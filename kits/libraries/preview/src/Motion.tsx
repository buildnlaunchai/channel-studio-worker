// MotionPreview (12 s, 1920 x 1080): characters that move, made only from
// moves (rig-core's planMoves; the plan's scenes[].characters[].motion).
//
// The first frames library (one with a walk cycle) walks in from the left on
// its real walk cycle, stops, waves and talks (its talk pose), then turns
// and runs off on its run cycle. The DIT seed's first parts-library member (a parts
// library) walks in from the right beside it, gliding with a step bob and a
// slight lean, answers (its mouth moves), and stays. Which libraries take
// part comes from the registry, so nothing here names one.
//
// FootCheck: a frames character alone on a transparent stage, for measuring
// (in rendered frames) that its planted foot holds still while it walks.
import React from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { LibraryActor, getLibrary, libraryIds, isFrames, speechFromWords, type Move, type RigManifest } from '../../LibraryRig';
import { castActor, type Cast } from '../../cast';
import seed from '../../seeds/dit.json';

export const MOTION_FRAMES = 360;
const INK = '#3B3A36';
const FONT = 'Helvetica, Arial, sans-serif';
const FLOOR = 860;

const framesLibrary = (): RigManifest | null => {
    const id = libraryIds().find((l) => isFrames(getLibrary(l)) && getLibrary(l).roles?.walk);
    return id ? getLibrary(id) : null;
};

// "Hi! I'm on my way out, see you soon." and the answer "Take care out there."
const HELLO = [[0.0, 0.3], [0.4, 0.55], [0.6, 0.75], [0.8, 0.95], [1.0, 1.2], [1.25, 1.45], [1.6, 1.8], [1.85, 2.2]].map(([start, end]) => ({ start, end }));
const ANSWER = [[0.0, 0.3], [0.35, 0.6], [0.65, 0.95], [1.0, 1.35]].map(([start, end]) => ({ start, end }));

export const SAY_AT = 150;
export const ANSWER_AT = 230;

export const kenneyMoves: Move[] = [
    { at: 12, do: 'enter', from: 'left', x: 0.36 },
    { at: 100, do: 'action', action: 'wave', frames: 48 },
    { at: 285, do: 'exit', to: 'left', gait: 'run' },
];
export const peepMoves: Move[] = [
    { at: 40, do: 'enter', from: 'right', x: 0.62 },
];

export const MotionPreview: React.FC = () => {
    const frame = useCurrentFrame();
    const { fps, width } = useVideoConfig();
    const fm = framesLibrary();
    const cast = seed as unknown as Cast;
    // the seed's first member of a parts library (it glides); rig members walk in RigPreview
    const agent = cast.characters.find((c) => !getLibrary(c.library).kind || getLibrary(c.library).kind === 'parts') || cast.characters[0];
    const H = 520;
    const peepH = 600;
    const kParts = fm ? { ...fm.defaults } : null;
    return (
        <AbsoluteFill style={{ background: '#EFE9DD', overflow: 'hidden' }}>
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR, bottom: 0, background: '#E2DACB' }} />
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR - 3, height: 6, background: INK }} />
            <div style={{ position: 'absolute', top: 46, width: '100%', textAlign: 'center', font: `700 38px ${FONT}`, letterSpacing: 6, color: INK }}>
                CHARACTERS THAT MOVE
            </div>
            {fm && kParts ? (
                <LibraryActor library={fm.library} parts={kParts} moves={kenneyMoves} stageWidth={width} floorY={FLOOR} height={H}
                    seed={5} speech={speechFromWords(HELLO, fps, SAY_AT)} />
            ) : null}
            <LibraryActor {...castActor(cast, agent.key, peepMoves)} stageWidth={width} floorY={FLOOR} height={peepH}
                speech={speechFromWords(ANSWER, fps, ANSWER_AT)} />
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR + 40, textAlign: 'center', font: `400 24px ${FONT}`, color: INK }}>
                {fm ? `${fm.name}: real walk and run cycles, feet locked to the floor · ` : ''}{getLibrary(agent.library).name}: glides with a step bob and a lean
            </div>
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR + 84, textAlign: 'center', font: `400 20px ${FONT}`, color: '#6B675E' }}>
                {[fm?.credit, getLibrary(agent.library).credit].filter(Boolean).join(' · ')}
            </div>
            <div style={{ position: 'absolute', right: 24, bottom: 16, font: `400 18px ${FONT}`, color: '#8A857A' }}>frame {frame}</div>
        </AbsoluteFill>
    );
};

/** A frames character alone on a transparent stage (walks right, then runs back), for measuring that its planted foot holds still. */
export const FOOT_FRAMES = 150;
export const FootCheck: React.FC = () => {
    const { width } = useVideoConfig();
    const fm = framesLibrary();
    if (!fm) return null;
    const moves: Move[] = [{ at: 0, do: 'place', x: 0.12, face: 'right' }, { at: 0, do: 'walk_to', x: 0.7 }, { at: 0, do: 'run_to', x: 0.1 }];
    return <LibraryActor library={fm.library} parts={{ ...fm.defaults }} moves={moves} stageWidth={width} floorY={560} height={512} sway={0} />;
};
