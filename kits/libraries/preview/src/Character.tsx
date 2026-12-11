// Contract 28: the still preview of a new character (every source ends here), its thumbnails, the
// lip-sync strip, and a parts sheet drawn from SVG. All are Stills (one frame, never a video).
//
// CharacterSheet: front and three-quarter at rest, its gestures and a walk and run step, the nine
// Rhubarb mouths (talking), its expressions and a blink — the picture a person approves or
// regenerates in Studio › Characters › New character. The character is either an installed
// library's (props.library + parts) or a built one (props.manifest: the one-character rig library
// tools/character_build.py writes; its files are served from Remotion's public dir).
// CharacterThumb: one view at rest on a transparent background (the builder's grid thumbnails).
// LipSyncStrip: a line's mouth over time (Rhubarb cues, else the word times), one tile per step.
// SvgSheet: an SVG picture (a Freestyle design laid out as a parts sheet) as a PNG.
//
// Rendered by kits/libraries/preview/render-character.mjs (bundled once, then each still).
import React, { useLayoutEffect, useRef, useState } from 'react';
import { AbsoluteFill, Img, continueRender, delayRender, staticFile, useCurrentFrame } from 'remotion';
import { getLibrary, libraryAsset } from '../../LibraryRig';
import {
    RHUBARB_SHAPES, RigActor, RigFigure, applyAffine, characterActions, planMoves, type Move, blinkIndex, isBlinking, isFrames, isRig, lipSyncFor, rigOf, rigPose, type AssetUrl, type ImgLike, type MouthCue, type RigManifest, type Viseme, movesFromPlan,
} from '../../rig-core';

const INK = '#2F2C28';
const FONT = 'Helvetica, Arial, sans-serif';
const RemotionImg: ImgLike = ({ src, alt, style }) => <Img src={src} alt={alt} style={style} />;

export type CharacterSource = {
    library?: string; manifest?: RigManifest; parts?: Record<string, string>; tint?: string | null;
    /** A built character's folder under the bundle's public dir (render-character.mjs copies its files there). */
    base?: string;
};

/** The manifest, the asset URLs and the default parts of the character to draw. */
const resolve = (p: CharacterSource): { m: RigManifest; assetUrl: AssetUrl; parts: Record<string, string> } => {
    if (p.manifest) {
        const base = p.base ? `${p.base.replace(/\/+$/, '')}/` : '';
        return { m: p.manifest, assetUrl: (f: string) => staticFile(base + f), parts: { ...p.manifest.defaults, ...(p.parts || {}) } };
    }
    const m = getLibrary(p.library as string);
    return { m, assetUrl: libraryAsset(p.library as string), parts: { ...m.defaults, ...(p.parts || {}) } };
};

const box = (m: RigManifest, parts: Record<string, string>) => {
    const root = m.types[0].id;
    const part = m.parts[root] && m.parts[root][parts[root]];
    const fam = m.families[(part && part.family) || Object.keys(m.families)[0]];
    return fam.view;
};

type FigProps = {
    src: CharacterSource; view?: string; action?: string; actionFrame?: number; expression?: string; lipSync?: Viseme[];
    height: number; frame?: number; blink?: boolean; actionStep?: number; uid: string; style?: React.CSSProperties;
};
const Fig: React.FC<FigProps> = ({ src, view, action, actionFrame, expression, lipSync, height, frame = 0, blink, actionStep, uid, style }) => {
    const { m, assetUrl, parts } = resolve(src);
    const ps = view && isRig(m) ? { ...parts, view } : parts;
    return (
        <RigFigure manifest={m} frame={frame} parts={ps} view={isRig(m) ? view : undefined} action={action} actionFrame={actionFrame}
            actionEnd={action ? 400 : undefined} actionStep={actionStep} expression={expression} lipSync={lipSync} height={height}
            sway={0} blink={blink ?? false} tint={src.tint || undefined} uid={uid} fps={30} assetUrl={assetUrl} Img={RemotionImg} style={style} />
    );
};

