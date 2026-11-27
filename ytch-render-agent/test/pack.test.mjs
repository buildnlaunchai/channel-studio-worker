// The zip the Hub serves (bin/pack.mjs): a valid zip that unzip and Windows' tar.exe/Expand-Archive read,
// one ytch-render-agent/ folder with the agent and no tests, the same bytes every time.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { collect, crc32, zip, zipName } from '../bin/pack.mjs';

test('crc32 is the zip one', () => {
  assert.equal(crc32(Buffer.from('123456789')), 0xcbf43926);
});

test('the zip unpacks to ytch-render-agent/ with the agent, no tests, agent.mjs runnable; same bytes every time', () => {
  const files = collect();
  const names = files.map((f) => f.name);
  assert.ok(names.includes('ytch-render-agent/bin/agent.mjs') && names.includes('ytch-render-agent/lib/service.mjs') && names.includes('ytch-render-agent/package.json'));
  assert.ok(!names.some((n) => n.includes('/test/')), 'no tests');
  const a = zip(files);
  assert.deepEqual(a, zip(collect()), 'reproducible');
  assert.equal(zipName('1.1.0'), 'ytch-render-agent-1.1.0.zip');
  const dir = mkdtempSync(join(tmpdir(), 'pack-'));
  const z = join(dir, 'a.zip');
  writeFileSync(z, a);
  const t = spawnSync('unzip', ['-t', z], { encoding: 'utf8' });
  if (t.error) return;   // no unzip on this machine: the bytes are still checked above
  assert.equal(t.status, 0, t.stdout + t.stderr);
  assert.equal(spawnSync('unzip', ['-q', z, '-d', dir]).status, 0);
  assert.deepEqual(readFileSync(join(dir, 'ytch-render-agent', 'lib', 'render.mjs')), readFileSync(new URL('../lib/render.mjs', import.meta.url)));
  assert.equal(statSync(join(dir, 'ytch-render-agent', 'bin', 'agent.mjs')).mode & 0o111, 0o111, 'executable');
  const help = spawnSync(process.execPath, [join(dir, 'ytch-render-agent', 'bin', 'agent.mjs'), 'help'], { encoding: 'utf8' });
  assert.equal(help.status, 0);
  assert.match(help.stdout, /install-service/);
  // bsdtar (what Windows 10+ has as tar.exe) reads it too.
  const bsd = spawnSync('tar', ['-tf', z], { encoding: 'utf8' });
  if (!bsd.error && /bsdtar/.test(spawnSync('tar', ['--version'], { encoding: 'utf8' }).stdout || '')) {
    assert.equal(bsd.status, 0);
    assert.ok(bsd.stdout.includes('ytch-render-agent/bin/agent.mjs'));
  }
});
