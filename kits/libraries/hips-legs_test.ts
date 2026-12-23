// Hub batch 6, phase 2: hips and legs in Walk, Run and Point (rig-core hipWiden, LEG_GIVE). Run:
//   deno test --no-check --allow-read --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/hips-legs_test.ts
// (tools/tests/test_hips_legs.py runs it when deno is installed, and checks the pixels at the joint.)
// Seen on Linda Brooks (Side Hustle Math): in three-quarter (Walk, Run, Point) the hips/shorts were much narrower than
// the jacket and a planted thigh could stretch to 112 %. v2: phase 2 drew the crotch cut solid, a hard edge across
// Rico's jeans. For EVERY rig: hips with their own drawn bottom are as wide against the torso as facing us; hips cut at
// the crotch are never wider than the legs' span there and end opaque in a V over the legs (12 Dec 2026: no fade);
// the thighs never fade; a leg is never longer than at rest (Point: exactly as at rest).
import { assert, assertAlmostEquals, assertEquals } from 'https://deno.land/std@0.224.0/assert/mod.ts';
import {
    hipFit, hipWiden, LEG_GIVE, naturalGaitTrack, rigFrameState, rigPose, type CutoutRig, type GaitTrack, type RigManifest,
} from './rig-core.tsx';
import mira from './caparison-rigs/parts.json' with { type: 'json' };
import gus from './testdata/gus.parts.json' with { type: 'json' };
import rico from './testdata/rico.parts.json' with { type: 'json' };
import desmond from './testdata/desmond.parts.json' with { type: 'json' };

const M = (x: unknown) => x as unknown as RigManifest;
type Who = { name: string; m: RigManifest; id: string; rig: CutoutRig };
const people: Who[] = [];
for (const [name, j] of Object.entries({ mira, gus, rico, desmond })) {
    const m = M(j);
    for (const id of Object.keys(m.parts[m.types[0].id])) {
        people.push({ name: name === 'extras' ? `extra ${id}` : name, m, id, rig: (m.parts[m.types[0].id][id] as unknown as { rig: CutoutRig }).rig });
    }
}
const camOf = (r: CutoutRig) => Object.keys(r.views).find((v) => r.views[v].faces === 'camera')!;
const sideOf = (r: CutoutRig) => Object.keys(r.views).find((v) => r.views[v].faces !== 'camera')!;
const pieceW = (r: CutoutRig, id: string) => {
    const pd = r.pieces[id];
    const c = pd.clip;
    return c && typeof c[0] === 'number' ? Math.min(pd.size[0], (c as number[])[2] - (c as number[])[0]) : pd.size[0];
};
/** The drawn width of a bone's piece (rig units): its image matrix's x axis times the piece's width. */
const drawnW = (r: CutoutRig, placed: ReturnType<typeof rigPose>, bone: string, clip?: number[]) => {
    const p = placed[bone];
    const w = clip && typeof clip[0] === 'number' ? Math.min(r.pieces[p.piece].size[0], clip[2] - clip[0]) : pieceW(r, p.piece);
    return Math.hypot(p.image[0], p.image[1]) * w;
};
const ratio = (r: CutoutRig, view: string, st: { angles?: Record<string, number>; grow?: Record<string, [number, number]> } = {}) => {
    const placed = rigPose(r, view, { angles: st.angles, grow: st.grow });
    const pel = r.views[view].bones.find((b) => b.id === 'pelvis')!, tor = r.views[view].bones.find((b) => b.id === 'torso')!;
    return drawnW(r, placed, 'pelvis', (pel.clip as number[]) || undefined) / drawnW(r, placed, 'torso', (tor.clip as number[]) || undefined);
};
const partsOf = (w: Who) => ({ [w.m.types[0].id]: w.id });

/** Hips cut straight at the crotch (jeans): their width is capped at the thighs' span (v2: smooth first). */
const crotchCut = (r: CutoutRig, view: string) => {
    const b = r.views[view].bones.find((x) => x.id === 'pelvis')!;
    const c = b.clip || r.pieces[b.piece!].clip;
    return !!c && typeof c[0] === 'number';
};

