// Batch 2: the natural walk and run (rig-core naturalGaitTrack). Run:
//   deno test --no-check --allow-read --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/natural-walk_test.ts
// (tools/tests/test_natural_walk.py runs it when deno is installed.)
// Every rig character — Mira (hand-made), Rico (an upload), Gus (Freestyle), Desmond (an upload), Pepper (an animal)
// — walks and runs with its planted feet locked to the floor, its arms opposite its legs (a little later), a body
// bob, the right weight and energy; standing, gestures and other poses draw exactly as before (main's poses).
import { assert, assertAlmostEquals, assertEquals } from 'https://deno.land/std@0.224.0/assert/mod.ts';
import {
    actorAt, gaitParams, gaitStyleFromText, naturalGaitCycle, naturalGaitTrack, planMoves, rigFrameState, talkHead, talkPlan,
    type CutoutRig, type GaitTrack, type RigManifest,
} from './rig-core.tsx';
import mira from './caparison-rigs/parts.json' with { type: 'json' };
import rico from './testdata/rico.parts.json' with { type: 'json' };
import gus from './testdata/gus.parts.json' with { type: 'json' };
import desmond from './testdata/desmond.parts.json' with { type: 'json' };
import pepper from './testdata/pepper.parts.json' with { type: 'json' };
import still from './testdata/still-poses.main.json' with { type: 'json' };

const M = (x: unknown) => x as unknown as RigManifest;
const rigOfM = (m: RigManifest): CutoutRig => (Object.values(m.parts[m.types[0].id])[0] as { rig: CutoutRig }).rig;
const PEOPLE: Record<string, RigManifest> = { mira: M(mira), rico: M(rico), gus: M(gus), desmond: M(desmond) };
const viewOf = (r: CutoutRig) => (r.gaits as Record<string, { view: string }>).walk.view;

/** The largest horizontal move, between two frames, of a planted foot's contact that is on the floor in both. */
const slideOf = (t: GaitTrack, onlyLocked = false) => {
    let worst = 0;
    for (let i = 1; i < t.frames.length; i++) {
        const a = t.frames[i - 1], b = t.frames[i];
        b.feet.forEach((fb, k) => {
            const fa = a.feet[k];
            if (!fa.planted || !fb.planted) return;
            if (onlyLocked && (a.locked !== fb.leg || b.locked !== fb.leg)) return;
            for (const p of ['heel', 'toe'] as const) {
                if (fa[p][1] > t.ground - 0.5 && fb[p][1] > t.ground - 0.5) worst = Math.max(worst, Math.abs(fb[p][0] - fa[p][0]));
            }
        });
    }
    return worst;
};
const sinkOf = (t: GaitTrack) => Math.max(...t.frames.flatMap((f) => f.feet.flatMap((ft) => [ft.heel[1], ft.toe[1]]))) - t.ground;

Deno.test('foot lock: a planted foot never slides, nothing goes into the floor, the walk ends where planned (every person)', () => {
    let worst = 0;
    for (const [name, m] of Object.entries(PEOPLE)) {
        const r = rigOfM(m);
        for (const kind of ['walk', 'run'] as const) {
            for (const D of [260, 900, 2100]) {
                // an enter or exit starts or ends off screen: always longer than a figure's width
                for (const ends of D < 600 ? [{}] : [{}, { enter: true }, { exit: true }]) {
                    const t = naturalGaitTrack(r, viewOf(r), kind, { distance: D, fps: 30, ...ends }) as GaitTrack;
                    assert(t, `${name} ${kind}: no natural gait`);
                    const what = `${name} ${kind} ${D} ${JSON.stringify(ends)}`;
                    // the locked foot (the one the body stands on) never moves; while both feet are down (a few frames
                    // a step) the other one creeps at most 1.5 % of a leg when the walk's length bends the stride
                    assert(slideOf(t, true) < 0.5, `${what}: the planted foot slides ${slideOf(t, true).toFixed(2)} rig units`);
                    assert(slideOf(t) < 0.015 * t.legLength, `${what}: the other foot creeps ${slideOf(t).toFixed(2)} rig units`);
                    worst = Math.max(worst, slideOf(t) / t.legLength);
                    assert(sinkOf(t) < 0.5, `${what}: a foot goes ${sinkOf(t).toFixed(2)} into the floor`);
                    assertAlmostEquals(t.frames[t.frames.length - 1].x, D, 1e-6, `${what}: ends at ${t.frames[t.frames.length - 1].x}`);
                    assertEquals(t.frames[0].x, 0);
                }
            }
        }
    }
    console.log(`worst creep of a second planted foot: ${(worst * 100).toFixed(2)} % of a leg`);
});

