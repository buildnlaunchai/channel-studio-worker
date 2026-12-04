// Snowy Studio: the agent's heavy-work side (lib/compute.mjs). No models here: the libraries are faked.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createCompute, estimateWords, resample, voiceFor, voiceIdOf, wavBytes, wordsFrom } from '../lib/compute.mjs';

test('voices: a Kokoro id is itself; any other id always maps to the same Kokoro voice', async () => {
  assert.equal(await voiceFor(voiceIdOf('bm_george')), 'bm_george');
  const a = await voiceFor('21m00Tcm4TlvDq8ikWAM'), b = await voiceFor('21m00Tcm4TlvDq8ikWAM');
  assert.equal(a, b);
  assert.match(a, /^[ab][fm]_[a-z]+$/);
});

test('resample 24 kHz → 16 kHz keeps the length in time; wav has a header and 16-bit samples', () => {
  const s = new Float32Array(24000).fill(0.5);
  assert.equal(resample(s, 24000).length, 16000);
  const w = wavBytes(new Float32Array([0, 1, -1]), 24000);
  assert.equal(w.toString('ascii', 0, 4), 'RIFF');
  assert.equal(w.length, 44 + 6);
  assert.equal(w.readInt16LE(46), 32767);
});

test('word times: spoken words only, rounded', () => {
  assert.deepEqual(wordsFrom([{ text: ' Hello', timestamp: [0.1234, 0.5] }, { text: ' ,', timestamp: [0.5, 0.6] }, { text: ' there.', timestamp: [0.6, null] }]),
    [{ word: 'Hello', start: 0.123, end: 0.5 }, { word: 'there.', start: 0.6, end: 0.6 }]);
});

function fakeHub(job) {
  const calls = [];
  return {
    calls,
    call: async (tool, args) => {
      calls.push([tool, args]);
      if (tool === 'agent_job_claim') { const j = job; job = null; return j; }
      if (tool === 'agent_job_upload_url') return { signedUrl: 'https://r2.example/put', publicUrl: 'https://pub.example/ytch/x/cache/a.wav', key: 'ytch/x/cache/a.wav' };
      return { ok: true };
    },
  };
}
const fakeLibs = async () => ({
  kokoro: { KokoroTTS: { from_pretrained: async () => ({ generate: async () => ({ sampling_rate: 24000, audio: new Float32Array(48000) }) }) } },
  hf: { env: {}, pipeline: async () => async () => ({ chunks: [{ text: ' Hi', timestamp: [0.2, 0.5] }] }) },
});

test('a tts job: claimed, voiced, uploaded as wav, reported with word times; no ffmpeg → no audio-reading kinds', async () => {
  const hub = fakeHub({ job_id: '11111111-2222-3333-4444-555555555555', kind: 'tts', input: { text: 'Hi', voice_id: voiceIdOf('af_heart') } });
  const ups = [];
  const c = createCompute({ hub, root: '/tmp/x', deps: { loadLibs: fakeLibs, upload: async (up, bytes) => ups.push([up.key, bytes.length]) } });
  assert.deepEqual(c.kinds(), ['render', 'tts', 'clap_text']);
  const r = await c.runOnce();
  assert.deepEqual(r, { kind: 'tts', ok: true });
  assert.deepEqual(ups, [['ytch/x/cache/a.wav', 44 + 48000 * 2]]);
  const done = hub.calls.find(([t]) => t === 'agent_job_done')[1];
  assert.equal(done.output.voice, 'af_heart');
  assert.equal(done.output.duration_s, 2);
  assert.deepEqual(done.output.words, [{ word: 'Hi', start: 0.2, end: 0.5 }]);
  assert.equal(await c.runOnce(), null);
});

test('a failing job is reported as failed, in words', async () => {
  const hub = fakeHub({ job_id: '11111111-2222-3333-4444-555555555555', kind: 'tts', input: { text: '' } });
  const c = createCompute({ hub, root: '/tmp/x', deps: { loadLibs: fakeLibs } });
  assert.deepEqual(await c.runOnce(), { kind: 'tts', ok: false });
  assert.match(hub.calls.find(([t]) => t === 'agent_job_fail')[1].error, /On this computer: tts: no text/);
});

