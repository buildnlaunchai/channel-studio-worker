// A fake ytch-worker for the tests: POST {tool, args} → a handler per tool,
// PUT /upload/<key> stores the bytes. Every call is recorded with its time.
import { mkdirSync, writeFileSync } from 'node:fs';
import http from 'node:http';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { renderBundle } from '../lib/render.mjs';
import { run } from '../lib/util.mjs';

export const FAKE_RENDER = fileURLToPath(new URL('./fixtures/fake-render.mjs', import.meta.url));
export const TOKEN = 'ytra_' + 'ab12'.repeat(16);

export async function fakeHub(handlers = {}) {
  const calls = [];
  const puts = [];
  const server = http.createServer((req, res) => {
    let body = [];
    req.on('data', (c) => body.push(c));
    req.on('end', async () => {
      body = Buffer.concat(body);
      if (req.method === 'PUT') {
        puts.push({ path: req.url, contentType: req.headers['content-type'], length: Number(req.headers['content-length']), bytes: body.length });
        res.writeHead(200).end();
        return;
      }
      const auth = req.headers.authorization || '';
      const { tool, args } = JSON.parse(body.toString() || '{}');
      calls.push({ tool, args, at: Date.now(), auth });
      const h = handlers[tool];
      try {
        const out = typeof h === 'function' ? await h(args, calls) : h;
        if (out && out.__status) { res.writeHead(out.__status, { 'Content-Type': 'application/json' }).end(JSON.stringify(out.body)); return; }
        res.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify({ result: out ?? null }));
      } catch (e) {
        res.writeHead(500, { 'Content-Type': 'application/json' }).end(JSON.stringify({ error: e.message }));
      }
    });
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const url = `http://127.0.0.1:${server.address().port}/`;
  return { url, calls, puts, close: () => new Promise((r) => { server.closeAllConnections?.(); server.close(r); }), tools: () => calls.map((c) => c.tool) };
}

export const SPEC = {
  schema: 'ytch.render/1', composition: 'Sample', site: 'site', fps: 30, frames: [0, 899], width: 1920, height: 1080,
  scale: 0.6667, out_width: 1280, out_height: 720, quality: 'draft', codec: 'h264', crf: 20, video_bitrate: '6M',
  audio: 'audio.wav', audio_bitrate: '192k', remotion_version: '4.0.543', props: {},
};

/**
 * Agent deps with no network and no Remotion: the "download" writes nothing, the
 * "extract" writes render.json, and the render runs the real renderBundle with
 * the fake renderer in place of Remotion (fakeArgs: its behaviour).
 */
export function fakeDeps(fakeArgs = []) {
  return {
    download: async (_url, file) => { mkdirSync(join(file, '..'), { recursive: true }); writeFileSync(file, 'tgz'); return { bytes: 3 }; },
    extract: async (_tgz, dir) => { mkdirSync(dir, { recursive: true }); writeFileSync(join(dir, 'render.json'), JSON.stringify(SPEC)); },
    ensureRemotion: async () => ({ cli: '/fake/node_modules/@remotion/cli/remotion-cli.js', dir: '/fake', version: '4.0.543' }),
    render: (o) => renderBundle({
      ...o,
      runFn: (cmd, args, opts) => (args[1] === 'render'
        ? run(process.execPath, [FAKE_RENDER, ...fakeArgs], { ...opts, cwd: undefined })
        : (writeFileSync(args[args.length - 1], 'fake mp4'), Promise.resolve({ code: 0, tail: '' }))),
    }),
  };
}

export const job = (id = 'job-1') => ({ id, sample_id: 'sample-1', channel_id: 'ch-1', bundle_url: 'http://x/bundle.tgz', bundle_key: 'ytch/render-jobs/x.tgz', spec: SPEC });

export const alive = (pid) => { try { process.kill(pid, 0); return true; } catch { return false; } };
export const wait = (ms) => new Promise((r) => setTimeout(r, ms));
