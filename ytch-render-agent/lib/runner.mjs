// The agent's loop (WORKER_CONTRACT §3.15): ask the Hub for a render job every
// few seconds (that is also how the Hub knows this machine is online), render
// it, upload it, report it done. While a job runs, a timer sends
// agent_progress at least every heartbeat interval, whatever the renderer
// prints; an answer {stop: true} (the job moved to the cloud, or a person
// cancelled the sample) kills the render at once, deletes the job's folder
// and goes back to waiting. A failed render is reported with agent_fail, which
// moves the job to the cloud. A computer whose GPU is switched off in the Hub
// (Studio › Try a sample › "Use this computer's GPU") gets no job
// ({use_gpu: false}); it keeps asking, so it stays connected and takes the
// next job as soon as the switch is ON again. Each change is logged once.
import { createReadStream, statSync } from 'node:fs';
import { mkdir } from 'node:fs/promises';
import http from 'node:http';
import https from 'node:https';
import { join } from 'node:path';
import { HubError } from './hub.mjs';
import { renderBundle } from './render.mjs';
import { ensureRemotion } from './remotion.mjs';
import { download as dl, extract as tarx, removeDir, round, sleep as sleepFor } from './util.mjs';

// The job's percent by phase (the Hub maps it into the sample's rendering step).
export const JOB_PHASES = { downloading: [0, 10], preparing: [10, 15], rendering: [15, 90], encoding: [90, 95], uploading: [95, 100] };
export const jobPercent = (phase, frac) => {
  const [lo, hi] = JOB_PHASES[phase] ?? [0, 100];
  return Math.round(lo + Math.min(1, Math.max(0, frac)) * (hi - lo));
};

class Stop extends Error {
  constructor(answer) { super(answer?.message || `stop (${answer?.reason})`); this.answer = answer; }
}

/** PUT a file to a signed R2 URL with exactly the Content-Type the Hub signed, streamed, with a Content-Length. */
export function putFile(url, file, contentType, { signal } = {}) {
  return new Promise((resolve, reject) => {
    const size = statSync(file).size;
    const u = new URL(url);
    const req = (u.protocol === 'http:' ? http : https).request(u, {
      method: 'PUT', headers: { 'Content-Type': contentType, 'Content-Length': size }, signal,
    }, (res) => {
      res.resume();
      res.on('end', () => (res.statusCode >= 200 && res.statusCode < 300 ? resolve({ bytes: size }) : reject(new Error(`upload refused: HTTP ${res.statusCode}`))));
    });
    req.on('error', reject);
    createReadStream(file).pipe(req);
  });
}

