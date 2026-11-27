// Hub batch 5, phase 1: phones held like phones (rig-core holdPose). Run:
//   deno test --no-check --allow-read --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/phone_test.ts
// (tools/tests/test_phone_hold.py runs it when deno is installed.)
// From DIT "The Lost Hour" V2: the "on a call" pose put the phone on the forehead with the hand like scratching the
// head; an idle "holding phone" squeezed it flat at the belly between both hands; Director Grave's landline handset
// lay across his forehead and eye. Now: a mobile against the near ear (top at eye level, bottom at the jaw, the hand
// cupping it from behind, the elbow down), a phone looked at in one hand at chest height (the other arm relaxed), a
// handset from the ear to the mouth along the jaw, and no prop ever over the eyes or the mouth — front and 3/4.
import { assert, assertEquals } from 'https://deno.land/std@0.224.0/assert/mod.ts';
import {
    actorAt, faceMeasure, heldCorners, holdForFigure, holdKindFor, nativeFacing, planMoves, propFaceOverlap, propKindOf, rigFrameState,
    rigPose, type CutoutRig, type HoldKind, type Move, type Pt, type RigManifest,
} from './rig-core.tsx';
import mira from './caparison-rigs/parts.json' with { type: 'json' };
import gus from './testdata/gus.parts.json' with { type: 'json' };
import rico from './testdata/rico.parts.json' with { type: 'json' };
import desmond from './testdata/desmond.parts.json' with { type: 'json' };

const M = (x: unknown) => x as unknown as RigManifest;
const PEOPLE: Record<string, RigManifest> = { mira: M(mira), gus: M(gus), rico: M(rico), desmond: M(desmond) };
const rigOfM = (m: RigManifest): CutoutRig => (Object.values(m.parts[m.types[0].id])[0] as { rig: CutoutRig }).rig;
const partsOf = (m: RigManifest) => ({ [m.types[0].id]: Object.keys(m.parts[m.types[0].id])[0] });
const H = 900;
const SIZE: Record<string, [number, number]> = { phone: [0.035, 0.07], handset: [0.035, 0.11], cup: [0.06, 0.07] };
const propSize = (p: string) => SIZE[p] || null;
const VIEWS = ['front', '3q'] as const;

const movesFor = (kind: HoldKind, view: string, prop = kind === 'phone_handset' ? 'handset' : 'phone', hand: 'right' | 'left' = 'right'): Move[] => [
    { at: 0, do: 'place', x: 0.5, face: 'right' }, ...(view === 'front' ? [{ at: 0, do: 'face', dir: 'front' } as Move] : []),
    { at: 2, do: 'hold', hold: kind, prop, hand },
];

const frameOf = (m: RigManifest, moves: Move[], f: number, withHold = true) => {
    const parts = partsOf(m);
    const plan = planMoves(moves, { manifest: m, parts, fps: 30, stageWidth: 1920, height: H });
    const a = actorAt(plan, f, H);
    const hold = withHold ? holdForFigure(m, parts, a, plan, H, nativeFacing(m)) : null;
    const st = rigFrameState(m, { parts, frame: f, view: a.view, hold, propSize, sway: 0, blink: false });
    const rig = rigOfM(m);
    const placed = rigPose(rig, st.view, { angles: st.angles, states: st.states, mirror: st.mirror, grow: st.grow, offset: [0, rig.views[st.view].shift + st.dy] });
    const fam = m.families[Object.keys(m.families)[0]];
    const Hr = fam.view[3];
    const face = faceMeasure(rig, rigPose(rig, st.view, { angles: st.angles, mirror: st.mirror, grow: st.grow, offset: [0, rig.views[st.view].shift + st.dy] }));
    const center = (b: string): Pt => {
        const pb = placed[b], pd = rig.pieces[pb.piece], x = pb.image;
        return [x[0] * pd.size[0] / 2 + x[2] * pd.size[1] / 2 + x[4], x[1] * pd.size[0] / 2 + x[3] * pd.size[1] / 2 + x[5]];
    };
    const joint = (b: string): Pt => [placed[b].frame[4], placed[b].frame[5]];
    return { st, held: st.held || [], placed, face, Hr, center, joint, view: rig.views[st.view] };
};

