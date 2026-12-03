// One render job (ytch.render/1, WORKER_CONTRACT §3.15): the bundle's Remotion
// site → an H.264 mp4 of only the frames asked for, at the size asked for,
// with the bundle's audio. The same code runs on a Mac, a Windows PC and in
// the cloud (the cloud fallback calls `agent.mjs render`).
//
//   macOS:   --gl=angle, all cores, VideoToolbox (--hardware-acceleration=if-possible
//            with --video-bitrate; Remotion refuses --crf with hardware encoding),
//            then the audio is muxed with Remotion's own ffmpeg.
//   Windows: --gl=angle, all cores; with an NVIDIA GPU and an ffmpeg that has
//            h264_nvenc: a JPEG image sequence, then ffmpeg h264_nvenc + AAC;
//            otherwise Remotion's H.264 (--crf) and the audio muxed.
//   Linux:   --gl=swiftshader (as the kits' config; --gl=swangle for a WebGL bundle), Chrome
//            at /usr/bin/google-chrome when it is there, --crf.
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathFor, round, run } from './util.mjs';

export const SCHEMA = 'ytch.render/1';
const PHASE_SPLIT = { rendering: [0, 90], encoding: [90, 100] };
// Remotion's project root is its working directory: the headless Chrome it
// downloads is cached in <root>/node_modules/.remotion. So Remotion runs in
// its own install folder (downloaded once, reused by every job), and with
// --config=<an empty file> so a kit's remotion.config.ts (Linux Chrome path,
// swiftshader) never applies on a Mac or PC: every option is a flag here.
export const CONFIG_NAME = 'ytch-agent.config.js';   // .js: a .ts config makes Remotion ask for a tsconfig.json
export const EMPTY_CONFIG = '// ytch-render-agent: no project config; every option is a command-line flag.\nexport {};\n';
/** The Remotion install folder that holds node_modules/@remotion/cli/remotion-cli.js. */
export const remotionRoot = (cli, platform = process.platform) => { const P = pathFor(platform); return P.resolve(P.dirname(cli), '..', '..', '..'); };

export function validateSpec(s) {
  const p = [];
  if (!s || typeof s !== 'object') return ['render.json: a JSON object'];
  if (s.schema !== SCHEMA) p.push(`schema: exactly "${SCHEMA}"`);
  if (typeof s.composition !== 'string' || !s.composition) p.push('composition: the composition id');
  if (!(Number.isFinite(s.fps) && s.fps > 0 && s.fps <= 120)) p.push('fps: 1–120');
  if (!Array.isArray(s.frames) || s.frames.length !== 2 || !s.frames.every(Number.isInteger) || s.frames[0] < 0 || s.frames[1] < s.frames[0]) {
    p.push('frames: [first, last] whole numbers, last ≥ first');
  }
  for (const k of ['width', 'height']) if (!(Number.isInteger(s[k]) && s[k] > 0)) p.push(`${k}: the composition's size in pixels`);
  for (const k of ['out_width', 'out_height']) if (s[k] !== undefined && !(Number.isInteger(s[k]) && s[k] > 0 && s[k] % 2 === 0)) p.push(`${k}: an even number of pixels`);
  if (s.codec !== undefined && s.codec !== 'h264') p.push('codec: h264');
  if (s.video_bitrate !== undefined && !/^\d+(\.\d+)?[kKmM]$/.test(String(s.video_bitrate))) p.push('video_bitrate: like "6M"');
  if (s.crf !== undefined && !(Number.isInteger(s.crf) && s.crf >= 1 && s.crf <= 51)) p.push('crf: 1–51');
  if (s.webgl !== undefined && typeof s.webgl !== 'boolean') p.push('webgl: true or false');
  if (s.depth !== undefined && typeof s.depth !== 'boolean') p.push('depth: true or false');
  if (s.audio != null && (typeof s.audio !== 'string' || s.audio.includes('..') || /^[\\/]/.test(s.audio))) p.push('audio: a file inside the bundle');
  if (s.site != null && (typeof s.site !== 'string' || s.site.includes('..') || /^[\\/]/.test(s.site))) p.push('site: a folder inside the bundle');
  return p;
}

export function readSpec(dir) {
  const file = join(dir, 'render.json');
  if (!existsSync(file)) throw new Error('The bundle has no render.json.');
  const spec = JSON.parse(readFileSync(file, 'utf8'));
  const problems = validateSpec(spec);
  if (problems.length) throw new Error(`render.json does not match ytch.render/1: ${problems.join('; ')}`);
  return spec;
}

