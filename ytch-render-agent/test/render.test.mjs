// The Remotion command lines per platform (WORKER_CONTRACT §3.15, ytch.render/1).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { durationS, nvencArgs, outSize, parseProgress, renderPlan, validateSpec } from '../lib/render.mjs';
import { SPEC } from './helpers.mjs';

const CLI = '/agent/remotion/4.0.543/node_modules/@remotion/cli/remotion-cli.js';
const plan = (platform, extra = {}, spec = SPEC) => renderPlan({ spec, bundleDir: '/job/bundle', workDir: '/job', out: '/job/out.mp4', platform, cpus: 12, cli: CLI, node: 'node', ...extra });
const flags = (p) => p.steps[0].args;

test('macOS: ANGLE, all cores, VideoToolbox with a bitrate and never --crf, only the frames, draft scale', () => {
  const p = plan('darwin');
  const a = flags(p);
  assert.deepEqual(a.slice(0, 5), [CLI, 'render', '/job/bundle/site', 'Sample', '/job/video.mp4']);
  for (const f of ['--gl=angle', '--concurrency=12', '--hardware-acceleration=if-possible', '--video-bitrate=6M', '--frames=0-899', '--muted', '--codec=h264']) assert.ok(a.includes(f), f);
  assert.ok(!a.some((x) => x.startsWith('--crf')), 'no --crf with hardware encoding');
  assert.ok(a.includes(`--scale=${1280 / 1920}`));
  assert.ok(a.includes('--config=/job/ytch-agent.config.js'), 'an empty config: a kit config never applies');
  assert.equal(p.steps[0].cwd, '/agent/remotion/4.0.543', 'Remotion runs in its install folder (cached headless Chrome)');
  assert.equal(p.hardware, true);
  const mux = p.steps[1].args;
  assert.deepEqual(mux.slice(0, 2), [CLI, 'ffmpeg']);
  assert.ok(mux.join(' ').includes('-i /job/video.mp4 -i /job/bundle/audio.wav -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -b:a 192k -t 30'));
  assert.equal(mux.at(-1), '/job/out.mp4');
});

test('macOS CPU fallback: --crf and no hardware flag, default GL', () => {
  const a = flags(plan('darwin', { hardware: false, gl: false }));
  assert.ok(a.includes('--crf=20') && !a.some((x) => x.startsWith('--hardware') || x.startsWith('--video-bitrate') || x.startsWith('--gl')));
});

test('Windows with NVENC: ANGLE, a JPEG sequence, then ffmpeg h264_nvenc with the audio', () => {
  const p = plan('win32', { nvenc: true, ffmpeg: 'C:\\ffmpeg\\bin\\ffmpeg.exe' });
  const a = flags(p);
  for (const f of ['--gl=angle', '--sequence', '--image-format=jpeg', '--image-sequence-pattern=frame_[frame].[ext]', '--frames=0-899']) assert.ok(a.includes(f), f);
  assert.equal(a[4], p.framesDir);
  assert.ok(!a.some((x) => x.startsWith('--crf') || x.startsWith('--hardware')));
  assert.equal(p.steps[1].kind, 'nvenc');
  assert.equal(p.steps[1].cmd, 'C:\\ffmpeg\\bin\\ffmpeg.exe');
  const n = nvencArgs({ spec: SPEC, framesDir: '/job/frames', files: ['frame_000.jpeg', 'frame_001.jpeg', 'notes.txt'], audio: '/job/bundle/audio.wav', out: '/job/out.mp4' });
  const s = n.join(' ');
  assert.ok(s.includes('-framerate 30 -start_number 0 -i /job/frames/frame_%03d.jpeg'));
  assert.ok(s.includes('-c:v h264_nvenc') && s.includes('-pix_fmt yuv420p') && s.includes('scale=1280:720') && s.includes('-c:a aac') && s.includes('-frames:v 900'));
});

