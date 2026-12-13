// Look: 2.5D Depth (contract 29): a scene as a stage of up to five planes under an eased virtual camera, light on
// the cut-out characters, atmosphere and a film finish. The maths is depth-math.ts; the numbers are
// tools/depth_look.py's (depth-rules.generated.ts).
//
//   import { DepthLook, DepthStage, DepthPlane, DepthFloor, ForegroundCross, LitFigure, DepthFinish } from '@motion';
//   import { DEPTH_LOOK } from './depth-look';          // tools/depth_look.py look $W/claim.json --project <dir>
//
//   <DepthLook on={DEPTH_LOOK}>
//     <DepthStage depth={scene.depth} haze="#1b2244">     {/* the plan's / recipe's depth block for this scene */}
//       <DepthPlane plane="far"><City /></DepthPlane>
//       <DepthPlane plane="distant"><BackWall /></DepthPlane>
//       <DepthPlane plane="middle"><Shelves /></DepthPlane>
//       <DepthPlane plane="subject">
//         <LitFigure box={{ x: 980, y: 140, w: 560, h: 900 }} lights={lights}><LibraryRig … height={900} /></LitFigure>
//       </DepthPlane>
//       <DepthPlane plane="foreground"><Desk /></DepthPlane>
//       <ForegroundCross><Cabinet /></ForegroundCross>
//     </DepthStage>
//     <DepthFinish />
//   </DepthLook>
//
// OFF (the channel's switch, default): the same code renders today's flat look: every plane moves as one block with
// the camera, no tilt, no rack focus, no haze, no light passes, the theme's own <Finish>. A channel that never turns
// the switch on never imports any of this.
import React, { createContext, useContext, useId } from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { DEPTH_RULES } from './depth-rules.generated';
import {
    PLANE_SPEED, atmosphereMatrix, contactShadow, depthCameraAt, floorMatrix, lightFlicker, lightsFromLocation, litFilter,
    normalizeDepth, occlusionAt, planeTransform, rackBlur, stageCover, tiltCover, floorSpeedAt,
    type DepthCam, type FilterPrim, type Floor, type PlaneName, type SceneDepth, type SceneLights, type StagePlan,
} from './depth-math';
import { Finish, Grain, Texture, Vignette } from './living';
import { useTheme } from './theme';

export * from './depth-math';
export { DEPTH_RULES } from './depth-rules.generated';

// ── the switch ───────────────────────────────────────────────────────────────

const LookCtx = createContext<boolean>(false);
/** The channel's Look: 2.5D Depth switch for everything inside (default OFF). */
export const DepthLook: React.FC<{ on: boolean; children: React.ReactNode }> = ({ on, children }) => <LookCtx.Provider value={!!on}>{children}</LookCtx.Provider>;
export const useDepthLook = () => useContext(LookCtx);

// ── the stage ────────────────────────────────────────────────────────────────

type StageState = { on: boolean; plan: StagePlan; cam: DepthCam; width: number; height: number; haze: string; uid: string; frame: number; floor?: Floor };
const StageCtx = createContext<StageState | null>(null);
export const useDepthStage = () => useContext(StageCtx);

const cleanId = (s: string) => s.replace(/[^a-zA-Z0-9]/g, '');

/**
 * One scene's stage. `depth` is the scene's block from the plan / recipe (planes, camera push and truck, tilt, rack,
 * occlusion); numbers outside the rules are held inside them. `haze` = the color far planes fade toward (the sky or
 * the location's fog). Frames are the scene's own (put it in a <Sequence>/<Scene>); `dur` defaults to its length.
 */