/** The output size and the --scale that gives it (the composition stays 1920×1080). */
export function outSize(spec) {
  const w = spec.out_width ?? Math.round(spec.width * (spec.scale ?? 1) / 2) * 2;
  const h = spec.out_height ?? Math.round(spec.height * (spec.scale ?? 1) / 2) * 2;
  // Full precision: Remotion needs width×scale and height×scale to be whole numbers
  // (0.666667 gives 720.00036 and fails; 1280/1920 gives exactly 1280×720).
  const scale = w / spec.width;
  if (Math.abs(spec.height * scale - h) > 1e-6) throw new Error(`out_width/out_height (${w}×${h}) do not keep the composition's shape (${spec.width}×${spec.height}).`);
  return { width: w, height: h, scale: Math.abs(scale - 1) < 1e-9 ? 1 : scale };
}

export const frameCount = (spec) => spec.frames[1] - spec.frames[0] + 1;

/** Browser tabs at once. A 2.5D Depth bundle (spec.depth: a real CSS 3D space) draws huge composited layers; many
 *  tabs at once run the GPU out of tile memory and some frames come out with wrong tiles (a quarter of the picture
 *  repeated), so it renders with at most 3. */
export const concurrencyFor = (spec, cpus) => Math.max(1, spec.depth ? Math.min(cpus, 3) : cpus);

/**
 * Frames that flash a wrong picture: a run of 1–4 frames that differs a lot from the frame before it and the frame
 * after it, while those two are alike (a cut changes the picture and stays changed; a glitch comes back).
 * gray: the video as w×h 8-bit frames one after another. → [{start, frames}] (0-based frame numbers).
 */
export function glitchRuns(gray, w, h, { big = 14, back = 0.4 } = {}) {
  const n = Math.floor(gray.length / (w * h));
  const px = w * h;
  const diff = (a, b) => { let s = 0; for (let i = 0; i < px; i++) s += Math.abs(gray[a * px + i] - gray[b * px + i]); return s / px; };
  const out = [];
  let i = 1;
  while (i < n - 1) {
    const jump = diff(i, i - 1);
    if (jump < big) { i += 1; continue; }
    let found = null;
    for (let k = i; k < Math.min(n - 1, i + 4); k++) {
      const after = diff(k + 1, i - 1);                 // the picture after the run against the one before it
      if (after < back * jump && diff(k + 1, k) >= big) { found = k; break; }
    }
    if (found !== null) { out.push({ start: i, frames: found - i + 1 }); i = found + 1; } else i += 1;
  }
  return out;
}
export const durationS = (spec) => frameCount(spec) / spec.fps;

/** Normalized correlation of two equal-length runs of pixels. */
function corr(a, b) {
  const n = a.length; let ma = 0, mb = 0;
  for (let i = 0; i < n; i++) { ma += a[i]; mb += b[i]; }
  ma /= n; mb /= n;
  let sab = 0, saa = 0, sbb = 0;
  for (let i = 0; i < n; i++) { const x = a[i] - ma, y = b[i] - mb; sab += x * y; saa += x * x; sbb += y * y; }
  const d = Math.sqrt(saa * sbb);
  return d > 1e-6 ? sab / d : 0;
}

/**
 * 3 Dec 2026: frames drawn as a repeated grid (cloud renders of 2.5D Depth scenes came out as the same picture
 * 3 × 3 or 2 × 2, for whole chunks: not a short glitch, so glitchRuns never saw it). A frame is tiled when it matches
 * itself shifted by a third (or a half) of its width AND of its height. gray: w×h 8-bit frames (w, h divisible by 6).
 * → the frame numbers that are tiled (0-based).
 */
export function tiledFrames(gray, w, h, { thresh = 0.92 } = {}) {
  const n = Math.floor(gray.length / (w * h));
  const out = [];
  for (let f = 0; f < n; f++) {
    const g = gray.subarray(f * w * h, (f + 1) * w * h);
    let mean = 0; for (let i = 0; i < g.length; i++) mean += g[i]; mean /= g.length;
    let v = 0; for (let i = 0; i < g.length; i++) v += (g[i] - mean) ** 2;
    if (Math.sqrt(v / g.length) < 4) continue;              // a flat frame (black, a fade) repeats trivially
    for (const k of [3, 2]) {
      const sx = w / k, sy = h / k;
      const a = [], b = [], c = [], d = [];
      for (let y = 0; y < h; y++) for (let x = 0; x < w - sx; x++) { a.push(g[y * w + x]); b.push(g[y * w + x + sx]); }
      for (let y = 0; y < h - sy; y++) for (let x = 0; x < w; x++) { c.push(g[y * w + x]); d.push(g[(y + sy) * w + x]); }
      if (corr(a, b) > thresh && corr(c, d) > thresh) { out.push(f); break; }
    }
  }
  return out;
}