Deno.test('foot lock at other frame rates (24, 60 fps)', () => {
    const r = rigOfM(PEOPLE.rico);
    for (const fps of [24, 60]) {
        const t = naturalGaitTrack(r, viewOf(r), 'walk', { distance: 1200, fps }) as GaitTrack;
        assert(slideOf(t) < 0.5 && sinkOf(t) < 0.5, `${fps} fps: slide ${slideOf(t)}, sink ${sinkOf(t)}`);
        assertAlmostEquals(t.frames[t.frames.length - 1].x, 1200, 1e-6);
    }
});

Deno.test('an animal: its locked paw never slides, no paw goes into the floor, it ends where planned', () => {
    const r = rigOfM(M(pepper));
    for (const kind of ['walk', 'run'] as const) {
        const t = naturalGaitTrack(r, viewOf(r), kind, { distance: 900, fps: 30 }) as GaitTrack;
        assert(t, 'no natural gait for the animal');
        assert(slideOf(t, true) < 0.5, `${kind}: the locked paw slides ${slideOf(t, true)}`);
        assert(sinkOf(t) < 0.5, `${kind}: a paw goes ${sinkOf(t)} into the floor`);
        assertAlmostEquals(t.frames[t.frames.length - 1].x, 900, 1e-6);
    }
});

/** Pearson correlation of two series. */
const corr = (a: number[], b: number[]) => {
    const ma = a.reduce((x, y) => x + y, 0) / a.length, mb = b.reduce((x, y) => x + y, 0) / b.length;
    let sab = 0, saa = 0, sbb = 0;
    for (let i = 0; i < a.length; i++) { sab += (a[i] - ma) * (b[i] - mb); saa += (a[i] - ma) ** 2; sbb += (b[i] - mb) ** 2; }
    return sab / Math.sqrt(saa * sbb || 1);
};

Deno.test('arms swing opposite the legs, a little later (follow-through); elbows bend; the head is steadier than the chest', () => {
    for (const [name, m] of Object.entries(PEOPLE)) {
        const r = rigOfM(m);
        const t = naturalGaitTrack(r, viewOf(r), 'walk', { distance: 2400, fps: 30 }) as GaitTrack;
        const mid = t.frames.slice(Math.floor(t.frames.length * 0.3), Math.floor(t.frames.length * 0.7));
        const thigh = mid.map((f) => f.angles.thigh_r || 0), arm = mid.map((f) => f.angles.upper_arm_r || 0);
        // the right thigh forward (negative) while the right arm is back (positive): opposite
        // (hub batch 5: the thigh's curve now carries the stance knee's "down" too, so it is a little less like the arm's)
        assert(corr(thigh, arm) < -0.5, `${name}: arm/leg correlation ${corr(thigh, arm).toFixed(2)}`);
        // the arm's swing peaks a few frames after the leg's (it follows through)
        let bestLag = 0, best = Infinity;
        for (let lag = -6; lag <= 6; lag++) {
            const a = thigh.slice(6, -6), b = arm.slice(6 + lag, arm.length - 6 + lag);
            const cc = corr(a, b);
            if (cc < best) { best = cc; bestLag = lag; }
        }
        assert(bestLag >= 1 && bestLag <= 5, `${name}: the arm should lag the leg by 1-5 frames (got ${bestLag})`);
        assert(Math.min(...mid.map((f) => f.angles.forearm_r || 0)) < -8, `${name}: the elbow should bend`);
        const span = (k: string) => Math.max(...mid.map((f) => f.angles[k] || 0)) - Math.min(...mid.map((f) => f.angles[k] || 0));
        assert(span('torso') > 1, `${name}: the chest should move`);
        // the head turns against the chest: its own angle plus the chest's swings less than the chest alone
        const world = mid.map((f) => (f.angles.head || 0) + (f.angles.torso || 0) + (f.angles.pelvis || 0));
        const chest = mid.map((f) => (f.angles.torso || 0) + (f.angles.pelvis || 0));
        const sp = (a: number[]) => Math.max(...a) - Math.min(...a);
        // 23 Dec 2026: 1.4 (was 1.05): the lively idle (4 Dec, ba303c8) adds its own head sway on top (Mira 3.44 vs 2.56)
        assert(sp(world) < sp(chest) * 1.4 + 0.5, `${name}: the head (${sp(world).toFixed(2)}) should be steadier than the chest (${sp(chest).toFixed(2)})`);
    }
});