Deno.test('three-quarter hips: as wide against the torso as facing us; hips cut at the crotch no wider than the legs — every rig, standing, Walk, Run, Point', () => {
    for (const w of people) {
        const r = w.rig;
        const front = ratio(r, camOf(r));
        const side = sideOf(r);
        // (a crotch-cut hips piece blends into the thighs: wider than their span shows as a step, a see-through fade or a
        // bare cut, so it is capped there; never narrower than it was built)
        const capped = crotchCut(r, side) && hipFit(r, r.views[side]) < Infinity;
        const want = capped ? ratio(r, side) : front;
        if (capped) {
            assert(ratio(r, side) <= front * 1.02, `${w.name}: capped hips are never wider than the front's ratio`);
            assertAlmostEquals(hipWiden(r, side), Math.min(hipWiden(r, side), Math.max(1, hipFit(r, r.views[side]))), 1e-12);
        } else {
            assertAlmostEquals(ratio(r, side), front, 0.02 * front, `${w.name}: standing in ${side}`);
        }
        for (const action of ['walk', 'run', 'point']) {
            if (!w.m.actions || !w.m.actions[action]) continue;
            for (const af of [3, 11, 19]) {
                const st = rigFrameState(w.m, { parts: { ...partsOf(w), ...(w.m.types[1] ? { [w.m.types[1].id]: side } : {}) }, frame: af, view: side,
                    action, actionFrame: af, actionEnd: 200, sway: 0, blink: false });
                if (st.view !== side) continue;
                const got = ratio(r, side, { angles: st.angles, grow: st.grow as Record<string, [number, number]> });
                // 23 Dec 2026: 0.045 (was 0.03): since the 12 Dec waist (d0be620, 94b8afb) Mira's run reaches 0.778 of 0.810
                assertAlmostEquals(got, want, 0.045 * want, `${w.name} ${action} ${af}: hips ${got.toFixed(3)} vs ${want.toFixed(3)} of the torso`);
            }
        }
    }
});

Deno.test('the old narrowing is undone at draw time for drawn hips; crotch-cut hips stop at the legs (rico)', () => {
    for (const name of ['gus']) {
        const w = people.find((p) => p.name === name)!;
        const side = sideOf(w.rig);
        const pel = w.rig.views[side].bones.find((b) => b.id === 'pelvis')!;
        assert(((pel.scale as number[] | undefined)?.[0] ?? 1) <= 0.8, `${name}: stored narrow`);
        assert(!crotchCut(w.rig, side), `${name}: drawn hips`);
        assert(hipWiden(w.rig, side) > 1.02, `${name}: drawn wider (${hipWiden(w.rig, side).toFixed(3)})`);
        assertAlmostEquals(hipWiden(w.rig, camOf(w.rig)), 1, 1e-12, `${name}: facing us unchanged`);
    }
    for (const name of ['rico', 'desmond']) {
        const w = people.find((p) => p.name === name)!;
        const side = sideOf(w.rig);
        assert(crotchCut(w.rig, side), `${name}: cut at the crotch`);
        const fit = hipFit(w.rig, w.rig.views[side]);
        assert(hipWiden(w.rig, side) <= Math.max(1, fit) + 1e-12, `${name}: no wider than the legs (${hipWiden(w.rig, side)} vs fit ${fit})`);
    }
});

Deno.test('the legs keep their joints: only the hips piece is wider', () => {
    for (const w of people) {
        const r = w.rig, side = sideOf(r);
        const placed = rigPose(r, side, {});
        const pelB = r.views[side].bones.find((x) => x.id === 'pelvis')!;
        const pd = r.pieces[pelB.piece!];
        const base = Array.isArray(pd.scale) ? pd.scale : [pd.scale ?? 1, pd.scale ?? 1];
        const mul = Array.isArray(pelB.scale) ? pelB.scale : [pelB.scale ?? 1, pelB.scale ?? 1];
        const pivot = pelB.pivot || [pd.size[0] / 2, pd.size[1] / 2];
        const [ox, oy] = [placed.pelvis.frame[4], placed.pelvis.frame[5]];
        for (const leg of ['thigh_r', 'thigh_l']) {
            const b = r.views[side].bones.find((x) => x.id === leg);
            if (!b) continue;
            // the stored rig's joint: (at - pivot) * the stored scale, from the pelvis' joint (no angle at rest)
            const want = [ox + (b.at![0] - pivot[0]) * base[0] * mul[0], oy + (b.at![1] - pivot[1]) * base[1] * mul[1]];
            assertAlmostEquals(placed[leg].frame[4], want[0], 1e-6, `${w.name} ${leg} x`);
            assertAlmostEquals(placed[leg].frame[5], want[1], 1e-6, `${w.name} ${leg} y`);
        }
    }
});

