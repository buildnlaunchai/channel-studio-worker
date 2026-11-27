// Hub batch 3, phase 3: holding things (rig-core holdPose / the `hold` move). Run:
//   deno test --no-check --allow-read --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/hold_test.ts
// (tools/tests/test_hold.py runs it when deno is installed.)
// From the QC of DIT "The Case of the Lost Hour" V1: Gus carried a box while walking, but his arms hung and swung and
// the box floated in front of his belly. Now a carried prop sits between the hands and moves with them, the arms do not
// swing, the legs walk exactly as before (planted feet), and the other holds (one hand, take out, put down, the phone)
// move the hands to the object for any rig.
import { assert, assertEquals, assertThrows } from 'https://deno.land/std@0.224.0/assert/mod.ts';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import {
    PUT_RELEASE, RigActor, actorAt, holdForFigure, movesFromPlan, nativeFacing, planMoves, rigFrameState, rigPose, withinReach,
    type CutoutRig, type HeldProp, type Move, type RigManifest,
} from './rig-core.tsx';
import mira from './caparison-rigs/parts.json' with { type: 'json' };
import gus from './testdata/gus.parts.json' with { type: 'json' };
import rico from './testdata/rico.parts.json' with { type: 'json' };

const M = (x: unknown) => x as unknown as RigManifest;
const PEOPLE: Record<string, RigManifest> = { mira: M(mira), gus: M(gus), rico: M(rico) };
const rigOfM = (m: RigManifest): CutoutRig => (Object.values(m.parts[m.types[0].id])[0] as { rig: CutoutRig }).rig;
const partsOf = (m: RigManifest) => ({ [m.types[0].id]: Object.keys(m.parts[m.types[0].id])[0] });
const H = 900;
const SIZE: Record<string, [number, number]> = { box: [0.3, 0.2], watch: [0.05, 0.065], envelope: [0.13, 0.085], phone: [0.035, 0.07], cup: [0.06, 0.07] };
const propSize = (p: string) => SIZE[p] || null;
const PROPS: Record<string, HeldProp> = Object.fromEntries(Object.entries(SIZE).map(([k, s]) => [k, { node: React.createElement('i', { 'data-p': k }), size: s }]));

/** The frame's state, its placed bones and the px per rig unit. */
const frameOf = (m: RigManifest, moves: Move[], f: number, withHold = true) => {
    const parts = partsOf(m);
    const plan = planMoves(moves, { manifest: m, parts, fps: 30, stageWidth: 1920, height: H });
    const a = actorAt(plan, f, H);
    const hold = withHold ? holdForFigure(m, parts, a, plan, H, nativeFacing(m)) : null;
    const st0 = rigFrameState(m, { parts, frame: f, view: a.view, gaitPose: a.gaitPose, hold, propSize, sway: 0,
        action: a.gait ? (m.roles || {})[a.gait] : a.action || undefined, actionFrame: a.gait || a.action ? a.actionFrame : undefined,
        actionEnd: a.gait || a.action ? a.actionLen : undefined });
    const st = { ...st0, held: st0.held || [] };
    const rig = rigOfM(m);
    const placed = rigPose(rig, st.view, { angles: st.angles, states: st.states, mirror: st.mirror, grow: st.grow, offset: [0, rig.views[st.view].shift + st.dy] });
    const fam = m.families[Object.keys(m.families)[0]];
    const center = (b: string): [number, number] => {
        const pb = placed[b], pd = rig.pieces[pb.piece], x = pb.image;
        return [x[0] * pd.size[0] / 2 + x[2] * pd.size[1] / 2 + x[4], x[1] * pd.size[0] / 2 + x[3] * pd.size[1] / 2 + x[5]];
    };
    return { a, st, placed, center, k: H / fam.view[3], plan };
};
const dist = (p: [number, number], q: [number, number]) => Math.hypot(p[0] - q[0], p[1] - q[1]);

const CARRY_WALK: Move[] = [{ at: 0, do: 'place', x: 0.15, face: 'right' }, { at: 0, do: 'hold', hold: 'carry', prop: 'box' }, { at: 0, do: 'walk_to', x: 0.85 }];
const WALK: Move[] = [{ at: 0, do: 'place', x: 0.15, face: 'right' }, { at: 0, do: 'walk_to', x: 0.85 }];

