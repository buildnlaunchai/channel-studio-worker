// Look figures drawn by rig-core (look-figure.ts). Run:
//   deno test --no-check --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/look-figure_test.ts
// (tools/tests/test_look_figure_draw.py runs it when deno is installed.)
// Every figure of seeds/figures.json in every pose renders, talks (the mouth
// changes inside speech spans only), blinks, keeps one look across poses,
// walks with rig-core's planner, and a bad spec is refused with a reason.
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { assert, assertEquals, assertNotEquals, assertThrows } from 'https://deno.land/std@0.224.0/assert/mod.ts';
import { RigFigure, actorAt, characterActions, figureBox, planMoves, type Speech } from './rig-core.tsx';
import { FIGURE_POSES, FIGURE_VIEW, FigureError, figureHead, figureManifest, figureParts, figurePoses, type FigureSpec } from './look-figure.ts';
import data from './seeds/figures.json' with { type: 'json' };

const FIGS = (data as { figures: FigureSpec[] }).figures;
const draw = (s: FigureSpec, pose: string, frame = 0, extra: Record<string, unknown> = {}) =>
    renderToStaticMarkup(React.createElement(RigFigure, { manifest: figureManifest(s), frame, uid: 't', parts: figureParts(s, pose), height: 600, ...extra }));

Deno.test('every figure renders in every pose, with no NaN and its own colours', () => {
    assert(FIGS.length >= 7);
    for (const s of FIGS) {
        const poses = figurePoses(s);
        assertEquals(poses.includes('cross_arms'), !s.prop, `${s.key}: cross_arms only with free hands`);
        for (const p of poses) {
            const svg = draw(s, p);
            assert(svg.startsWith('<svg'), `${s.key} ${p}`);
            assert(!/NaN|undefined|Infinity/.test(svg), `${s.key} ${p}: a bad number`);
            for (const c of [s.skin, s.top.color, s.hair.style === 'bald' ? null : s.hair.color].filter(Boolean)) {
                assert(svg.toUpperCase().includes(String(c).toUpperCase()), `${s.key} ${p}: ${c} missing`);
            }
        }
    }
});

Deno.test('one look across poses: only the body part changes', () => {
    const s = FIGS[0];
    const m = figureManifest(s);
    assert(figureManifest(s) === m, 'cached: the same spec, the same manifest');
    assertEquals(figureManifest(JSON.parse(JSON.stringify(s))), m, 'and equal for an equal spec (read again from characters.json)');
    assertEquals(Object.keys(m.parts.body), figurePoses(s));
    for (const t of m.types) assertEquals(t.poseable, t.id === 'body', t.id);
    assertEquals(Object.keys(m.parts.head), ['head'], 'one head, hair, face and hat for every pose');
    assertEquals(new Set(Object.values(m.parts.body).map((p) => p.outfit)).size, 1, 'one outfit');
    assertNotEquals(draw(s, 'stand'), draw(s, 'wave'));
});

Deno.test('the mouth moves only while speaking; the eyes blink', () => {
    const s = FIGS[1];
    const speech: Speech = [[10, 40]];
    const quiet = draw(s, 'stand', 5, { speech, blink: false, sway: 0 });
    const frames = Array.from({ length: 28 }, (_, i) => draw(s, 'stand', 11 + i, { speech, blink: false, sway: 0 }));
    assert(new Set(frames).size >= 3, 'at least three mouth shapes while talking');
    assertEquals(draw(s, 'stand', 50, { speech, blink: false, sway: 0 }), quiet, 'after speech: the closed mouth again');
    const open = Array.from({ length: 400 }, (_, f) => draw(s, 'stand', f, { sway: 0 }));
    assert(new Set(open).size > 1, 'blinks over 400 frames');
    const m = figureManifest(s);
    assertEquals(m.face?.talk.groups.default, ['say_a', 'say_e', 'say_o', 'own']);
    assert(m.parts.face.calm.blink_ok && !m.parts.face.eyes_closed.blink_ok);
});

Deno.test('actions, a silhouette, and moving on a stage', () => {
    for (const s of FIGS) {
        const m = figureManifest(s);
        const acts = Object.keys(characterActions(m, figureParts(s), { body: figurePoses(s) })).sort();
        assertEquals(acts, [...(s.actions || [])].sort(), s.key);
    }
    const s = FIGS.find((f) => !f.prop)!;
    const sil = draw(s, 'stand', 0, { silhouette: '#2B2B33' });
    const fills = new Set((sil.match(/(fill|stroke)="(#[0-9A-Fa-f]{6})"/g) || []).map((x) => x.split('"')[1].toUpperCase()));
    assertEquals([...fills], ['#2B2B33'], 'a silhouette is one colour');
    const m = figureManifest(s);
    const plan = planMoves([{ at: 0, do: 'enter', from: 'left', x: 0.5 }, { at: 0, do: 'action', action: 'cross_arms' }, { at: 0, do: 'exit', to: 'right' }],
        { manifest: m, parts: figureParts(s), fps: 30, stageWidth: 1920, height: 600, poses: { body: figurePoses(s) } });
    assertEquals(plan.segs.map((x) => x.kind), ['gait', 'action', 'turn', 'gait'].filter((k) => k !== 'turn' || plan.segs.some((x) => x.kind === 'turn')));
    const mid = actorAt(plan, 10, 600);
    assert(mid.visible && mid.gait === 'walk');
    const act = plan.segs.find((x) => x.kind === 'action')!;
    assertEquals(actorAt(plan, act.start + 2, 600).pose, { body: 'cross_arms' });
    assert(!actorAt(plan, plan.segs[plan.segs.length - 1].end + 1, 600).visible, 'gone after the exit');
    assertThrows(() => planMoves([{ at: 0, do: 'action', action: 'dance' }], { manifest: m, parts: figureParts(s), fps: 30, stageWidth: 1920, height: 600 }));
    const box = figureBox(m, figureParts(s), 1070);
    assertEquals(box.groundOffset, 1050);
    assertEquals(FIGURE_VIEW[3], 1070);
});

Deno.test('the head for close-ups; children are shorter with a bigger head', () => {
    const adult = FIGS.find((f) => f.age === 'adult')!, child = FIGS.find((f) => f.age === 'child')!;
    const a = figureHead(adult), c = figureHead(child);
    assert(a.y > 0.1 && a.y < 0.3 && Math.abs(a.x - 0.5) < 1e-9);
    assert(c.y > a.y + 0.2, 'a child stands lower in the same box');
    assert(c.r / (1 - c.y) > a.r / (1 - a.y), 'and its head is bigger for its height');
});

Deno.test('a bad spec is refused with what to fix; an unknown pose too', () => {
    const s = FIGS[0];
    assertThrows(() => figureManifest({ ...s, skin: 'tan' }), FigureError, 'skin: #RRGGBB');
    assertThrows(() => figureManifest({ ...s, schema: 'x' }), FigureError, 'schema');
    assertThrows(() => figureParts(s, 'dance'), FigureError, 'no pose "dance"');
    assertEquals([...FIGURE_POSES], ['stand', 'explain', 'point', 'wave', 'think', 'cross_arms']);
});
