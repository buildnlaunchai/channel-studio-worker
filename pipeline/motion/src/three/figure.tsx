// Look: 3D: the skeleton of a person (or a robot, a bear on two legs): joints, balance, walking, breathing and blinking.
// It has NO body: every figure is designed for its video and drawn by you, part by part, on these joints (`draw`).
// The legs are driven by the distance walked, so a planted foot never slides.
import React from 'react';
import * as THREE from 'three';
import { useWorld } from './world';
import { alongPath, clamp, gaitPose, legDrop, mix, noise2, smooth, type Gait, type V3, type Walk } from './math3';

/** Joint angles in degrees. shoulder: + = forward/up, out = away from the body; hip + = forward. */
export type Pose3 = { armL?: { shoulder?: number; out?: number; elbow?: number }; armR?: { shoulder?: number; out?: number; elbow?: number }; legL?: { hip?: number; knee?: number; out?: number }; legR?: { hip?: number; knee?: number; out?: number }; lean?: number; twist?: number; head?: { turn?: number; nod?: number; tilt?: number } };
const REST: Pose3 = { armL: { shoulder: 2, out: 7, elbow: 12 }, armR: { shoulder: 2, out: 7, elbow: 12 } };
/** One thing the figure does from frame `from` on: hold a pose of your own, or go along `go` walking or running until `to`. */
export type Act3 = { from: number; to?: number; pose?: Pose3; go?: V3[]; gait?: Gait; turn?: number };

const flat = (p: Pose3) => [p.armL?.shoulder ?? 0, p.armL?.out ?? 6, p.armL?.elbow ?? 10, p.armR?.shoulder ?? 0, p.armR?.out ?? 6, p.armR?.elbow ?? 10, p.legL?.hip ?? 0, p.legL?.knee ?? 2, p.legL?.out ?? 2, p.legR?.hip ?? 0, p.legR?.knee ?? 2, p.legR?.out ?? 2, p.lean ?? 0, p.twist ?? 0, p.head?.turn ?? 0, p.head?.nod ?? 0, p.head?.tilt ?? 0];
const rad = (d: number) => (d * Math.PI) / 180;

/** Where the figure is and how it stands at frame f (also useful to make the camera follow it). */
export function figureAt(acts: Act3[], f: number, start: V3, turn0: number, height: number, rest3: Pose3 = REST, walk: Walk = {}): { at: V3; turn: number; pose: number[] } {
    let at = start, turn = rad(turn0), pose = flat(rest3);
    for (const a of [...acts].sort((x, y) => x.from - y.from)) {
        if (f < a.from) break;
        const k = smooth((f - a.from) / 9);      // 9 frames to change over
        if (a.go) {
            const path = [at, ...a.go], len = alongPath(path, 0).length, end = a.to ?? a.from + 60, p = clamp((f - a.from) / Math.max(1, end - a.from));
            const ramp = 0.12, d = len * (p < ramp ? (p * p) / (2 * ramp) : p > 1 - ramp ? 1 - ramp - ((1 - p) ** 2) / (2 * ramp) : p - ramp / 2) / (1 - ramp);
            const g = gaitPose(a.gait ?? 'walk', d, height, walk), to = alongPath(path, d), out = smooth((f - end) / 9);
            const now = flat({ armL: { ...g.armL, out: rest3.armL?.out ?? 6 }, armR: { ...g.armR, out: rest3.armR?.out ?? 6 }, legL: g.legL, legR: g.legR, lean: g.lean, twist: g.twist }), rest = flat(rest3);
            pose = now.map((v, i) => mix(mix(pose[i], v, k), rest[i], out));
            at = to.at; turn = turnTo(turn, to.turn, k);
        } else pose = flat(a.pose ?? rest3).map((v, i) => mix(pose[i], v, k));
        if (a.turn != null) turn = turnTo(turn, rad(a.turn), k);
    }
    return { at, turn, pose };
}
const turnTo = (a: number, b: number, k: number) => a + (((((b - a) % (2 * Math.PI)) + 3 * Math.PI) % (2 * Math.PI)) - Math.PI) * k;


