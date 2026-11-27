// Hub batch 6, phase 1: a talking head that moves with the phrase, never shakes (rig-core talkHead). Run:
//   deno test --no-check --allow-read --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/talking-head_test.ts
// (tools/tests/test_talking_head.py runs it when deno is installed.)
// The shake: with a lip sync the old nod's "syllable" restarted every frame (span [frame-2, frame+3]) with a random
// length, and it ran on through Rhubarb's X: 0.6 deg/frame, a reversal every frame or two, motion in silence.
// For EVERY rig character (Mira, Gus, Rico, Desmond, Pepper, the ten Extras), both views, Rhubarb and word times:
// the head's angle changes <= 0.3 deg/frame at 30 fps (idle sway on), never turns back within ~0.4 s, nods 2-4 deg,
// tilts <= 3 deg, and is exactly still (no talk motion) once a pause is 0.8 s old.
import { assert, assertEquals } from 'https://deno.land/std@0.224.0/assert/mod.ts';
import {
    rigFrameState, talkHead, talkPlan, TALK_HEAD, visemesFromRhubarb, visemesFromWords, type CutoutRig, type RigManifest, type Viseme,
} from './rig-core.tsx';
import mira from './caparison-rigs/parts.json' with { type: 'json' };
import gus from './testdata/gus.parts.json' with { type: 'json' };
import rico from './testdata/rico.parts.json' with { type: 'json' };
import desmond from './testdata/desmond.parts.json' with { type: 'json' };
import pepper from './testdata/pepper.parts.json' with { type: 'json' };
import extras from './background-people/parts.json' with { type: 'json' };

const M = (x: unknown) => x as unknown as RigManifest;
type Who = { name: string; m: RigManifest; id: string };
const people: Who[] = [];
for (const [name, j] of Object.entries({ mira, gus, rico, desmond, pepper, extras })) {
    const m = M(j);
    for (const id of Object.keys(m.parts[m.types[0].id])) people.push({ name: name === 'extras' ? `extra ${id}` : name, m, id });
}
const rigOf = (w: Who): CutoutRig => (w.m.parts[w.m.types[0].id][w.id] as unknown as { rig: CutoutRig }).rig;

// 6 s: speech 0.3-2.4 s, a 1 s pause, speech 3.4-5.2 s, silence to the end (Rhubarb cues)
const SHAPES = ['B', 'C', 'D', 'A', 'E', 'F', 'C', 'B', 'D', 'G', 'H', 'A'];
function rhubarb() {
    const cues: Array<{ start: number; end: number; value: string }> = [{ start: 0, end: 0.3, value: 'X' }];
    let t = 0.3, k = 0;
    const speak = (until: number) => {
        while (t < until) { const d = 0.06 + ((k * 37) % 9) / 100; cues.push({ start: t, end: Math.min(until, t + d), value: SHAPES[k++ % SHAPES.length] }); t += d; }
    };
    speak(2.4); cues.push({ start: 2.4, end: 3.4, value: 'X' }); t = 3.4; speak(5.2); cues.push({ start: 5.2, end: 6, value: 'X' });
    return cues;
}
const WORDS = [['So', 0.3, 0.5], ['the', 0.52, 0.6], ['form', 0.62, 1.0], ['says', 1.05, 1.4], ['rain', 1.45, 1.9], ['indoors', 1.95, 2.4],
    ['Approved', 3.4, 4.0], ['for', 4.05, 4.2], ['Tuesdays', 4.25, 5.2]].map(([word, start, end]) => ({ word: word as string, start: start as number, end: end as number }));

const headAngles = (w: Who, view: string, lip: Viseme[], fps: number, frames: number, sway = 1) => {
    const parts = { [w.m.types[0].id]: w.id };
    return Array.from({ length: frames }, (_, f) =>
        rigFrameState(w.m, { parts, frame: f, view, lipSync: lip, blink: false, sway, fps, seed: 7 }).angles.head || 0);
};

/** Direction reversals with a 0.1 deg dead band (a turn that is not a visible wobble is not counted): frame gaps. */
const reversals = (a: number[], band = 0.1): number[] => {
    const at: number[] = [];
    let dir = 0, ext = a[0], extF = 0;
    for (let f = 1; f < a.length; f++) {
        if (dir >= 0 && a[f] > ext) { ext = a[f]; extF = f; if (!dir) dir = 1; continue; }
        if (dir <= 0 && a[f] < ext) { ext = a[f]; extF = f; if (!dir) dir = -1; continue; }
        if (Math.abs(a[f] - ext) >= band) {
            if (dir) at.push(extF);
            dir = a[f] > ext ? 1 : -1; ext = a[f]; extF = f;
        }
    }
    return at.slice(1).map((f, i) => f - at[i]);
};

const silentFor = (lip: Viseme[], f: number, frames: number) => !lip.some((v) => v.shape !== 'X' && v.shape !== 'rest' && f >= v.from && f - frames < v.to);

