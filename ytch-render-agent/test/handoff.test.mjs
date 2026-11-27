// The handoff (WORKER_CONTRACT §3.15): the agent renders a job, stops at once
// when the Hub moves it to the cloud, sends its heartbeat while the renderer
// is quiet, reports a crash, and says clearly when its token is refused.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { createHub, HubError, UNAUTHORIZED } from '../lib/hub.mjs';
import { createAgent, jobPercent } from '../lib/runner.mjs';
import { alive, fakeDeps, fakeHub, job, TOKEN, wait } from './helpers.mjs';

const AGENT = fileURLToPath(new URL('../bin/agent.mjs', import.meta.url));
const servers = [];
after(async () => { for (const s of servers) await s.close(); });

async function setup(handlers, fakeArgs, opts = {}) {
  const hub = await fakeHub({
    agent_hello: { agent_id: 'a1', name: 'Test Mac', platform: 'darwin', poll_s: 3, heartbeat_s: 10, offline_after_s: 60 },
    agent_upload_url: (a) => ({ signedUrl: `${hubUrl()}upload/${a.file_name}`, publicUrl: 'https://pub/x.mp4', key: `ytch/samples/2026-11/${a.file_name}`, contentType: 'video/mp4' }),
    agent_done: { ok: true },
    agent_fail: { moved: true },
    agent_progress: { stop: false },
    ...handlers,
  });
  servers.push(hub);
  function hubUrl() { return hub.url; }
  const jobsDir = mkdtempSync(join(tmpdir(), 'agent-test-'));
  const client = createHub({ url: hub.url, token: TOKEN, waits: [10] });
  const agent = createAgent({
    hub: client, info: { platform: 'darwin' }, jobsDir, remotionRoot: join(jobsDir, 'remotion'), platform: 'darwin', cpus: 2,
    heartbeatMs: opts.heartbeatMs ?? 1000, pollMs: opts.pollMs ?? 30, progressGapMs: opts.progressGapMs ?? 0,
    deps: { ...fakeDeps(fakeArgs), sleep: (ms) => wait(Math.min(ms, 30)) }, log: opts.log,
  });
  return { hub, agent, jobsDir };
}

test('claim → render → upload → done, with timings and the exact Content-Type', async () => {
  let given = 0;
  const { hub, agent, jobsDir } = await setup({ agent_claim: () => (given++ ? { job: null } : { job: job() }) }, ['--frames', '20', '--every', '5']);
  const r = await agent.runOnce();
  assert.equal(r.status, 'done');
  assert.equal(r.output_key, 'ytch/samples/2026-11/sample-sample-1.mp4');
  const tools = hub.tools();
  assert.deepEqual(tools.filter((t) => t !== 'agent_progress'), ['agent_claim', 'agent_upload_url', 'agent_done']);
  const done = hub.calls.find((c) => c.tool === 'agent_done').args;
  assert.equal(done.job_id, 'job-1');
  assert.equal(done.seconds, 30);
  for (const k of ['download_s', 'prepare_s', 'render_s', 'encode_s', 'upload_s']) assert.equal(typeof done.timings[k], 'number', k);
  // Progress calls go one at a time and a newer state replaces a waiting one, so a
  // short phase (preparing) may be skipped; the order never goes back.
  const phases = hub.calls.filter((c) => c.tool === 'agent_progress').map((c) => c.args.phase);
  for (const p of ['downloading', 'rendering', 'uploading']) assert.ok(phases.includes(p), p);
  const order = ['downloading', 'preparing', 'rendering', 'encoding', 'uploading'];
  assert.ok(phases.every((p, i) => i === 0 || order.indexOf(p) >= order.indexOf(phases[i - 1])), phases.join(' → '));
  const pct = hub.calls.filter((c) => c.tool === 'agent_progress').map((c) => c.args.percent);
  assert.ok(pct.every((p, i) => i === 0 || p >= pct[i - 1] - 0), 'percent only moves forward');
  assert.equal(hub.puts.length, 1);
  assert.equal(hub.puts[0].contentType, 'video/mp4');
  assert.equal(hub.puts[0].length, hub.puts[0].bytes);
  assert.ok(hub.calls.every((c) => c.auth === `Bearer ${TOKEN}`));
  assert.ok(!existsSync(join(jobsDir, 'job-1')), 'the job folder is deleted');
});