Deno.test('a prop kind comes from its name; a held or carried phone is looked at, a handset at the ear is a handset', () => {
    assertEquals(propKindOf('phone'), 'mobile');
    assertEquals(propKindOf('maya_cell_phone'), 'mobile');
    assertEquals(propKindOf('grave_handset'), 'handset');
    assertEquals(propKindOf('desk_telephone'), 'handset');
    assertEquals(propKindOf('landline'), 'handset');
    assertEquals(propKindOf('lantern'), 'other');
    assertEquals(propKindOf('lantern', 'mobile'), 'mobile');
    assertEquals(holdKindFor('carry', 'mobile'), 'phone_look');
    assertEquals(holdKindFor('hold', 'mobile'), 'phone_look');
    assertEquals(holdKindFor('phone_ear', 'handset'), 'phone_handset');
    assertEquals(holdKindFor('phone_handset', 'mobile'), 'phone_ear');
    assertEquals(holdKindFor('carry', 'other'), 'carry');
});

Deno.test('no prop ever covers the eyes or the mouth: every phone hold, every rig, front and 3/4, every frame of the move', () => {
    for (const [name, m] of Object.entries(PEOPLE)) for (const v of VIEWS) {
        for (const kind of ['phone_ear', 'phone_look', 'phone_dial', 'phone_handset'] as HoldKind[]) {
            for (let f = 0; f <= 24; f++) {
                const { held, face, Hr } = frameOf(m, movesFor(kind, v), f);
                for (const hp of held) {
                    const hit = propFaceOverlap(hp, face, Hr);
                    assertEquals(hit, [], `${name} ${v} ${kind} f${f}: the ${hp.prop} covers ${hit.join(', ')}`);
                }
            }
        }
    }
});

Deno.test('mobile at the ear: against the near ear, top at eye level, bottom near the jaw, the hand under it, the elbow down', () => {
    for (const [name, m] of Object.entries(PEOPLE)) for (const v of VIEWS) {
        const { held, face, Hr, center, joint, view } = frameOf(m, movesFor('phone_ear', v), 30);
        assertEquals(held.length, 1, `${name} ${v}: one phone`);
        const cs = heldCorners(held[0], Hr);
        const top = Math.min(...cs.map((c) => c[1])), bottom = Math.max(...cs.map((c) => c[1]));
        const span = face.jawY - face.eyeTop;
        assert(Math.abs(top - face.eyeTop) < 0.3 * span, `${name} ${v}: the phone's top (${top.toFixed(0)}) is at eye level (${face.eyeTop.toFixed(0)})`);
        assert(Math.abs(bottom - face.jawY) < 0.35 * span, `${name} ${v}: the phone's bottom (${bottom.toFixed(0)}) is near the jaw (${face.jawY.toFixed(0)})`);
        const mid = (cs[0][0] + cs[2][0]) / 2;
        const eyesL = Math.min(...face.eyes.map((e) => e[0])), eyesR = Math.max(...face.eyes.map((e) => e[2]));
        if (view.faces === 'camera') {
            // the right hand is on screen left: the phone is outside the face on that side, never between the eyes
            assert(mid < eyesL, `${name} front: the phone (${mid.toFixed(0)}) is beside the face (eyes from ${eyesL.toFixed(0)})`);
        } else {
            assert(mid < eyesL, `${name} 3/4: the phone (${mid.toFixed(0)}) is behind the eyes (${eyesL.toFixed(0)}), at the ear`);
            assert(mid > face.head[0] - 0.15 * (face.head[2] - face.head[0]), `${name} 3/4: the phone is at the head, not behind it`);
        }
        assert(mid > eyesR - 10 * (eyesR - eyesL) && mid < eyesR + 10 * (eyesR - eyesL), 'sanity');
        // the hand holds it from behind and below (its middle under the phone's middle); the elbow is lower than the hand
        const hand = held[0].after ? held[0].after : held[0].under[0];
        assert(hand === 'hand_r' || hand === 'hand_l', `${name} ${v}: drawn with the hand`);
        const hc = center(hand), el = joint(hand === 'hand_r' ? 'forearm_r' : 'forearm_l');
        assert(hc[1] > (top + bottom) / 2 - 0.05 * span, `${name} ${v}: the hand cups the lower half`);
        assert(el[1] > hc[1], `${name} ${v}: the elbow (${el[1].toFixed(0)}) is below the hand (${hc[1].toFixed(0)})`);
        assertEquals(held[0].under, [hand], `${name} ${v}: the phone is drawn under the hand that cups it`);
    }
});