/** The bones, as shares of the height: this is the character's silhouette, so design it (long legs, a big head, a short neck…). */
export type Bones = { thigh: number; shin: number; foot: number; torso: number; upper: number; fore: number; neck: number; shoulders: number; hips: number };
export type Side = 1 | -1;                                  // 1 = the figure's left
/** Draw each part at its joint, in metres (`len` = that bone's length). Limbs hang down (−y) from the joint; torso, neck and head go up; the face looks to +z. */
export type Draw = {
    pelvis?: () => React.ReactNode; torso: (len: number) => React.ReactNode; neck?: (len: number) => React.ReactNode; head: (face: Face) => React.ReactNode;
    upper: (len: number, side: Side) => React.ReactNode; fore: (len: number, side: Side) => React.ReactNode; hand?: (side: Side) => React.ReactNode;
    thigh: (len: number, side: Side) => React.ReactNode; shin: (len: number, side: Side) => React.ReactNode; foot?: (len: number, side: Side) => React.ReactNode;
    /** On the hips, over the legs: a skirt, a long coat's tail, a belt. `open` = how far the legs are apart, 0..1. */
    over?: (open: number) => React.ReactNode;
};
/** What a living face does by itself: lids 0 (closed)..1, small eye movements −1..1. The mood and the mouth are yours. */
export type Face = { lids: number; lookX: number; lookY: number };
export type Figure3DProps = { height: number; bones: Bones; draw: Draw; at?: V3; turn?: number; acts?: Act3[]; rest?: Pose3; walk?: Walk; ground?: (x: number, z: number) => number; /** the height of the seat's top over the floor when sitting */ seat?: number; seed?: number; alive?: number };
export const Figure3D: React.FC<Figure3DProps> = ({ height: H, bones: b, draw, at = [0, 0, 0], turn = 0, acts = [], rest = REST, walk = {}, ground, seat, seed = 1, alive = 1 }) => {
    const { frame, fps } = useWorld(), w = figureAt(acts, frame, at, turn, H, rest, walk), p = w.pose, t = frame / fps;
    const thigh = H * b.thigh, shin = H * b.shin, foot = H * b.foot, torso = H * b.torso;
    const breath = Math.sin(t * 1.7 + seed) * 0.006 * alive, sway = noise2(t * 0.35, seed * 3.3) * 1.2 * alive;
    const drop = Math.max(legDrop({ hip: p[6], knee: p[7] }, thigh, shin), legDrop({ hip: p[9], knee: p[10] }, thigh, shin));
    const down = smooth((Math.min(p[6], p[9]) - 45) / 40), hipY = mix(foot + drop, seat ?? foot + shin, down);
    const floor = ground ? ground(w.at[0], w.at[2]) : w.at[1];
    const beat = Math.floor((frame + seed * 47) / 46), face: Face = { lids: (frame + seed * 47) % 113 < 4 ? 0.08 : 1, lookX: noise2(beat * 3.1, seed) * 0.5 * alive, lookY: noise2(beat * 5.7, seed + 9) * 0.25 * alive };
    const leg = (side: Side, hip: number, knee: number, out: number) => (
        <group position={[(side * H * b.hips) / 2, 0, 0]} rotation={new THREE.Euler(rad(-hip), 0, rad(side * out), 'ZXY')}>
            {draw.thigh(thigh, side)}
            <group position={[0, -thigh, 0]} rotation={[rad(knee), 0, 0]}>{draw.shin(shin, side)}
                <group position={[0, -shin, 0]} rotation={[rad(clamp(hip - knee, -40, 25)), 0, 0]}>{draw.foot?.(foot, side)}</group></group>
        </group>);
    const arm = (side: Side, sh: number, out: number, el: number) => (
        <group position={[(side * H * b.shoulders) / 2, torso * 0.94, 0]} rotation={new THREE.Euler(rad(-sh), 0, rad(side * out), 'ZXY')}>
            {draw.upper(H * b.upper, side)}
            <group position={[0, -H * b.upper, 0]} rotation={[rad(-el), 0, 0]}>{draw.fore(H * b.fore, side)}<group position={[0, -H * b.fore, 0]}>{draw.hand?.(side)}</group></group>
        </group>);
    return (
        <group position={[w.at[0], floor, w.at[2]]} rotation={[0, w.turn, 0]}>
            <group position={[0, hipY, 0]} rotation={[0, rad(p[13]) * 0.4, 0]}>
                {leg(1, p[6], p[7], p[8])}{leg(-1, p[9], p[10], p[11])}{draw.pelvis?.()}{draw.over?.(clamp(Math.abs(p[6] - p[9]) / 70))}
                <group rotation={[rad(p[12] + sway * 0.4), -rad(p[13]) * 1.4, rad(sway * 0.5)]}>
                    <group scale={[1 + breath, 1, 1 + breath * 2]}>{draw.torso(torso)}</group>
                    {arm(1, p[0], p[1], p[2] + sway)}{arm(-1, p[3], p[4], p[5] - sway)}
                    <group position={[0, torso, 0]}>{draw.neck?.(H * b.neck)}
                        <group position={[0, H * b.neck, 0]} rotation={new THREE.Euler(rad(p[15] - p[12] * 0.7 + sway), rad(p[14]), rad(p[16]), 'YXZ')}>{draw.head(face)}</group></group>
                </group>
            </group>
        </group>
    );
};
