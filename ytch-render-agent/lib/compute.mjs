// Channel Studio: heavy work on this computer (017 ytch_agent_jobs; docs/CAPARISON-PORT-PLAN.md, 27–28 Nov).
//
// The worker (the person's Claude) runs on a fresh cloud machine every time, so voice, word times, transcription and
// sound embeddings run here instead, installed once:
//   tts         Kokoro-82M (Apache-2.0) through kokoro-js (ONNX, CPU) → a WAV + each word's start/end (Whisper)
//   transcribe  Whisper (base.en) through transformers.js → text + word times (needs an ffmpeg to read the file)
//   clap_text   CLAP text embeddings (laion/larger_clap_general, ONNX) → 512 numbers per text
//   clap_audio  CLAP audio embedding of a sound → 512 numbers (needs an ffmpeg)
// The packages and models are downloaded into <agent home>/compute the first time a job needs them.
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { npmCommand } from './remotion.mjs';
import { run } from './util.mjs';

export const COMPUTE_VERSION = '1';
const PACKAGES = ['kokoro-js@^1.2.0', '@huggingface/transformers@^3.5.0'];
const KOKORO_MODEL = 'onnx-community/Kokoro-82M-v1.0-ONNX';
const WHISPER_MODEL = 'onnx-community/whisper-base.en';
const CLAP_MODEL = 'Xenova/larger_clap_general';

// Kokoro English voices, the same table as the worker's tools/kokoro_tts.py.
export const VOICES = ['af_heart', 'af_bella', 'af_nicole', 'af_sarah', 'am_michael', 'am_fenrir', 'am_puck', 'am_adam',
  'bf_emma', 'bf_isabella', 'bm_george', 'bm_fable'];
const KEYS = [...VOICES].sort();
export const voiceIdOf = (v) => 'kokoro' + v.replace('_', '');
const BY_ID = Object.fromEntries(VOICES.map((v) => [voiceIdOf(v), v]));

/** Any voice id → a Kokoro voice: a Kokoro id as is, else a stable pick (same id → same voice), as the worker does. */
export async function voiceFor(voiceId, speaker) {
  const v = String(voiceId ?? '');
  if (BY_ID[v]) return BY_ID[v];
  const data = new TextEncoder().encode(v || String(speaker ?? ''));
  const h = new Uint8Array(await crypto.subtle.digest('SHA-256', data));
  let n = 0n;
  for (const b of h) n = (n << 8n) | BigInt(b);
  return KEYS[Number(n % BigInt(KEYS.length))];
}

/** 24 kHz (or any rate) mono → 16 kHz, linear: what Whisper wants. */
export function resample(samples, from, to = 16000) {
  if (from === to) return samples;
  const out = new Float32Array(Math.floor(samples.length * to / from));
  const step = from / to;
  for (let i = 0; i < out.length; i++) {
    const x = i * step, i0 = Math.floor(x), f = x - i0;
    const a = samples[i0] ?? 0, b = samples[i0 + 1] ?? a;
    out[i] = a + (b - a) * f;
  }
  return out;
}

/** Float32 mono → 16-bit PCM WAV bytes. */
export function wavBytes(samples, rate) {
  const n = samples.length, buf = Buffer.alloc(44 + n * 2);
  buf.write('RIFF', 0); buf.writeUInt32LE(36 + n * 2, 4); buf.write('WAVE', 8);
  buf.write('fmt ', 12); buf.writeUInt32LE(16, 16); buf.writeUInt16LE(1, 20); buf.writeUInt16LE(1, 22);
  buf.writeUInt32LE(rate, 24); buf.writeUInt32LE(rate * 2, 28); buf.writeUInt16LE(2, 32); buf.writeUInt16LE(16, 34);
  buf.write('data', 36); buf.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) buf.writeInt16LE(Math.max(-32768, Math.min(32767, Math.round(samples[i] * 32767))), 44 + i * 2);
  return buf;
}

/** Whisper chunks ({text, timestamp:[s,e]}) → [{word, start, end}], spoken words only. */
export function wordsFrom(chunks) {
  const out = [];
  for (const c of chunks ?? []) {
    const word = String(c.text ?? '').trim();
    const [s, e] = c.timestamp ?? [];
    if (!word || !/[\p{L}\p{N}]/u.test(word) || typeof s !== 'number') continue;
    out.push({ word, start: Math.round(s * 1000) / 1000, end: Math.round((typeof e === 'number' ? e : s) * 1000) / 1000 });
  }
  return out;
}

