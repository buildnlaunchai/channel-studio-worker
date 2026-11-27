// Rig libraries (kind "rig": cut-out characters on bones).
//
// RigPreview (1920 x 1080): the first rig library's default character, made
// only from moves (rig-core's planMoves, as a plan's scenes[].characters[].motion):
// it walks in (side view), stops, turns to the front, says a short line with
// lip sync (mouth shapes from the line's word times) and an open-palm
// gesture, blinks on its own, looks suspicious, writes on its clipboard, then
// turns and walks off. The caption under it names what it is doing.
//
// Sheet-<id>-expressions: every expression in every view, and the mouth
// shapes lip sync uses. Sheet-<id>-actions: every gesture in every view and
// eight frames of the walk. RigFootCheck: the character alone on a
// transparent stage, walking, for measuring that the planted foot holds
// still. Which library takes part comes from the registry; nothing here
// names one.
import React from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import {
    LibraryActor, LibraryRig, getLibrary, isRig, libraryIds, planMoves, rigOf, visemesFromWords, type Move, type MotionPlan, type RigManifest,
} from '../../LibraryRig';

const INK = '#3B3A36';
const FONT = 'Helvetica, Arial, sans-serif';

export const rigLibrary = (): RigManifest | null => {
    const id = libraryIds().find((l) => isRig(getLibrary(l)));
    return id ? getLibrary(id) : null;
};

// The line, as TTS word times (seconds from the line's start): "Something about this file doesn't add up."
export const LINE = 'Something about this file doesn’t add up.';
export const LINE_WORDS = [
    ['Something', 0.0, 0.42], ['about', 0.46, 0.72], ['this', 0.76, 0.93], ['file', 0.97, 1.34],
    ['doesn’t', 1.42, 1.74], ['add', 1.78, 2.0], ['up', 2.04, 2.32],
].map(([word, start, end]) => ({ word: String(word), start: Number(start), end: Number(end) }));

export const RIG_FRAMES = 390;
export const SAY_AT = 104;
export const rigMoves: Move[] = [
    { at: 10, do: 'enter', from: 'left', x: 0.42 },
    { at: 70, do: 'face', dir: 'front' },
    { at: 100, do: 'action', action: 'open_palm', frames: 56 },
    { at: 172, do: 'expression', expression: 'suspicious' },
    { at: 186, do: 'action', action: 'write', frames: 84 },
    { at: 280, do: 'expression', expression: 'neutral' },
    { at: 286, do: 'exit', to: 'right' },
];

/** What the figure is doing at a frame, in words (from the schedule). */
const doing = (plan: MotionPlan, frame: number): string => {
    let out = 'stands';
    for (const s of plan.segs) {
        if (frame < s.start) break;
        if (s.kind === 'expression') { out = s.expression === 'neutral' ? 'relaxes' : `looks ${s.expression}`; continue; }
        if (frame >= s.end) { if (s.kind === 'gait' && s.exit) out = 'has walked off'; continue; }
        if (s.kind === 'gait') out = s.enter ? 'walks in (three-quarter view)' : s.exit ? 'walks off' : 'walks';
        else if (s.kind === 'turn') out = s.toView !== s.fromView ? `turns to the ${s.toView === 'front' ? 'front' : 'side'}` : 'turns';
        else if (s.kind === 'action') out = s.action === 'write' ? 'writes on the clipboard' : s.action.replace(/_/g, ' ');
    }
    return out;
};

