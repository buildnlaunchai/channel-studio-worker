// Rhubarb Lip Sync on this Mac or PC (contract 28), pinned to the same release and SHA-256 hashes as the
// worker's tools/lipsync.py. `prepare` installs it into the agent's folder (rhubarb/<version>/), checking the
// download's hash before unpacking; `lipsync <audio> [--text …]` prints a line's mouth cues (A-H, X) as JSON,
// the same shape tools/lipsync.py writes (clips.json → mouth). The cloud makes the voice and its lip sync;
// this is the same tool for local work on the Mac, and tools/lipsync.py finds this install too.
import { createHash } from 'node:crypto';
import { createReadStream, existsSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { download as dl, run, tarCommand } from './util.mjs';

export const RHUBARB = {
  version: '1.14.0',
  assets: {
    linux: { file: 'Rhubarb-Lip-Sync-1.14.0-Linux.zip', sha256: 'a9a9074862cff47b2d59b8bf399a678a3b0b74f9452ad6ad94cb292913dd8667' },
    darwin: { file: 'Rhubarb-Lip-Sync-1.14.0-macOS.zip', sha256: 'f991deacac6c973a14a4431a16a58b842f436531e120cfaea142c87c0d3ab4c5' },
    win32: { file: 'Rhubarb-Lip-Sync-1.14.0-Windows.zip', sha256: '62fa416a8d5e382a3828ee4bef358ce520d0b4cabdeaea75a7ac266d098d1fe3' },
  },
  url: (file) => `https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v1.14.0/${file}`,
};

const exeName = (platform) => (platform === 'win32' ? 'rhubarb.exe' : 'rhubarb');

export function sha256File(file) {
  return new Promise((resolve, reject) => {
    const h = createHash('sha256');
    createReadStream(file).on('data', (b) => h.update(b)).on('error', reject).on('end', () => resolve(h.digest('hex')));
  });
}

/** The pinned binary under root (rhubarb/<version>/…), or null. */
export function findRhubarb(root, platform = process.platform) {
  const dir = join(root, RHUBARB.version);
  if (!existsSync(dir)) return null;
  const walk = (d) => {
    for (const f of readdirSync(d)) {
      const p = join(d, f);
      if (statSync(p).isDirectory()) { const r = walk(p); if (r) return r; } else if (f === exeName(platform)) return p;
    }
    return null;
  };
  return walk(dir);
}

/** → {exe, installed}. Downloads the release for this OS, checks its SHA-256, unpacks it. Plain errors. */
export async function ensureRhubarb({ root, platform = process.platform, runFn = run, downloadFn = dl, log = () => {} }) {
  const have = findRhubarb(root, platform);
  if (have) return { exe: have, installed: false };
  const asset = RHUBARB.assets[platform];
  if (!asset) throw new Error(`Rhubarb has no build for ${platform}.`);
  const dir = join(root, RHUBARB.version);
  mkdirSync(dir, { recursive: true });
  const zip = join(tmpdir(), `${asset.file}.${process.pid}`);
  log(`Installing Rhubarb Lip Sync ${RHUBARB.version} (once, about 87 MB)…`);
  try {
    await downloadFn(RHUBARB.url(asset.file), zip);
    const got = await sha256File(zip);
    if (got !== asset.sha256) throw new Error(`The Rhubarb download does not match its pinned SHA-256 (got ${got.slice(0, 12)}…); nothing was installed.`);
    const r = platform === 'win32'
      ? await runFn(tarCommand({ platform }), ['-xf', zip, '-C', dir], { platform })
      : await runFn('unzip', ['-q', '-o', zip, '-d', dir], { platform });
    if (r.code !== 0) throw new Error(`Rhubarb could not be unpacked (exit ${r.code}).`);
    // Rhubarb 1.14.0 crashes (SIGSEGV) when the path to its res/ folder is long: keep it short, <root>/<version>/r/rhubarb
    const top = readdirSync(dir).find((d) => d.startsWith('Rhubarb-Lip-Sync-'));
    if (top && !existsSync(join(dir, 'r'))) renameSync(join(dir, top), join(dir, 'r'));
  } finally {
    rmSync(zip, { force: true });
  }
  const exe = findRhubarb(root, platform);
  if (!exe) throw new Error('The Rhubarb download has no rhubarb program.');
  return { exe, installed: true };
}

/** One voice line (WAV or OGG) → its mouth cues [{start, end, value}] (Rhubarb's JSON). */
export async function lipsync({ exe, audio, text = null, runFn = run, platform = process.platform }) {
  const out = join(tmpdir(), `rhubarb-${process.pid}-${Date.now()}.json`);
  const args = ['-q', '-f', 'json', '-o', out];
  let dialog = null;
  if (text && text.trim()) {
    dialog = `${out}.txt`;
    writeFileSync(dialog, `${text.trim()}\n`);
    args.push('--dialogFile', dialog);
  }
  args.push(audio);
  try {
    const r = await runFn(exe, args, { platform });
    if (r.signal === 'SIGSEGV') throw new Error('Rhubarb crashed (a known Rhubarb 1.14.0 crash when its folder path is long). Reinstall it in a shorter folder.');
    if (r.code !== 0 || !existsSync(out)) throw new Error(`Rhubarb failed on ${audio} (exit ${r.code}).`);
    const cues = JSON.parse(readFileSync(out, 'utf8')).mouthCues || [];
    return cues.map((c) => ({ start: c.start, end: c.end, value: c.value }));
  } finally {
    rmSync(out, { force: true });
    if (dialog) rmSync(dialog, { force: true });
  }
}
