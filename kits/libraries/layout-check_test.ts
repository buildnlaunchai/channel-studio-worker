// Hub batch 3, phase 4: the layout rules (pipeline/motion/src/layout.ts) and the layout gate (layout-check.ts). Run:
//   deno test --no-check --allow-read --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/layout-check_test.ts
// (tools/tests/test_visual_gates.py runs it when deno is installed.)
import { assert, assertEquals } from 'https://deno.land/std@0.224.0/assert/mod.ts';
import { ENDING_BLACK_S, coverGap, doorAt, endBlackAt, endingFrames, facadeSign, fitText, followCenter, followKeys, signProblems, visibleRect } from '../../pipeline/motion/src/layout.ts';
import { checkLayout, type Layout, type Shot } from './layout-check.ts';

Deno.test('text always fits its box: wrapped on words, shrunk only as needed, padded; a text that cannot fit is caught', () => {
    const t = 'DEPARTMENT OF IMPOSSIBLE THINGS — CASE 7: THE LOST HOUR';
    const f = fitText(t, { w: 520, h: 200 }, { font: 'mono', max: 64, min: 16 });
    assert(f.fits && f.lines.length > 1, 'it wraps');
    for (const l of f.lines) assert(l.length * 0.6 * f.size <= f.inner.w + 1e-6, `"${l}" fits the width`);
    assert(f.lines.length * f.size * 1.18 <= f.inner.h + 1e-6, 'and the height');
    assert(f.inner.x >= 0.08 * 200 - 1e-9, 'never touching the edge');
    assertEquals(fitText('OK', { w: 400, h: 200 }, { max: 64 }).size, 64);            // short text keeps its size
    const no = fitText('SUPERCALIFRAGILISTICEXPIALIDOCIOUS', { w: 120, h: 40 }, { font: 'mono', min: 14 });
    assert(!no.fits && no.overflow > 0, 'a word that cannot fit fails with how far it runs out');
});

Deno.test('a name sign sits above the entrance on the facade, never at or under the ground', () => {
    const facade = { x: 400, y: 120, w: 900, h: 760 }, entrance = { x: 760, y: 560, w: 180, h: 320 }, ground = 880;
    const s = facadeSign(facade, entrance);
    assertEquals(signProblems(s, entrance, ground, facade), []);
    assert(s.y + s.h < entrance.y && s.x + s.w / 2 === entrance.x + entrance.w / 2);
    const low = { x: 760, y: 850, w: 300, h: 60 };                                    // the QC's sign at street level
    assert(signProblems(low, entrance, ground, facade).length >= 2);
});

Deno.test('a door starts shut and opens on the action; the ending holds at least 2 s of black', () => {
    assertEquals(doorAt(44, 45).open, 0);
    assert(doorAt(50, 45).open > 0.3 && doorAt(70, 45).open === 1);
    assertEquals(doorAt(90, 45, { closeAt: 80 }).open < 1, true);
    const fps = 30, total = 300;
    let black = 0;
    for (let f = total - 1; f >= 0 && endBlackAt(f, total, fps) === 1; f--) black++;
    assert(black >= ENDING_BLACK_S * fps && ENDING_BLACK_S >= 2, `${black} black frames at the end`);
    assert(endBlackAt(total - 2 * fps - 5, total, fps) > 0 && endBlackAt(total - 2 * fps - 5, total, fps) < 1, 'a fade into it, not a cut');
    assert(endingFrames(fps) >= 2 * fps);
});

Deno.test('a code-drawn set: the camera follows a walker inside the set, and the cover check finds an edge', () => {
    const xAt = (f: number) => 300 + f * 9;                     // walks right across a 3600 px street
    const keys = followKeys(xAt, 0, 300, { w: 1920, h: 1080, stageW: 3600 });
    for (const k of keys) assert(k.x >= 960 && k.x <= 3600 - 960, 'never past the set');
    assert(keys[keys.length - 1].x > keys[0].x + 1000, 'it tracks');
    assert(Math.abs(followCenter(xAt, 150, { w: 1920, stageW: 3600 }) - xAt(150)) < 0.35 * 1920, 'the walker stays in frame');
    // a skyline at depth 0.3 drawn only 2200 px wide shows its edge once the camera has gone far right
    const need = visibleRect({ x: 2640, y: 540, zoom: 1 }, 0.3, 1920, 1080);
    assert(coverGap({ x: 0, y: 0, w: 2200, h: 1080 }, need) > 0);
    assertEquals(coverGap({ x: -300, y: -100, w: 3000, h: 1300 }, need), 0);
});

