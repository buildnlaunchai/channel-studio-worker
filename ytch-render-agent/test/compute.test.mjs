// Channel Studio: the agent's heavy-work side (lib/compute.mjs). No models here: the libraries are faked.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createCompute, resample, voiceFor, voiceIdOf, wavBytes, wordsFrom } from '../lib/compute.mjs';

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
  assert.deepEqual(c.kinds(), ['tts', 'clap_text']);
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