/** Installs kokoro-js and transformers.js once into <root>/<version>, then loads them. */
export async function loadLibs({ root, platform = process.platform, execPath = process.execPath, runFn = run, log = () => {}, signal }) {
  const dir = join(root, COMPUTE_VERSION);
  const loader = join(dir, 'load.mjs');
  if (!existsSync(join(dir, 'node_modules', 'kokoro-js')) || !existsSync(join(dir, 'node_modules', '@huggingface', 'transformers'))) {
    mkdirSync(dir, { recursive: true });
    writeFileSync(join(dir, 'package.json'), JSON.stringify({ name: 'channel-studio-compute', private: true, type: 'module' }, null, 2));
    log('Installing the voice and sound tools (once; about 1 GB with their models)…');
    const npm = npmCommand({ platform, execPath });
    const r = await runFn(npm.cmd, [...npm.pre, 'install', '--no-audit', '--no-fund', '--loglevel=error', ...PACKAGES],
      { cwd: dir, signal, platform, shell: npm.shell });
    if (r.code !== 0) throw new Error(`npm could not install the voice tools (exit ${r.code}): ${String(r.tail).slice(-300)}`);
  }
  writeFileSync(loader, "export * as kokoro from 'kokoro-js';\nexport * as hf from '@huggingface/transformers';\n");
  const libs = await import(pathToFileURL(loader).href);
  libs.hf.env.cacheDir = join(root, 'models');
  return libs;
}

/** Reads any audio file (or URL) with ffmpeg → Float32 mono at `rate`. */
export async function decodeAudio({ input, rate, ffmpeg, runFn = run, signal }) {
  if (!ffmpeg) throw new Error('This computer has no ffmpeg, so it cannot read sound files. Install ffmpeg (Mac: brew install ffmpeg) and restart the agent.');
  const chunks = [];
  const { spawn } = await import('node:child_process');
  return await new Promise((resolve, reject) => {
    const p = spawn(ffmpeg, ['-hide_banner', '-loglevel', 'error', '-i', input, '-ac', '1', '-ar', String(rate), '-f', 'f32le', 'pipe:1'], { signal });
    p.stdout.on('data', (d) => chunks.push(d));
    let err = '';
    p.stderr.on('data', (d) => { err += d; });
    p.on('error', reject);
    p.on('close', (code) => {
      if (code !== 0) return reject(new Error(`ffmpeg could not read the sound (exit ${code}): ${err.slice(-200)}`));
      const b = Buffer.concat(chunks);
      resolve(new Float32Array(b.buffer, b.byteOffset, Math.floor(b.length / 4)));
    });
  });
}

const norm = (v) => { let s = 0; for (const x of v) s += x * x; s = Math.sqrt(s) || 1; return Array.from(v, (x) => Math.round((x / s) * 1e6) / 1e6); };

/**
 * The compute side of the agent. runOnce() claims one job of the kinds this computer can do, does it and reports.
 * → null when there was nothing to do.
 */