Deno.test('mobile at the ear in 3/4 is in the near hand, whatever hand the plan names', () => {
    for (const [name, m] of Object.entries(PEOPLE)) {
        const { held, view } = frameOf(m, movesFor('phone_ear', '3q', 'phone', 'left'), 30);
        const torso = view.draw.indexOf('torso');
        const hand = held[0].under[0];
        assert(view.draw.indexOf(hand) > torso, `${name}: the phone is in the near hand (${hand})`);
    }
});

Deno.test('looking at the phone: one hand at chest height, the other arm relaxed; never two hands at the belly', () => {
    for (const [name, m] of Object.entries(PEOPLE)) for (const v of VIEWS) {
        for (const kind of ['phone_look', 'hold', 'carry'] as HoldKind[]) {
            const { held, joint, center, st, view } = frameOf(m, movesFor(kind, v), 30);
            const still = frameOf(m, movesFor(kind, v), 30, false);
            assertEquals(held.length, 1, `${name} ${v} ${kind}: one phone`);
            const hand = held[0].after as string;
            const other = hand === 'hand_r' ? 'l' : 'r';
            const sh = joint(hand === 'hand_r' ? 'upper_arm_r' : 'upper_arm_l'), hip = joint(hand === 'hand_r' ? 'thigh_r' : 'thigh_l');
            const hy = center(hand)[1];
            assert(hy > sh[1] && hy < sh[1] + 0.62 * (hip[1] - sh[1]), `${name} ${v} ${kind}: the hand (${hy.toFixed(0)}) is at chest height (${sh[1].toFixed(0)}–${hip[1].toFixed(0)})`);
            for (const b of [`upper_arm_${other}`, `forearm_${other}`]) {
                assert(Math.abs((st.angles[b] || 0) - (still.st.angles[b] || 0)) < 1e-6, `${name} ${v} ${kind}: the other arm (${b}) is relaxed`);
            }
            if (view.faces !== 'camera') assert(Math.abs(held[0].angle) > 15, `${name} ${v}: the screen tips toward the face`);
            // the phone keeps its own shape: it is never squeezed flat (its height stays its height)
            assert(held[0].size[1] > held[0].size[0], `${name} ${v} ${kind}: the phone stands upright in the hand`);
        }
    }
});

Deno.test('dialling: the other hand comes to the phone', () => {
    for (const [name, m] of Object.entries(PEOPLE)) for (const v of VIEWS) {
        const { held, center, Hr } = frameOf(m, movesFor('phone_dial', v), 30);
        const hand = held[0].after as string;
        const oh = hand === 'hand_r' ? 'hand_l' : 'hand_r';
        const d = Math.hypot(center(oh)[0] - held[0].at[0], center(oh)[1] - held[0].at[1]);
        assert(d < 0.12 * Hr, `${name} ${v}: the other hand is on the phone (${(d / Hr).toFixed(3)} of the height)`);
    }
});