const MIRA = { key: 'mira', library: 'caparison-rigs', parts: { character: 'mira-hale', view: 'three-quarter' }, stageWidth: 1920, floorY: 960, height: 760 };
const shot = (extra: Partial<Shot>): Shot => ({ id: 'S1', from: 0, to: 30, ...extra });
const L = (shots: Shot[]): Layout => ({ width: 1920, height: 1080, fps: 30, shots });
const gates = (l: Layout) => checkLayout(l).problems.map((p) => p.gate);

Deno.test('the layout gate: a well-framed shot passes', () => {
    const r = checkLayout(L([shot({
        actors: [{ ...MIRA, moves: [{ at: 0, do: 'place', x: 0.45 }] }],
        texts: [{ id: 'folder', text: 'CASE 7: THE LOST HOUR', box: [1200, 300, 520, 160], font: 'mono', upper: true }],
        props: [{ key: 'wall_clock', box: [1500, 120, 160, 160], design: 'WallClock' }],
    })]));
    assertEquals(r.problems, []);
    assert(r.checked.actor_frames > 0 && r.checked.texts === 1);
});

Deno.test('the layout gate: a character cut by the edge, a cropped head, a clock behind the head', () => {
    assert(gates(L([shot({ actors: [{ ...MIRA, moves: [{ at: 0, do: 'place', x: 0.01 }] }] })])).includes('framing_cut'));
    assert(gates(L([shot({ actors: [{ ...MIRA, height: 1300, floorY: 1205, crop: 'close_up', moves: [{ at: 0, do: 'place', x: 0.5 }] }] })])).includes('framing_head'));
    // where Mira's head is, then a clock right there
    const r0 = checkLayout(L([shot({ actors: [{ ...MIRA, moves: [{ at: 0, do: 'place', x: 0.5 }] }] })]));
    assertEquals(r0.problems, []);
    const clock: Shot['props'] = [{ key: 'wall_clock', box: [900, 190, 140, 140] }];
    assert(gates(L([shot({ actors: [{ ...MIRA, moves: [{ at: 0, do: 'place', x: 0.5 }] }], props: clock })])).includes('framing_behind_head'));
    // walking in from off the stage is not "cut by the edge"
    const enter = checkLayout(L([shot({ to: 40, actors: [{ ...MIRA, moves: [{ at: 0, do: 'enter', from: 'left', x: 0.4 }] }] })]));
    assertEquals(enter.problems.filter((p) => p.gate === 'framing_cut'), []);
});

Deno.test('the layout gate: text overflow, a sign on the ground, a door already open, a prop drawn two ways, a background edge', () => {
    const g = gates(L([
        shot({ id: 'S1', texts: [{ id: 'sign', text: 'DEPARTMENT OF IMPOSSIBLE THINGS', box: [10, 10, 140, 30], font: 'mono', min: 20 }],
            signs: [{ id: 'archive', box: [760, 850, 300, 60], entrance: [760, 560, 180, 320], ground: 880 }],
            doors: [{ id: 'office', at: 0, cue: 40 }], props: [{ key: 'pocket_watch', box: [0, 0, 10, 10], design: 'PocketWatch' }] }),
        shot({ id: 'S2', props: [{ key: 'pocket_watch', box: [0, 0, 10, 10], design: 'GoldWatch2' }],
            camera: { keys: [{ at: 0, x: 960, y: 540 }, { at: 30, x: 2600, y: 540 }] }, layers: [{ id: 'skyline', depth: 0.3, box: [0, 0, 2000, 1080] }] }),
    ]));
    for (const want of ['text_fits', 'sign_place', 'door_on_action', 'prop_continuity', 'background_cover']) assert(g.includes(want), `${want} in ${g}`);
});