export function createCompute({ hub, root, ffmpeg = null, log = () => {}, deps = {} }) {
  const d = {
    loadLibs: deps.loadLibs ?? ((o) => loadLibs(o)),
    upload: deps.upload ?? null,
    decode: deps.decode ?? ((o) => decodeAudio(o)),
  };
  let libs = null, tts = null, asr = null, clap = null;
  const kinds = () => (ffmpeg ? ['tts', 'transcribe', 'clap_text', 'clap_audio'] : ['tts', 'clap_text']);

  async function lib(signal) { return (libs ??= await d.loadLibs({ root, log, signal })); }
  async function whisper(signal) {
    const L = await lib(signal);
    return (asr ??= await L.hf.pipeline('automatic-speech-recognition', WHISPER_MODEL, { dtype: 'q8' }));
  }
  async function clapModels(signal) {
    const L = await lib(signal);
    return (clap ??= {
      tok: await L.hf.AutoTokenizer.from_pretrained(CLAP_MODEL),
      text: await L.hf.ClapTextModelWithProjection.from_pretrained(CLAP_MODEL, { dtype: 'q8' }),
      proc: await L.hf.AutoProcessor.from_pretrained(CLAP_MODEL),
      audio: await L.hf.ClapAudioModelWithProjection.from_pretrained(CLAP_MODEL, { dtype: 'q8' }),
    });
  }

  async function doTts(job, signal) {
    const text = String(job.input?.text ?? '').trim();
    if (!text) throw new Error('tts: no text');
    if (text.length > 4000) throw new Error('tts: at most 4000 characters per line');
    const voice = await voiceFor(job.input?.voice_id, job.input?.speaker);
    const L = await lib(signal);
    tts ??= await L.kokoro.KokoroTTS.from_pretrained(KOKORO_MODEL, { dtype: 'q8', device: 'cpu' });
    const audio = await tts.generate(text, { voice, speed: Number(job.input?.speed) > 0 ? Number(job.input.speed) : 1 });
    const rate = audio.sampling_rate ?? 24000;
    const samples = audio.audio;
    const asrOut = await (await whisper(signal))(resample(samples, rate, 16000), { return_timestamps: 'word' });
    const words = wordsFrom(asrOut?.chunks);
    const up = await hub.call('agent_job_upload_url', { job_id: job.job_id, file_name: `tts-${job.job_id}.wav` });
    const bytes = wavBytes(samples, rate);
    if (d.upload) await d.upload(up, bytes);
    else {
      const res = await fetch(up.signedUrl, { method: 'PUT', headers: { 'Content-Type': 'audio/wav' }, body: bytes, signal });
      if (!res.ok) throw new Error(`upload refused: HTTP ${res.status}`);
    }
    return { key: up.key, url: up.publicUrl, format: 'wav', sample_rate: rate, duration_s: Math.round((samples.length / rate) * 1000) / 1000, voice, words };
  }

  async function doTranscribe(job, signal) {
    const url = String(job.input?.url ?? '');
    if (!/^https:\/\//.test(url)) throw new Error('transcribe: an https url');
    const pcm = await d.decode({ input: url, rate: 16000, ffmpeg, signal });
    const out = await (await whisper(signal))(pcm, { return_timestamps: 'word', chunk_length_s: 30, stride_length_s: 5 });
    return { text: String(out?.text ?? '').trim(), words: wordsFrom(out?.chunks), duration_s: Math.round((pcm.length / 16000) * 1000) / 1000 };
  }

  async function doClapText(job, signal) {
    const texts = Array.isArray(job.input?.texts) ? job.input.texts.map(String).filter(Boolean).slice(0, 64) : [];
    if (!texts.length) throw new Error('clap_text: texts');
    const m = await clapModels(signal);
    const inputs = m.tok(texts, { padding: true, truncation: true });
    const { text_embeds } = await m.text(inputs);
    const dim = text_embeds.dims[1];
    return { dim, embeddings: texts.map((_, i) => norm(text_embeds.data.slice(i * dim, (i + 1) * dim))) };
  }

  async function doClapAudio(job, signal) {
    const url = String(job.input?.url ?? '');
    if (!/^https:\/\//.test(url)) throw new Error('clap_audio: an https url');
    const pcm = await d.decode({ input: url, rate: 48000, ffmpeg, signal });
    const m = await clapModels(signal);
    const inputs = await m.proc(pcm);
    const { audio_embeds } = await m.audio(inputs);
    return { dim: audio_embeds.dims[1], embedding: norm(audio_embeds.data) };
  }

  const DO = { tts: doTts, transcribe: doTranscribe, clap_text: doClapText, clap_audio: doClapAudio };

  async function runOnce(signal) {
    const job = await hub.call('agent_job_claim', { kinds: kinds() });
    if (!job?.job_id) return null;
    const t0 = Date.now();
    log(`${job.kind} job ${job.job_id.slice(0, 8)}…`);
    try {
      const output = await DO[job.kind](job, signal);
      await hub.call('agent_job_done', { job_id: job.job_id, output: { ...output, seconds: Math.round((Date.now() - t0) / 100) / 10 } });
      log(`${job.kind} done in ${Math.round((Date.now() - t0) / 1000)} s`);
      return { kind: job.kind, ok: true };
    } catch (e) {
      const msg = String(e?.message ?? e).slice(0, 1500);
      log(`${job.kind} failed: ${msg}`);
      try { await hub.call('agent_job_fail', { job_id: job.job_id, error: `On this computer: ${msg}` }); } catch { /* the claim times out */ }
      return { kind: job.kind, ok: false };
    }
  }

  return { runOnce, kinds };
}