test('Windows without NVENC: Remotion H.264 with --crf, then the audio muxed', () => {
  const p = plan('win32', { nvenc: false });
  const a = flags(p);
  assert.ok(a.includes('--gl=angle') && a.includes('--crf=20') && a.includes('--codec=h264') && !a.includes('--sequence'));
  assert.equal(p.steps[1].kind, 'mux');
});

test('Linux (the cloud): swiftshader and --crf', () => {
  const a = flags(plan('linux', { browserExecutable: '/usr/bin/google-chrome' }));
  assert.ok(a.includes('--gl=swiftshader') && a.includes('--crf=20') && a.includes('--browser-executable=/usr/bin/google-chrome'));
  assert.ok(!a.some((x) => x.startsWith('--hardware')));
});

test('final 1080p has no --scale and a higher default bitrate; vertical draft is 720×1280', () => {
  const fin = { ...SPEC, quality: 'final', scale: 1, out_width: 1920, out_height: 1080, video_bitrate: undefined };
  const a = flags(plan('darwin', {}, fin));
  assert.ok(!a.some((x) => x.startsWith('--scale')));
  assert.ok(a.includes('--video-bitrate=12M'));
  assert.deepEqual(outSize({ ...SPEC, width: 1080, height: 1920, out_width: 720, out_height: 1280 }), { width: 720, height: 1280, scale: 720 / 1080 });
  assert.equal(outSize(SPEC).height, 720);
  assert.equal(1080 * outSize(SPEC).scale, 720, 'whole pixels (Remotion refuses 720.00036)');
});

test('a window of frames: only those frames, and the length follows them', () => {
  const w = { ...SPEC, frames: [0, 836] };
  assert.ok(flags(plan('darwin', {}, w)).includes('--frames=0-836'));
  assert.equal(durationS(w), 837 / 30);
  assert.ok(plan('darwin', {}, w).steps[1].args.includes('27.9'));
});

test('no audio in the bundle: the video is only remuxed', () => {
  const m = plan('darwin', {}, { ...SPEC, audio: null }).steps[1].args.join(' ');
  assert.ok(m.includes('-map 0:v:0 -c copy') && !m.includes('aac'));
});

test('render.json is checked', () => {
  assert.deepEqual(validateSpec(SPEC), []);
  const bad = validateSpec({ ...SPEC, schema: 'x', frames: [10, 2], out_width: 1281, audio: '../../etc/passwd', video_bitrate: 'fast' });
  assert.equal(bad.length, 5);
});

test('Remotion progress lines', () => {
  assert.deepEqual(parseProgress('Rendered 120/300, time remaining: 3s'), { phase: 'rendering', done: 120, total: 300 });
  assert.deepEqual(parseProgress('Encoded 90/300'), { phase: 'encoding', done: 90, total: 300 });
  assert.equal(parseProgress('Bundling 87%'), null);
  assert.equal(parseProgress('Composition Sample'), null);
});

test('macOS: a failed GPU render is tried once more on the CPU, and the answer says so', async () => {
  const { mkdtempSync, writeFileSync, mkdirSync } = await import('node:fs');
  const { tmpdir } = await import('node:os');
  const { join } = await import('node:path');
  const { renderBundle } = await import('../lib/render.mjs');
  const dir = mkdtempSync(join(tmpdir(), 'fb-'));
  mkdirSync(join(dir, 'bundle'));
  writeFileSync(join(dir, 'bundle', 'render.json'), JSON.stringify(SPEC));
  const seen = [];
  const runFn = async (cmd, args) => {
    seen.push(args);
    if (args[1] === 'render') return seen.length === 1 ? { code: 1, tail: 'Error: VideoToolbox session could not be created' } : { code: 0, tail: '' };
    writeFileSync(args.at(-1), 'mp4');
    return { code: 0, tail: '' };
  };
  const r = await renderBundle({ bundleDir: join(dir, 'bundle'), out: join(dir, 'out.mp4'), workDir: dir, cli: CLI, platform: 'darwin', cpus: 8, runFn });
  assert.match(r.fallback, /GPU path failed \(exit 1\): Error: VideoToolbox session could not be created — rendered again on the CPU/);
  assert.equal(r.hardware, false);
  assert.ok(seen[0].includes('--hardware-acceleration=if-possible') && seen[0].includes('--gl=angle'));
  assert.ok(seen[1].includes('--crf=20') && !seen[1].some((x) => x.startsWith('--hardware') || x.startsWith('--gl')));
  assert.equal(seen.length, 3, 'render, render again, mux');
});

