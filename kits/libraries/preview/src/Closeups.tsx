// Close-ups of a rig character for checking fixes (Still `RigCloseups-<set>`): each cell draws the
// first rig library's default character in one view, doing one thing (idle, a gesture at a frame,
// a walk or run step), cropped to a region in rig units and enlarged. The sets name what they check
// (collar, joints, seam, write, hip, skirt, shoulders); nothing here names a library.
import React from 'react';
import { AbsoluteFill } from 'remotion';
import { LibraryRig, type RigManifest } from '../../LibraryRig';
import { rigLibrary } from './Rig';

type Cell = { label: string; view: string; action?: string; actionFrame?: number; actionStep?: number; actionEnd?: number; expression?: string; sway?: number; crop: [number, number, number, number] };

const steps = (gait: string, ks: number[], crop: Cell['crop']): Cell[] => ks.map((k) => ({ label: `${gait} ${k}`, view: 'three-quarter', action: gait, actionStep: k, crop }));
const both = (label: string, action: string | undefined, af: number, cropF: Cell['crop'], cropT: Cell['crop'], extra: Partial<Cell> = {}): Cell[] => [
    { label: `${label} · front`, view: 'front', action, actionFrame: af, actionEnd: action ? 400 : undefined, crop: cropF, ...extra },
    { label: `${label} · three-quarter`, view: 'three-quarter', action, actionFrame: af, actionEnd: action ? 400 : undefined, crop: cropT, ...extra },
];

export const CLOSEUP_SETS: Record<string, Cell[]> = {
    collar: [
        ...both('idle', undefined, 0, [-110, 110, 110, 250], [-110, 110, 110, 250]),
        ...both('shocked', undefined, 0, [-110, 110, 110, 250], [-110, 110, 110, 250], { expression: 'shocked' }),
        ...both('write', 'write', 30, [-110, 110, 110, 250], [-110, 110, 110, 250]),
    ],
    joints: [
        ...steps('walk', [0, 8, 16, 24], [-260, 560, 220, 1040]),
        ...steps('run', [0, 5, 10, 15], [-260, 560, 220, 1040]),
        ...both('point', 'point', 30, [-60, 160, 420, 420], [-100, 160, 380, 420]),
        ...both('fist', 'fist', 30, [-60, 160, 300, 520], [-160, 160, 200, 520]),
    ],
    seam: [
        ...both('idle', undefined, 0, [-170, 360, 170, 560], [-170, 360, 170, 560]),
        ...steps('walk', [0, 8, 16, 24], [-200, 360, 200, 640]),
    ],
    write: [
        ...both('write f10', 'write', 10, [-170, 230, 170, 470], [-40, 160, 260, 400]),
        ...both('write f20', 'write', 20, [-170, 230, 170, 470], [-40, 160, 260, 400]),
        ...both('write f26', 'write', 26, [-170, 230, 170, 470], [-40, 160, 260, 400]),
        ...both('write f33', 'write', 33, [-170, 230, 170, 470], [-40, 160, 260, 400]),
        ...both('write f54 (as in the scene: sway, suspicious)', 'write', 54, [-170, 230, 170, 470], [-40, 160, 260, 400], { sway: 1, expression: 'suspicious', actionEnd: 84 }),
    ],
    hip: [
        ...both('hand on hip', 'hand_on_hip', 30, [-260, 140, 200, 620], [-260, 140, 200, 620]),
        ...both('idle', undefined, 0, [-260, 140, 200, 620], [-260, 140, 200, 620]),
    ],
    skirt: [
        ...steps('walk', [0, 4, 8, 12, 16, 20, 24, 28], [-330, 380, 300, 1040]),
        ...steps('run', [0, 3, 6, 10, 13, 16], [-330, 380, 300, 1040]),
    ],
    shoulders: [
        ...both('idle', undefined, 0, [-170, 150, 170, 360], [-170, 150, 170, 360]),
        ...both('point', 'point', 30, [-170, 150, 260, 360], [-170, 150, 260, 360]),
        ...both('open palm', 'open_palm', 30, [-170, 120, 260, 360], [-170, 120, 260, 360]),
        ...steps('walk', [0, 16], [-170, 150, 170, 360]),
    ],
};

const CELL_W = 520;
const CELL_H = 520;
const COLS = 4;
export const closeupSize = (set: string) => {
    const n = (CLOSEUP_SETS[set] || []).length;
    return { width: COLS * (CELL_W + 16) + 32, height: Math.max(1, Math.ceil(n / COLS)) * (CELL_H + 52) + 32 };
};

const Cut: React.FC<{ m: RigManifest; c: Cell }> = ({ m, c }) => {
    const fam = m.families[Object.keys(m.families)[0]];
    const [vx, vy, vw, vh] = fam.view;
    const [x0, y0, x1, y1] = c.crop;
    const k = Math.min(CELL_W / (x1 - x0), CELL_H / (y1 - y0));
    const H = vh * k;
    return (
        <div style={{ width: CELL_W, height: CELL_H, overflow: 'hidden', position: 'relative', background: '#F7F3EA', borderRadius: 10 }}>
            <LibraryRig library={m.library} parts={{ ...m.defaults, view: c.view }} view={c.view} action={c.action} actionFrame={c.actionFrame}
                actionStep={c.actionStep} actionEnd={c.actionEnd} expression={c.expression} height={H} sway={c.sway ?? 0} blink={false} seed={7}
                style={{ position: 'absolute', left: -(x0 - vx) * k, top: -(y0 - vy) * k }} />
        </div>
    );
};

export const RigCloseups: React.FC<{ set: string }> = ({ set }) => {
    const m = rigLibrary();
    if (!m) return null;
    return (
        <AbsoluteFill style={{ background: '#E6E0D3', padding: 16, display: 'grid', gridTemplateColumns: `repeat(${COLS}, ${CELL_W}px)`, gap: 16, alignContent: 'start' }}>
            {(CLOSEUP_SETS[set] || []).map((c, i) => (
                <div key={i}>
                    <Cut m={m} c={c} />
                    <div style={{ font: '600 22px Helvetica, Arial, sans-serif', color: '#333', textAlign: 'center', marginTop: 6 }}>{c.label}</div>
                </div>
            ))}
        </AbsoluteFill>
    );
};