export const RigPreview: React.FC = () => {
    const frame = useCurrentFrame();
    const { fps, width } = useVideoConfig();
    const m = rigLibrary();
    if (!m) return <AbsoluteFill style={{ background: '#EFE9DD' }} />;
    const parts = { ...m.defaults };
    const H = 780;
    const FLOOR = 900;
    const plan = planMoves(rigMoves, { manifest: m, parts, fps, stageWidth: width, height: H });
    const lipSync = visemesFromWords(LINE_WORDS, fps, SAY_AT);
    const lineOn = frame >= SAY_AT - 4 && frame < SAY_AT + Math.round(2.6 * fps);
    const name = m.parts[m.types[0].id][parts[m.types[0].id]].name;
    return (
        <AbsoluteFill style={{ background: '#EFE9DD', overflow: 'hidden' }}>
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR, bottom: 0, background: '#E2DACB' }} />
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR - 3, height: 6, background: INK }} />
            <div style={{ position: 'absolute', top: 40, width: '100%', textAlign: 'center', font: `700 38px ${FONT}`, letterSpacing: 6, color: INK }}>
                {name.toUpperCase()} · CUT-OUT RIG
            </div>
            <LibraryActor library={m.library} parts={parts} moves={rigMoves} plan={plan} stageWidth={width} floorY={FLOOR} height={H}
                seed={7} lipSync={lipSync} />
            {lineOn ? (
                <div style={{ position: 'absolute', left: 0, right: 0, top: 120, textAlign: 'center', font: `600 40px ${FONT}`, color: INK }}>
                    “{LINE}”
                </div>
            ) : null}
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR + 34, textAlign: 'center', font: `400 28px ${FONT}`, color: INK }}>
                {name} {doing(plan, frame)}
            </div>
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR + 84, textAlign: 'center', font: `400 20px ${FONT}`, color: '#6B675E' }}>
                {m.credit} · real walk (feet planted), gestures, blinks, expressions, lip sync from word times
            </div>
            <div style={{ position: 'absolute', right: 24, bottom: 16, font: `400 18px ${FONT}`, color: '#8A857A' }}>frame {frame}</div>
        </AbsoluteFill>
    );
};

const Label: React.FC<{ children: React.ReactNode; size?: number }> = ({ children, size = 26 }) => (
    <div style={{ font: `600 ${size}px ${FONT}`, color: '#333', textAlign: 'center', marginTop: 6 }}>{children}</div>
);

/** A head-and-shoulders crop of the character (the top `crop` of a figure drawn `h` tall). */
const Bust: React.FC<{ m: RigManifest; view: string; expression?: string; mouth?: string; h?: number; crop?: number; w?: number }> = ({ m, view, expression, mouth, h = 1500, crop = 0.3, w = 400 }) => {
    const fam = m.families[Object.keys(m.families)[0]];
    const fw = (h * fam.view[2]) / fam.view[3];
    const lipSync = mouth ? [{ from: 0, to: 1, shape: mouth }] : undefined;
    return (
        <div style={{ width: w, height: h * crop, overflow: 'hidden', position: 'relative', background: '#F7F3EA', borderRadius: 12 }}>
            <LibraryRig library={m.library} parts={{ ...m.defaults, view }} view={view} expression={expression} lipSync={lipSync}
                height={h} sway={0} blink={false} style={{ position: 'absolute', left: (w - fw) / 2, top: -h * 0.005 }} />
        </div>
    );
};

export const expressionSheetSize = () => ({ width: 2900, height: 1720 });

export const ExpressionSheet: React.FC<{ library: string }> = ({ library }) => {
    const m = getLibrary(library);
    const { rig } = rigOf(m, m.defaults);
    const exprs = Object.keys((rig.face && rig.face.expressions) || {});
    const views = Object.keys(rig.views);
    const visemes = Object.keys((rig.face && rig.face.visemes) || {});
    return (
        <AbsoluteFill style={{ background: '#EDE7DA', padding: 30 }}>
            <div style={{ font: `700 34px ${FONT}`, color: INK, marginBottom: 14 }}>{m.name}: expressions (eyes, brows and mouth together), every view</div>
            {views.map((v) => (
                <div key={v} style={{ display: 'flex', gap: 18, marginBottom: 16 }}>
                    {exprs.map((e) => (
                        <div key={e}><Bust m={m} view={v} expression={e} /><Label>{e} · {rig.views[v].label.toLowerCase()}</Label></div>
                    ))}
                </div>
            ))}
            <div style={{ font: `700 30px ${FONT}`, color: INK, margin: '10px 0 10px' }}>Lip sync: the mouth shape for each sound class (from the voice&apos;s word times)</div>
            <div style={{ display: 'flex', gap: 10 }}>
                {visemes.map((s) => (
                    <div key={s}><Bust m={m} view={views[0]} mouth={s} h={1500} crop={0.2} w={290} /><Label size={22}>{s} → {rig.face?.visemes[s]}</Label></div>
                ))}
            </div>
        </AbsoluteFill>
    );
};

export const rigActionSheetSize = (library: string) => {
    const m = getLibrary(library);
    const { rig } = rigOf(m, m.defaults);
    const poses = Object.keys(rig.poses || {}).length + 1;
    return { width: 3000, height: (Object.keys(rig.views).length + 1) * 640 + 80 + (poses > 6 ? 640 : 0) };
};

