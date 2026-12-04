// The agent updates itself (1.3.0, 4 Dec 2026). The Hub answers agent_hello with the newest agent:
// {version, zip_url, sha256}. When it is newer than this one, the agent downloads the zip (https only, at most
// 20 MB), checks its SHA-256 against the Hub's, unpacks it (only bin/, lib/, package.json, README.md under
// ytch-render-agent/, no ".."), checks that the new lib/system.mjs is that version, and writes every file over its
// own (each through a temporary file and a rename). Then the agent stops: the background service starts it again
// with the new code (macOS LaunchAgent KeepAlive; the Windows task's loop, 15 s later). Started by hand (`start` in a
// terminal), it only says that the update is on disk.
//
// It never updates:
//   - an agent that runs from a git checkout (a developer's copy: update it with git pull),
//   - while a job runs (it checks only between jobs),
//   - when YTCH_AGENT_NO_UPDATE=1 is set.
// A failed update changes nothing on disk and is tried again at the next check (every 6 hours, and at every start).
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, renameSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve, sep } from 'node:path';
import { inflateRawSync } from 'node:zlib';
import { crc32 } from '../bin/pack.mjs';

export const CHECK_EVERY_MS = 6 * 3600 * 1000;
export const MAX_ZIP_BYTES = 20 * 1024 * 1024;
const PREFIX = 'ytch-render-agent/';
const ALLOWED = [/^bin\/[A-Za-z0-9._-]+\.mjs$/, /^lib\/[A-Za-z0-9._-]+\.mjs$/, /^package\.json$/, /^README\.md$/];

/** -1 / 0 / 1 for dotted versions ("1.10.0" > "1.9.2"); a missing or odd version is older than any. */
export function compareVersions(a, b) {
  const p = (v) => (typeof v === 'string' && /^\d+(\.\d+)*$/.test(v) ? v.split('.').map(Number) : null);
  const x = p(a), y = p(b);
  if (!x && !y) return 0;
  if (!x) return -1;
  if (!y) return 1;
  for (let i = 0; i < Math.max(x.length, y.length); i++) {
    const d = (x[i] ?? 0) - (y[i] ?? 0);
    if (d) return d < 0 ? -1 : 1;
  }
  return 0;
}

/** The folder (or one above it, up to the filesystem root) is a git checkout. */
export function inGitCheckout(root) {
  let d = resolve(root);
  for (;;) {
    if (existsSync(join(d, '.git'))) return true;
    const up = dirname(d);
    if (up === d) return false;
    d = up;
  }
}

/** Started by the background service (it starts the agent again when it stops). */
export function underService({ env = process.env, platform = process.platform, ppid = process.ppid } = {}) {
  if (env.YTCH_AGENT_SERVICE === '1') return true;
  if (platform === 'darwin') return ppid === 1;            // launchd (LaunchAgent made before 1.3.0)
  if (platform === 'win32') return !!env.YTCH_AGENT_LOG;   // the task's run-agent.ps1 sets it (before 1.3.0)
  return false;
}

/** The files of a zip made by bin/pack.mjs: [{name, data, mode}]. Throws on anything else. */
export function unzip(buf) {
  let end = -1;
  for (let i = buf.length - 22; i >= Math.max(0, buf.length - 22 - 65535); i--) {
    if (buf.readUInt32LE(i) === 0x06054b50) { end = i; break; }
  }
  if (end < 0) throw new Error('not a zip file');
  const count = buf.readUInt16LE(end + 10);
  let at = buf.readUInt32LE(end + 16);
  const files = [];
  for (let n = 0; n < count; n++) {
    if (buf.readUInt32LE(at) !== 0x02014b50) throw new Error('the zip is damaged (central directory)');
    const method = buf.readUInt16LE(at + 10);
    const crc = buf.readUInt32LE(at + 16);
    const compSize = buf.readUInt32LE(at + 20);
    const size = buf.readUInt32LE(at + 24);
    const nameLen = buf.readUInt16LE(at + 28), extraLen = buf.readUInt16LE(at + 30), commentLen = buf.readUInt16LE(at + 32);
    const mode = (buf.readUInt32LE(at + 38) >>> 16) & 0o777;
    const local = buf.readUInt32LE(at + 42);
    const name = buf.toString('utf8', at + 46, at + 46 + nameLen);
    at += 46 + nameLen + extraLen + commentLen;
    if (buf.readUInt32LE(local) !== 0x04034b50) throw new Error('the zip is damaged (local header)');
    const start = local + 30 + buf.readUInt16LE(local + 26) + buf.readUInt16LE(local + 28);
    const comp = buf.subarray(start, start + compSize);
    if (name.endsWith('/')) continue;
    let data;
    if (method === 0) data = Buffer.from(comp);
    else if (method === 8) data = inflateRawSync(comp);
    else throw new Error(`the zip uses an unknown method (${method})`);
    if (data.length !== size || crc32(data) !== crc) throw new Error(`the zip is damaged (${name})`);
    files.push({ name, data, mode });
  }
  return files;
}

