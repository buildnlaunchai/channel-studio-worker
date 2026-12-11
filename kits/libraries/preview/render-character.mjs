#!/usr/bin/env node
// Renders contract 28's stills (src/Character.tsx): a new character's preview sheet, its thumbnails,
// a lip-sync strip, a Freestyle design's parts sheet; and (hub batch 1) a short motion reel: a job with
// "video": true is rendered as an H.264 mp4 (CharacterReel: walk in, its actions, run off).
//
//   node render-character.mjs <jobs.json>
//
// jobs.json: {"stills": [{"id": "CharacterSheet", "props": {…}, "out": "/abs/sheet.png",
//                         "files": "/abs/folder"?, "base": "c1"?}], "scale": 1?}
// `extra`: [{files, base}] more folders copied the same way (a location and the characters in it).
// `files` (a built character's library folder, or a folder with an SVG) is copied into the bundle's
// public dir under `base`, so the still reads it with staticFile(`${base}/…`). The bundle is made
// once per source version and kept in ../../../out/.character-bundle/ (or $CHARACTER_BUNDLE_DIR).
// Prints one JSON line per still: {"id", "out", "ms"}.
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { createHash } from 'node:crypto';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { bundle } from '@remotion/bundler';
import { renderMedia, renderStill, selectComposition } from '@remotion/renderer';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..', '..', '..');

const findUp = (dir) => {
    const p = path.join(dir, 'pipeline', 'motion', 'src');
    if (existsSync(p)) return p;
    const up = path.dirname(dir);
    if (up === dir) throw new Error('pipeline/motion/src not found');
    return findUp(up);
};

/** A hash of every source the bundle depends on (src/, the libraries' code and generated registry). */
const sourceHash = () => {
    const h = createHash('sha256');
    const walk = (d) => {
        for (const f of readdirSync(d).sort()) {
            const p = path.join(d, f);
            const st = statSync(p);
            if (st.isDirectory()) { if (f !== 'node_modules' && !f.startsWith('.')) walk(p); }
            else if (/\.(tsx?|json|mjs)$/.test(f)) h.update(p).update(readFileSync(p));
        }
    };
    walk(path.join(here, 'src'));
    for (const f of ['rig-core.tsx', 'location-core.tsx', 'LibraryRig.tsx', 'look-figure.ts', 'libraries.generated.ts', 'cast.ts']) {
        const p = path.join(here, '..', f);
        if (existsSync(p)) h.update(readFileSync(p));
    }
    return h.digest('hex').slice(0, 16);
};

const getBundle = async () => {
    const dir = process.env.CHARACTER_BUNDLE_DIR || path.join(root, 'out', '.character-bundle');
    const out = path.join(dir, sourceHash());
    if (existsSync(path.join(out, 'index.html'))) return out;
    mkdirSync(dir, { recursive: true });
    const motion = findUp(here);
    return bundle({
        entryPoint: path.join(here, 'src', 'index.ts'),
        outDir: out,
        webpackOverride: (c) => ({
            ...c,
            resolve: {
                ...c.resolve,
                alias: { ...(c.resolve?.alias ?? {}), '@motion': motion },
                modules: [...(c.resolve?.modules ?? ['node_modules']), path.join(here, 'node_modules')],
            },
        }),
    });
};

const main = async () => {
    const jobsPath = process.argv[2];
    if (!jobsPath) {
        console.error('usage: node render-character.mjs <jobs.json>');
        process.exit(2);
    }
    const jobs = JSON.parse(readFileSync(jobsPath, 'utf8'));
    const serveUrl = await getBundle();
    const chrome = existsSync('/usr/bin/google-chrome') ? '/usr/bin/google-chrome' : null;
    for (const s of jobs.stills) {
        const t0 = Date.now();
        if (s.files) {
            const dest = path.join(serveUrl, 'public', s.base || 'character');
            mkdirSync(dest, { recursive: true });
            cpSync(s.files, dest, { recursive: true });
        }
        // more folders for one job (hub batch 1: a location and the characters standing in it)
        for (const x of s.extra || []) {
            const dest = path.join(serveUrl, 'public', x.base);
            mkdirSync(dest, { recursive: true });
            cpSync(x.files, dest, { recursive: true });
        }
        const props = { ...(s.props || {}), ...(s.files ? { base: s.base || 'character' } : {}) };
        const composition = await selectComposition({ serveUrl, id: s.id, inputProps: props, browserExecutable: chrome });
        mkdirSync(path.dirname(s.out), { recursive: true });
        if (s.video) {
            await renderMedia({
                composition, serveUrl, outputLocation: s.out, inputProps: props, codec: 'h264', crf: 20, muted: true,
                browserExecutable: chrome, chromiumOptions: chrome ? { gl: 'swiftshader' } : {}, overwrite: true,
            });
        } else {
            await renderStill({
                composition, serveUrl, output: s.out, inputProps: props, imageFormat: 'png', scale: jobs.scale || 1, frame: s.frame || 0,
                browserExecutable: chrome, chromiumOptions: chrome ? { gl: 'swiftshader' } : {}, overwrite: true,
            });
        }
        console.log(JSON.stringify({ id: s.id, out: s.out, ms: Date.now() - t0 }));
    }
};

main().catch((e) => {
    console.error(`render-character: ${e && e.message ? e.message : e}`);
    process.exit(1);
});