/** How much of the figure's height a bust shows: a rig's head (from its piece) plus a margin; else `fallback`. */
const bustCrop = (m: RigManifest, parts: Record<string, string>, fallback: number): number => {
    if (!isRig(m)) return fallback;
    const { rig } = rigOf(m, parts);
    const v = rig.views[Object.keys(rig.views).find((x) => rig.views[x].faces === 'camera') || Object.keys(rig.views)[0]];
    const hb = v.bones.find((b) => b.id === 'head');
    const pd = hb && hb.piece ? rig.pieces[hb.piece] : null;
    if (!pd) return fallback;
    const sc = Array.isArray(pd.scale) ? pd.scale[1] : (pd.scale ?? 1);
    const vh = box(m, parts)[3];
    return Math.min(0.45, Math.max(fallback, (pd.size[1] * sc) / vh + 0.05));
};

/** An animal on four legs (manifest body "quadruped", hub batch 1). */
const isQuadruped = (m: RigManifest): boolean => (m as RigManifest & { body?: string }).body === 'quadruped';

/** An animal's head crop: the figure drawn so its head is `w` * 0.9 wide, the head's center in the tile's middle
 * (rig-core's own forward kinematics find the head at rest in that view). */
const HeadBust: React.FC<Omit<FigProps, 'height'> & { w: number; th: number }> = ({ w, th, ...rest }) => {
    const { m, parts } = resolve(rest.src);
    const view = rest.view || Object.keys(rigOf(m, parts).rig.views)[0];
    const { rig } = rigOf(m, { ...parts, view });
    const v = rig.views[view] as typeof rig.views[string] & { shift?: number };
    const placed = rigPose(rig, view, { offset: [0, v.shift || 0] });
    const hb = placed.head;
    const pd = rig.pieces[(v.bones.find((b) => b.id === 'head') || { piece: '' }).piece || ''];
    const [vx, vy, , vh] = box(m, parts);
    if (!hb || !pd) return <Bust {...rest} w={w} h={1300} crop={0.3} />;
    const [hx, hy] = applyAffine(hb.image, pd.size[0] / 2, pd.size[1] / 2);
    const [ax] = applyAffine(hb.image, 0, 0);
    const [bx] = applyAffine(hb.image, pd.size[0], 0);
    const headW = Math.abs(bx - ax) || pd.size[0];
    const h = (w * 0.9 * vh) / headW;          // the figure's height in px when the head is 0.9 of the tile's width
    const k = h / vh;
    return (
        <div style={{ width: w, height: th, overflow: 'hidden', position: 'relative', background: '#F7F3EA', borderRadius: 14 }}>
            <Fig {...rest} height={h} style={{ position: 'absolute', left: w / 2 - (hx - vx) * k, top: th * 0.52 - (hy - vy) * k }} />
        </div>
    );
};

/** A head-and-shoulders crop: the figure drawn `h` tall, the top `crop` shown in a w-wide tile. */
const Bust: React.FC<Omit<FigProps, 'height'> & { w: number; h: number; crop: number }> = ({ w, h, crop: want, ...rest }) => {
    const { m, parts } = resolve(rest.src);
    const crop = bustCrop(m, parts, want);
    h = Math.round(h * (want / crop));
    const [, , vw, vh] = box(m, parts);
    const fw = (h * vw) / vh;
    return (
        <div style={{ width: w, height: h * crop, overflow: 'hidden', position: 'relative', background: '#F7F3EA', borderRadius: 14 }}>
            <Fig {...rest} height={h} style={{ position: 'absolute', left: (w - fw) / 2, top: -h * 0.01 }} />
        </div>
    );
};

const Label: React.FC<{ children: React.ReactNode; size?: number; color?: string }> = ({ children, size = 24, color = '#333' }) => (
    <div style={{ font: `600 ${size}px ${FONT}`, color, textAlign: 'center', marginTop: 6 }}>{children}</div>
);
const Section: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => (
    <div style={{ marginTop: 22 }}>
        <div style={{ font: `700 30px ${FONT}`, color: INK, marginBottom: 10, letterSpacing: 1 }}>{title}</div>
        <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', alignItems: 'flex-end' }}>{children}</div>
    </div>
);
/** A figure in its tile, standing on the tile's floor. A pose that reaches past the tile (a raised
 *  arm, a long point) is measured once it is laid out and drawn smaller so all of it shows: the drawn
 *  pieces' boxes, not the rest view box, decide. A figure that fits is left exactly as it is. */
