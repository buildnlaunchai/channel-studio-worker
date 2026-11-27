#!/usr/bin/env node
// Pack the agent into one zip a teammate downloads from the Hub (Studio › Try a sample › How to connect your
// computer). The worker repo is private, so the Hub serves this zip as a static file:
//
//   node bin/pack.mjs --out ../../Caparison-ERP/public/downloads
//
// → ytch-render-agent-<version>.zip (one folder, ytch-render-agent/, with bin/, lib/, package.json, README.md;
// no tests) and prints its SHA-256. The zip is the same byte for byte for the same files (fixed times, sorted),
// so a re-pack without changes changes nothing in git. No dependencies: Node's zlib only.
import { createHash } from 'node:crypto';
import { mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { deflateRawSync } from 'node:zlib';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
export const INCLUDE = ['bin', 'lib', 'package.json', 'README.md'];
const DOS_TIME = 0;                                // 00:00:00
const DOS_DATE = ((2026 - 1980) << 9) | (1 << 5) | 1;   // 2026-01-01

const CRC = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
  return t;
})();
export function crc32(buf) {
  let c = 0xffffffff;
  for (const b of buf) c = CRC[(c ^ b) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

/** The files to pack: [{name: 'ytch-render-agent/bin/agent.mjs', data, mode}], sorted. */
export function collect(root = ROOT) {
  const out = [];
  const walk = (p) => {
    const st = statSync(p);
    if (st.isDirectory()) { for (const f of readdirSync(p).sort()) if (!f.startsWith('.')) walk(join(p, f)); return; }
    const rel = relative(root, p).split(sep).join('/');
    out.push({ name: `ytch-render-agent/${rel}`, data: readFileSync(p), mode: rel === 'bin/agent.mjs' || rel === 'bin/pack.mjs' ? 0o755 : 0o644 });
  };
  for (const f of INCLUDE) walk(join(root, f));
  return out.sort((a, b) => (a.name < b.name ? -1 : 1));
}

/** A zip (deflate, Unix modes) of the given files. */
export function zip(files) {
  const locals = [];
  const centrals = [];
  let offset = 0;
  for (const f of files) {
    const name = Buffer.from(f.name, 'utf8');
    const comp = deflateRawSync(f.data, { level: 9 });
    const crc = crc32(f.data);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0); local.writeUInt16LE(20, 4); local.writeUInt16LE(0x0800, 6); local.writeUInt16LE(8, 8);
    local.writeUInt16LE(DOS_TIME, 10); local.writeUInt16LE(DOS_DATE, 12); local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(comp.length, 18); local.writeUInt32LE(f.data.length, 22); local.writeUInt16LE(name.length, 26); local.writeUInt16LE(0, 28);
    locals.push(local, name, comp);
    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0); central.writeUInt16LE((3 << 8) | 20, 4); central.writeUInt16LE(20, 6); central.writeUInt16LE(0x0800, 8);
    central.writeUInt16LE(8, 10); central.writeUInt16LE(DOS_TIME, 12); central.writeUInt16LE(DOS_DATE, 14); central.writeUInt32LE(crc, 16);
    central.writeUInt32LE(comp.length, 20); central.writeUInt32LE(f.data.length, 24); central.writeUInt16LE(name.length, 28);
    central.writeUInt32LE(((0o100000 | f.mode) << 16) >>> 0, 38); central.writeUInt32LE(offset, 42);
    centrals.push(central, name);
    offset += 30 + name.length + comp.length;
  }
  const cd = Buffer.concat(centrals);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(files.length, 8); end.writeUInt16LE(files.length, 10);
  end.writeUInt32LE(cd.length, 12); end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, cd, end]);
}

export const zipName = (version) => `ytch-render-agent-${version}.zip`;

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const i = process.argv.indexOf('--out');
  const outDir = resolve(i > 0 ? process.argv[i + 1] : join(ROOT, 'dist'));
  const { version } = JSON.parse(readFileSync(join(ROOT, 'package.json'), 'utf8'));
  const buf = zip(collect());
  mkdirSync(outDir, { recursive: true });
  const file = join(outDir, zipName(version));
  writeFileSync(file, buf);
  console.log(`${file}\n${buf.length} bytes, sha256 ${createHash('sha256').update(buf).digest('hex')}`);
}