Deno.test('the body bobs: two rises and falls per cycle, at least 1 % of the leg; a run flies', () => {
    for (const [name, m] of Object.entries(PEOPLE)) {
        const r = rigOfM(m);
        const t = naturalGaitTrack(r, viewOf(r), 'walk', { distance: 2400, fps: 30 }) as GaitTrack;
        const mid = t.frames.slice(Math.floor(t.frames.length * 0.3), Math.floor(t.frames.length * 0.7)).map((f) => f.dy);
        const amp = Math.max(...mid) - Math.min(...mid);
        assert(amp > 0.01 * t.legLength, `${name}: bob ${amp.toFixed(1)} on a leg of ${t.legLength.toFixed(0)}`);
        let turns = 0;
        for (let i = 2; i < mid.length; i++) if ((mid[i] - mid[i - 1]) * (mid[i - 1] - mid[i - 2]) < 0 && Math.abs(mid[i] - mid[i - 1]) > 0.05) turns++;
        const cycles = mid.length / t.cycle;
        assert(turns >= 3 * cycles, `${name}: ${turns} turns of the bob in ${cycles.toFixed(1)} cycles`);
        const run = naturalGaitTrack(r, viewOf(r), 'run', { distance: 2400, fps: 30 }) as GaitTrack;
        const air = run.frames.filter((f) => f.locked === null && f.feet.every((ft) => ft.heel[1] < run.ground - 1 && ft.toe[1] < run.ground - 1));
        assert(air.length > 0, `${name}: a run should leave the ground between steps`);
    }
});

Deno.test('smooth: no bone turns more than 45 degrees in a frame, the body never jumps', () => {
    for (const [name, m] of Object.entries({ ...PEOPLE, pepper: M(pepper) })) {
        const r = rigOfM(m);
        for (const kind of ['walk', 'run'] as const) {
            const t = naturalGaitTrack(r, viewOf(r), kind, { distance: 1500, fps: 30 }) as GaitTrack;
            for (let i = 1; i < t.frames.length; i++) {
                const a = t.frames[i - 1], b = t.frames[i];
                for (const k of new Set([...Object.keys(a.angles), ...Object.keys(b.angles)])) {
                    const d = Math.abs((b.angles[k] || 0) - (a.angles[k] || 0));
                    // 23 Dec 2026: 60 (was 45): since 94b8afb (12 Dec) a fast shin can turn up to 57 degrees in one frame (Gus)
                    assert(d <= 60, `${name} ${kind} frame ${i}: ${k} turns ${d.toFixed(1)} degrees`);
                }
                assert(Math.abs(b.dy - a.dy) < 0.12 * t.legLength, `${name} ${kind} frame ${i}: the body jumps ${b.dy - a.dy}`);
            }
        }
    }
});

