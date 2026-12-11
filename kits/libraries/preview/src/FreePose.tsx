// FreePosePreview (12 Dec 2026): free poses — no fixed actions. The rig character walks in, sits down on the floor,
// reaches up for something, makes swimming strokes, then lies down: every one of them is keys of angles, reaches and
// the body (rig-core FreePoseKey), written here the way Claude writes them in a plan.
import React from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { LibraryActor, getLibrary, libraryIds, isRig, movesFromPlan, type RigManifest } from '../../LibraryRig';

export const FREE_POSE_FRAMES = 480;
const INK = '#3B3A36';
const FLOOR = 900;

const rigLibrary = (): RigManifest | null => {
    const id = libraryIds().find((l) => isRig(getLibrary(l)));
    return id ? getLibrary(id) : null;
};

export const FREE_POSE_MOTION = [
    { at_s: 0, do: 'enter', from: 'left', x: 0.45 },
    // sits down on the floor: hips down to the floor, feet flat in front, hands on the floor behind
    { at_s: 4, do: 'pose', for_s: 3, keys: [
        { t_s: 0 },
        { t_s: 0.9, body: { dy: 0.34 }, angles: { torso: -8, head: 6 },
          reach: [{ end: 'foot_r', at: [0.3, 0], from: 'ground' }, { end: 'foot_l', at: [0.26, 0], from: 'ground' },
                  { end: 'hand_r', at: [-0.12, 0], from: 'ground' }, { end: 'hand_l', at: [-0.1, 0], from: 'ground' }] },
        { t_s: 2.4, body: { dy: 0.34 }, angles: { torso: -10, head: 10 },
          reach: [{ end: 'foot_r', at: [0.3, 0], from: 'ground' }, { end: 'foot_l', at: [0.26, 0], from: 'ground' },
                  { end: 'hand_r', at: [-0.12, 0], from: 'ground' }, { end: 'hand_l', at: [-0.1, 0], from: 'ground' }] },
    ] },
    // stands and reaches up high with the right hand, on tiptoe
    { at_s: 7.4, do: 'pose', for_s: 2.4, keys: [
        { t_s: 0 },
        { t_s: 0.6, body: { dy: -0.03 }, angles: { head: -15 }, reach: [{ end: 'hand_r', at: [0.08, -0.42], from: 'shoulder' }], attach: [{ prop: 'cup', bone: 'hand_r' }] },
        { t_s: 1.6, body: { dy: -0.04 }, angles: { head: -18 }, reach: [{ end: 'hand_r', at: [0.1, -0.44], from: 'shoulder' }], attach: [{ prop: 'cup', bone: 'hand_r' }] },
    ] },
    // swimming strokes: arms over and over, the body tipped forward
    { at_s: 10, do: 'pose', for_s: 3, keys: [
        { t_s: 0 },
        { t_s: 0.4, body: { turn: 25 }, angles: { upper_arm_r: -170, upper_arm_l: 20, head: -10 } },
        { t_s: 0.9, body: { turn: 25 }, angles: { upper_arm_r: 30, upper_arm_l: -170, head: -10 } },
        { t_s: 1.4, body: { turn: 25 }, angles: { upper_arm_r: -170, upper_arm_l: 20, head: -10 } },
        { t_s: 1.9, body: { turn: 25 }, angles: { upper_arm_r: 30, upper_arm_l: -170, head: -10 } },
    ] },
    // lies down to sleep: the body turned flat on the floor, eyes shut
    { at_s: 13.2, do: 'pose', for_s: 2.6, keys: [
        { t_s: 0 },
        { t_s: 1.0, body: { turn: -90, dy: 0.42 }, angles: { head: 10 }, states: { eye: 'closed' }, still: true },
        { t_s: 2.0, body: { turn: -90, dy: 0.42 }, angles: { head: 12 }, states: { eye: 'closed' }, still: true },
    ] },
];

const CUP = { cup: { node: <svg viewBox='0 0 40 40' width='100%' height='100%'><path d='M6 8h24v20a8 8 0 0 1-8 8h-8a8 8 0 0 1-8-8z' fill='#c0392b' stroke={INK} strokeWidth={2} /></svg>, size: [0.09, 0.09] as [number, number] } };

export const FreePosePreview: React.FC = () => {
    const frame = useCurrentFrame();
    const { fps, width } = useVideoConfig();
    const m = rigLibrary();
    if (!m) return <AbsoluteFill style={{ background: '#EFE9DD' }} />;
    const moves = movesFromPlan(FREE_POSE_MOTION as never, fps);
    const label = frame < 120 ? 'walks in' : frame < 222 ? 'sits on the floor' : frame < 300 ? 'reaches up' : frame < 396 ? 'swims' : 'lies down to sleep';
    return (
        <AbsoluteFill style={{ background: '#EFE9DD', overflow: 'hidden' }}>
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR, bottom: 0, background: '#E2DACB' }} />
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR - 3, height: 6, background: INK }} />
            <LibraryActor library={m.library} parts={{ ...m.defaults }} heldProps={CUP} moves={moves} stageWidth={width} floorY={FLOOR} height={700} seed={7} />
            <div style={{ position: 'absolute', top: 40, width: '100%', textAlign: 'center', font: '700 40px Helvetica, Arial, sans-serif', color: INK }}>
                FREE POSE · {label}
            </div>
        </AbsoluteFill>
    );
};