export const DepthStage: React.FC<{
    depth?: SceneDepth | null; haze?: string; dur?: number; background?: string;
    /** the floor of the scene (when a <DepthFloor> is used): its fastest row is counted in the stage's cover */
    floor?: Floor;
    /** true when every plane is drawn with enough bleed past the frame edges: no cover scale */
    bleed?: boolean;
    /** Hub batch 3: a tracking camera (someone walks across): extra truck this frame, px at 1920 wide on the subject
     *  plane (+ = the camera moves right; layout followCenter / location-core followShift work it out), and the
     *  most it reaches in the scene, so the cover is set once and the planes never pump */
    track?: number; trackReach?: number;
    children: React.ReactNode;
}> = ({ depth, haze, dur, background, floor, bleed = false, track = 0, trackReach = 0, children }) => {
    const frame = useCurrentFrame();
    const { width, height, fps, durationInFrames } = useVideoConfig();
    const on = useDepthLook();
    const theme = useTheme();
    const uid = 'ds' + cleanId(useId());
    const plan0 = normalizeDepth(depth, fps, dur ?? durationInFrames);
    // OFF: today's flat look (no tilt, no rack focus, no crossing blur); the camera still pushes and trucks the block
    const plan: StagePlan = on ? plan0 : { ...plan0, tilt: null, rack: null };
    const cam0 = depthCameraAt(plan, frame);
    const reach = Math.max(Math.abs(trackReach), Math.abs(track));
    const cam = reach ? { ...cam0, truck: cam0.truck + Math.max(-reach, Math.min(reach, track)) } : cam0;
    const st: StageState = { on, plan, cam, width, height, haze: haze ?? theme.colors.bg, uid, frame, floor };
    const fastest = on ? Math.max(...plan.planes.map((p) => PLANE_SPEED[p]), floor ? floorSpeedAt(floor, 1) : 0) : 1;
    // the cover counts the tracking reach too (and a 2 % overscan margin), so no plane's edge ever shows
    const cover = bleed ? 1 : stageCover(reach ? { ...plan, truck: Math.abs(plan.truck) + reach } : plan, width, height, fastest) * 1.02;
    const A = DEPTH_RULES.atmosphere as unknown as Record<string, { haze: number; contrast: number; saturate: number; blur: number }>;
    const tilt = on && cam.tilt ? cam.tilt : 0;
    const scale = cover * (tilt ? tiltCover(tilt, cam.axis, width, height) : 1);
    const stageT = `${tilt ? `${cam.axis === 'y' ? 'rotateY' : 'rotateX'}(${tilt.toFixed(3)}deg) ` : ''}scale(${scale.toFixed(5)})`;
    return (
        <StageCtx.Provider value={st}>
            <AbsoluteFill style={{ overflow: 'hidden', background: background ?? st.haze, perspective: tilt ? DEPTH_RULES.camera.perspective : undefined }}>
                {on ? (
                    <svg width={0} height={0} style={{ position: 'absolute' }} aria-hidden>
                        <defs>
                            {(['far', 'distant', 'middle'] as PlaneName[]).map((p) => A[p].haze > 0 || A[p].contrast < 1 ? (
                                <filter key={p} id={`${uid}${p}`} colorInterpolationFilters="sRGB" x="0" y="0" width="100%" height="100%">
                                    <feColorMatrix type="matrix" values={atmosphereMatrix(A[p].haze, A[p].contrast, A[p].saturate, st.haze).join(' ')} />
                                </filter>
                            ) : null)}
                        </defs>
                    </svg>
                ) : null}
                <AbsoluteFill data-camera="stage" style={{ transform: stageT, transformOrigin: `${plan.focus.x * 100}% ${plan.focus.y * 100}%`, transformStyle: tilt ? 'preserve-3d' : undefined }}>
                    {children}
                </AbsoluteFill>
            </AbsoluteFill>
        </StageCtx.Provider>
    );
};

const planeBlur = (st: StageState, plane: PlaneName, extra = 0, sharp = false) => {
    if (!st.on) return 0;
    const A = DEPTH_RULES.atmosphere as unknown as Record<string, { blur: number }> & { foreground_soft_blur: number };
    const r = st.plan.rack;
    if (r && (r.to === plane || r.from === plane)) return rackBlur(st.plan, plane, st.frame) + extra;
    const base = plane === 'foreground' && !sharp ? A.foreground_soft_blur : A[plane].blur;
    return base + extra;
};