Deno.test('carry while walking: the box stays between the hands within 3 px, the hands stay on it, the arms do not swing', () => {
    for (const [name, m] of Object.entries(PEOPLE)) {
        const plan = planMoves(CARRY_WALK, { manifest: m, parts: partsOf(m), fps: 30, stageWidth: 1920, height: H });
        const walk = plan.segs.find((s) => s.kind === 'gait')!;
        const ua: number[] = [], free: number[] = [], gaps: number[] = [];
        for (let f = 14; f < walk.end - 10; f += 2) {
            const { st, center, k } = frameOf(m, CARRY_WALK, f);
            const box = st.held.find((p) => p.prop === 'box');
            assert(box, `${name} f${f}: the box is held`);
            const mid: [number, number] = [(center('hand_r')[0] + center('hand_l')[0]) / 2, (center('hand_r')[1] + center('hand_l')[1]) / 2];
            assert(dist(box.at, mid) * k < 3, `${name} f${f}: the box is ${(dist(box.at, mid) * k).toFixed(1)} px off the hands`);
            gaps.push(dist(center('hand_r'), center('hand_l')) * k);
            // the hand against its shoulder (what the eye sees as an arm swing), carrying and walking free
            const rel = (c: ReturnType<typeof frameOf>) => (c.center('hand_r')[0] - c.placed.upper_arm_r.frame[4]) * c.k;
            ua.push(rel(frameOf(m, CARRY_WALK, f)));
            free.push(rel(frameOf(m, WALK, f, false)));
            assertEquals(box.under.length > 0, true, `${name}: the box is drawn under the hands in front of the body`);
        }
        const range = (xs: number[]) => Math.max(...xs) - Math.min(...xs);
        assert(range(gaps) < 6, `${name}: the hands keep the box's width (${range(gaps).toFixed(1)} px of change)`);
        assert(range(ua) < 0.25 * range(free), `${name}: no arm swing while carrying (the hand moves ${range(ua).toFixed(1)} px against the shoulder vs ${range(free).toFixed(1)} px walking free)`);
    }
});

Deno.test('carry: the legs, the feet and the walk are exactly the walk without the box', () => {
    for (const [name, m] of Object.entries(PEOPLE)) {
        for (const f of [20, 31, 47, 60]) {
            const a = frameOf(m, CARRY_WALK, f), b = frameOf(m, WALK, f, false);
            assertEquals(a.a.x, b.a.x, `${name} f${f}: the same place on the stage`);
            assertEquals(a.st.dy, b.st.dy);
            for (const bone of ['thigh_r', 'thigh_l', 'shin_r', 'shin_l', 'pelvis']) {
                assertEquals(a.st.angles[bone] || 0, b.st.angles[bone] || 0, `${name} f${f} ${bone}`);
            }
        }
    }
});

Deno.test('carry facing the camera: both hands on the sides of the box, the elbows never flip', () => {
    const moves: Move[] = [{ at: 0, do: 'place', x: 0.5 }, { at: 0, do: 'face', dir: 'front' }, { at: 0, do: 'hold', hold: 'carry', prop: 'box' }];
    for (const [name, m] of Object.entries(PEOPLE)) {
        let last: number | null = null;
        for (let f = 6; f < 60; f++) {
            const { st, center, k } = frameOf(m, moves, f);
            const ua = st.angles.upper_arm_r || 0;
            if (last !== null) assert(Math.abs(ua - last) < 12, `${name} f${f}: the upper arm jumps ${(ua - last).toFixed(1)}°`);
            last = ua;
            if (f > 24) {
                const box = st.held[0];
                const w = SIZE.box[0] * H;
                const gap = dist(center('hand_r'), center('hand_l')) * k;
                assert(Math.abs(gap - w * 0.92) < 0.25 * w, `${name}: the hands ${gap.toFixed(0)} px apart for a ${w.toFixed(0)} px box`);
                assertEquals(box.under.sort(), ['hand_l', 'hand_r']);
            }
        }
    }
});

Deno.test('take out of the envelope, then put it on the table: the hand moves it, it never pops, it stays where it was put', () => {
    const m = PEOPLE.mira;
    const moves: Move[] = [{ at: 0, do: 'place', x: 0.42, face: 'right' }, { at: 0, do: 'hold', hold: 'hold', prop: 'envelope', hand: 'left' },
        { at: 15, do: 'hold', hold: 'take_out', prop: 'watch', hand: 'right', from: 'other_hand', other: 'envelope' },
        { at: 60, do: 'hold', hold: 'put_down', prop: 'watch', hand: 'right', surface: 0.5, x: 0.45 }];
    let lastOp = 0;
    for (let f = 15; f < 60; f++) {
        const { st } = frameOf(m, moves, f);
        const w = st.held.find((p) => p.prop === 'watch');
        const op = w ? w.opacity : 0;
        assert(op - lastOp < 0.4, `f${f}: the watch appears too fast (${lastOp.toFixed(2)} -> ${op.toFixed(2)})`);
        lastOp = op;
        assert(st.held.some((p) => p.prop === 'envelope' && p.opacity > 0.99), `f${f}: the envelope stays in the other hand`);
    }
    assert(lastOp > 0.99, 'the watch is out');
    const plan = frameOf(m, moves, 0).plan;
    const put = plan.segs.find((s) => s.kind === 'hold' && s.hold === 'put_down')! as { start: number; len: number };
    const rel = put.start + Math.ceil(PUT_RELEASE * put.len) - 1;
    const before = frameOf(m, moves, rel - 1).st.held.find((p) => p.prop === 'watch')!;
    const at = frameOf(m, moves, rel).st.held.find((p) => p.prop === 'watch')!;
    assert(at.released && !before.released);
    const fam = m.families[Object.keys(m.families)[0]];
    assert(Math.abs(at.at[1] - (fam.ground - 0.5 * fam.view[3])) < 1e-6, 'it rests on the surface, not in mid-air');
    assert(dist(before.at, at.at) * (H / fam.view[3]) < 4, 'no jump when the hand lets go');
    // the actor draws it on the stage from then on, at the same place while the hand goes back
    const html = (f: number) => renderToStaticMarkup(React.createElement(RigActor, {
        manifest: m, frame: f, uid: 't', parts: partsOf(m), moves, stageWidth: 1920, floorY: 1000, height: H, heldProps: PROPS, assetUrl: (x: string) => x,
    }));
    const spot = (s: string) => /data-put-down="watch" style="[^"]*left:([\d.]+)px;top:([\d.]+)px/.exec(s)?.slice(1).map(Number);
    assertEquals(spot(html(rel - 1)), undefined);
    const s1 = spot(html(rel)), s2 = spot(html(rel + 25));
    assert(s1 && s2 && Math.abs(s1[0] - s2[0]) < 0.01 && Math.abs(s1[1] - s2[1]) < 0.01, `the watch stays put (${s1} / ${s2})`);
});