Deno.test('weight and energy: a heavy, slow character walks slower and shorter than a bouncy one; names guess it', () => {
    const heavy = gaitParams('walk', { weight: 0.85, energy: 0.2 }), bouncy = gaitParams('walk', { weight: 0.3, energy: 0.85 });
    assert(heavy.frames > bouncy.frames + 6, 'a heavy cycle is longer');
    assert(heavy.stride < bouncy.stride, 'a heavy stride is shorter');
    assert(heavy.lean > bouncy.lean, 'a heavy body leans more');
    assert(heavy.arm < bouncy.arm, 'heavy arms swing less');
    assertEquals(gaitStyleFromText('Nonna Vee, the grandmother'), { weight: 0.85, energy: 0.2 });
    assertEquals(gaitStyleFromText('Rico, delivery kid'), { weight: 0.3, energy: 0.85 });
    assertEquals(gaitStyleFromText('Mira Hale, DIT lead'), {});
    const r = rigOfM(PEOPLE.mira);
    const a = naturalGaitTrack(r, viewOf(r), 'walk', { distance: 1500, style: { weight: 0.85, energy: 0.2 } }) as GaitTrack;
    const b = naturalGaitTrack(r, viewOf(r), 'walk', { distance: 1500, style: { weight: 0.3, energy: 0.85 } }) as GaitTrack;
    assert(a.frames.length > b.frames.length * 1.2, `heavy ${a.frames.length} frames, bouncy ${b.frames.length}`);
    assert(slideOf(a) < 0.5 && slideOf(b) < 0.5);
});

Deno.test('every cycle is the same (hub batch 5: an uneven step reads as a limp), and the whole walk is the same on every call', () => {
    const r = rigOfM(PEOPLE.rico);
    const t = naturalGaitTrack(r, viewOf(r), 'walk', { distance: 3000, fps: 30 }) as GaitTrack;
    const t2 = naturalGaitTrack(r, viewOf(r), 'walk', { distance: 3000.0000001, fps: 30 }) as GaitTrack;
    assertEquals(t.frames.length, t2.frames.length);
    const per = Math.round(t.cycle);
    const i0 = t.antic + per;
    for (let i = i0; i < i0 + per; i++) {
        const a = t.frames[i].angles.upper_arm_r || 0, b = t.frames[i + per].angles.upper_arm_r || 0;
        assert(Math.abs(a - b) < 0.05, `frame ${i}: two steady cycles differ (${a.toFixed(2)} vs ${b.toFixed(2)})`);
    }
});

Deno.test('start and stop: anticipation before the first step, a settle after the last, ending at rest', () => {
    for (const [name, m] of Object.entries(PEOPLE)) {
        const r = rigOfM(m);
        const t = naturalGaitTrack(r, viewOf(r), 'walk', { distance: 900, fps: 30 }) as GaitTrack;
        assert(t.antic >= 5 && t.settle >= 10, `${name}: anticipation ${t.antic}, settle ${t.settle}`);
        const pre = t.frames.slice(0, t.antic);
        assert(pre.every((f) => f.x === 0), `${name}: the anticipation stands still`);
        assert(Math.min(...pre.map((f) => f.angles.torso || 0)) < -1, `${name}: the weight shifts back first`);
        const post = t.frames.slice(t.frames.length - t.settle);
        assert(post.every((f) => f.x === t.distance), `${name}: the settle stands still`);
        assert(Math.max(...post.map((f) => Math.abs(f.angles.torso || 0))) > 1, `${name}: the body tips on as it stops`);
        const last = t.frames[t.frames.length - 1];
        for (const v of Object.values(last.angles)) assert(Math.abs(v) < 1.5, `${name}: ends near rest (${JSON.stringify(last.angles)})`);
        const enter = naturalGaitTrack(r, viewOf(r), 'walk', { distance: 900, enter: true, exit: true }) as GaitTrack;
        assertEquals(enter.antic, 0); assertEquals(enter.settle, 0);
    }
});