const filterOf = (st: StageState, plane: PlaneName, blur: number, atmosphere: boolean) => {
    if (!st.on) return undefined;
    const parts: string[] = [];
    if (atmosphere && ['far', 'distant', 'middle'].includes(plane)) parts.push(`url(#${st.uid}${plane})`);
    if (blur > 0.05) parts.push(`blur(${blur.toFixed(2)}px)`);
    return parts.length ? parts.join(' ') : undefined;
};

/**
 * One plane of the stage. Its children are drawn in frame px (camera at rest) and move at the plane's parallax
 * speed; far planes get the haze and a light blur, the foreground a soft blur unless `sharp`; a rack focus blurs
 * the plane losing focus. OFF: every plane moves as one block with the subject.
 */
export const DepthPlane: React.FC<{ plane: PlaneName; blur?: number; sharp?: boolean; atmosphere?: boolean; style?: React.CSSProperties; children?: React.ReactNode }> = ({ plane, blur = 0, sharp = false, atmosphere = true, style, children }) => {
    const st = useDepthStage();
    if (!st) return <AbsoluteFill style={style}>{children}</AbsoluteFill>;
    const speed = st.on ? PLANE_SPEED[plane] : 1;
    const t = planeTransform(speed, st.cam, st.width);
    return (
        <AbsoluteFill data-plane={plane} style={{
            transform: `translate(${t.x.toFixed(2)}px, ${t.y.toFixed(2)}px) scale(${t.scale.toFixed(5)})`,
            transformOrigin: `${st.plan.focus.x * 100}% ${st.plan.focus.y * 100}%`,
            filter: filterOf(st, plane, planeBlur(st, plane, blur, sharp), atmosphere), ...style,
        }}>{children}</AbsoluteFill>
    );
};

/**
 * The floor (a ground layer from the horizon down): sheared so the horizon moves with the distant plane and the
 * row at `floor.feet` (where the subject stands, parts of the height) moves exactly with the subject; nearer rows
 * move faster, as a real ground plane does. OFF: one block with the subject.
 */
export const DepthFloor: React.FC<{ floor?: Floor; style?: React.CSSProperties; children?: React.ReactNode }> = ({ floor: given, style, children }) => {
    const st = useDepthStage();
    const floor = given ?? st?.floor ?? { horizon: 0.55, feet: 0.92 };
    if (!st || !st.on) return <DepthPlane plane="subject" style={style}>{children}</DepthPlane>;
    const m = floorMatrix(floor, st.cam, st.plan, st.width, st.height);
    return (
        <AbsoluteFill data-plane="floor" style={{
            transform: `matrix(${[m.a, m.b, m.c, m.d, m.e, m.f].map((v) => +v.toFixed(5)).join(',')})`, transformOrigin: '0 0',
            filter: filterOf(st, 'middle', 0, true), ...style,
        }}>{children}</AbsoluteFill>
    );
};

/** The scene's one foreground crossing (occlusion): the piece crosses in front of the subject once, from off one
 * side to off the other, on the foreground plane (soft, out of focus). Nothing when the scene plans none. */
export const ForegroundCross: React.FC<{ width?: number; children: React.ReactNode }> = ({ width: pw, children }) => {
    const st = useDepthStage();
    if (!st) return null;
    const x = occlusionAt(st.plan, st.frame);
    if (x === null) return null;
    const w = pw ?? st.width * 0.3;
    return (
        <DepthPlane plane="foreground">
            <div style={{ position: 'absolute', left: x * st.width - w / 2, top: (st.plan.occlusion?.y ?? 0.62) * st.height, width: w, transform: 'translateY(-50%)' }}>{children}</div>
        </DepthPlane>
    );
};

// ── light on the characters ──────────────────────────────────────────────────

const Prim: React.FC<{ p: FilterPrim }> = ({ p }) => React.createElement(p.tag, p.attrs, ...(p.children || []).map((c, i) => <Prim key={i} p={c} />));

/** A gentle flicker multiplier for a light source (lamps, screens, glowing objects): slow, small, never a flash. */
export const useLightFlicker = (seed = 'lamp', amount?: number) => {
    const f = useCurrentFrame();
    const { fps } = useVideoConfig();
    return lightFlicker(f, fps, seed, amount);
};