/** The zip's files as {rel: data} for this agent's folder, or an error for anything that does not belong there. */
export function agentFiles(files) {
  const out = {};
  for (const f of files) {
    if (!f.name.startsWith(PREFIX)) throw new Error(`the zip has a file outside ${PREFIX}: ${f.name}`);
    const rel = f.name.slice(PREFIX.length);
    if (rel.split('/').includes('..') || rel.startsWith('/') || rel.includes('\\')) throw new Error(`the zip has an unsafe path: ${f.name}`);
    if (!ALLOWED.some((re) => re.test(rel))) continue;              // tests and anything else: not needed to run
    out[rel] = f.data;
  }
  for (const need of ['bin/agent.mjs', 'lib/system.mjs', 'package.json']) {
    if (!out[need]) throw new Error(`the zip has no ${need}`);
  }
  return out;
}

/** Writes the files over the agent's own, each through <file>.update and a rename. */
export function writeAgentFiles(root, files) {
  const base = resolve(root);
  for (const [rel, data] of Object.entries(files)) {
    const dest = resolve(base, rel);
    if (!dest.startsWith(base + sep)) throw new Error(`unsafe path ${rel}`);
    mkdirSync(dirname(dest), { recursive: true });
    const tmp = `${dest}.update`;
    let mode = rel.startsWith('bin/') ? 0o755 : 0o644;
    try { mode = statSync(dest).mode & 0o777; } catch { /* a new file */ }
    writeFileSync(tmp, data, { mode });
    renameSync(tmp, dest);
  }
}

/**
 * Updates the agent when the Hub names a newer one. → {updated: true, version} | {updated: false, reason}.
 * latest: {version, zip_url, sha256} from agent_hello (absent from an older Hub: nothing happens).
 */
export async function selfUpdate({ latest, current, root, env = process.env, fetchFn = fetch, log = () => {} }) {
  if (!latest || typeof latest !== 'object' || !latest.version) return { updated: false, reason: 'no-release' };
  if (compareVersions(latest.version, current) <= 0) return { updated: false, reason: 'current' };
  if (env.YTCH_AGENT_NO_UPDATE === '1') return { updated: false, reason: 'off' };
  if (inGitCheckout(root)) {
    log(`ytch-render-agent ${latest.version} is out (this is ${current}). This copy is in a git checkout: update it with git pull, then restart the agent.`);
    return { updated: false, reason: 'git' };
  }
  const url = String(latest.zip_url || '');
  const want = String(latest.sha256 || '').toLowerCase();
  if (!/^https:\/\//.test(url) || !/^[0-9a-f]{64}$/.test(want)) return { updated: false, reason: 'bad-release' };
  try {
    log(`updating ytch-render-agent ${current} → ${latest.version}`);
    const res = await fetchFn(url, { signal: AbortSignal.timeout(120000) });
    if (!res.ok) throw new Error(`download answered HTTP ${res.status}`);
    const len = Number(res.headers?.get?.('content-length') || 0);
    if (len > MAX_ZIP_BYTES) throw new Error('the download is too big');
    const buf = Buffer.from(await res.arrayBuffer());
    if (buf.length > MAX_ZIP_BYTES) throw new Error('the download is too big');
    const got = createHash('sha256').update(buf).digest('hex');
    if (got !== want) throw new Error('the download does not match the Hub\'s SHA-256');
    const files = agentFiles(unzip(buf));
    if (!files['lib/system.mjs'].toString('utf8').includes(`VERSION = '${latest.version}'`)) throw new Error(`the zip is not version ${latest.version}`);
    writeAgentFiles(root, files);
    log(`ytch-render-agent ${latest.version} is on disk`);
    return { updated: true, version: latest.version };
  } catch (e) {
    log(`the update to ${latest.version} failed (${e?.message || e}); this agent keeps running ${current} and tries again later`);
    return { updated: false, reason: 'failed', error: String(e?.message || e) };
  }
}