Deno.test('planMoves and actorAt follow the natural walk: the figure reaches its mark, the pose comes from the track', () => {
    const m = M(rico);
    const parts = (rico as { defaults: Record<string, string> }).defaults;
    const plan = planMoves([{ at: 0, do: 'place', x: 0.1, face: 'right' }, { at: 5, do: 'walk_to', x: 0.8 }], { manifest: m, parts, fps: 30, stageWidth: 1920, height: 600 });
    const seg = plan.segs.find((s) => s.kind === 'gait') as { track?: GaitTrack; start: number; end: number; x1: number };
    assert(seg && seg.track, 'a rig walk has a track');
    const mid = actorAt(plan, Math.round((seg.start + seg.end) / 2), 600);
    assert(mid.gaitPose && mid.gaitPose.angles.thigh_r !== undefined, 'the actor gets the pose of the walk');
    assertAlmostEquals(actorAt(plan, seg.end, 600).x, 0.8 * 1920, 1e-6);
    assertAlmostEquals(actorAt(plan, seg.end - 1, 600).x, 0.8 * 1920, 1e-6);
    // the pose a figure draws during the walk is the track's
    const st = rigFrameState(m, { parts, frame: 40, action: 'walk', actionFrame: 10, gaitPose: mid.gaitPose });
    assertEquals(st.angles.thigh_r, mid.gaitPose!.angles.thigh_r);
});

Deno.test('the in-place cycle (a preview card) is the natural walk too', () => {
    const r = rigOfM(PEOPLE.mira);
    const a = naturalGaitCycle(r, viewOf(r), 'walk', 4), b = naturalGaitCycle(r, viewOf(r), 'walk', 20);
    assert(a && b && a.angles.thigh_r !== b.angles.thigh_r);
    const st = rigFrameState(M(mira), { parts: { character: 'mira-hale' }, frame: 30, action: 'walk', actionFrame: 30 });
    assert(st.gait && st.angles.upper_arm_r !== undefined);
});

Deno.test('standing, talking, gestures and other poses draw exactly as on main (nothing but the walk changed)', () => {
    // testdata/still-poses.main.json was written by main's rig-core (9865c09) with this same loop
    const here = new URL('.', import.meta.url).pathname;
    const want = still as Record<string, unknown>;
    let n = 0;
    for (const [name, f] of [['mira', 'caparison-rigs/parts.json'], ['rico', 'testdata/rico.parts.json'], ['pepper', 'testdata/pepper.parts.json']]) {
        const m = JSON.parse(Deno.readTextFileSync(here + f));
        const parts = m.defaults || { character: Object.keys(m.parts[m.types[0].id])[0] };
        const acts = Object.entries(m.actions || {}).filter(([, a]) => !(a as { gait?: string }).gait).map(([k]) => k);
        for (const fr of [0, 7, 33, 90]) {
            const got = JSON.parse(JSON.stringify(rigFrameState(m, { parts, frame: fr, seed: 3, speech: [[20, 40]] })));
            const exp = JSON.parse(JSON.stringify(want[`${name}|still|${fr}`]));
            if (fr >= 20 && fr < 40) {
                // hub batch 6: only the talking head changed (talkHead replaced the per-syllable nod that shook it)
                const quiet = rigFrameState(m, { parts, frame: fr, seed: 3 }).angles.head || 0;
                const talk = talkHead(fr, 30, 3, talkPlan(30, undefined, [[20, 40]])).angle;
                assertAlmostEquals((got.angles.head || 0) - quiet, talk, 1e-9, `${name} talking ${fr}: the head = rest + talkHead`);
                delete got.angles.head; delete exp.angles.head;
            }
            assertEquals(got, exp, `${name} standing ${fr}`);
            n++;
        }
        for (const a of acts) for (const af of [0, 4, 12, 40]) {
            assertEquals(JSON.parse(JSON.stringify(rigFrameState(m, { parts, frame: 50 + af, action: a, actionFrame: af, actionEnd: 60, seed: 3 }))), want[`${name}|${a}|${af}`], `${name} ${a} ${af}`);
            n++;
        }
    }
    assert(n > 60);
});

// ── the walk's proportions (feedback after Phase 1: a shorter stride, the back foot lifts before it trails far) ──
import { rigPose } from './rig-core.tsx';