const Fit: React.FC<{ w: number; h: number; children: React.ReactNode }> = ({ w, h, children }) => {
    const box = useRef<HTMLDivElement | null>(null);
    const [handle] = useState(() => delayRender('fit a pose in its tile'));
    const [t, setT] = useState<string | undefined>(undefined);
    useLayoutEffect(() => {
        const el = box.current;
        try {
            if (!el) return;
            const o = el.getBoundingClientRect();
            let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
            el.querySelectorAll('img').forEach((n) => {
                const r = n.getBoundingClientRect();
                if (!r.width || !r.height) return;
                x0 = Math.min(x0, r.left - o.left); y0 = Math.min(y0, r.top - o.top);
                x1 = Math.max(x1, r.right - o.left); y1 = Math.max(y1, r.bottom - o.top);
            });
            const pad = 14;
            if (!isFinite(x0) || (x0 >= pad && y0 >= pad && x1 <= w - pad && y1 <= h)) return;
            const k = Math.min(1, (w - 2 * pad) / (x1 - x0), (h - pad) / (y1 - y0));
            const dx = (w - k * (x1 - x0)) / 2 - k * x0;
            const dy = h - k * y1;                                   // the feet stay on the tile's floor
            setT(`translate(${dx.toFixed(2)}px, ${dy.toFixed(2)}px) scale(${k.toFixed(4)})`);
        } finally {
            continueRender(handle);
        }
    }, [handle, w, h]);
    return (
        <div ref={box} style={{ position: 'relative', width: w, height: h }}>
            <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'flex-end', justifyContent: 'center', transformOrigin: '0 0', transform: t }}>
                {children}
            </div>
        </div>
    );
};

const Tile: React.FC<{ label: string; w: number; h: number; fit?: boolean; children: React.ReactNode }> = ({ label, w, h, fit, children }) => (
    <div style={{ width: w }}>
        <div style={{ width: w, height: h, background: '#F7F3EA', borderRadius: 14, display: 'flex', alignItems: 'flex-end', justifyContent: 'center', overflow: 'hidden' }}>
            {fit ? <Fit w={w} h={h}>{children}</Fit> : children}
        </div>
        <Label>{label}</Label>
    </div>
);

export type SheetProps = CharacterSource & { title?: string; subtitle?: string; note?: string };
export const CHARACTER_SHEET = { width: 2600, height: 2860 };