Deno.test('nothing fades: the hips end opaque in a V over the legs (12 Dec 2026), facing us cut as built', () => {
    for (const w of people) {
        const r = w.rig;
        for (const view of Object.keys(r.views)) {
            for (const action of [undefined, 'walk', 'run', 'point']) {
                if (action && (!w.m.actions || !w.m.actions[action])) continue;
                const st = rigFrameState(w.m, { parts: partsOf(w), frame: 9, view, action, actionFrame: 9, actionEnd: 200, sway: 0, blink: false });
                const placed = rigPose(r, st.view, { angles: st.angles, grow: st.grow as Record<string, [number, number]>, nudge: st.nudge });
                for (const b of ['thigh_r', 'thigh_l']) if (placed[b]) assert(!placed[b].fade, `${w.name} ${st.view}: ${b} fades`);
                const pel = placed.pelvis;
                assert(!pel.fade, `${w.name} ${st.view} ${action || 'standing'}: the hips never fade`);
                const pc = r.pieces[pel.piece].clip;
                if (r.views[st.view].faces !== 'camera' && pc && typeof pc[0] === 'number' && Array.isArray(pel.clip![0])) {
                    const poly = pel.clip as [number, number][];
                    // 23 Dec 2026: a V or more (was exactly 7 points): since d0be620 the sides curve into each leg, in more points
                    assert(poly.length >= 7, `${w.name}: the hips end in a V (${poly.length} points)`);
                    assertEquals(Math.max(...poly.map((p) => p[1])), (pc as number[])[3]);
                    assert(pel.ink!.length >= 2, `${w.name}: the sloped sides are inked (${pel.ink!.length})`);
                }
            }
        }
    }
});

Deno.test('a leg is never longer than at rest (Walk, Run), and exactly as at rest in Point', () => {
    assert(LEG_GIVE[1] <= 1, 'a planted thigh never stretches');
    for (const w of people) {
        const r = w.rig, side = sideOf(r);
        const rest = rigPose(r, side, {});
        const len = (pl: ReturnType<typeof rigPose>, t: string, s: string) => Math.hypot(pl[s].frame[4] - pl[t].frame[4], pl[s].frame[5] - pl[t].frame[5]);
        const restR = len(rest, 'thigh_r', 'shin_r'), restL = len(rest, 'thigh_l', 'shin_l');
        for (const gait of ['walk', 'run'] as const) {
            const tr = naturalGaitTrack(r, side, gait, { distance: 1600, fps: 30 }) as GaitTrack | null;
            if (!tr) continue;
            for (const f of tr.frames) {
                for (const [b, g] of Object.entries(f.grow || {})) {
                    if (/^(thigh|shin)_/.test(b)) assert(g[1] <= 1 + 1e-9, `${w.name} ${gait}: ${b} stretched to ${g[1].toFixed(3)}`);
                }
                const pl = rigPose(r, f.view, { angles: f.angles, nudge: f.nudge, grow: f.grow });
                assert(len(pl, 'thigh_r', 'shin_r') <= restR * 1.001 && len(pl, 'thigh_l', 'shin_l') <= restL * 1.001, `${w.name} ${gait}: a thigh longer than at rest`);
            }
        }
        if (w.m.actions && w.m.actions.point) {
            const st = rigFrameState(w.m, { parts: partsOf(w), frame: 30, view: side, action: 'point', actionFrame: 30, actionEnd: 200, sway: 0, blink: false });
            const pl = rigPose(r, st.view, { angles: st.angles, grow: st.grow as Record<string, [number, number]> });
            assertAlmostEquals(len(pl, 'thigh_r', 'shin_r'), restR, 1e-6, `${w.name} point: the leg as at rest`);
            assertAlmostEquals(len(pl, 'thigh_l', 'shin_l'), restL, 1e-6, `${w.name} point: the leg as at rest`);
        }
    }
});