/**
 * A cut-out character (any drawing: <LibraryRig>, <LibraryActor>, a picture) lit by the scene: the unlit side falls
 * to the scene's shade color, the key light (a lamp, a glowing object) and its bounce wrap it from their side, a rim
 * of the rim light's color runs along the edge that faces it, all masked to the character's own alpha, plus a soft
 * contact shadow at its feet. `box` = where the element is drawn (frame px, camera at rest); `figure` = the
 * character inside it when the element is bigger (a stage-sized actor layer). OFF: the children as they are.
 */
export const LitFigure: React.FC<{
    box: { x: number; y: number; w: number; h: number };
    figure?: { x: number; y: number; w: number; h: number };
    lights: SceneLights;
    /** feet (frame px) for the contact shadow; default the bottom middle of `figure`; null = no shadow */
    feet?: { x: number; y: number } | null;
    flicker?: boolean;
    children: React.ReactNode;
}> = ({ box, figure, lights, feet, flicker = true, children }) => {
    const on = useDepthLook();
    const { height } = useVideoConfig();
    const fid = 'lit' + cleanId(useId());
    const level = useLightFlicker('key');
    const fig = figure ?? box;
    const place: React.CSSProperties = { position: 'absolute', left: box.x, top: box.y, width: box.w, height: box.h };
    if (!on) return <div style={place}>{children}</div>;
    const f = litFilter({ box, figure: fig, lights, level: flicker ? level : 1, frameHeight: height });
    const ft = feet === null ? null : feet ?? { x: fig.x + fig.w / 2, y: fig.y + fig.h };
    const sh = ft ? contactShadow(ft.x, ft.y, fig.w, lights.key) : null;
    return (
        <>
            {sh ? (
                <div style={{ position: 'absolute', left: sh.cx - sh.rx, top: sh.cy - sh.ry, width: sh.rx * 2, height: sh.ry * 2, borderRadius: '50%',
                    background: 'radial-gradient(ellipse at center, rgba(0,0,0,0.85) 0%, rgba(0,0,0,0.45) 45%, rgba(0,0,0,0) 72%)', opacity: sh.opacity, filter: `blur(${(sh.ry * 0.35).toFixed(1)}px)` }} />
            ) : null}
            <div style={place}>
                <svg width={0} height={0} style={{ position: 'absolute' }} aria-hidden>
                    <defs>
                        <filter id={fid} filterUnits="userSpaceOnUse" primitiveUnits="userSpaceOnUse" colorInterpolationFilters="sRGB"
                            x={f.region.x} y={f.region.y} width={f.region.w} height={f.region.h}>
                            {f.prims.map((p, i) => <Prim key={i} p={p} />)}
                        </filter>
                    </defs>
                </svg>
                <div style={{ position: 'absolute', inset: 0, filter: `url(#${fid})` }}>{children}</div>
            </div>
        </>
    );
};

/** A location's measured light spots (location.json) -> the scene's key, rim and bounce lights in frame px. */
export const useLocationLights = (loc: Parameters<typeof lightsFromLocation>[0], subjectX = 0.5) => {
    const { width, height } = useVideoConfig();
    return lightsFromLocation(loc, width, height, subjectX);
};

// ── the finish ───────────────────────────────────────────────────────────────

/** On top of everything: film grain, a vignette and a gentle light flicker (never a flash). OFF: the theme's own
 * <Finish>, exactly as before. */
export const DepthFinish: React.FC<{ vignette?: number }> = ({ vignette }) => {
    const on = useDepthLook();
    const theme = useTheme();
    const level = useLightFlicker('room');
    if (!on) return <Finish vignette={vignette} />;
    const F = DEPTH_RULES.finish;
    const grain = F.grain / 0.22;                      // living.tsx Grain draws at amount * 0.22 opacity
    return (
        <AbsoluteFill style={{ pointerEvents: 'none' }}>
            <Texture />
            <Grain amount={Math.max(theme.texture.grain, grain)} />
            <Vignette strength={vignette ?? Math.max(theme.texture.vignette, F.vignette * 0.6)} />
            <AbsoluteFill style={{ background: '#000', opacity: +(1 - level).toFixed(4) }} />
        </AbsoluteFill>
    );
};