test('moved to the cloud mid-render: the render is killed within ~1 s, nothing is uploaded, polling goes on', async () => {
  const pidfile = join(mkdtempSync(join(tmpdir(), 'pid-')), 'pid');
  let moved = false;
  const { hub, agent, jobsDir } = await setup({
    agent_claim: (_a, calls) => (calls.filter((c) => c.tool === 'agent_claim').length === 1 ? { job: job() } : { job: null }),
    agent_progress: (a) => {
      if (a.phase === 'rendering' && a.percent >= 20) { moved = true; return { stop: true, reason: 'moved', message: 'This job moved to the cloud; stop.' }; }
      return { stop: false };
    },
  }, ['--frames', '400', '--every', '25', '--pidfile', pidfile]);   // 10 s of "rendering" unless stopped
  const t0 = Date.now();
  const r = await agent.runOnce();
  const took = Date.now() - t0;
  assert.equal(r.status, 'stopped');
  assert.equal(r.reason, 'moved');
  assert.ok(moved);
  const stopAt = hub.calls.find((c) => c.tool === 'agent_progress' && c.args.percent >= 20).at;
  assert.ok(Date.now() - stopAt < 1500 && took < 8000, `stopped ${Date.now() - stopAt} ms after the answer`);
  const pid = Number(readFileSync(pidfile, 'utf8'));
  await wait(100);
  assert.equal(alive(pid), false, 'the renderer process is gone');
  assert.ok(!hub.tools().includes('agent_done') && !hub.tools().includes('agent_upload_url') && !hub.tools().includes('agent_fail'));
  assert.equal(hub.puts.length, 0);
  assert.ok(!existsSync(join(jobsDir, 'job-1')), 'temp files deleted');
  // ...and the agent keeps polling for the next job.
  const ac = new AbortController();
  const loop = agent.loop(ac.signal);
  await wait(200);
  ac.abort();
  await loop;
  assert.ok(hub.tools().filter((t) => t === 'agent_claim').length >= 3, 'claims again after the stop');
});

test('the heartbeat goes on while the renderer prints nothing', async () => {
  const { hub, agent } = await setup({ agent_claim: { job: job() } }, ['--frames', '2', '--every', '1', '--silent', '1300'], { heartbeatMs: 150, progressGapMs: 10_000 });
  const r = await agent.runJob(job());
  assert.equal(r.status, 'done');
  const beats = hub.calls.filter((c) => c.tool === 'agent_progress').map((c) => c.at);
  assert.ok(beats.length >= 7, `${beats.length} progress calls`);
  const gaps = beats.slice(1).map((t, i) => t - beats[i]);
  assert.ok(Math.max(...gaps) < 450, `largest gap ${Math.max(...gaps)} ms (heartbeat 150 ms)`);
});

test('a renderer crash → agent_fail with the reason (the Hub moves the job to the cloud)', async () => {
  const { hub, agent } = await setup({}, ['--frames', '20', '--every', '5', '--exit', '3']);
  const r = await agent.runJob(job());
  assert.equal(r.status, 'failed');
  const fail = hub.calls.find((c) => c.tool === 'agent_fail');
  assert.ok(fail, 'agent_fail sent');
  assert.match(fail.args.error, /Remotion could not render \(exit 3\).*crashed/);
  assert.match(fail.args.error, /^Render on this Mac failed/);
  assert.ok(!hub.tools().includes('agent_done'));
});

test('agent_done refused because the job moved meanwhile → stopped, not failed', async () => {
  const { hub, agent } = await setup({
    agent_done: { __status: 409, body: { error: 'This job moved to the cloud; delete your copy.', stop: true, reason: 'moved' } },
  }, ['--frames', '5', '--every', '1']);
  const r = await agent.runJob(job());
  assert.equal(r.status, 'stopped');
  assert.ok(!hub.tools().includes('agent_fail'));
});