/**
 * The commands for one job (pure: the tests check them).
 * cli: Remotion's remotion-cli.js; node: the node binary.
 * Returns {steps: [{phase, cmd, args, kind}], video, framesDir, out, hardware, nvenc}.
 */
export function renderPlan({
  spec, bundleDir, workDir, out, platform = process.platform, cpus = 4, nvenc = false, ffmpeg = 'ffmpeg',
  cli, node = process.execPath, browserExecutable, hardware = true, gl = true, glName = null,
}) {
  // Windows paths on Windows (and in the tests that check the Windows commands on a Mac).
  const { join, resolve } = pathFor(platform);
  const site = resolve(bundleDir, spec.site || 'site');
  const audio = spec.audio ? resolve(bundleDir, spec.audio) : null;
  const size = outSize(spec);
  const secs = durationS(spec);
  const crf = String(spec.crf ?? 20);
  const vb = String(spec.video_bitrate ?? (size.height >= 1080 ? '12M' : '6M'));
  const ab = String(spec.audio_bitrate ?? '192k');
  const useNvenc = platform === 'win32' && nvenc;
  const video = join(workDir, 'video.mp4');
  const framesDir = join(workDir, 'frames');

  const cwd = remotionRoot(cli, platform);
  const base = [cli, 'render', site, spec.composition, useNvenc ? framesDir : video, `--config=${join(workDir, CONFIG_NAME)}`,
    `--frames=${spec.frames[0]}-${spec.frames[1]}`, `--concurrency=${concurrencyFor(spec, cpus)}`, '--muted', '--overwrite', '--log=info'];
  if (size.scale !== 1) base.push(`--scale=${size.scale}`);
  if (spec.props && Object.keys(spec.props).length) base.push(`--props=${join(workDir, 'props.json')}`);

  let flags;
  if (platform === 'darwin') {
    flags = [...(gl ? [`--gl=${glName || 'angle'}`] : []), '--codec=h264',
      ...(hardware ? ['--hardware-acceleration=if-possible', `--video-bitrate=${vb}`] : [`--crf=${crf}`])];
  } else if (platform === 'win32') {
    flags = useNvenc
      ? [...(gl ? ['--gl=angle'] : []), '--sequence', '--image-format=jpeg', '--jpeg-quality=95', '--image-sequence-pattern=frame_[frame].[ext]']
      : [...(gl ? [`--gl=${glName || 'angle'}`] : []), '--codec=h264', `--crf=${crf}`];
  } else {
    // WebGL (a three.js bundle, spec.webgl): SwiftShader through ANGLE renders it in software, the same
    // picture as a GPU, only slower; plain swiftshader cannot create a three.js context.
    // 3 Dec 2026: a 2.5D Depth bundle starts on swangle too (SwiftShader alone drew some depth scenes as a 3 × 3 grid);
    // renderBundle checks every frame for a grid and renders again another way when it finds one.
    flags = [...(gl ? [`--gl=${glName || (spec.webgl || spec.depth ? 'swangle' : 'swiftshader')}`] : []), '--codec=h264', `--crf=${crf}`];
    const chrome = browserExecutable ?? (existsSync('/usr/bin/google-chrome') ? '/usr/bin/google-chrome' : null);
    if (chrome) flags.push(`--browser-executable=${chrome}`);
  }
  const steps = [{ phase: 'rendering', kind: 'remotion', cmd: node, args: [...base, ...flags], cwd }];

  if (useNvenc) {
    // The ffmpeg arguments need the padded frame file names: built after the render (nvencArgs).
    steps.push({ phase: 'encoding', kind: 'nvenc', cmd: ffmpeg, args: null, cwd: workDir });
  } else {
    const mux = [cli, 'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-i', video];
    if (audio) mux.push('-i', audio, '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-b:a', ab, '-t', String(round(secs, 3)));
    else mux.push('-map', '0:v:0', '-c', 'copy');
    mux.push('-movflags', '+faststart', out);
    steps.push({ phase: 'encoding', kind: 'mux', cmd: node, args: mux, cwd });
  }
  return { steps, video, framesDir, out, audio, size, seconds: secs, hardware: platform === 'darwin' && hardware, nvenc: useNvenc };
}