export const RigActionSheet: React.FC<{ library: string }> = ({ library }) => {
    const m = getLibrary(library);
    const { rig } = rigOf(m, m.defaults);
    const acts = Object.entries(m.actions || {}).filter(([, a]) => a.pose && rig.poses && rig.poses[a.pose]);
    const views = Object.keys(rig.views);
    const walk = m.roles?.walk;
    const n = walk && m.actions && m.actions[walk].gait && rig.gaits ? rig.gaits[m.actions[walk].gait as string].frames : 0;
    const H = 560;
    return (
        <AbsoluteFill style={{ background: '#F4F1EA', padding: 30 }}>
            {views.map((v) => (
                <div key={v} style={{ display: 'flex', gap: 10, height: 640 }}>
                    {[['idle', null] as [string, null], ...acts].map(([id]) => (
                        <div key={id} style={{ width: 460, display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                            <LibraryRig library={library} parts={{ ...m.defaults, view: v }} view={v} action={id === 'idle' ? undefined : id} actionFrame={24}
                                height={H} sway={0} blink={false} debug />
                            <Label>{id.replace(/_/g, ' ')} · {rig.views[v].label.toLowerCase()}</Label>
                        </div>
                    ))}
                </div>
            ))}
            {walk && n ? (
                <div style={{ display: 'flex', gap: 0, height: 640 }}>
                    {Array.from({ length: 8 }, (_, i) => Math.round((i * n) / 8)).map((k) => (
                        <div key={k} style={{ width: 360, display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                            <LibraryRig library={library} parts={{ ...m.defaults }} action={walk} actionStep={k} height={H} sway={0} blink={false} debug />
                            <Label>walk {k}/{n}</Label>
                        </div>
                    ))}
                </div>
            ) : null}
        </AbsoluteFill>
    );
};

/** The rig character alone on a transparent stage (walks right, then back), for measuring that its planted foot holds still. */
export const RIG_FOOT_FRAMES = 150;
export const RigFootCheck: React.FC = () => {
    const { width } = useVideoConfig();
    const m = rigLibrary();
    if (!m) return null;
    const moves: Move[] = [{ at: 0, do: 'place', x: 0.12, face: 'right' }, { at: 0, do: 'walk_to', x: 0.75 }, { at: 0, do: 'walk_to', x: 0.2 }];
    return <LibraryActor library={m.library} parts={{ ...m.defaults }} moves={moves} stageWidth={width} floorY={560} height={512} sway={0} blink={false} />;
};

/** One still to check a rig character at a glance: front and three-quarter at rest, the write gesture in
 * both views (the three-quarter one tinted, so a held-out clipboard is checked under the tint filter too),
 * talking in both views, and three expressions. */
export const rigFinalSheetSize = () => ({ width: 2240, height: 1340 });

export const RigFinalSheet: React.FC<{ library: string }> = ({ library }) => {
    const m = getLibrary(library);
    const { rig } = rigOf(m, m.defaults);
    const views = Object.keys(rig.views);
    const exprs = ['suspicious', 'shocked', 'smile'].filter((e) => rig.face && rig.face.expressions[e]);
    const H = 600;
    const full: [string, string, string | undefined, string | undefined][] = [
        ...views.map((v) => [`rest · ${rig.views[v].label.toLowerCase()}`, v, undefined, undefined] as [string, string, undefined, undefined]),
        ...views.map((v, i) => [`write · ${rig.views[v].label.toLowerCase()}${i ? ' · tinted' : ''}`, v, 'write', i ? (m.tint?.presets?.[0]) : undefined] as [string, string, string, string | undefined]),
    ];
    return (
        <AbsoluteFill style={{ background: '#F4F1EA', padding: 30 }}>
            <div style={{ display: 'flex', gap: 20, height: H + 60 }}>
                {full.map(([label, v, action, tint]) => (
                    <div key={label} style={{ width: 520, display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                        <LibraryRig library={library} parts={{ ...m.defaults, view: v }} view={v} action={action} actionFrame={30}
                            tint={tint} height={H} sway={0} blink={false} />
                        <Label>{label}</Label>
                    </div>
                ))}
            </div>
            <div style={{ display: 'flex', gap: 18, marginTop: 20 }}>
                {views.map((v) => (
                    <div key={`talk-${v}`}><Bust m={m} view={v} mouth="ah" /><Label>talking (ah) · {rig.views[v].label.toLowerCase()}</Label></div>
                ))}
                {exprs.map((e, i) => (
                    <div key={e}><Bust m={m} view={views[i % views.length]} expression={e} /><Label>{e} · {rig.views[views[i % views.length]].label.toLowerCase()}</Label></div>
                ))}
            </div>
        </AbsoluteFill>
    );
};