/** The still preview sheet of a character (any library kind; a built rig has every row). */
export const CharacterSheet: React.FC<SheetProps> = (props) => {
    const { m, parts } = resolve(props);
    const root = m.types[0].id;
    const name = (m.parts[root][parts[root]] || { name: props.title || 'Character' }).name;
    const rigged = isRig(m);
    const rig = rigged ? rigOf(m, parts).rig : null;
    const views = rig ? Object.keys(rig.views) : [undefined];
    const acts = Object.entries(m.actions || {}).filter(([id, a]) => !a.gait && !a.hop && id !== (m.roles || {}).idle && id !== (m.roles || {}).talk);
    const gestures = acts.filter(([, a]) => !rig || (a.pose && rig.poses && rig.poses[a.pose])).slice(0, 7);
    const exprs = rig ? Object.keys((rig.face && rig.face.expressions) || {}) : Object.keys((m.face && m.face.expressions) || {});
    const walk = m.roles && m.roles.walk;
    const run = m.roles && m.roles.run;
    const sideView = rig ? (Object.keys(rig.views).find((v) => rig.views[v].faces === 'side') || views[0]) : undefined;
    const frontView = rig ? (Object.keys(rig.views).find((v) => rig.views[v].faces === 'camera') || views[0]) : undefined;
    const q = isQuadruped(m);           // an animal is wide and low: shorter, wider tiles
    const BIG = q ? 520 : 900;
    const POSE = q ? 380 : 600;
    const mouthNote = rigged ? 'its own mouth for each sound' : (m.face ? 'no mouth shapes in this library: open or closed' : 'no face: it talks with its body');
    return (
        <AbsoluteFill style={{ background: '#EDE7DA', padding: 36 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
                <div style={{ font: `700 54px ${FONT}`, color: INK }}>{props.title || name}</div>
                <div style={{ font: `500 28px ${FONT}`, color: '#6B675E' }}>Still preview · not a video · Approve or Regenerate</div>
            </div>
            <div style={{ font: `400 28px ${FONT}`, color: '#4A463F', marginTop: 6 }}>{props.subtitle || m.name}{props.note ? ` · ${props.note}` : ''}</div>
            <Section title={isQuadruped(m) ? 'Side and three-quarter, at rest' : 'Front and three-quarter, at rest'}>
                {views.map((v) => (
                    <Tile key={v || 'one'} label={v ? (rig as NonNullable<typeof rig>).views[v].label : 'At rest'} w={q ? 620 : 560} h={BIG + 20} fit>
                        <Fig src={props} view={v} height={BIG} uid={`rest-${v}`} />
                    </Tile>
                ))}
                {gestures.slice(0, 3).map(([id, a]) => (
                    <Tile key={id} label={a.label} w={q ? 560 : 430} h={BIG + 20} fit>
                        <Fig src={props} view={rig && (id === 'point' || isQuadruped(m)) ? sideView : frontView} action={id} actionFrame={30} height={BIG} uid={`g-${id}`} frame={30} />
                    </Tile>
                ))}
            </Section>
            <Section title="Poses">
                {gestures.slice(3).map(([id, a]) => (
                    <Tile key={id} label={a.label} w={q ? 470 : 360} h={POSE + 10} fit>
                        <Fig src={props} view={isQuadruped(m) ? sideView : frontView} action={id} actionFrame={30} height={POSE} uid={`p-${id}`} frame={30} />
                    </Tile>
                ))}
                {walk ? (
                    <Tile label="Walk" w={q ? 470 : 360} h={POSE + 10} fit>
                        <Fig src={props} view={sideView} action={walk} actionStep={isFrames(m) ? 2 : 8} actionFrame={8} height={POSE} uid="walk" frame={8} />
                    </Tile>
                ) : null}
                {run ? (
                    <Tile label={q ? 'Trot' : 'Run'} w={q ? 470 : 360} h={POSE + 10} fit>
                        {/* a rig shows the moment that reads as a run (the back arm pumped behind, the back foot kicked up),
                            not mid-stance; actionFrame past GAIT_EASE so the still is the full stride, not the ease-in */}
                        <Fig src={props} view={sideView} action={run} actionStep={2} actionFrame={30} height={POSE} uid="run" frame={30} />
                    </Tile>
                ) : null}
            </Section>
            <Section title={`Talking: the nine Rhubarb mouths (${mouthNote})`}>
                {RHUBARB_SHAPES.map((s) => (
                    <div key={s}>
                        {isQuadruped(m) ? <HeadBust src={props} view={frontView} lipSync={[{ from: 0, to: 1, shape: s }]} w={262} th={286} uid={`m-${s}`} />
                            : <Bust src={props} view={frontView} lipSync={[{ from: 0, to: 1, shape: s }]} w={262} h={1300} crop={0.22} uid={`m-${s}`} />}
                        <Label size={26}>{s}</Label>
                    </div>
                ))}
            </Section>
            <Section title="Expressions and a blink">
                {exprs.map((e) => (
                    <div key={e}>
                        {isQuadruped(m) ? <HeadBust src={props} view={frontView} expression={e} w={262} th={286} uid={`e-${e}`} />
                            : <Bust src={props} view={frontView} expression={e} w={262} h={1300} crop={0.22} uid={`e-${e}`} />}
                        <Label size={24}>{e}</Label>
                    </div>
                ))}
                {m.face || rigged ? (
                    <div>
                        {isQuadruped(m) ? <HeadBust src={props} view={frontView} blink frame={blinkFrame(m)} w={262} th={286} uid="blink" />
                            : <Bust src={props} view={frontView} blink frame={blinkFrame(m)} w={262} h={1300} crop={0.22} uid="blink" />}
                        <Label size={24}>blink</Label>
                    </div>
                ) : null}
            </Section>
            <div style={{ position: 'absolute', left: 36, bottom: 22, font: `400 22px ${FONT}`, color: '#7A756B' }}>{m.credit}</div>
        </AbsoluteFill>
    );
};

/** A frame inside the first blink (seed 1): the eyes closed. */
const blinkFrame = (m: RigManifest): number => {
    for (let f = 0; f < 600; f++) {
        if (isRig(m) ? blinkIndex(f, 1).i === 1 : isBlinking(f, 1)) return f;
    }
    return 0;
};

export type ThumbProps = CharacterSource & { view?: string; height?: number };
export const CharacterThumb: React.FC<ThumbProps> = (props) => {
    const { m, parts } = resolve(props);
    const [, , vw, vh] = box(m, parts);
    const h = props.height || 512;
    return (
        <AbsoluteFill style={{ background: 'transparent', alignItems: 'center', justifyContent: 'flex-end' }}>
            <div style={{ width: (h * vw) / vh }}><Fig src={props} view={props.view} height={h} uid="thumb" /></div>
        </AbsoluteFill>
    );
};

export type StripProps = CharacterSource & {
    title?: string; line?: string; mouth?: MouthCue[] | null; words?: Array<{ word?: string; start: number; end: number }>;
    seconds?: number; step?: number; fps?: number;
};
export const stripSize = (p: StripProps) => {
    const n = Math.ceil((p.seconds || 10) / (p.step || 0.2));
    const cols = 10;
    return { width: 2440, height: 360 + Math.ceil(n / cols) * 300 };
};
const SHAPE_COLORS: Record<string, string> = {
    A: '#6E5A8A', B: '#3F7CAC', C: '#4FA36B', D: '#D3A021', E: '#D96C3B', F: '#B84B6B', G: '#7A8F3A', H: '#2E9C9A', X: '#B9B3A6',
    rest: '#B9B3A6', mbp: '#6E5A8A', ee: '#3F7CAC', eh: '#4FA36B', ah: '#D3A021', wide: '#D3A021', oh: '#D96C3B', oo: '#B84B6B', fv: '#7A8F3A',
};
/** A line's mouth over time: a coloured bar of the shapes, then a tile every `step` seconds with the mouth it shows. */
export const LipSyncStrip: React.FC<StripProps> = (props) => {
    const fps = props.fps || 30;
    const secs = props.seconds || 10;
    const step = props.step || 0.2;
    const lip = lipSyncFor({ mouth: props.mouth, words: props.words }, fps, 0);
    const total = Math.round(secs * fps);
    const src = props.mouth && props.mouth.length ? 'Rhubarb Lip Sync (from the voice)' : 'word times (fallback)';
    const n = Math.ceil(secs / step);
    const W = 2440 - 72;
    const { m: sm, parts: sp } = resolve(props);
    const srig = isRig(sm) ? rigOf(sm, sp).rig : null;
    const front = srig ? Object.keys(srig.views).find((v) => srig.views[v].faces === 'camera') : undefined;
    return (
        <AbsoluteFill style={{ background: '#EDE7DA', padding: 36 }}>
            <div style={{ font: `700 44px ${FONT}`, color: INK }}>{props.title || 'Lip sync'} · {secs} s · mouth from {src}</div>
            {props.line ? <div style={{ font: `400 28px ${FONT}`, color: '#4A463F', marginTop: 6 }}>“{props.line}”</div> : null}
            <div style={{ position: 'relative', height: 70, marginTop: 18, background: '#F7F3EA', borderRadius: 10, overflow: 'hidden' }}>
                {lip.map((v, i) => (
                    <div key={i} style={{
                        position: 'absolute', left: (v.from / total) * W, width: Math.max(2, ((v.to - v.from) / total) * W), top: 0, bottom: 0,
                        background: SHAPE_COLORS[v.shape] || '#999', borderRight: '1px solid #EDE7DA',
                        font: `700 20px ${FONT}`, color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center',
                    }}>{(v.to - v.from) / total * W > 18 ? v.shape : ''}</div>
                ))}
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', font: `400 20px ${FONT}`, color: '#6B675E', marginTop: 4 }}>
                {Array.from({ length: secs + 1 }, (_, s) => <span key={s}>{s}s</span>)}
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, marginTop: 18 }}>
                {Array.from({ length: n }, (_, i) => {
                    const f = Math.round(i * step * fps);
                    const v = lip.find((x) => f >= x.from && f < x.to);
                    const shape = v ? v.shape : 'X';
                    return (
                        <div key={i}>
                            <Bust src={props} view={front} lipSync={lip} frame={f} w={224} h={1100} crop={0.21} uid={`s-${i}`} />
                            <Label size={22} color={SHAPE_COLORS[shape] || '#333'}>{(i * step).toFixed(1)}s · {shape}</Label>
                        </div>
                    );
                })}
            </div>
        </AbsoluteFill>
    );
};