/** ffmpeg h264_nvenc over the JPEG sequence (Windows + NVIDIA). files: the frame file names. */
export function nvencArgs({ spec, framesDir, files, audio, out, platform = process.platform }) {
  const { join } = pathFor(platform);
  const names = files.filter((f) => /^frame_\d+\.jpe?g$/i.test(f)).sort();
  if (!names.length) throw new Error('Remotion wrote no frames.');
  const m = names[0].match(/^frame_(\d+)\.(jpe?g)$/i);
  const pad = m[1].length;
  const size = outSize(spec);
  const args = ['-y', '-hide_banner', '-loglevel', 'error', '-framerate', String(spec.fps), '-start_number', String(Number(m[1])),
    '-i', join(framesDir, `frame_%0${pad}d.${m[2]}`)];
  if (audio) args.push('-i', audio, '-map', '0:v:0', '-map', '1:a:0');
  args.push('-c:v', 'h264_nvenc', '-preset', 'p5', '-rc', 'vbr', '-cq', '21', '-b:v', '0', '-pix_fmt', 'yuv420p',
    '-vf', `scale=${size.width}:${size.height}`);
  if (audio) args.push('-c:a', 'aac', '-b:a', String(spec.audio_bitrate ?? '192k'));
  args.push('-frames:v', String(frameCount(spec)), '-movflags', '+faststart', out);
  return args;
}

const FRAME_RE = /(?:render(?:ed|ing)?|frames?)\D{0,30}?(\d+)\s*\/\s*(\d+)/i;
const ENCODE_RE = /encod(?:ed|ing)\D{0,30}?(\d+)\s*\/\s*(\d+)/i;
/** A line of Remotion output → {phase, done, total} or null ("Rendered 120/300", "Encoded 90/300"). */
export function parseProgress(line) {
  const e = ENCODE_RE.exec(line);
  if (e) return { phase: 'encoding', done: Number(e[1]), total: Number(e[2]) };
  const m = FRAME_RE.exec(line);
  if (m && Number(m[2]) > 0 && Number(m[1]) <= Number(m[2])) return { phase: 'rendering', done: Number(m[1]), total: Number(m[2]) };
  return null;
}

/**
 * Render one extracted bundle. onProgress({phase, percent (0–100 of the render job), detail}).
 * On macOS a failed hardware/ANGLE render is tried once more on the CPU (no
 * --hardware-acceleration, default GL); the answer says so in `fallback`.
 */