Deno.test('landline handset: earpiece on the ear, mouthpiece near (never on) the mouth, tilted along the jaw', () => {
    for (const [name, m] of Object.entries(PEOPLE)) for (const v of VIEWS) {
        for (const kind of ['phone_handset', 'phone_ear'] as HoldKind[]) {
            const { held, face, Hr } = frameOf(m, movesFor(kind, v, 'handset'), 30);
            assertEquals(held.length, 1);
            const hp = held[0];
            const cs = heldCorners(hp, Hr);
            const ear: Pt = [(cs[0][0] + cs[1][0]) / 2, (cs[0][1] + cs[1][1]) / 2];      // the top edge's middle
            const mouthEnd: Pt = [(cs[2][0] + cs[3][0]) / 2, (cs[2][1] + cs[3][1]) / 2];
            const span = face.jawY - face.eyeY;
            assert(ear[1] < face.mouth[1], `${name} ${v} ${kind}: the earpiece (${ear[1].toFixed(0)}) is up at the ear, above the mouth (${face.mouth[1].toFixed(0)})`);
            assert(ear[1] > face.eyeTop - 0.8 * span, `${name} ${v} ${kind}: the earpiece is not on the forehead`);
            assert(mouthEnd[1] > face.mouthY - 0.1 * span, `${name} ${v} ${kind}: the mouthpiece reaches the mouth (${mouthEnd[1].toFixed(0)} vs ${face.mouthY.toFixed(0)})`);
            const mx = (face.mouth[0] + face.mouth[2]) / 2;
            assert(Math.abs(mouthEnd[0] - mx) < 1.6 * (face.head[2] - face.head[0]) * 0.5, `${name} ${v} ${kind}: the mouthpiece is near the mouth`);
            assert(Math.abs(hp.angle) > 5 && Math.abs(hp.angle) < 80, `${name} ${v} ${kind}: tilted along the jaw (${hp.angle.toFixed(1)}°)`);
            assertEquals(propFaceOverlap(hp, face, Hr), []);
        }
    }
});

Deno.test('a phone call starts and ends smoothly: the phone moves with the hand, no jump, the elbow never flips', () => {
    for (const [name, m] of Object.entries(PEOPLE)) for (const v of VIEWS) {
        const moves: Move[] = [...movesFor('phone_look', v), { at: 30, do: 'hold', hold: 'phone_ear', prop: 'phone', hand: 'right' },
            { at: 60, do: 'hold', hold: 'none' }];
        // a jump = a step far bigger than the steps around it (a fast move is fine), or more than 0.1 of the height
        const steps: Array<{ f: number; ph: number; el: number; Hr: number }> = [];
        let last: { at: Pt; el: Pt } | null = null;
        for (let f = 0; f < 90; f++) {
            const { held, joint, Hr } = frameOf(m, moves, f);
            const ph = held.find((p) => p.prop === 'phone' && p.opacity > 0.05);
            const el = joint('forearm_r'), el2 = joint('forearm_l');
            const elbow: Pt = [el[0] + el2[0], el[1] + el2[1]];
            if (ph && last) steps.push({ f, ph: Math.hypot(ph.at[0] - last.at[0], ph.at[1] - last.at[1]), el: Math.hypot(elbow[0] - last.el[0], elbow[1] - last.el[1]), Hr });
            last = ph ? { at: ph.at, el: elbow } : null;
        }
        steps.forEach((s0, i) => {
            const near = [steps[i - 1], steps[i + 1]].filter(Boolean).map((x) => x.ph);
            const nearEl = [steps[i - 1], steps[i + 1]].filter(Boolean).map((x) => x.el);
            assert(s0.ph < 0.1 * s0.Hr, `${name} ${v} f${s0.f}: the phone moves ${(s0.ph / s0.Hr).toFixed(3)} of the height in a frame`);
            assert(s0.ph < 2.5 * Math.max(...near, 0.004 * s0.Hr), `${name} ${v} f${s0.f}: the phone jumps (${s0.ph.toFixed(1)} vs ${near.map((x) => x.toFixed(1))})`);
            assert(s0.el < 2.5 * Math.max(...nearEl, 0.006 * s0.Hr), `${name} ${v} f${s0.f}: an elbow flips (${s0.el.toFixed(1)} vs ${nearEl.map((x) => x.toFixed(1))})`);
        });
    }
});