test('a render job: the bundle is fetched once, each chunk gets its own frames, the MP4 is uploaded', async () => {
  const { mkdtempSync, writeFileSync, readFileSync, mkdirSync } = await import('node:fs');
  const { tmpdir } = await import('node:os');
  const { join } = await import('node:path');
  const { execFileSync } = await import('node:child_process');
  const src = mkdtempSync(join(tmpdir(), 'cs-bundle-src-'));
  mkdirSync(join(src, 'site'));
  writeFileSync(join(src, 'site', 'index.html'), '<html></html>');
  writeFileSync(join(src, 'render.json'), JSON.stringify({ schema: 'ytch.render/1', composition: 'Main', fps: 30, frames: [0, 2999] }));
  execFileSync('tar', ['-czf', join(src, 'b.tgz'), '-C', src, 'render.json', 'site']);
  const tgz = readFileSync(join(src, 'b.tgz'));
  let fetched = 0;
  const fetchFn = async () => { fetched += 1; return new Response(tgz); };
  const jobs = [
    { job_id: 'aaaaaaaa-0000-0000-0000-000000000001', kind: 'render', input: { bundle_url: 'https://pub.example/b.tgz', frames: [0, 1499] } },
    { job_id: 'aaaaaaaa-0000-0000-0000-000000000002', kind: 'render', input: { bundle_url: 'https://pub.example/b.tgz', frames: [1500, 2999] } },
  ];
  const calls = [];
  const hub = { call: async (tool, args) => {
    calls.push([tool, args]);
    if (tool === 'agent_job_claim') return jobs.shift() ?? null;
    if (tool === 'agent_job_upload_url') return { signedUrl: 'https://r2.example/put', publicUrl: `https://pub.example/${args.file_name}`, key: args.file_name };
    return { ok: true, stop: false };
  } };
  const rendered = [];
  const render = async ({ bundleDir, out, onProgress }) => {
    rendered.push(JSON.parse(readFileSync(join(bundleDir, 'render.json'), 'utf8')).frames);
    await onProgress(50, 'frame 750');
    writeFileSync(out, Buffer.alloc(10));
  };
  const ups = [];
  const c = createCompute({ hub, root: mkdtempSync(join(tmpdir(), 'cs-root-')), ffmpeg: 'ffmpeg',
    deps: { render, fetchFn, upload: async (up, bytes) => ups.push([up.key, bytes.length]) } });
  assert.deepEqual(await c.runOnce(), { kind: 'render', ok: true });
  assert.deepEqual(await c.runOnce(), { kind: 'render', ok: true });
  assert.equal(fetched, 1);
  assert.deepEqual(rendered, [[0, 1499], [1500, 2999]]);
  assert.equal(ups.length, 2);
  assert.ok(calls.some(([t, a]) => t === 'agent_job_progress' && a.percent === 50));
  const done = calls.filter(([t]) => t === 'agent_job_done').map(([, a]) => a.output.frames);
  assert.deepEqual(done, [[0, 1499], [1500, 2999]]);
});

test('a render whose bundle cannot be fetched fails, in words, and nothing is uploaded', async () => {
  const hub = { call: async (tool) => {
    if (tool === 'agent_job_claim') return { job_id: 'bbbbbbbb-0000-0000-0000-000000000001', kind: 'render', input: { bundle_url: 'https://pub.example/c.tgz', frames: [0, 9] } };
    if (tool === 'agent_job_progress') return { ok: false, stop: true };
    return { ok: true };
  } };
  const { mkdtempSync } = await import('node:fs');
  const { tmpdir } = await import('node:os');
  const { join } = await import('node:path');
  let uploaded = false;
  const c = createCompute({ hub, root: mkdtempSync(join(tmpdir(), 'cs-root-')), ffmpeg: 'ffmpeg', deps: {
    fetchFn: async () => { throw new Error('offline'); },
    upload: async () => { uploaded = true; },
  } });
  const r = await c.runOnce();
  assert.deepEqual(r, { kind: 'render', ok: false });
  assert.equal(uploaded, false);
});