export async function renderBundle({
  bundleDir, out, workDir, cli, platform = process.platform, cpus, nvenc = false, ffmpeg, onProgress, signal,
  runFn = run, now = () => Date.now(), log = () => {},
}) {
  const spec = readSpec(bundleDir);
  writeFileSync(join(workDir, CONFIG_NAME), EMPTY_CONFIG);
  if (spec.props && Object.keys(spec.props).length) writeFileSync(join(workDir, 'props.json'), JSON.stringify(spec.props));
  const total = frameCount(spec);
  const report = (phase, frac, detail) => {
    const [lo, hi] = PHASE_SPLIT[phase] ?? [0, 100];
    onProgress?.({ phase, percent: Math.round(lo + Math.min(1, Math.max(0, frac)) * (hi - lo)), detail });
  };

  const attempt = async (opts) => {
    const plan = renderPlan({ spec, bundleDir, workDir, out, platform, cpus, nvenc, ffmpeg, cli, ...opts });
    const t0 = now();
    const r = await runFn(plan.steps[0].cmd, plan.steps[0].args, {
      cwd: plan.steps[0].cwd, signal, platform,
      onLine: (line) => {
        const p = parseProgress(line);
        if (p && p.phase === 'rendering') report('rendering', p.done / (p.total || total), `frame ${p.done} of ${p.total || total}`);
        else if (p && p.phase === 'encoding') report('rendering', 0.95 + 0.05 * (p.done / (p.total || total)), `encoding ${p.done} of ${p.total || total}`);
      },
    });
    return { plan, r, render_s: (now() - t0) / 1000 };
  };

  report('rendering', 0, `${total} frames`);
  let first = await attempt({});
  let fallback = null;
  if (first.r.code !== 0 && platform === 'darwin') {
    fallback = `GPU path failed (exit ${first.r.code}): ${lastError(first.r.tail)} — rendered again on the CPU`;
    log(fallback);
    first = await attempt({ hardware: false, gl: false });
  }
  if (first.r.code !== 0) throw new Error(`Remotion could not render (exit ${first.r.code}): ${lastError(first.r.tail)}`);
  // Frames that flash a wrong picture (the GPU out of tile memory): render again with one tab, then on the CPU
  const glitches = async (p) => {
    if (p.steps[1].kind === 'nvenc' || !existsSync(p.video)) return [];
    const W = 48, H = 27, file = join(workDir, 'check.gray');
    const g = await runFn(p.steps[1].cmd, [cli, 'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-i', p.video, '-vf', `scale=${W}:${H},format=gray`, '-f', 'rawvideo', file],
      { cwd: p.steps[1].cwd, signal, platform });
    if (g.code !== 0 || !existsSync(file)) return [];
    return glitchRuns(readFileSync(file), W, H);
  };
  let bad = await glitches(first.plan);
  for (const opts of [{ cpus: 1 }, { cpus: 1, hardware: false, gl: false }]) {
    if (bad.length < 2) break;
    const note = `${bad.length} glitched frame runs (first at frame ${bad[0].start}): rendered again ${opts.gl === false ? 'on the CPU, one tab' : 'with one tab'}`;
    log(note);
    fallback = fallback ? `${fallback}; ${note}` : note;
    report('rendering', 0, 'rendering again: some frames glitched');
    const again = await attempt(opts);
    if (again.r.code !== 0) break;
    const b2 = await glitches(again.plan);
    first = again;
    bad = b2;
  }
  // 3 Dec 2026: frames drawn as a repeated grid → render again another way; a tiled video is never shipped
  const tiles = async (p) => {
    if (p.steps[1].kind === 'nvenc' || !existsSync(p.video)) return [];
    const W = 72, H = 42, file = join(workDir, 'tiles.gray');
    const g = await runFn(p.steps[1].cmd, [cli, 'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-i', p.video, '-vf', `fps=2,scale=${W}:${H},format=gray`, '-f', 'rawvideo', file],
      { cwd: p.steps[1].cwd, signal, platform });
    if (g.code !== 0 || !existsSync(file)) return [];
    return tiledFrames(readFileSync(file), W, H);
  };
  let tiled = await tiles(first.plan);
  const ways = platform === 'linux' || (platform !== 'darwin' && platform !== 'win32')
    ? [{ glName: 'swangle', cpus: 1 }, { glName: 'swiftshader', cpus: 1 }, { gl: false, cpus: 1 }]
    : [{ cpus: 1 }, { cpus: 1, hardware: false, gl: false }];
  for (const opts of ways) {
    if (!tiled.length) break;
    const note = `${tiled.length} frame(s) drawn as a repeated grid (first at ${(tiled[0] / 2).toFixed(1)} s): rendered again (${opts.gl === false ? 'default GL' : opts.glName || 'GPU'}, one tab)`;
    log(note);
    fallback = fallback ? `${fallback}; ${note}` : note;
    report('rendering', 0, 'rendering again: some frames came out as a grid');
    const again = await attempt(opts);
    if (again.r.code !== 0) continue;
    first = again;
    tiled = await tiles(again.plan);
  }
  if (tiled.length) throw new Error(`Some frames came out as a repeated grid (first at ${(tiled[0] / 2).toFixed(1)} s) however it was rendered; the video was not saved. Render it on your computer (Render on › My computer), then try again.`);
  const { plan } = first;

  report('encoding', 0, plan.audio ? 'adding the audio' : 'finishing the file');
  const t1 = now();
  const step = plan.steps[1];
  const args = step.kind === 'nvenc'
    ? nvencArgs({ spec, framesDir: plan.framesDir, files: readdirSync(plan.framesDir), audio: plan.audio, out, platform })
    : step.args;
  const e = await runFn(step.cmd, args, { cwd: step.cwd, signal, platform });
  if (e.code !== 0) throw new Error(`ffmpeg could not finish the video (exit ${e.code}): ${lastError(e.tail)}`);
  if (!existsSync(out) || statSync(out).size === 0) throw new Error('The render produced no file.');
  report('encoding', 1, 'done');
  return {
    out, seconds: round(plan.seconds, 3), width: plan.size.width, height: plan.size.height, frames: total,
    timings: { render_s: round(first.render_s, 2), encode_s: round((now() - t1) / 1000, 2) },
    hardware: plan.hardware && !fallback, nvenc: plan.nvenc, fallback,
    command: [step.kind === 'nvenc' ? 'remotion render (jpeg sequence) + ffmpeg h264_nvenc' : 'remotion render', ...plan.steps[0].args.slice(2)].join(' '),
  };
}

const lastError = (tail) => String(tail || '').split('\n').filter((l) => /error|fail|cannot|could not/i.test(l)).slice(-3).join(' | ').slice(0, 600)
  || String(tail || '').slice(-400);