export type SvgSheetProps = { file: string };
export const SvgSheet: React.FC<SvgSheetProps> = ({ file }) => (
    <AbsoluteFill style={{ background: '#FFFFFF' }}>
        <Img src={staticFile(file)} style={{ width: '100%', height: '100%' }} />
    </AbsoluteFill>
);

// ---------------------------------------------------------------- a motion reel (hub batch 1)

export type ReelProps = CharacterSource & { title?: string; moves?: Move[]; seconds?: number };
export const REEL = { width: 1280, height: 720, fps: 30 };

/** The reel's moves when none are given: walk in, every action it has (a gesture, a sit, a stretch…), face the
 * camera and back, then trot or run off. Only actions the character really has. */
export const reelMoves = (m: RigManifest, parts: Record<string, string>): Move[] => {
    const can = Object.keys(characterActions(m, parts));
    const roles = m.roles || {};
    const skip = new Set([roles.idle, roles.walk, roles.run, roles.talk].filter(Boolean) as string[]);
    const acts = can.filter((a) => !skip.has(a) && !(m.actions && m.actions[a] && m.actions[a].gait)).slice(0, 6);
    const ctx = { manifest: m, parts, fps: REEL.fps, stageWidth: REEL.width, height: 360 };
    // `at` is an absolute frame: each move starts a few frames after the planner says the last one ends
    const moves: Move[] = [{ at: 0, do: 'enter', from: 'left', x: 0.4 }];
    const next = (gap: number) => {
        const segs = planMoves(moves, ctx).segs;
        return Math.ceil((segs.length ? Math.max(...segs.map((x) => x.end)) : 0) + gap);
    };
    for (const a of acts) moves.push({ at: next(10), do: 'action', action: a, frames: 60 });
    moves.push({ at: next(8), do: 'face', dir: 'front' });
    moves.push({ at: next(36), do: 'face', dir: 'right' });
    moves.push({ at: next(8), do: 'exit', to: 'right', gait: roles.run ? 'run' : 'walk' });
    return moves;
};