test('Linux (the cloud) with a WebGL bundle: SwiftShader through ANGLE (same picture, slower)', () => {
  const p = renderPlan({ spec: { ...SPEC, webgl: true }, bundleDir: '/b', workDir: '/w', out: '/o.mp4', platform: 'linux', cli: CLI, node: 'node', browserExecutable: '/usr/bin/google-chrome' });
  const a = p.steps[0].args;
  assert.ok(a.includes('--gl=swangle') && !a.includes('--gl=swiftshader'));
  assert.deepEqual(validateSpec({ ...SPEC, webgl: 'yes' }).filter((x) => x.startsWith('webgl')), ['webgl: true or false']);
});

test('glitchRuns finds frames that flash a wrong picture, not cuts', async () => {
  const { glitchRuns } = await import('../lib/render.mjs');
  const W = 8, H = 4, px = W * H;
  const frames = [10, 10, 10, 200, 200, 10, 10, 10, 90, 90, 90, 90, 160, 90, 90];   // a glitch (3-4), a cut (8), a glitch (12)
  const buf = new Uint8Array(frames.length * px);
  frames.forEach((v, i) => buf.fill(v, i * px, (i + 1) * px));
  const runs = glitchRuns(buf, W, H);
  assert.deepEqual(runs, [{ start: 3, frames: 2 }, { start: 12, frames: 1 }]);
});

test('a 2.5D Depth bundle renders with at most 3 tabs', async () => {
  const { concurrencyFor } = await import('../lib/render.mjs');
  assert.equal(concurrencyFor({ depth: true }, 10), 3);
  assert.equal(concurrencyFor({}, 10), 10);
  assert.equal(concurrencyFor({ depth: true }, 2), 2);
});

// 3 Dec 2026: frames drawn as a repeated grid (cloud 2.5D renders)
test('tiledFrames finds a 3 × 3 grid and leaves a normal frame alone', async () => {
  const { tiledFrames } = await import('../lib/render.mjs');
  const W = 72, H = 42;
  let seed = 7; const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed % 256; };
  const tile = Array.from({ length: (W / 3) * (H / 3) }, rnd);
  const frames = new Uint8Array(W * H * 3);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) frames[y * W + x] = tile[(y % (H / 3)) * (W / 3) + (x % (W / 3))];
  for (let i = 0; i < W * H; i++) frames[W * H + i] = rnd();   // a normal (noisy) frame
  // frame 2 stays black: flat frames never count
  assert.deepEqual(tiledFrames(frames, W, H), [0]);
});

test('a 2.5D Depth bundle renders with swangle in the cloud; glName overrides', async () => {
  const { renderPlan } = await import('../lib/render.mjs');
  const spec = { schema: 'ytch.render/1', composition: 'Main', fps: 30, frames: [0, 29], width: 1920, height: 1080, depth: true };
  const a = renderPlan({ spec, bundleDir: '/b', workDir: '/w', out: '/o.mp4', platform: 'linux', cli: '/r/node_modules/@remotion/cli/dist/index.js', browserExecutable: '/c' }).steps[0].args;
  assert.ok(a.includes('--gl=swangle') && a.includes('--concurrency=3'));
  const b = renderPlan({ spec, bundleDir: '/b', workDir: '/w', out: '/o.mp4', platform: 'linux', cli: '/r/node_modules/@remotion/cli/dist/index.js', browserExecutable: '/c', glName: 'swiftshader', cpus: 1 }).steps[0].args;
  assert.ok(b.includes('--gl=swiftshader') && b.includes('--concurrency=1'));
});