Deno.test('phone: at the ear while talking; dialling with the other hand on it', () => {
    const m = PEOPLE.mira;
    const ear: Move[] = [{ at: 0, do: 'place', x: 0.5 }, { at: 0, do: 'face', dir: 'front' }, { at: 0, do: 'hold', hold: 'phone_ear', prop: 'phone' }];
    const { st, placed, center, k } = frameOf(m, ear, 40);
    const rig = rigOfM(m);
    const head = placed.head, pd = rig.pieces[head.piece];
    const xs = [0, pd.size[0]].map((x) => head.image[0] * x + head.image[4]);
    const ph = st.held[0];
    assert(ph.at[1] > head.image[5] && Math.min(...xs.map((x) => Math.abs(ph.at[0] - x))) * k < 40, 'the phone is at the side of the head');
    const dial: Move[] = [{ at: 0, do: 'place', x: 0.5 }, { at: 0, do: 'face', dir: 'front' }, { at: 0, do: 'hold', hold: 'phone_dial', prop: 'phone', hand: 'right' }];
    const d = frameOf(m, dial, 40);
    assert(dist(d.center('hand_l'), d.st.held[0].at) * d.k < 0.12 * H, 'the other hand is on the phone');
    void center;
});

Deno.test('a hold changes over frames; a prop never appears or vanishes in one frame', () => {
    const m = PEOPLE.gus;
    const moves: Move[] = [{ at: 0, do: 'place', x: 0.5, face: 'right' }, { at: 0, do: 'hold', hold: 'hold', prop: 'cup' },
        { at: 30, do: 'hold', hold: 'none' }];
    let last = frameOf(m, moves, 0).center('hand_r');
    for (let f = 1; f < 60; f++) {
        const c = frameOf(m, moves, f);
        const h = c.center('hand_r');
        assert(dist(h, last) * c.k < 40, `f${f}: the hand jumps ${(dist(h, last) * c.k).toFixed(0)} px`);
        last = h;
    }
    const ops = [30, 36, 42, 50].map((f) => (frameOf(m, moves, f).st.held[0] || { opacity: 0 }).opacity);
    assert(ops[0] > 0.9 && ops[3] < 0.05 && ops.every((o, i) => i === 0 || o <= ops[i - 1] + 1e-9), `the cup goes into the pocket (${ops})`);
});

Deno.test('the plan: hold moves from seconds, and their checks', () => {
    const mv = movesFromPlan([{ at_s: 1, do: 'hold', hold: 'put_down', prop: 'watch', surface: 0.45, x: 0.6, for_s: 1 }], 30);
    assertEquals(mv[0], { at: 30, do: 'hold', hold: 'put_down', prop: 'watch', hand: undefined, surface: 0.45, other: undefined, x: 0.6, from: undefined, frames: 30 });
    const ctx = { manifest: PEOPLE.mira, parts: partsOf(PEOPLE.mira), fps: 30, stageWidth: 1920, height: H };
    assertThrows(() => planMoves([{ at: 0, do: 'hold', hold: 'carry' }], ctx), Error, 'needs the prop');
    assertThrows(() => planMoves([{ at: 0, do: 'hold', hold: 'put_down', prop: 'watch' }], ctx), Error, 'surface');
    assertThrows(() => planMoves([{ at: 0, do: 'hold', hold: 'juggle' as never, prop: 'x' }], ctx), Error, 'not a hold');
    // a hold takes no time of its own: the walk after it starts at once; a put down makes the next move wait
    const p = planMoves([{ at: 0, do: 'place', x: 0.2 }, { at: 0, do: 'hold', hold: 'carry', prop: 'box' }, { at: 0, do: 'walk_to', x: 0.8 }], ctx);
    assertEquals(p.segs.find((s) => s.kind === 'gait')!.start, 0);
    assertEquals(withinReach([0, 0], [10, 0], 5), [4.85, 0]);
});