/** A short video of a character moving (walk in, its actions, face the camera, run off): the same planner as the videos. */
export const CharacterReel: React.FC<ReelProps> = (props) => {
    const frame = useCurrentFrame();
    const { m, assetUrl, parts } = resolve(props);
    const moves = props.moves || reelMoves(m, parts);
    const H = 360;
    const plan = planMoves(moves, { manifest: m, parts, fps: REEL.fps, stageWidth: REEL.width, height: H });
    const label = (() => {
        let txt = 'walks in';
        for (const sg of plan.segs) {
            if (frame < sg.start) continue;
            txt = sg.kind === 'action' ? (m.actions?.[sg.action]?.label || sg.action)
                : sg.kind === 'gait' ? (sg.exit ? 'off it goes' : sg.enter ? 'walks in' : 'moves')
                    : sg.kind === 'turn' ? 'turns' : txt;
        }
        return txt;
    })();
    return (
        <AbsoluteFill style={{ background: 'linear-gradient(#EFE9DD, #E3DACA)' }}>
            <div style={{ position: 'absolute', left: 0, right: 0, top: 600, bottom: 0, background: '#D8CDB8' }} />
            <div style={{ position: 'absolute', left: 30, top: 24, font: `700 34px ${FONT}`, color: INK }}>{props.title || m.name}</div>
            <div style={{ position: 'absolute', left: 30, top: 70, font: `500 26px ${FONT}`, color: '#6B675E' }}>{label}</div>
            <RigActor manifest={m} frame={frame} plan={plan} moves={moves} stageWidth={REEL.width} floorY={600} height={H} parts={parts}
                uid="reel" assetUrl={assetUrl} Img={RemotionImg} seed={7} fps={REEL.fps} />
        </AbsoluteFill>
    );
};