test('estimated word times: every spoken word, in order, inside the line', () => {
  const w = estimateWords('Hello there, little owl!', 2);
  assert.deepEqual(w.map((x) => x.word), ['Hello', 'there,', 'little', 'owl!']);
  assert.ok(w[0].start >= 0 && w[w.length - 1].end <= 2);
  for (let i = 1; i < w.length; i++) assert.ok(w[i].start >= w[i - 1].end);
  assert.deepEqual(estimateWords('', 2), []);
  assert.deepEqual(estimateWords('Hi', 0), []);
});

test('Whisper cannot time the line → the voice still goes, with estimated word times', async () => {
  const hub = fakeHub({ job_id: '11111111-2222-3333-4444-555555555555', kind: 'tts', input: { text: 'Hi there', voice_id: voiceIdOf('af_heart') } });
  const libs = async () => ({ ...(await fakeLibs()), hf: { env: {}, pipeline: async () => async () => { throw new Error('Model outputs must contain cross attentions to extract timestamps.'); } } });
  const c = createCompute({ hub, root: '/tmp/x', deps: { loadLibs: libs, upload: async () => {} } });
  assert.deepEqual(await c.runOnce(), { kind: 'tts', ok: true });
  const done = hub.calls.find(([t]) => t === 'agent_job_done')[1];
  assert.equal(done.output.words_estimated, true);
  assert.deepEqual(done.output.words.map((w) => w.word), ['Hi', 'there']);
});

test('056: a screenshot job: only a public page, a fresh profile, the PNG uploaded', async () => {
  const { publicUrl, findChrome } = await import('../lib/compute.mjs');
  assert.equal(publicUrl('http://192.168.1.10/admin'), null);
  assert.equal(publicUrl('https://localhost:3000/'), null);
  assert.equal(publicUrl('file:///etc/passwd'), null);
  assert.equal(publicUrl('https://user:pw@example.com/'), null);
  assert.equal(publicUrl('https://example.com/news'), 'https://example.com/news');
  assert.equal(findChrome({}, 'darwin', (p) => p.includes('Google Chrome')), '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
  assert.equal(findChrome({}, 'linux', () => false), null);

  const { writeFileSync } = await import('node:fs');
  const hub = fakeHub({ job_id: '22222222-2222-3333-4444-555555555555', kind: 'screenshot', input: { url: 'https://example.com/news' } });
  const ups = [];
  let args = null;
  const c = createCompute({ hub, root: '/tmp/x', chrome: '/usr/bin/google-chrome', deps: {
    upload: async (up, bytes) => ups.push([up.key, bytes.length]),
    shoot: async (bin, a) => { args = a; const out = a.find((x) => x.startsWith('--screenshot=')).slice(13); writeFileSync(out, Buffer.alloc(500)); return { code: 0 }; },
  } });
  assert.ok(c.kinds().includes('screenshot'));
  assert.deepEqual(await c.runOnce(), { kind: 'screenshot', ok: true });
  assert.ok(args.includes('--headless=new') && args.some((x) => x.startsWith('--user-data-dir=')));
  assert.equal(args.at(-1), 'https://example.com/news');
  assert.equal(ups.length, 1);
  const done = hub.calls.find(([t]) => t === 'agent_job_done')[1];
  assert.equal(done.output.url, 'https://pub.example/ytch/x/cache/a.wav');

  const bad = fakeHub({ job_id: '33333333-2222-3333-4444-555555555555', kind: 'screenshot', input: { url: 'http://10.0.0.1/' } });
  const c2 = createCompute({ hub: bad, root: '/tmp/x', chrome: '/usr/bin/google-chrome', deps: { shoot: async () => ({ code: 0 }) } });
  assert.deepEqual(await c2.runOnce(), { kind: 'screenshot', ok: false });
});
