#!/usr/bin/env node
// ytch-render-agent — renders YT Channel Hub Studio samples on your own Mac or
// PC (worker contract 24, WORKER_CONTRACT §3.15). See README.md.
//
//   node bin/agent.mjs login [--url <ytch-worker URL>]     the token comes from stdin (never an argument)
//   node bin/agent.mjs start [--remotion-dir DIR]          wait for render jobs (Ctrl+C stops)
//   node bin/agent.mjs status                              is the agent running here, is the Hub reachable, who am I
//   node bin/agent.mjs render <bundle.tgz|dir> --out f.mp4 [--json-progress] [--remotion-dir DIR]
//                                                          one bundle, no Hub (the cloud uses this too)
//   node bin/agent.mjs prepare [--version 4.0.543]         install Remotion and its headless Chrome now, so the first job is fast,
//                                                         and Rhubarb Lip Sync 1.14.0 (pinned, hash-checked; contract 28)
//   node bin/agent.mjs lipsync <audio.wav> [--text "…"]     a voice line's mouth cues (A-H, X) as JSON, with the pinned Rhubarb
//   node bin/agent.mjs install-service [--dry-run]         keep it running (macOS LaunchAgent / Windows task at logon, hidden)
//   node bin/agent.mjs uninstall-service [--dry-run]       stop it and remove the service (the token stays: remove the computer in the Hub)
//   start --log FILE (or YTCH_AGENT_LOG) also writes everything it prints to FILE (the Windows task does).
//   start updates the agent by itself when the Hub has a newer one (1.3.0; not in a git checkout, not with
//   YTCH_AGENT_NO_UPDATE=1): it checks at start and every 6 hours between jobs, then the service restarts it.
import { mkdtempSync, readFileSync, statSync } from 'node:fs';
import { mkdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import { delimiter, dirname } from 'node:path';

// 9 Dec 2026: a service starts with a bare PATH; whatever this agent runs (npm, its install scripts, Remotion) finds
// the same node that runs the agent.
{
  const bin = dirname(process.execPath);
  const parts = (process.env.PATH || '').split(delimiter);
  if (!parts.includes(bin)) process.env.PATH = [bin, ...parts.filter(Boolean)].join(delimiter);
}
import { configDir, localState, paths, pidAlive, readConfig, readState, readToken, workerUrl, writeConfig, writeState, writeToken } from '../lib/config.mjs';
import { createHub, HubError } from '../lib/hub.mjs';
import { renderBundle } from '../lib/render.mjs';
import { ensureRemotion } from '../lib/remotion.mjs';
import { createAgent } from '../lib/runner.mjs';
import { createCompute, findChrome } from '../lib/compute.mjs';
import { applyServicePlan, servicePlan } from '../lib/service.mjs';
import { detect, machineWord, systemFfmpeg } from '../lib/system.mjs';
import { extract, redact, removeDir, round, run, teeConsole } from '../lib/util.mjs';
import { remotionRoot } from '../lib/render.mjs';
import { RHUBARB, ensureRhubarb, findRhubarb, lipsync } from '../lib/rhubarb.mjs';
import { selfUpdate, underService } from '../lib/update.mjs';

export const DEFAULT_REMOTION = '4.0.543';   // the kits' Remotion version (render.json names the exact one per job)

const SCRIPT = fileURLToPath(import.meta.url);
const AGENT_ROOT = resolve(SCRIPT, '..', '..');   // the agent's folder (bin/, lib/), which an update replaces
const HELP = (() => {
  const lines = readFileSync(SCRIPT, 'utf8').split('\n').slice(1);
  const end = lines.findIndex((l) => !l.startsWith('//'));
  return lines.slice(0, end).map((l) => l.replace(/^\/\/ ?/, '')).join('\n');
})();

function parse(argv) {
  const a = { _: [], flags: {} };
  for (let i = 0; i < argv.length; i++) {
    const x = argv[i];
    if (x.startsWith('--')) {
      const [k, v] = x.slice(2).split('=', 2);
      if (v !== undefined) a.flags[k] = v;
      else if (argv[i + 1] !== undefined && !argv[i + 1].startsWith('--') && !['json-progress', 'dry-run'].includes(k)) a.flags[k] = argv[++i];
      else a.flags[k] = true;
    } else a._.push(x);
  }
  return a;
}

const stamp = () => new Date().toLocaleString('sv-SE');   // local time, 2026-11-20 21:15:10

async function readStdin() {
  if (process.stdin.isTTY) {
    throw new Error('Pipe the token in, so it is never shown or saved in your shell history:\n'
      + '  macOS:   read -s "T?Agent token: " && printf %s "$T" | node bin/agent.mjs login --url <ytch-worker URL>; unset T\n'
      + '  Windows: $t = Read-Host -AsSecureString "Agent token"; [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($t)) | node bin\\agent.mjs login --url <ytch-worker URL>; Remove-Variable t');
  }
  let s = '';
  for await (const c of process.stdin) s += c;
  return s.trim();
}

async function main() {
  const { _: [cmd, ...rest], flags } = parse(process.argv.slice(2));
  const dir = configDir();
  const p = paths(dir);
  let token = null;
  const say = (m) => console.log(redact(m, token));

  if (!cmd || cmd === 'help' || flags.help) { console.log(HELP); return 0; }

  if (cmd === 'login') {
    const url = workerUrl(dir, { flag: typeof flags.url === 'string' ? flags.url : undefined });
    if (!url) throw new Error('Give the ytch-worker URL once: login --url https://<project>.supabase.co/functions/v1/ytch-worker');
    token = await readStdin();
    if (!/^ytra_[0-9a-f]{64}$/.test(token)) throw new Error('That is not an agent token (it starts with "ytra_" and has 64 more characters). Copy it again from the Hub.');
    const info = detect();
    const hello = await createHub({ url, token }).call('agent_hello', { info });
    writeConfig(dir, { ...readConfig(dir), url });
    const file = writeToken(dir, token);
    say(`Logged in as "${hello?.name}". The token is saved in ${file} (only your user can read it).`);
    say('Next: node bin/agent.mjs start   (or install-service to keep it running)');
    return 0;
  }

  if (cmd === 'render') {
    const src = rest[0];
    const out = flags.out;
    if (!src || typeof out !== 'string') throw new Error('Usage: render <bundle.tgz|dir> --out f.mp4 [--json-progress] [--remotion-dir DIR]');
    const json = !!flags['json-progress'];
    const emit = (o) => (json ? console.log(JSON.stringify(o)) : o.detail && console.log(`${stamp()} ${o.phase} ${o.percent ?? ''}% ${o.detail}`));
    const t0 = Date.now();
    const work = mkdtempSync(join(tmpdir(), 'ytch-render-'));
    const timings = {};
    try {
      let bundleDir = resolve(src);
      if (statSync(bundleDir).isFile()) {
        emit({ phase: 'preparing', percent: 0, detail: 'Unpacking the bundle' });
        const t = Date.now();
        bundleDir = join(work, 'bundle');
        await extract(resolve(src), bundleDir);
        timings.extract_s = round((Date.now() - t) / 1000, 2);
      }
      const spec = JSON.parse(readFileSync(join(bundleDir, 'render.json'), 'utf8'));
      const t1 = Date.now();
      const rem = await ensureRemotion({ version: spec.remotion_version, remotionDir: typeof flags['remotion-dir'] === 'string' ? resolve(flags['remotion-dir']) : null, cacheRoot: p.remotion, log: (m) => emit({ phase: 'preparing', detail: m }) });
      timings.prepare_s = round((Date.now() - t1) / 1000, 2);
      const sys = detect();
      const r = await renderBundle({
        bundleDir, out: resolve(out), workDir: work, cli: rem.cli, platform: sys.platform, cpus: sys.cpus, nvenc: sys.nvenc, ffmpeg: sys.ffmpeg ?? 'ffmpeg',
        onProgress: emit, log: (m) => emit({ phase: 'rendering', detail: m }),
      });
      Object.assign(timings, r.timings, { total_s: round((Date.now() - t0) / 1000, 2) });
      console.log(JSON.stringify({ done: true, out: r.out, seconds: r.seconds, width: r.width, height: r.height, frames: r.frames,
        hardware: r.hardware, nvenc: r.nvenc, fallback: r.fallback, timings, command: r.command }));
      return 0;
    } finally {
      await removeDir(work);
    }
  }

  if (cmd === 'prepare') {
    const version = typeof flags.version === 'string' ? flags.version : DEFAULT_REMOTION;
    const rem = await ensureRemotion({ version, cacheRoot: p.remotion, log: say });
    say(`Remotion ${rem.version} is ready in ${rem.dir}${rem.installed ? ' (installed now)' : ''}. Getting its headless Chrome…`);
    const r = await run(process.execPath, [rem.cli, 'browser', 'ensure'], { cwd: remotionRoot(rem.cli), onLine: (l) => /download|ready|ensure|Mb/i.test(l) && say(l.trim()) });
    if (r.code !== 0) throw new Error(`Remotion could not get its headless Chrome (exit ${r.code}): ${r.tail.slice(-300)}`);
    const rh = await ensureRhubarb({ root: join(dir, 'rhubarb'), log: say });
    say(`Rhubarb Lip Sync ${RHUBARB.version} is ready: ${rh.exe}${rh.installed ? ' (installed now)' : ''}.`);
    say('Ready: the first render job will not need to download anything.');
    return 0;
  }

  if (cmd === 'lipsync') {
    const audio = rest[0];
    if (!audio) throw new Error('lipsync needs a voice line: node bin/agent.mjs lipsync line.wav [--text "…"]');
    const rh = findRhubarb(join(dir, 'rhubarb'));
    if (!rh) throw new Error('Rhubarb is not installed yet: run node bin/agent.mjs prepare');
    const mouth = await lipsync({ exe: rh, audio: resolve(audio), text: typeof flags.text === 'string' ? flags.text : null });
    console.log(JSON.stringify({ mouth }));
    return 0;
  }

  if (cmd === 'install-service' || cmd === 'uninstall-service') {
    const plan = servicePlan({ action: cmd === 'install-service' ? 'install' : 'uninstall', script: SCRIPT, dir });
    applyServicePlan(plan, { dryRun: !!flags['dry-run'], dir, killAgent: () => stopRunningAgent(dir, say) });
    if (cmd === 'uninstall-service' && !flags['dry-run']) {
      say('This computer stays in the Hub (offline). To remove it for good: Studio › Try a sample › Your computers › Remove.');
    }
    return 0;
  }

  if (cmd === 'status' || cmd === 'start') {
    const logFile = typeof flags.log === 'string' ? flags.log : process.env.YTCH_AGENT_LOG;
    if (cmd === 'start' && logFile) teeConsole(resolve(logFile));
    const url = workerUrl(dir, { flag: typeof flags.url === 'string' ? flags.url : undefined });
    token = readToken(dir);
    if (!url || !token) throw new Error('Not logged in yet. Run login first (Studio › Try a sample › Your computers › How to connect your computer).');
    const info = detect();
    const hub = createHub({ url, token });
    if (cmd === 'status') {
      const here = localState(readState(dir));
      const hello = await hub.call('agent_hello', { info });
      say(`Connected as "${hello?.name}" (${machineWord(info.platform)}, ${info.cpus} CPU cores, GPU: ${info.gpu ?? 'unknown'}${info.platform === 'win32' ? `, NVENC: ${info.nvenc ? 'yes' : 'no'}` : ''}).`);
      say(here.text);
      if (hello?.use_gpu === false) say('GPU is switched OFF in the Hub: samples render in the cloud until you switch it ON (Your computers).');
      if (!here.running) return 3;
      return 0;
    }
    const started = new Date().toISOString();
    const beat = (b = {}) => writeState(dir, { pid: process.pid, ppid: process.ppid, version: info.version, started_at: started, seen_at: new Date().toISOString(), ...b });
    beat();
    await mkdir(p.jobs, { recursive: true });
    const ac = new AbortController();
    for (const s of ['SIGINT', 'SIGTERM']) process.on(s, () => { say(`${stamp()} stopping`); ac.abort(); });
    const agent = createAgent({
      hub, info, jobsDir: p.jobs, remotionRoot: p.remotion,
      remotionDir: typeof flags['remotion-dir'] === 'string' ? resolve(flags['remotion-dir']) : null, platform: info.platform, cpus: info.cpus, nvenc: info.nvenc, ffmpeg: info.ffmpeg ?? 'ffmpeg',
      log: (m) => say(`${stamp()} ${m}`), onBeat: beat,
      compute: createCompute({ hub, root: join(p.dir, 'compute'), ffmpeg: info.ffmpeg ?? systemFfmpeg(), chrome: findChrome(), log: (m) => say(`${stamp()} ${m}`) }),
      // 1.3.0: a newer agent from the Hub is put on disk; the background service starts it (a terminal start only says so).
      updater: async (latest) => {
        const u = await selfUpdate({ latest, current: info.version, root: AGENT_ROOT, log: (m) => say(`${stamp()} ${m}`) });
        if (!u.updated) return null;
        if (underService()) { say(`${stamp()} restarting with ${u.version}`); return 'restart'; }
        say(`${stamp()} ${u.version} is ready: stop this agent (Ctrl+C) and start it again to use it`);
        return null;
      },
    });
    say(`${stamp()} ytch-render-agent ${info.version} on this ${machineWord(info.platform)} (${info.cpus} cores, GPU: ${info.gpu ?? 'unknown'})`);
    await agent.loop(ac.signal);
    return 0;
  }

  console.error(`Unknown command "${cmd}".\n\n${HELP}`);
  return 2;
}

/** Windows: stop the agent the task started (and the PowerShell loop around it), so a new install or an uninstall never leaves a second copy. */
function stopRunningAgent(dir, say) {
  if (process.platform !== 'win32') return;
  const st = readState(dir);
  for (const pid of [st?.ppid, st?.pid]) {
    if (!Number.isInteger(pid) || pid === process.pid || pid === process.ppid || !pidAlive(pid)) continue;
    spawnSync('taskkill', ['/PID', String(pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true });
    say(`stopped the running agent (pid ${pid})`);
  }
}

main().then((code) => process.exit(code ?? 0)).catch((e) => {
  const tok = (() => { try { return readToken(configDir()); } catch { return null; } })();
  const msg = redact(e instanceof HubError ? e.message : (e?.message || String(e)), tok);
  console.error(`ytch-render-agent: ${msg}`);
  process.exit(e instanceof HubError && e.status === 401 ? 4 : 1);
});