/** The reel's length in frames (the plan's last move, then a short rest). */
export const reelFrames = (props: ReelProps): number => {
    const { m, parts } = resolve(props);
    const plan = planMoves(props.moves || reelMoves(m, parts), { manifest: m, parts, fps: REEL.fps, stageWidth: REEL.width, height: 360 });
    const end = plan.segs.length ? Math.max(...plan.segs.map((x) => x.end)) : 90;
    return Math.max(60, Math.min(REEL.fps * 60, Math.ceil(end + 20)));
};

// ---------------------------------------------------------------- a custom action's still (hub batch 1)

export type ActionStillProps = CharacterSource & { action: string; view?: string; title?: string; subtitle?: string };
export const ACTION_STILL = { width: 1800, height: 820 };

/** A custom action at three moments (its props in place, wheels turning, the bounce), side by side. */
export const ActionStill: React.FC<ActionStillProps> = (props) => {
    const { m, parts } = resolve(props);
    const rig = isRig(m) ? rigOf(m, parts).rig : null;
    const pose = rig && rig.poses ? rig.poses[(m.actions?.[props.action]?.pose) || props.action] : undefined;
    const view = props.view || (pose ? Object.keys(pose.views)[0] : undefined);
    const label = m.actions?.[props.action]?.label || props.action;
    return (
        <AbsoluteFill style={{ background: '#EDE7DA', padding: 30 }}>
            <div style={{ font: `700 44px ${FONT}`, color: INK }}>{props.title || m.name}: {label}</div>
            <div style={{ font: `400 24px ${FONT}`, color: '#4A463F', marginTop: 4 }}>{props.subtitle || 'Still preview of the new action · three moments'}</div>
            <div style={{ display: 'flex', gap: 18, marginTop: 20 }}>
                {[12, 34, 56].map((f) => (
                    <Tile key={f} label={`frame ${f}`} w={560} h={620} fit>
                        <Fig src={props} view={view} action={props.action} actionFrame={f} frame={f} height={600} uid={`a-${f}`} />
                    </Tile>
                ))}
            </div>
        </AbsoluteFill>
    );
};

/** 12 Dec 2026 (083, "Tell Claude how it moves"): six moments of a move test, the same moves the Hub plays. */
export type MoveSheetProps = CharacterSource & { moves: unknown[]; seconds?: number[]; title?: string };
export const MOVE_SHEET = { width: 2400, height: 1440 };
export const MoveSheet: React.FC<MoveSheetProps> = (props) => {
    const { m, assetUrl, parts } = resolve(props);
    const fps = 30;
    const moves = movesFromPlan(props.moves as never, fps);
    const end = Math.max(1, ...(props.moves as Array<{ at_s?: number; for_s?: number }>).map((x) => (x.at_s || 0) + (x.for_s || 1)));
    const secs = props.seconds && props.seconds.length ? props.seconds.slice(0, 6) : [0.1, 0.2, 0.4, 0.6, 0.8, 0.98].map((u) => +(u * end).toFixed(2));
    return (
        <AbsoluteFill style={{ background: '#EDE7DA', padding: 24 }}>
            <div style={{ font: `700 40px ${FONT}`, color: INK }}>{props.title || m.name}</div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 16, marginTop: 14 }}>
                {secs.map((s) => (
                    <div key={s} style={{ position: 'relative', width: 770, height: 640, background: '#F6F1E7', overflow: 'hidden', border: `2px solid ${INK}` }}>
                        <div style={{ position: 'absolute', left: 0, right: 0, top: 560, bottom: 0, background: '#E2DACB' }} />
                        <RigActor manifest={m} frame={Math.round(s * fps)} uid={`mv${Math.round(s * 100)}`} fps={fps} assetUrl={assetUrl} Img={RemotionImg}
                            parts={parts} moves={moves} stageWidth={770} floorY={560} height={430} seed={3} />
                        <div style={{ position: 'absolute', left: 12, top: 8, font: `700 26px ${FONT}`, color: INK }}>{s.toFixed(1)} s</div>
                    </div>
                ))}
            </div>
        </AbsoluteFill>
    );
};