for (const [label, fps] of [['30 fps', 30], ['24 fps', 24], ['60 fps', 60]] as const) {
    Deno.test(`talking: <= 0.3 deg/frame at 30 fps, no reversal within 0.4 s, still in silence — every rig, both views (${label})`, () => {
        const lip = visemesFromRhubarb(rhubarb(), fps);
        const frames = 6 * fps;
        for (const w of people) {
            for (const view of Object.keys(rigOf(w).views)) {
                const a = headAngles(w, view, lip, fps, frames);
                for (let f = 1; f < frames; f++) {
                    const perFrame30 = Math.abs(a[f] - a[f - 1]) * (fps / 30);
                    assert(perFrame30 <= 0.3 + 1e-9, `${w.name} ${view} ${label}: ${perFrame30.toFixed(3)} deg/frame at frame ${f}`);
                }
                const gaps = reversals(a);
                assert(gaps.every((g) => g >= 0.4 * fps), `${w.name} ${view} ${label}: a reversal ${Math.min(...gaps)} frames after the last`);
                // the talk part alone is exactly 0 once a pause is 0.8 s old
                const still = headAngles(w, view, lip, fps, frames, 0);
                const idle = headAngles(w, view, [], fps, frames, 0);
                for (let f = 0; f < frames; f++) {
                    if (silentFor(lip, f, Math.round(0.8 * fps))) assertEquals(still[f], idle[f], `${w.name} ${view} ${label}: the head moves in silence at frame ${f}`);
                }
            }
        }
    });
}

Deno.test('the old shake is gone: a few slow moves per phrase, not one per frame', () => {
    const lip = visemesFromRhubarb(rhubarb(), 30);
    for (const w of people.filter((p) => ['mira', 'rico', 'gus', 'desmond'].includes(p.name))) {
        const a = headAngles(w, 'three-quarter', lip, 30, 180, 0);
        const turns = reversals(a, 0.01);
        assert(turns.length <= 12, `${w.name}: ${turns.length} turns in 6 s (the shake had ~90)`);
        const moved = a.slice(9, 72).some((x) => Math.abs(x) > 1);
        assert(moved, `${w.name}: the head does move while talking`);
    }
});

Deno.test('nods are 2-4 deg, the tilt stays within 3 deg, phrases start with a nod', () => {
    const lip = visemesFromRhubarb(rhubarb(), 30);
    const plan = talkPlan(30, lip);
    assertEquals(plan.phrases.length, 2, 'two phrases (the 1 s pause splits them; the gaps between syllables do not)');
    let nodMax = 0, tiltMax = 0;
    for (let f = 0; f < 180; f++) {
        const t = talkHead(f, 30, 7, plan);
        nodMax = Math.max(nodMax, t.nod); tiltMax = Math.max(tiltMax, Math.abs(t.tilt));
    }
    assert(nodMax >= 2 && nodMax <= 4, `nod ${nodMax}`);
    assert(tiltMax > 0.5 && tiltMax <= TALK_HEAD.tiltMax + 1e-9, `tilt ${tiltMax}`);
    const first = plan.phrases[0][0];
    // the first nod starts on the phrase's first stressed syllable (within 0.4 s of its start): a full nod within 1.2 s
    const early = Math.max(...Array.from({ length: 36 }, (_, i) => talkHead(first + i, 30, 7, plan).nod));
    assert(early >= TALK_HEAD.nod[0] - 0.05, `a nod at the phrase start (${early.toFixed(2)} deg)`);
});

Deno.test('word-time lip sync (no Rhubarb) and plain speech spans move the same smooth way', () => {
    const lip = visemesFromWords(WORDS, 30);
    const w = people.find((p) => p.name === 'rico')!;
    const a = headAngles(w, 'front', lip, 30, 180);
    for (let f = 1; f < 180; f++) assert(Math.abs(a[f] - a[f - 1]) <= 0.3 + 1e-9, `frame ${f}`);
    assert(reversals(a).every((g) => g >= 12));
    const parts = { [w.m.types[0].id]: w.id };
    const sp = Array.from({ length: 180 }, (_, f) => rigFrameState(w.m, { parts, frame: f, speech: [[9, 72], [102, 156]], blink: false, sway: 0 }).angles.head || 0);
    for (let f = 1; f < 180; f++) assert(Math.abs(sp[f] - sp[f - 1]) <= 0.3 + 1e-9, `speech spans, frame ${f}`);
    assertEquals(sp[179], 0, 'still at the end');
});

Deno.test('walking: the step nod alone (no talk motion on top)', () => {
    const w = people.find((p) => p.name === 'mira')!;
    const parts = { [w.m.types[0].id]: w.id };
    const lip = visemesFromRhubarb(rhubarb(), 30);
    for (let f = 0; f < 90; f++) {
        const a = rigFrameState(w.m, { parts, frame: f, action: 'walk', actionFrame: f, lipSync: lip, blink: false, sway: 0 }).angles.head || 0;
        const b = rigFrameState(w.m, { parts, frame: f, action: 'walk', actionFrame: f, blink: false, sway: 0 }).angles.head || 0;
        assertEquals(a, b, `frame ${f}`);
    }
});
