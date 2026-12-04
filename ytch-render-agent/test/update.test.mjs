// 1.3.0 (4 Dec 2026): the agent updates itself from the Hub's newest zip.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';
import { collect, zip } from '../bin/pack.mjs';
import { createAgent } from '../lib/runner.mjs';
import { agentFiles, compareVersions, inGitCheckout, selfUpdate, underService, unzip } from '../lib/update.mjs';
import { VERSION } from '../lib/system.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const sha = (b) => createHash('sha256').update(b).digest('hex');

/** A copy of this agent with another VERSION, packed like bin/pack.mjs packs it. */
function release(version) {
  const dir = mkdtempSync(join(tmpdir(), 'agent-release-'));
  for (const f of ['bin', 'lib', 'package.json', 'README.md']) cpSync(join(ROOT, f), join(dir, f), { recursive: true });
  const sys = join(dir, 'lib', 'system.mjs');
  writeFileSync(sys, readFileSync(sys, 'utf8').replace(/VERSION = '[^']+'/, `VERSION = '${version}'`));
  return zip(collect(dir));
}

/** An installed agent (no .git anywhere above it). */
function installed() {
  const dir = mkdtempSync(join(tmpdir(), 'agent-installed-'));
  for (const f of ['bin', 'lib', 'package.json', 'README.md']) cpSync(join(ROOT, f), join(dir, f), { recursive: true });
  return dir;
}

const serve = (buf, status = 200) => async () => ({ ok: status === 200, status, headers: { get: () => String(buf.length) }, arrayBuffer: async () => buf });

test('versions compare by number; a missing one is the oldest', () => {
  assert.equal(compareVersions('1.10.0', '1.9.2'), 1);
  assert.equal(compareVersions('1.3.0', '1.3'), 0);
  assert.equal(compareVersions('1.2.0', '1.3.0'), -1);
  assert.equal(compareVersions(undefined, '1.0.0'), -1);
  assert.equal(compareVersions('1.0.0', 'x'), 1);
});

test('a zip made by pack.mjs unpacks to the same files; anything outside the agent folder is refused', () => {
  const buf = release('9.9.9');
  const files = agentFiles(unzip(buf));
  assert.ok(files['bin/agent.mjs'] && files['lib/update.mjs'] && files['package.json']);
  assert.ok(files['lib/system.mjs'].toString().includes("VERSION = '9.9.9'"));
  const bad = zip([{ name: 'ytch-render-agent/../evil.mjs', data: Buffer.from('x'), mode: 0o644 }]);
  assert.throws(() => agentFiles(unzip(bad)), /unsafe path/);
  const outside = zip([{ name: 'other/agent.mjs', data: Buffer.from('x'), mode: 0o644 }]);
  assert.throws(() => agentFiles(unzip(outside)), /outside/);
  const broken = Buffer.from(buf); broken[60] ^= 0xff;
  assert.throws(() => agentFiles(unzip(broken)));
});

test('a newer release with the right SHA-256 replaces the agent files', async () => {
  const buf = release('9.9.9');
  const root = installed();
  const logs = [];
  const u = await selfUpdate({ latest: { version: '9.9.9', zip_url: 'https://hub.example/downloads/a.zip', sha256: sha(buf) }, current: VERSION, root, env: {}, fetchFn: serve(buf), log: (m) => logs.push(m) });
  assert.deepEqual(u, { updated: true, version: '9.9.9' });
  assert.ok(readFileSync(join(root, 'lib', 'system.mjs'), 'utf8').includes("VERSION = '9.9.9'"));
  assert.ok(!existsSync(join(root, 'lib', 'system.mjs.update')));
});

test('nothing changes on disk for a wrong SHA-256, a non-https address, the same version, a git checkout or the switch off', async () => {
  const buf = release('9.9.9');
  const root = installed();
  const before = readFileSync(join(root, 'lib', 'system.mjs'), 'utf8');
  const latest = { version: '9.9.9', zip_url: 'https://hub.example/a.zip', sha256: sha(buf) };
  assert.equal((await selfUpdate({ latest: { ...latest, sha256: 'f'.repeat(64) }, current: VERSION, root, env: {}, fetchFn: serve(buf) })).reason, 'failed');
  assert.equal((await selfUpdate({ latest: { ...latest, zip_url: 'http://hub.example/a.zip' }, current: VERSION, root, env: {}, fetchFn: serve(buf) })).reason, 'bad-release');
  assert.equal((await selfUpdate({ latest: { ...latest, version: VERSION }, current: VERSION, root, env: {}, fetchFn: serve(buf) })).reason, 'current');
  assert.equal((await selfUpdate({ latest, current: VERSION, root, env: { YTCH_AGENT_NO_UPDATE: '1' }, fetchFn: serve(buf) })).reason, 'off');
  assert.equal((await selfUpdate({ latest: { ...latest, version: '9.9.8' }, current: VERSION, root, env: {}, fetchFn: serve(buf) })).reason, 'failed');   // the zip is 9.9.9
  assert.equal((await selfUpdate({ latest, current: VERSION, root, env: {}, fetchFn: serve(buf, 404) })).reason, 'failed');
  assert.equal((await selfUpdate({ latest: null, current: VERSION, root, env: {} })).reason, 'no-release');
  mkdirSync(join(root, '.git'));
  assert.ok(inGitCheckout(join(root, 'lib')));
  assert.equal((await selfUpdate({ latest, current: VERSION, root, env: {}, fetchFn: serve(buf) })).reason, 'git');
  assert.equal(readFileSync(join(root, 'lib', 'system.mjs'), 'utf8'), before);
});

test('the service is told apart from a terminal start', () => {
  assert.equal(underService({ env: { YTCH_AGENT_SERVICE: '1' }, platform: 'linux', ppid: 99 }), true);
  assert.equal(underService({ env: {}, platform: 'darwin', ppid: 1 }), true);
  assert.equal(underService({ env: {}, platform: 'darwin', ppid: 4242 }), false);
  assert.equal(underService({ env: { YTCH_AGENT_LOG: 'C:\\x\\agent.log' }, platform: 'win32', ppid: 4242 }), true);
});

test('the loop stops for a restart when the updater put a newer agent on disk (at hello, and between jobs)', async () => {
  const calls = [];
  const hub = { call: async (tool) => { calls.push(tool); return tool === 'agent_hello' ? { name: 'Mac', latest: { version: '9.9.9' } } : { job: null }; } };
  const base = { hub, info: {}, jobsDir: tmpdir(), remotionRoot: tmpdir(), deps: { sleep: async () => {} } };
  let r = await createAgent({ ...base, updater: async () => 'restart' }).loop(new AbortController().signal);
  assert.equal(r.restart, true);
  assert.deepEqual(calls, ['agent_hello']);
  // Between jobs: the first check says nothing; 6 hours later the second one restarts.
  calls.length = 0;
  let t = 0, n = 0;
  r = await createAgent({ ...base, now: () => (t += 3 * 3600 * 1000), updater: async () => (n++ ? 'restart' : null) }).loop(new AbortController().signal);
  assert.equal(r.restart, true);
  assert.equal(calls.filter((c) => c === 'agent_hello').length, 2);
  // No updater (or one that throws): the loop keeps going until it is stopped.
  const ac = new AbortController();
  let claims = 0;
  const hub2 = { call: async (tool) => { if (tool === 'agent_claim' && ++claims === 3) ac.abort(); return tool === 'agent_hello' ? { latest: { version: '9.9.9' } } : { job: null }; } };
  r = await createAgent({ ...base, hub: hub2, updater: async () => { throw new Error('boom'); } }).loop(ac.signal);
  assert.equal(r.restart, undefined);
});
