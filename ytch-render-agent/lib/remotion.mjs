// Remotion for a job: a given project folder (--remotion-dir: the cloud passes
// the kit, which already has node_modules), or a per-version install kept in
// the agent's folder (installed once, reused by every later job).
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathFor, run } from './util.mjs';

const VERSION_RE = /^\d+\.\d+\.\d+$/;

export const cliIn = (dir, platform = process.platform) => pathFor(platform).join(dir, 'node_modules', '@remotion', 'cli', 'remotion-cli.js');

export function installedVersion(dir) {
  try { return JSON.parse(readFileSync(join(dir, 'node_modules', 'remotion', 'package.json'), 'utf8')).version; } catch { return null; }
}

/**
 * How to run npm. Windows: the npm-cli.js that comes with node.exe, run by node itself (no shell, so no
 * cmd.exe quoting, and Node 20.12+ refuses to spawn npm.cmd without a shell); npm.cmd through the shell only
 * when that file is not there. Elsewhere: npm.
 */
export function npmCommand({ platform = process.platform, execPath = process.execPath, exists = existsSync } = {}) {
  if (platform !== 'win32') {
    // 9 Dec 2026: a LaunchAgent starts with a bare PATH (no nvm or Homebrew bin), so "npm" was not found
    // (spawn npm ENOENT). The npm that comes with this node runs by this node: <prefix>/lib/node_modules/npm.
    const P = pathFor(platform);
    const cli = P.join(P.dirname(P.dirname(execPath)), 'lib', 'node_modules', 'npm', 'bin', 'npm-cli.js');
    return exists(cli) ? { cmd: execPath, pre: [cli], shell: false } : { cmd: 'npm', pre: [], shell: false };
  }
  const P = pathFor('win32');
  const cli = P.join(P.dirname(execPath), 'node_modules', 'npm', 'bin', 'npm-cli.js');
  return exists(cli) ? { cmd: execPath, pre: [cli], shell: false } : { cmd: 'npm.cmd', pre: [], shell: true };
}

/**
 * npm install into `dir`; when it fails, once more from a clean folder with --legacy-peer-deps (14 Dec 2026: a Mac
 * mini's npm stopped on "ERESOLVE … partially broken dependency resolution": a half-made earlier install or the
 * person's own npm settings; npm 10 and 11 install the same list cleanly). -> {code, tail} of the last try.
 */
export async function npmInstall({ dir, packages, platform = process.platform, execPath = process.execPath, runFn = run, signal, log = () => {} }) {
  const npm = npmCommand({ platform, execPath });
  // 17 Dec 2026: the agent's own npm cache, next to its installs. A ~/.npm with root-owned files (an old `sudo npm`)
  // made every install fail with EACCES, so voice and sound jobs never ran on the Mac; this cache is always ours.
  const P = pathFor(platform);
  const cache = P.join(P.dirname(dir), '.npm-cache');
  const base = [...npm.pre, 'install', '--no-audit', '--no-fund', '--loglevel=error', `--cache=${cache}`];
  let r = await runFn(npm.cmd, [...base, ...packages], { cwd: dir, signal, platform, shell: npm.shell });
  if (r.code === 0 || signal?.aborted) return r;
  log('npm stopped; trying once more from a clean folder…');
  for (const f of ['node_modules', 'package-lock.json']) {
    try { rmSync(join(dir, f), { recursive: true, force: true }); } catch { /* not there */ }
  }
  r = await runFn(npm.cmd, [...base, '--legacy-peer-deps', '--prefer-online', ...packages], { cwd: dir, signal, platform, shell: npm.shell });
  return r;
}

/** → {cli, dir, version, installed: bool}. Throws a plain message when Remotion can't be found or installed. */
export async function ensureRemotion({ version, remotionDir, cacheRoot, platform = process.platform, execPath = process.execPath, runFn = run, signal, log = () => {} }) {
  const P = pathFor(platform);
  if (remotionDir) {
    const cli = cliIn(remotionDir, platform);
    if (!existsSync(cli)) throw new Error(`No Remotion in ${remotionDir} (node_modules/@remotion/cli is missing). Run npm install there.`);
    return { cli, dir: remotionDir, version: installedVersion(remotionDir), installed: false };
  }
  if (!VERSION_RE.test(String(version || ''))) throw new Error(`render.json names no exact Remotion version ("${version}").`);
  const dir = P.join(cacheRoot, version);
  const cli = cliIn(dir, platform);
  if (existsSync(cli) && installedVersion(dir) === version) return { cli, dir, version, installed: false };
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, 'package.json'), JSON.stringify({ name: `remotion-${version}`, private: true }, null, 2));
  log(`Installing Remotion ${version} (once; later jobs reuse it)…`);
  const r = await npmInstall({ dir, packages: [`@remotion/cli@${version}`, `remotion@${version}`, 'react@18.3.1', 'react-dom@18.3.1'],
    platform, execPath, runFn, signal, log });
  if (r.code !== 0 || !existsSync(cli)) throw new Error(`npm could not install Remotion ${version} (exit ${r.code}): ${String(r.tail).slice(-600)}`);
  return { cli, dir, version, installed: true };
}
