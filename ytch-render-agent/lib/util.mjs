// Small helpers: secret redaction, process trees, tar, streaming download.
import { spawn as nodeSpawn, spawnSync } from 'node:child_process';
import { appendFileSync, createWriteStream, existsSync, mkdirSync } from 'node:fs';
import { mkdir, rm } from 'node:fs/promises';
import path, { dirname } from 'node:path';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';

export const TOKEN_RE = /ytra_[0-9a-f]{16,}/gi;

/** Replace the token (and anything that looks like an agent token) with [redacted]. */
export function redact(text, token) {
  let s = String(text ?? '');
  if (token) s = s.split(token).join('[redacted]');
  return s.replace(TOKEN_RE, '[redacted]');
}

/** Kill a child and everything it started (Windows: taskkill /T /F; elsewhere the process group). */
export function killTree(child, platform = process.platform) {
  if (!child || child.exitCode !== null || child.killed && child.signalCode) return;
  try {
    if (platform === 'win32') {
      spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore' });
    } else {
      try { process.kill(-child.pid, 'SIGKILL'); } catch { child.kill('SIGKILL'); }
    }
  } catch { /* already gone */ }
}

/**
 * Run a command; resolves {code, signal}. onLine(line, stream) gets every output line.
 * signal (AbortSignal) kills the whole tree at once. On POSIX the child gets its own
 * process group (detached) so the tree can be killed together.
 */
export function run(cmd, args, { cwd, env, onLine, signal, spawnFn = nodeSpawn, platform = process.platform, shell = false } = {}) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) { reject(abortError(signal)); return; }
    const child = spawnFn(cmd, args, {
      cwd, env: env ?? process.env, stdio: ['ignore', 'pipe', 'pipe'],
      detached: platform !== 'win32', windowsHide: true, shell,
    });
    const tail = [];
    const feed = (stream, name) => {
      if (!stream) return;
      let buf = '';
      stream.setEncoding('utf8');
      stream.on('data', (d) => {
        buf += d;
        const parts = buf.split(/\r\n|\r|\n/);
        buf = parts.pop();
        for (const p of parts) { if (p.trim()) { tail.push(p); if (tail.length > 40) tail.shift(); onLine?.(p, name); } }
      });
      stream.on('end', () => { if (buf.trim()) { tail.push(buf); onLine?.(buf, name); } });
    };
    feed(child.stdout, 'stdout');
    feed(child.stderr, 'stderr');
    const onAbort = () => killTree(child, platform);
    signal?.addEventListener('abort', onAbort, { once: true });
    child.on('error', (e) => { signal?.removeEventListener('abort', onAbort); reject(e); });
    child.on('close', (code, sig) => {
      signal?.removeEventListener('abort', onAbort);
      if (signal?.aborted) { reject(abortError(signal)); return; }
      resolve({ code, signal: sig, tail: tail.join('\n') });
    });
  });
}

export function abortError(signal) {
  const e = new Error(`stopped: ${signal?.reason?.message ?? signal?.reason ?? 'aborted'}`);
  e.name = 'AbortError';
  e.reason = signal?.reason;
  return e;
}

/** Stream a URL to a file (never into memory). */
export async function download(url, file, { fetchFn = fetch, signal, onProgress } = {}) {
  await mkdir(dirname(file), { recursive: true });
  const res = await fetchFn(url, { signal });
  if (!res.ok || !res.body) throw new Error(`download failed: HTTP ${res.status}`);
  const total = Number(res.headers.get('content-length')) || 0;
  let done = 0;
  const body = Readable.fromWeb(res.body);
  body.on('data', (c) => { done += c.length; onProgress?.(done, total); });
  await pipeline(body, createWriteStream(file), { signal });
  return { bytes: done };
}

/** The path helpers for a platform (the tests build Windows paths on a Mac). */
export const pathFor = (platform = process.platform) => (platform === 'win32' ? path.win32 : path.posix);

/**
 * The tar to run. Windows: always %SystemRoot%\System32\tar.exe (bsdtar, in Windows 10 1803+), never a
 * GNU tar that Git or MSYS put earlier on PATH: GNU tar reads "C:\…" as a remote host and cannot open zips.
 */
export function tarCommand({ platform = process.platform, env = process.env, exists = existsSync } = {}) {
  if (platform !== 'win32') return 'tar';
  const exe = path.win32.join(env.SystemRoot || env.windir || 'C:\\Windows', 'System32', 'tar.exe');
  return exists(exe) ? exe : 'tar';
}

/** Extract a .tgz with the system tar (macOS bsdtar, Windows 10+ tar.exe, GNU tar). */
export async function extract(tgz, dir, opts = {}) {
  await mkdir(dir, { recursive: true });
  const r = await run(tarCommand({ platform: opts.platform }), ['-xzf', tgz, '-C', dir], opts);
  if (r.code !== 0) throw new Error(`tar could not extract the bundle (exit ${r.code}): ${r.tail.slice(-300)}`);
}

export async function removeDir(dir) {
  await rm(dir, { recursive: true, force: true, maxRetries: 3 }).catch(() => {});
}

export const sleep = (ms, signal) => new Promise((resolve) => {
  const t = setTimeout(resolve, ms);
  signal?.addEventListener('abort', () => { clearTimeout(t); resolve(); }, { once: true });
});

export const round = (n, d = 1) => Math.round(n * 10 ** d) / 10 ** d;

/**
 * Also write everything the agent prints to a log file (the background service has no window on Windows).
 * Returns the file. Lines keep going to the console too.
 */
export function teeConsole(file, { platform = process.platform } = {}) {
  mkdirSync(pathFor(platform).dirname(file), { recursive: true });
  for (const k of ['log', 'error']) {
    const orig = console[k].bind(console);
    console[k] = (...a) => {
      orig(...a);
      try { appendFileSync(file, a.map((x) => (typeof x === 'string' ? x : JSON.stringify(x))).join(' ') + '\n'); } catch { /* a full disk never stops a render */ }
    };
  }
  return file;
}