export function createAgent({
  hub, info, jobsDir, remotionRoot, remotionDir = null, platform = process.platform, cpus = 4, nvenc = false, ffmpeg = 'ffmpeg',
  heartbeatMs = 5000, pollMs = 3000, progressGapMs = 2000,
  deps = {}, now = () => Date.now(), setIntervalFn = setInterval, clearIntervalFn = clearInterval, log = () => {},
  onBeat = () => {}, compute = null,
  // 1.3.0: (latest from agent_hello) → 'restart' when a newer agent is on disk and the service should start it.
  updater = null, updateEveryMs = 6 * 3600 * 1000,
}) {
  const d = {
    download: deps.download ?? ((url, file, o) => dl(url, file, o)),
    extract: deps.extract ?? ((tgz, dir, o) => tarx(tgz, dir, o)),
    ensureRemotion: deps.ensureRemotion ?? ((o) => ensureRemotion(o)),
    render: deps.render ?? ((o) => renderBundle(o)),
    upload: deps.upload ?? ((up, file, o) => putFile(up.signedUrl, file, up.contentType, o)),
    sleep: deps.sleep ?? sleepFor,
  };

  async function runJob(job) {
    const dir = join(jobsDir, job.id);
    const tgz = join(dir, 'bundle.tgz');
    const bundleDir = join(dir, 'bundle');
    const out = join(dir, `sample-${job.sample_id || job.id}.mp4`);
    const ac = new AbortController();
    const timings = {};
    let state = { phase: 'downloading', percent: 0, detail: 'Downloading the project' };
    let stopAnswer = null;
    let fatal = null;
    let lastSent = 0;

    // One progress call at a time; a newer state waiting meanwhile is sent right after (in order, no pile-up).
    let inflight = null;
    let again = false;
    const sendOne = async () => {
      lastSent = now();
      try {
        const a = await hub.call('agent_progress', { job_id: job.id, ...state });
        if (a?.stop && !stopAnswer) { stopAnswer = a; ac.abort(new Stop(a)); }
      } catch (e) {
        if (e instanceof HubError && e.status === 401) { fatal = e; ac.abort(e); return; }
        log(`progress not sent: ${e.message}`);   // the Hub moves the job after 60 s without news; keep going
      }
    };
    const send = () => {
      if (inflight) { again = true; return inflight; }
      inflight = (async () => {
        do { again = false; await sendOne(); } while (again && !stopAnswer && !fatal);
      })().finally(() => { inflight = null; });
      return inflight;
    };
    const set = (phase, frac, detail, force = false) => {
      state = { phase, percent: jobPercent(phase, frac), detail: detail ?? null };
      if (force || now() - lastSent >= progressGapMs) void send();
    };
    const timer = setIntervalFn(() => { void send(); }, heartbeatMs);
    const timed = async (key, fn) => { const t = now(); const r = await fn(); timings[key] = round((now() - t) / 1000, 2); return r; };

    log(`job ${job.id}: started`);
    try {
      await mkdir(dir, { recursive: true });
      set('downloading', 0, 'Downloading the project', true);
      await timed('download_s', () => d.download(job.bundle_url, tgz, {
        signal: ac.signal, onProgress: (done, total) => total && set('downloading', done / total, `${Math.round(done / 1e6)} of ${Math.round(total / 1e6)} MB`),
      }));
      await d.extract(tgz, bundleDir, { signal: ac.signal, platform });
      set('preparing', 0, 'Getting Remotion ready', true);
      const rem = await timed('prepare_s', () => d.ensureRemotion({
        version: job.spec?.remotion_version, remotionDir, cacheRoot: remotionRoot, platform, signal: ac.signal, log,
      }));
      set('rendering', 0, 'Rendering', true);
      const r = await d.render({
        bundleDir, out, workDir: dir, cli: rem.cli, platform, cpus, nvenc, ffmpeg, signal: ac.signal, log,
        onProgress: (p) => set(p.phase === 'encoding' ? 'encoding' : 'rendering', p.phase === 'encoding' ? (p.percent - 90) / 10 : p.percent / 90, p.detail),
      });
      timings.render_s = r.timings?.render_s;
      timings.encode_s = r.timings?.encode_s;
      if (r.fallback) timings.fallback = r.fallback;
      set('uploading', 0, 'Uploading the video', true);
      // 3 Dec 2026: storage can answer a PUT with a passing 500; ask for a fresh address and try again (3 tries).
      let up = null;
      await timed('upload_s', async () => {
        for (let attempt = 1; ; attempt++) {
          up = await hub.call('agent_upload_url', { job_id: job.id, file_name: `sample-${job.sample_id || job.id}.mp4` });
          if (stopAnswer) throw new Stop(stopAnswer);
          try { return await d.upload(up, out, { signal: ac.signal }); }
          catch (e) {
            if (attempt >= 3 || ac.signal.aborted || stopAnswer) throw e;
            log(`job ${job.id}: upload try ${attempt} failed (${e.message}); trying again`);
            await d.sleep(attempt * 4000, ac.signal);
          }
        }
      });
      if (stopAnswer) throw new Stop(stopAnswer);
      clearIntervalFn(timer);
      await hub.call('agent_done', { job_id: job.id, output_key: up.key, seconds: r.seconds, timings });
      log(`job ${job.id}: done in ${Object.entries(timings).map(([k, v]) => `${k} ${v}`).join(', ')}`);
      return { status: 'done', output_key: up.key, seconds: r.seconds, timings };
    } catch (e) {
      if (fatal) throw fatal;
      const s = stopAnswer || (e instanceof Stop ? e.answer : null) || (e instanceof HubError && e.payload?.stop ? e.payload : null);
      if (s) {
        log(`job ${job.id}: stopped (${s.reason || 'stop'}): ${s.message || ''}`.trim());
        return { status: 'stopped', reason: s.reason || 'stop' };
      }
      if (e instanceof HubError && e.status === 401) throw e;
      const msg = String(e?.message || e).slice(0, 1800);
      log(`job ${job.id}: failed: ${msg}`);
      try { await hub.call('agent_fail', { job_id: job.id, error: `Render on this ${platform === 'darwin' ? 'Mac' : platform === 'win32' ? 'PC' : 'machine'} failed: ${msg}` }); }
      catch (e2) { log(`agent_fail not sent: ${e2.message}`); }
      return { status: 'failed', error: msg };
    } finally {
      clearIntervalFn(timer);
      if (!ac.signal.aborted) ac.abort(new Error('job over'));
      await removeDir(dir);
    }
  }

  // The Hub's GPU switch as last seen (null = not told yet; older Hubs never say).
  let gpuOn = null;
  function noteGpu(on) {
    if (typeof on !== 'boolean' || on === gpuOn) return;
    if (on === false) log('GPU switched off in the Hub: samples render in the cloud. Staying connected; switch it back on in Studio › Try a sample.');
    else if (gpuOn === false) log('GPU switched on in the Hub: waiting for render jobs');
    gpuOn = on;
  }

  // "Only my samples" (Hub v33) as last seen: logged once when it changes.
  let onlyOwner = null;
  function noteOnly(on) {
    if (typeof on !== 'boolean' || on === onlyOwner) return;
    if (on) log('"Only my samples" is on in the Hub: this computer renders only its owner\'s samples.');
    else if (onlyOwner === true) log('"Only my samples" is off in the Hub: this computer renders the team\'s samples again.');
    onlyOwner = on;
  }

  /** One claim: runs the job when there is one. → null (nothing to do) or the job's result. */
  async function runOnce() {
    const c = await hub.call('agent_claim', {});
    noteGpu(c?.use_gpu);
    noteOnly(c?.only_owner);
    try { onBeat({ use_gpu: c?.use_gpu ?? null, only_owner: c?.only_owner ?? null, job: c?.job?.id ?? null }); } catch { /* status only */ }
    if (!c?.job) return compute ? compute.runOnce() : null;  // Snowy Studio: no render → heavy-work jobs
    return runJob(c.job);
  }

  /** 1.3.0: a newer agent from the Hub → 'restart' (only between jobs; a failed update never stops the agent). */
  async function maybeUpdate(latest) {
    if (!updater || !latest) return null;
    try { return (await updater(latest)) === 'restart' ? 'restart' : null; } catch (e) { log(`update check failed: ${e?.message || e}`); return null; }
  }

  /**
   * Forever (until signal): hello, then claim / render / wait. A 401 ends the loop with a clear error.
   * → hello, with restart: true when a newer agent was put on disk (the service starts it again).
   */
  async function loop(signal) {
    const hello = await hub.call('agent_hello', { info });
    if (hello?.poll_s) pollMs = Math.max(1000, hello.poll_s * 1000);
    if (hello?.heartbeat_s) heartbeatMs = Math.min(heartbeatMs, hello.heartbeat_s * 1000 / 2);
    log(`connected as "${hello?.name ?? '?'}"; waiting for render jobs`);
    noteGpu(hello?.use_gpu);
    if ((await maybeUpdate(hello?.latest)) === 'restart') return { ...hello, restart: true };
    let checked = now();
    let backoff = pollMs;
    while (!signal?.aborted) {
      try {
        const r = await runOnce();
        backoff = pollMs;
        if (!r && updater && now() - checked >= updateEveryMs) {          // idle: ask the Hub for a newer agent
          checked = now();
          const again = await hub.call('agent_hello', { info });
          if ((await maybeUpdate(again?.latest)) === 'restart') return { ...hello, restart: true };
        }
        if (!r) await d.sleep(pollMs, signal);
      } catch (e) {
        if (e instanceof HubError && e.status === 401) throw e;
        log(`the Hub did not answer: ${e.message}; trying again`);
        await d.sleep(backoff, signal);
        backoff = Math.min(30000, backoff * 2);
      }
    }
    return hello;
  }

  return { runJob, runOnce, loop };
}