test('401: a clear message, never the token (client and CLI)', async () => {
  const hub = await fakeHub({ agent_hello: { __status: 401, body: { error: `Unauthorized ${TOKEN}` } } });
  servers.push(hub);
  await assert.rejects(createHub({ url: hub.url, token: TOKEN }).call('agent_hello', {}), (e) => {
    assert.ok(e instanceof HubError && e.status === 401);
    assert.equal(e.message, UNAUTHORIZED);
    assert.ok(!e.message.includes(TOKEN));
    return true;
  });
  const home = mkdtempSync(join(tmpdir(), 'agent-home-'));
  // Async: the fake Hub answers from this same process.
  const r = await new Promise((resolve) => {
    const c = spawn(process.execPath, [AGENT, 'status'], { env: { ...process.env, YTCH_AGENT_HOME: home, YTCH_AGENT_TOKEN: TOKEN, YTCH_WORKER_URL: hub.url } });
    let stdout = '', stderr = '';
    c.stdout.on('data', (d) => { stdout += d; });
    c.stderr.on('data', (d) => { stderr += d; });
    c.on('close', (status) => resolve({ status, stdout, stderr }));
  });
  assert.equal(r.status, 4);
  assert.match(r.stderr, /did not accept this agent's token/);
  assert.ok(!r.stderr.includes(TOKEN) && !r.stdout.includes(TOKEN));
});

test('502s are retried; the job percent only moves forward through the phases', async () => {
  let n = 0;
  const hub = await fakeHub({ agent_claim: () => (n++ < 2 ? { __status: 502, body: { error: 'bad gateway' } } : { job: null }) });
  servers.push(hub);
  const r = await createHub({ url: hub.url, token: TOKEN, waits: [5, 5, 5] }).call('agent_claim', {});
  assert.deepEqual(r, { job: null });
  assert.equal(hub.calls.length, 3);
  assert.deepEqual(['downloading', 'preparing', 'rendering', 'encoding', 'uploading'].map((p) => [jobPercent(p, 0), jobPercent(p, 1)]),
    [[0, 10], [10, 15], [15, 90], [90, 95], [95, 100]]);
});

test('a late computer (it slept through the move): the upload URL is refused, nothing is PUT, nothing is reported done', async () => {
  const { hub, agent } = await setup({
    agent_upload_url: { __status: 409, body: { error: 'This job moved to the cloud (no news from you for 2 minutes). Delete your copy and stop.', stop: true, reason: 'moved' } },
  }, ['--frames', '5', '--every', '1']);
  const r = await agent.runJob(job());
  assert.equal(r.status, 'stopped');
  assert.equal(r.reason, 'moved');
  const tools = hub.tools();
  assert.ok(!tools.includes('agent_done') && !tools.includes('agent_fail'), tools.join(','));
  assert.equal(hub.puts.length, 0, 'no PUT of an old half result');
});

test('GPU switched off in the Hub: no job, still asking (connected), one log line; ON again takes the next job', async () => {
  const answers = [{ job: null, use_gpu: false }, { job: null, use_gpu: false }, { job: null, use_gpu: true }, { job: job(), use_gpu: true }];
  let n = 0;
  const lines = [];
  const { hub, agent } = await setup({ agent_claim: () => answers[Math.min(n++, answers.length - 1)] }, ['--frames', '10', '--every', '5'],
    { log: (m) => lines.push(m) });
  assert.equal(await agent.runOnce(), null, 'OFF: nothing to render');
  assert.equal(await agent.runOnce(), null, 'OFF: still nothing, still asking');
  assert.equal(lines.filter((l) => /GPU switched off/.test(l)).length, 1, 'the OFF line is logged once');
  assert.equal(await agent.runOnce(), null, 'ON: no job yet');
  assert.equal(lines.filter((l) => /GPU switched on/.test(l)).length, 1, 'the ON line is logged once');
  const r = await agent.runOnce();
  assert.equal(r.status, 'done', 'ON: the next job renders here');
  assert.equal(hub.tools().filter((t) => t === 'agent_claim').length, 4, 'it kept asking the whole time');
});

test('start writes its log file (--log) and state.json; status then says it runs here; Only my samples is logged once', async () => {
  const hub = await fakeHub({
    agent_hello: { agent_id: 'a1', name: 'Test PC', platform: 'win32', poll_s: 1, heartbeat_s: 10, offline_after_s: 120, use_gpu: true },
    agent_claim: { job: null, use_gpu: true, only_owner: true },
  });
  servers.push(hub);
  const home = mkdtempSync(join(tmpdir(), 'agent-home-'));
  const log = join(home, 'logs', 'agent.log');
  const env = { ...process.env, YTCH_AGENT_HOME: home, YTCH_AGENT_TOKEN: TOKEN, YTCH_WORKER_URL: hub.url };
  const c = spawn(process.execPath, [AGENT, 'start', '--log', log], { env, stdio: 'ignore' });
  try {
    for (let i = 0; i < 100 && !(existsSync(log) && readFileSync(log, 'utf8').includes('Only my samples')); i++) await wait(50);
    for (let i = 0; i < 60 && hub.tools().filter((t) => t === 'agent_claim').length < 2; i++) await wait(50);
    const text = readFileSync(log, 'utf8');
    assert.match(text, /connected as "Test PC"/);
    assert.equal(text.match(/"Only my samples" is on/g)?.length, 1, 'logged once');
    assert.ok(!text.includes(TOKEN));
    const st = JSON.parse(readFileSync(join(home, 'state.json'), 'utf8'));
    assert.equal(st.pid, c.pid);
    assert.equal(st.only_owner, true);
    const out = await new Promise((resolve) => {
      let s = '';
      const p = spawn(process.execPath, [AGENT, 'status'], { env });
      p.stdout.on('data', (d) => { s += d; });
      p.on('close', (code) => resolve({ code, s }));
    });
    assert.equal(out.code, 0);
    assert.match(out.s, new RegExp(`running in the background \\(pid ${c.pid}`));
  } finally {
    c.kill('SIGTERM');
    await new Promise((r) => c.on('close', r));
  }
  const after = await new Promise((resolve) => {
    let s = '';
    const p = spawn(process.execPath, [AGENT, 'status'], { env });
    p.stdout.on('data', (d) => { s += d; });
    p.on('close', (code) => resolve({ code, s }));
  });
  assert.equal(after.code, 3, 'status exits 3 when no agent runs here');
  assert.match(after.s, /not running/);
});
