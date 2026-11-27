// Where the agent keeps its token, settings, Remotion installs, job folders and logs.
//   macOS / Linux: ~/.ytch-render-agent/        Windows: %APPDATA%\ytch-render-agent\
//   (YTCH_AGENT_HOME overrides both; the tests use it.)
// The token file is written with mode 0600 and is never printed.
import { chmodSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { pathFor } from './util.mjs';

export const TOKEN_SHAPE = /^ytra_[0-9a-f]{64}$/;

export function configDir({ platform = process.platform, env = process.env, home = homedir() } = {}) {
  if (env.YTCH_AGENT_HOME) return env.YTCH_AGENT_HOME;
  const P = pathFor(platform);
  if (platform === 'win32') return P.join(env.APPDATA || P.join(home, 'AppData', 'Roaming'), 'channel-studio-render-agent');
  return P.join(home, '.channel-studio-render-agent');
}

export const paths = (dir, platform = process.platform) => {
  const P = pathFor(platform);
  return {
    dir,
    token: P.join(dir, 'token'),
    config: P.join(dir, 'config.json'),
    state: P.join(dir, 'state.json'),     // the running agent's pid and its last talk with the Hub (status reads it)
    jobs: P.join(dir, 'jobs'),
    remotion: P.join(dir, 'remotion'),
    logs: P.join(dir, 'logs'),
  };
};

/** The running agent's state file: {pid, ppid, version, started_at, seen_at, name, use_gpu, only_owner}. */
export function writeState(dir, state) {
  try { mkdirSync(dir, { recursive: true }); writeFileSync(paths(dir).state, JSON.stringify(state, null, 2) + '\n'); } catch { /* status only */ }
}
export function readState(dir) {
  try { return JSON.parse(readFileSync(paths(dir).state, 'utf8')); } catch { return null; }
}

/** Is this process id alive (works on Windows too)? */
export const pidAlive = (pid) => { if (!Number.isInteger(pid) || pid <= 0) return false; try { process.kill(pid, 0); return true; } catch (e) { return e?.code === 'EPERM'; } };

/**
 * What `status` says about the agent on this computer: running (with how long ago it last asked the Hub),
 * stale (the process is gone or silent), or none.
 */
export function localState(state, { now = Date.now(), alive = pidAlive } = {}) {
  if (!state || !state.pid) return { running: false, text: 'No agent is running on this computer. Start it with install-service (background) or start (this window).' };
  const ago = state.seen_at ? Math.max(0, Math.round((now - Date.parse(state.seen_at)) / 1000)) : null;
  if (!alive(state.pid)) return { running: false, text: `The agent is not running (it stopped${state.seen_at ? ` ${agoWords(ago)}` : ''}). Start it with install-service or start.` };
  if (ago !== null && ago > 120) return { running: true, quiet: true, text: `The agent runs (pid ${state.pid}) but has not reached the Hub for ${agoWords(ago, false)}: check the network.` };
  return { running: true, text: `The agent is running in the background (pid ${state.pid}${ago !== null ? `, asked the Hub ${agoWords(ago)}` : ''}).` };
}
const agoWords = (s, suffix = true) => (s === null ? '' : s < 60 ? `${s} s${suffix ? ' ago' : ''}` : s < 3600 ? `${Math.round(s / 60)} min${suffix ? ' ago' : ''}` : `${Math.round(s / 3600)} h${suffix ? ' ago' : ''}`);

export function readConfig(dir) {
  const p = paths(dir).config;
  if (!existsSync(p)) return {};
  try { return JSON.parse(readFileSync(p, 'utf8')); } catch { return {}; }
}

export function writeConfig(dir, cfg) {
  mkdirSync(dir, { recursive: true });
  writeFileSync(paths(dir).config, JSON.stringify(cfg, null, 2) + '\n', { mode: 0o600 });
}

/** The token, from YTCH_AGENT_TOKEN (tests) or the token file. null when there is none. */
export function readToken(dir, env = process.env) {
  if (env.YTCH_AGENT_TOKEN) return env.YTCH_AGENT_TOKEN.trim();
  const p = paths(dir).token;
  if (!existsSync(p)) return null;
  return readFileSync(p, 'utf8').trim() || null;
}

/** Save the token with owner-only permissions (0600; on Windows the profile folder is the user's own). */
export function writeToken(dir, token) {
  const t = String(token ?? '').trim();
  if (!TOKEN_SHAPE.test(t)) throw new Error('That is not an agent token (it starts with "ytra_" and has 64 more characters). Copy it again from the Hub.');
  mkdirSync(dir, { recursive: true, mode: 0o700 });
  const p = paths(dir).token;
  writeFileSync(p, t + '\n', { mode: 0o600 });
  try { chmodSync(p, 0o600); } catch { /* Windows */ }
  return p;
}

/** The ytch-worker URL: --url, then YTCH_WORKER_URL, then config.json. */
export function workerUrl(dir, { flag, env = process.env } = {}) {
  const u = (flag || env.YTCH_WORKER_URL || readConfig(dir).url || '').trim();
  if (!u) return null;
  if (!/^https?:\/\//i.test(u)) throw new Error('The ytch-worker URL must start with https://');
  return u;
}