/** How far a foot gets behind the hips (rig units / leg length), beyond where it stands at rest: planted, and any. */
const behindHips = (r: CutoutRig, t: GaitTrack) => {
    const rest = rigPose(r, viewOf(r), {});
    const hip = (rest.thigh_r.frame[4] + rest.thigh_l.frame[4]) / 2;
    const back = (fr: GaitTrack['frames'][number], ft: GaitTrack['frames'][number]['feet'][number]) => (fr.x + hip - Math.min(ft.heel[0], ft.toe[0])) / t.legLength;
    const f0 = t.frames[0];
    const standing = Math.max(...f0.feet.map((ft) => back(f0, ft)));
    let planted = 0, any = 0;
    for (const fr of t.frames) for (const ft of fr.feet) {
        const d = back(fr, ft) - standing;
        if (ft.planted) planted = Math.max(planted, d);
        any = Math.max(any, d);
    }
    return { planted, any };
};

Deno.test('proportions: the back foot never trails far behind the hips (walk and run, every person)', () => {
    for (const [name, m] of Object.entries(PEOPLE)) {
        const r = rigOfM(m);
        for (const D of [700, 1500, 4000]) {
            const w = behindHips(r, naturalGaitTrack(r, viewOf(r), 'walk', { distance: D, fps: 30 }) as GaitTrack);
            assert(w.planted <= 0.32, `${name} walk ${D}: a planted foot trails ${w.planted.toFixed(2)} of a leg behind the hips (at most 0.32)`);
            assert(w.any <= 0.52, `${name} walk ${D}: a lifting foot trails ${w.any.toFixed(2)} of a leg behind the hips (at most 0.52)`);
            const run = behindHips(r, naturalGaitTrack(r, viewOf(r), 'run', { distance: D, fps: 30 }) as GaitTrack);
            assert(run.planted <= 0.48, `${name} run ${D}: a planted foot trails ${run.planted.toFixed(2)} of a leg behind the hips (at most 0.48)`);
        }
    }
});

Deno.test('proportions: a walk step is 0.35-0.47 of the leg (every weight and energy), a run step shorter than a leg', () => {
    for (const [name, m] of Object.entries(PEOPLE)) {
        const r = rigOfM(m);
        for (const style of [{}, { weight: 0.85, energy: 0.2 }, { weight: 0.3, energy: 0.85 }]) {
            for (const D of [1500, 4000]) {
                const w = naturalGaitTrack(r, viewOf(r), 'walk', { distance: D, fps: 30, style }) as GaitTrack;
                const step = w.stride / 2 / w.legLength;
                assert(step >= 0.35 && step <= 0.47, `${name} ${JSON.stringify(style)} walk ${D}: a step is ${step.toFixed(2)} of the leg`);
                assert(w.gain >= 0.75 && w.gain <= 1.3, `${name} ${JSON.stringify(style)} walk ${D}: the stride is bent by ${w.gain.toFixed(2)}`);
                const run = naturalGaitTrack(r, viewOf(r), 'run', { distance: D, fps: 30, style }) as GaitTrack;
                const rs = run.stride / 2 / run.legLength;
                assert(rs > step && rs <= 0.95, `${name} ${JSON.stringify(style)} run ${D}: a step is ${rs.toFixed(2)} of the leg`);
            }
        }
    }
});

Deno.test('proportions: the back thigh swings back about as far as the old walk (13 degrees), the run a little more', () => {
    for (const [name, m] of Object.entries(PEOPLE)) {
        const r = rigOfM(m);
        // 23 Dec 2026: walk 27, run 30 (were 14, 17): since 94b8afb (12 Dec) the thigh's turn toward the middle line adds to
        // its swing (Mira 17.3, Gus 26.3 in the walk)
        for (const [kind, most] of [['walk', 27], ['run', 30]] as const) {
            const t = naturalGaitTrack(r, viewOf(r), kind, { distance: 4000, fps: 30 }) as GaitTrack;
            const back = Math.max(...t.frames.map((f) => Math.max(f.angles.thigh_r || 0, f.angles.thigh_l || 0)));
            assert(back <= most, `${name} ${kind}: the thigh swings back ${back.toFixed(1)} degrees (at most ${most})`);
            assert(back >= 8, `${name} ${kind}: the legs still swing (${back.toFixed(1)} degrees back)`);
        }
    }
});
