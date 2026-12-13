// Look: 2.5D Depth with a real camera (Snowy Studio). A scene is a real 3D space the browser projects: every layer,
// prop and person sits at its own depth, and the camera dollies, trucks, cranes, orbits, dolly-zooms or pushes
// through the way a real one does. Parallax, growth and the turn of a box come from the projection itself.
// The maths is space-math.ts. It replaces the five fixed-speed planes of depth.tsx for new work (that file stays for
// older projects); <LitFigure> and <DepthFinish> from depth.tsx still light the people and finish the frame.
//
//   import { DepthSpace, SpaceLayer, SpaceItem, SpaceGround, SpaceBox, SpaceParticles, SpaceLight, DEPTHS } from '@motion';
//
//   <DepthSpace move={{ type: 'dolly_in', amount: 0.5 }} handheld={0} horizon={0.46} haze="#cfd8e6" sky={<Sky />}
//               focus={{ z: 0, aperture: 8 }} rack={{ to: 2600, from: 0.55, to_t: 0.75 }}>
//     <SpaceLayer z={DEPTHS.far}><Mountains /></SpaceLayer>
//     <SpaceGround y={300} color="#6b7f4a" />                          {/* a real floor that recedes to the horizon */}
//     <SpaceBox x={-500} z={1400} w={360} h={520} d={300} y={300} front={<Shop />} side="#a35" top="#c66" />
//     <SpaceItem x={120} z={0} y={300} w={300} h={560}><Person /></SpaceItem>   {/* feet on the floor */}
//     <SpaceParticles kind="dust" count={60} />
//     <SpaceLayer z={DEPTHS.foreground}><Branch /></SpaceLayer>       {/* only when the story has something there */}
//   </DepthSpace>
//
// The camera: `move` (one named move over the scene, or a part of it with from/to as 0..1), or `keys` (camera
// keyframes in frames) for anything else; `handheld` 0..1 adds a slow hand drift. A foreground layer is optional:
// put one only when the place really has something near the lens (a branch, a window frame, a railing); nothing
// is made to cross the frame just to show depth.
// OFF (the channel's 2.5D switch, from <DepthLook on>): every layer and item is drawn flat as placed, no camera.
import React, { createContext, useContext, useId } from 'react';
import { AbsoluteFill, Img, useCurrentFrame, useVideoConfig } from 'remotion';
import { useDepthLook } from './depth';
import { PlaceLife, type PlaceLifeMap } from './life';
import { atmosphereMatrix } from './depth-math';
import {
    BASE_P, apparentScale, atmosphereAt, camAt, camDistance, defocus, handheld as handheldAt, spaceLayerTransform, moveKeys,
    depthPlaceMove, nearFade, paintedMove, rand, restCam, worldTransform,
    type SpaceKey, type SceneMove, type SpaceCam,
} from './space-math';

export * from './space-math';

type SpaceState = { pass: 'ground' | 'main'; on: boolean; cam: SpaceCam; P0: number; width: number; height: number; haze: string; uid: string; frame: number; fps: number; dur: number; horizonY: number; zFar: number; atmos: number; floor?: number; light: Required<SpaceLighting> };
const Ctx = createContext<SpaceState | null>(null);
export const useSpace = () => useContext(Ctx);

const clean = (s: string) => s.replace(/[^a-zA-Z0-9]/g, '');

/** The scene's light on standing things: a rim of `rim` color on the side the light comes from (a lamp, the moon, a
 *  window), and a soft contact shadow on the floor. Default: a soft warm rim from the left. `null` rim = no rim. */
export type SpaceLighting = { rim?: string | null; side?: 'left' | 'right'; strength?: number; shadow?: number };
// 3 Dec 2026: a thin edge only (the old glow read as a cut-out sticker); raise strength for a strong back light.
const DEFAULT_LIGHT: Required<SpaceLighting> = { rim: 'rgba(255, 228, 190, 0.6)', side: 'left', strength: 0.5, shadow: 0.55 };

/** A rim light as stacked drop shadows: a crisp edge plus a soft glow on the lit side (it follows the drawing's own
 *  alpha, so it works on any person or prop drawn in code). */
const rimFilter = (l: Required<SpaceLighting>, size: number) => {
    if (!l.rim || l.strength <= 0) return '';
    const dir = l.side === 'right' ? 1 : -1;
    const px = Math.max(1.5, Math.min(5, size / 140)) * l.strength;
    const edge = `drop-shadow(${(dir * px).toFixed(1)}px ${(-px * 0.4).toFixed(1)}px 0 ${l.rim})`;
    // the soft glow only for a strong back light (strength ≥ 0.8)
    return l.strength >= 0.8 ? `${edge} drop-shadow(${(dir * px * 2.2).toFixed(1)}px 0 ${(px * 3).toFixed(1)}px ${l.rim})` : edge;
};

export type DepthSpaceProps = {
    /** one named move (from/to are parts of the scene, 0..1) */
    move?: SceneMove | null;
    /** or several moves one after another */
    moves?: SceneMove[];
    /** or camera keyframes, `at` in frames of this scene (wins over move/moves for the values it sets) */
    keys?: SpaceKey[];
    /** 0..1: a slow handheld drift on top of the move (the Camera group's Handheld) */
    handheld?: number;
    /** where the horizon sits (0..1 of the height): the vanishing point of the floor and of the dolly */
    horizon?: number;
    /** the floor: px below the horizon at the subject plane (what <SpaceGround> uses by default). Far layers are cut
     *  at the line where the floor meets them, so a backdrop never covers the floor in front of it. */
    floor?: number;
    /** the color far things fade toward (sky, fog) and the background behind everything */
    haze?: string;
    /** atmospheric perspective strength (0 = none, 1 = normal, 2 = thick fog); zFar = where it is strongest */
    atmosphere?: number; zFar?: number;
    /** the sky (or any backdrop at infinity): drawn in frame px, it never parallaxes on a truck or a dolly, turns with
     *  an orbit or a tilt, and magnifies with a dolly zoom, like the real sky. Draw it past the edges (it gets a
     *  frame-wide bleed on every side). */
    sky?: React.ReactNode;
    /** depth of field: the depth in focus and the lens opening (px of blur per unit of defocus). Default: focus on
     *  the subject plane (z 0) with a soft lens (aperture 7), so the far world and anything near the lens go soft;
     *  `focus={null}` = everything sharp (a document insert, a map). */
    focus?: { z: number; aperture?: number } | null;
    /** the light on people and props (rim color and side, contact shadows); see SpaceLight */
    light?: SpaceLighting;
    /** a rack focus: the focus slides to depth `to` between from/to_t (0..1 of the scene) */
    rack?: { to: number; from?: number; to_t?: number };
    dur?: number;
    /** the scene stands in a painted place (<SpaceLocation>): true = one flat picture (gentle moves, paintedMove,
     *  handheld ≤ 0.3); "depth" = a place with real depth layers (tools/place_depth.py: depthPlaceMove, a strong
     *  dolly in, small dolly out and truck, handheld ≤ 0.2). Set `horizon={placeHorizon(place)}` with it. */
    painted?: boolean | 'depth';
    children: React.ReactNode;
};

/** One scene as a real 3D space under a moving camera. */
export const DepthSpace: React.FC<DepthSpaceProps> = ({ sky, move, moves, keys, handheld = 0, horizon = 0.46, floor, haze = '#c9d3e0', atmosphere = 1.2, zFar = 7000, focus, light, rack, dur, painted, children }) => {
    const frame = useCurrentFrame();
    const { width, height, fps, durationInFrames } = useVideoConfig();
    const on = useDepthLook();
    const uid = 'sp' + clean(useId());
    const D = dur ?? durationInFrames;
    const t = D > 1 ? frame / (D - 1) : 0;
    const base: SpaceCam = { ...restCam(width), focusZ: focus?.z ?? 0, aperture: focus === null ? 0 : (focus?.aperture ?? 4) };
    // the named moves, chained: each starts where the last one ended
    let cam = base;
    const list = (moves ?? (move ? [move] : [])).map((m) => (painted === 'depth' ? depthPlaceMove(m) : painted ? paintedMove(m) : m));
    let cur = base;
    for (const m of list) {
        const k = moveKeys(m, width, cur);
        const here = camAt(k, t, cur);
        cur = camAt(k, 1, cur);
        if (t >= (m.from ?? 0)) cam = here;
    }
    if (keys?.length) cam = camAt(keys, frame, cam);
    if (rack) {
        const u = Math.min(1, Math.max(0, (t - (rack.from ?? 0.45)) / Math.max(1e-3, (rack.to_t ?? 0.7) - (rack.from ?? 0.45))));
        const e = u * u * (3 - 2 * u);
        cam = { ...cam, focusZ: cam.focusZ + (rack.to - cam.focusZ) * e, aperture: Math.max(cam.aperture, 6) };
    }
    const h = handheldAt(frame / fps, painted === 'depth' ? Math.min(0.2, handheld) : painted ? Math.min(0.3, handheld) : handheld);
    cam = { ...cam, x: cam.x + h.x, y: cam.y + h.y, roll: cam.roll + h.roll };
    const horizonY = height * horizon;
    const st: SpaceState = { pass: 'main', on, cam, P0: BASE_P(width), width, height, haze, uid, frame, fps, dur: D, horizonY, zFar, atmos: atmosphere, floor, light: { ...DEFAULT_LIGHT, ...(light ?? {}) } };
    if (!on) {
        return <Ctx.Provider value={st}><AbsoluteFill style={{ overflow: 'hidden', background: haze }}>{children}</AbsoluteFill></Ctx.Provider>;
    }
    return (
        <Ctx.Provider value={st}>
            <AbsoluteFill style={{ overflow: 'hidden', background: haze, perspective: `${cam.P.toFixed(1)}px`, perspectiveOrigin: `50% ${horizonY}px` }}>
                {sky ? <SkyAtInfinity cam={cam} st={st}>{sky}</SkyAtInfinity> : null}
                {/* Two passes under the same camera: the floor (and the shadows lying on it) first, then everything
                    standing on it. Kept apart because the browser's 3D sorting breaks when a huge floor plane
                    intersects every standing card (missing rectangles); nothing ever goes under the floor. */}
                {(['ground', 'main'] as const).map((pass) => (
                    <Ctx.Provider key={pass} value={{ ...st, pass }}>
                        <div data-camera="space" style={{
                            position: 'absolute', inset: 0, transformStyle: 'preserve-3d',
                            transformOrigin: `50% ${horizonY}px 0px`, transform: worldTransform(cam),
                        }}>
                            {children}
                        </div>
                    </Ctx.Provider>
                ))}
            </AbsoluteFill>
        </Ctx.Provider>
    );
};

const SkyAtInfinity: React.FC<{ cam: SpaceCam; st: SpaceState; children: React.ReactNode }> = ({ cam, st, children }) => {
    const rad = Math.PI / 180;
    const dx = cam.P * Math.tan(cam.yaw * rad), dy = -cam.P * Math.tan(cam.pitch * rad);
    const k = cam.P / st.P0;
    const b = Math.round(st.width * 0.6);
    return (
        <div data-camera="sky" style={{ position: 'absolute', left: -b, top: -b, width: st.width + 2 * b, height: st.height + 2 * b,
            transformOrigin: `${st.width / 2 + b}px ${st.horizonY + b}px`, transform: `translate(${dx.toFixed(2)}px, ${dy.toFixed(2)}px) rotate(${cam.roll.toFixed(3)}deg) scale(${k.toFixed(5)})` }}>
            <div style={{ position: 'absolute', left: b, top: b, width: st.width, height: st.height, overflow: 'visible' }}>{children}</div>
        </div>
    );
};

/** The filters for something at depth z: atmosphere (an SVG color matrix) and the depth-of-field blur. */
const useDepthFilter = (st: SpaceState | null, z: number, opts: { atmosphere?: boolean; blur?: number; sharp?: boolean } = {}) => {
    const id = 'f' + clean(useId());
    if (!st || !st.on) return { filter: undefined as string | undefined, defs: null as React.ReactNode };
    const a = opts.atmosphere === false ? null : atmosphereAt(z, st.zFar, st.atmos);
    const useA = a && (a.haze > 0.01 || a.contrast < 0.99);
    const b = (opts.sharp ? 0 : defocus(z, st.cam)) + (opts.blur ?? 0);
    const parts: string[] = [];
    if (useA) parts.push(`url(#${st.uid}${id})`);
    if (b > 0.15) parts.push(`blur(${b.toFixed(2)}px)`);
    const defs = useA ? (
        <svg width={0} height={0} style={{ position: 'absolute' }} aria-hidden>
            <defs>
                <filter id={`${st.uid}${id}`} colorInterpolationFilters="sRGB" x="-300%" y="-300%" width="700%" height="700%">
                    <feColorMatrix type="matrix" values={atmosphereMatrix(a!.haze, a!.contrast, a!.saturate, st.haze).join(' ')} />
                </filter>
            </defs>
        </svg>
    ) : null;
    return { filter: parts.length ? parts.join(' ') : undefined, defs };
};

/**
 * A flat layer at depth z (sky, mountains, a back wall, a branch near the lens), drawn in frame px. At rest it
 * covers the frame as drawn; draw past the edges by `bleed` px (default enough for normal moves) so no edge shows.
 */
export const SpaceLayer: React.FC<{ z: number; bleed?: number; atmosphere?: boolean; blur?: number; sharp?: boolean; clipToFloor?: boolean; style?: React.CSSProperties; children?: React.ReactNode }> = ({ z, bleed, atmosphere, blur, sharp, clipToFloor = true, style, children }) => {
    const st = useSpace();
    const { filter, defs } = useDepthFilter(st, z, { atmosphere, blur, sharp });
    if (!st || !st.on) return <AbsoluteFill style={style}>{children}</AbsoluteFill>;
    if (st.pass !== 'main') return null;
    const b = bleed ?? Math.round(st.width * 0.12 + 0.47 * Math.max(0, z) * st.P0 / (st.P0 + Math.max(0, z)));
    const op = z < 0 ? nearFade(z, st.cam) : 1;
    if (op <= 0) return null;
    // a backdrop standing behind the floor is cut where the floor meets it (content px, camera at rest)
    const cut = st.floor !== undefined && z > 0 && clipToFloor ? st.horizonY + st.floor * st.P0 / (st.P0 + z) : null;
    return (
        <div data-z={z} style={{
            position: 'absolute', left: -b, top: -b, width: st.width + 2 * b, height: st.height + 2 * b,
            transformOrigin: `${st.width / 2 + b}px ${st.horizonY + b}px`, transform: spaceLayerTransform(z, st.P0),
            filter, opacity: op, ...style,
        }}>
            {defs}
            <div style={{ position: 'absolute', left: b, top: b, width: st.width, height: st.height, overflow: 'visible',
                clipPath: cut === null ? undefined : `polygon(-20000px -20000px, 20000px -20000px, 20000px ${cut.toFixed(1)}px, -20000px ${cut.toFixed(1)}px)` }}>{children}</div>
        </div>
    );
};

/**
 * One thing standing in the space (a person, a tree, a lamp post): a card facing the camera at depth z, `x` px from
 * the frame's center (at the subject plane), its feet at `y` px below the horizon. It is NOT pre-scaled: it gets
 * smaller as it moves away (z up) and bigger as it comes near, like a real thing. `w`/`h` = its size at z = 0.
 * `shadow` = a soft contact shadow on the floor under it.
 */
export const SpaceItem: React.FC<{ x: number; y: number; z: number; w: number; h: number; shadow?: number; rim?: boolean; atmosphere?: boolean; sharp?: boolean; style?: React.CSSProperties; children?: React.ReactNode }> = ({ x, y, z, w, h, shadow: shadow0, rim = true, atmosphere, sharp, style, children }) => {
    const st = useSpace();
    const { filter, defs } = useDepthFilter(st, z, { atmosphere, sharp });
    if (!st) return null;
    const left = st.width / 2 + x - w / 2, top = st.horizonY + y - h;
    if (!st.on) return <div style={{ position: 'absolute', left, top, width: w, height: h, ...style }}>{children}</div>;
    const shadow = shadow0 ?? st.light.shadow;
    const lit = rim ? rimFilter(st.light, Math.max(w, h)) : '';
    const itemFilter = [lit, filter].filter(Boolean).join(' ') || undefined;
    const op = z < 0 ? nearFade(z, st.cam) : 1;
    if (op <= 0) return null;
    if (st.pass === 'ground') return shadow > 0 ? (
                <div style={{
                    position: 'absolute', left: st.width / 2 + x - w * 0.45, top: st.horizonY + y - w * 0.12, width: w * 0.9, height: w * 0.24,
                    transformOrigin: '50% 50%', transform: `translate3d(0px, 0px, ${(-z).toFixed(2)}px) rotateX(90deg)`,
                    borderRadius: '50%', background: 'radial-gradient(ellipse at center, rgba(0,0,0,0.75) 0%, rgba(0,0,0,0.35) 45%, rgba(0,0,0,0) 72%)',
                    opacity: shadow * op, filter: 'blur(4px)',
                }} />
    ) : null;
    return (
        <>
            <div data-z={z} style={{
                position: 'absolute', left, top, width: w, height: h, transformOrigin: '50% 100%',
                transform: `translate3d(0px, 0px, ${(-z).toFixed(2)}px)`, filter: itemFilter, opacity: op, ...style,
            }}>
                {defs}
                {children}
            </div>
        </>
    );
};

/**
 * A real floor: a plane lying flat `y` px below the horizon (at the subject plane), from `near` (z, negative = in
 * front; kept clear of the camera) back to `far`. Its rows recede to the horizon in true perspective. `children` (optional) is drawn on it
 * as a top-down texture (paths, tiles, grass), width = the floor's width, height = far - near.
 */
export const SpaceGround: React.FC<{ y?: number; near?: number; far?: number; width?: number; color?: string; fade?: string; children?: React.ReactNode }> = ({ y: y0, near = -1100, far = 9000, width, color = '#7a8a5a', fade, children }) => {
    const st = useSpace();
    if (!st) return null;
    const y = y0 ?? st.floor ?? 300;
    if (!st.on) return <div style={{ position: 'absolute', left: 0, right: 0, top: st.horizonY + y, bottom: 0, background: color }} />;
    if (st.pass !== 'ground') return null;
    const W = width ?? st.width * 8;   // wide enough for a ~25 deg orbit
    const nearZ = Math.max(near, -(st.cam.P - st.cam.dz) + 250); // never through the camera (the browser drops a plane that crosses it)
    const L = far - nearZ;
    // drawn small and scaled up: a floor many thousand px across would be rasterized full size and blow the
    // browser's tile memory (whole rectangles of the frame go missing); a floor is soft anyway
    const K = 8;
    return (
        <div style={{
            position: 'absolute', left: st.width / 2 - W / (2 * K), top: st.horizonY + y, width: W / K, height: L / K,
            transformOrigin: '50% 0%', transform: `translate3d(0px, 0px, ${(-nearZ).toFixed(2)}px) rotateX(-90deg) scale(${K})`,
            background: fade ? `linear-gradient(to bottom, ${color} 0%, ${color} 35%, ${fade} 100%)` : color,
        }}>
            {children ? <div style={{ position: 'absolute', left: 0, top: 0, width: W, height: L, transformOrigin: '0 0', transform: `scale(${1 / K})` }}>{children}</div> : null}
        </div>
    );
};

/**
 * A solid box (a building, a crate, a table) with real faces: when the camera orbits or trucks, its side turns into
 * view. Faces are colors or drawings. x = center from the frame's center, y = its base below the horizon, z = its
 * front face's depth; w x h x d in px.
 */
export const SpaceBox: React.FC<{ x: number; y: number; z: number; w: number; h: number; d: number; front?: React.ReactNode; back?: React.ReactNode; side?: React.ReactNode | string; top?: React.ReactNode | string; atmosphere?: boolean }> = ({ x, y, z, w, h, d, front, side = '#888', top = '#aaa', atmosphere }) => {
    const st = useSpace();
    const { filter, defs } = useDepthFilter(st, z + d / 2, { atmosphere });
    if (!st) return null;
    const left = st.width / 2 + x - w / 2, topY = st.horizonY + y - h;
    if (!st.on) return <div style={{ position: 'absolute', left, top: topY, width: w, height: h }}>{front}</div>;
    if (st.pass !== 'main') return null;
    const face = (c: React.ReactNode | string) => (typeof c === 'string' ? <div style={{ width: '100%', height: '100%', background: c }} /> : c);
    const shade = (k: number) => <div style={{ position: 'absolute', inset: 0, background: `rgba(0,0,0,${k})` }} />;
    return (
        <div style={{ position: 'absolute', left, top: topY, width: w, height: h, transformStyle: 'preserve-3d', transform: `translate3d(0px, 0px, ${(-z).toFixed(2)}px)` }}>
            {defs}
            {/* back faces first */}
            <div style={{ position: 'absolute', left: 0, top: 0, width: d, height: h, transformOrigin: '0 0', transform: 'rotateY(90deg)', filter, backfaceVisibility: 'hidden' }}>{face(side)}{shade(0.28)}</div>
            <div style={{ position: 'absolute', left: w, top: 0, width: d, height: h, transformOrigin: '0 0', transform: 'rotateY(90deg)', filter }}>{face(side)}{shade(0.28)}</div>
            <div style={{ position: 'absolute', left: 0, top: 0, width: w, height: d, transformOrigin: '0 0', transform: 'rotateX(-90deg)', filter }}>{face(top)}{shade(-0)}</div>
            <div style={{ position: 'absolute', inset: 0, filter }}>{face(front ?? '#bbb')}</div>
        </div>
    );
};

/** Floating particles spread through the space (dust in light, rain, snow, embers): each at its own depth, so they
 *  parallax and blur with the rest. Deterministic. */
export const SpaceParticles: React.FC<{ kind?: 'dust' | 'rain' | 'snow' | 'embers'; count?: number; zMin?: number; zMax?: number; color?: string; seed?: number }> = ({ kind = 'dust', count = 60, zMin = -300, zMax = 3500, color, seed = 3 }) => {
    const st = useSpace();
    if (!st || !st.on || st.pass !== 'main') return null;
    const t = st.frame / st.fps;
    const col = color ?? ({ dust: 'rgba(255,244,214,0.75)', rain: 'rgba(200,215,235,0.55)', snow: 'rgba(255,255,255,0.9)', embers: 'rgba(255,150,60,0.9)' } as const)[kind];
    return (
        <>
            {Array.from({ length: count }, (_, i) => {
                const z = zMin + rand(i, seed) * (zMax - zMin);
                const s = Math.max(0.2, apparentScale(z, st.cam));
                const span = st.width * 1.6;
                let x = (rand(i + 101, seed) - 0.5) * span, y = (rand(i + 202, seed) - 0.62) * st.height * 1.5;
                let w = 4, h = 4, r = 50;
                if (kind === 'rain') { y = ((y + t * 1900 + 4000) % (st.height * 1.6)) - st.height * 0.9; w = 2; h = 46; r = 2; x += t * 120; }
                else if (kind === 'snow') { y = ((y + t * 90 + 4000) % (st.height * 1.6)) - st.height * 0.9; x += Math.sin(t * 0.8 + i) * 30; w = h = 7; }
                else if (kind === 'embers') { y = st.height * 0.6 - ((t * 120 + rand(i + 9, seed) * 900) % (st.height * 1.4)); x += Math.sin(t + i) * 40; w = h = 5; }
                else { x += Math.sin(t * 0.35 + i) * 40; y += Math.cos(t * 0.3 + i * 1.3) * 30; w = h = 3 + rand(i + 7, seed) * 4; }
                const blur = defocus(z, st.cam) + (z < 0 ? 2 : 0);
                const op = (kind === 'dust' ? 0.35 + 0.5 * Math.abs(Math.sin(t * 0.6 + i)) : 1) * nearFade(z, st.cam);
                return (
                    <div key={i} style={{
                        position: 'absolute', left: st.width / 2 + x, top: st.horizonY + y, width: w / Math.min(1.5, s) * 1.2, height: h, borderRadius: `${r}%`,
                        background: col, transform: `translate3d(0px, 0px, ${(-z).toFixed(1)}px)`, opacity: op, filter: blur > 0.3 ? `blur(${blur.toFixed(1)}px)` : undefined,
                    }} />
                );
            })}
        </>
    );
};

/** A shaft of light (sun through a window or trees, a stage light) hanging in the space at depth z: a soft beam that
 *  breathes slowly and parallaxes like a real volume of lit dust. */
export const SpaceLight: React.FC<{ z: number; x: number; angle?: number; width?: number; color?: string; strength?: number }> = ({ z, x, angle = 18, width = 260, color = 'rgba(255,236,190,1)', strength = 0.35 }) => {
    const st = useSpace();
    if (!st || !st.on || st.pass !== 'main') return null;
    const breathe = 0.85 + 0.15 * Math.sin((st.frame / st.fps) * 0.9);
    return (
        <SpaceLayer z={z} atmosphere={false} sharp>
            <div style={{
                position: 'absolute', left: st.width / 2 + x - width / 2, top: -st.height * 0.3, width, height: st.height * 1.7,
                transformOrigin: '50% 0%', transform: `rotate(${angle}deg)`,
                background: `linear-gradient(to bottom, ${color} 0%, rgba(255,255,255,0) 100%)`,
                opacity: strength * breathe, filter: 'blur(22px)',
            }} />
        </SpaceLayer>
    );
};

/** For a plan: how far the scene's camera moves, so layers can be drawn with enough bleed (see bleedFor). */
export const cameraDistance = camDistance;

/** A place picture (one of the channel's Places: a painted plate split into layers by tools/depth_planes.py, or a
 *  person's four-plate background) inside a <DepthSpace>: the far plate deep back, the distant plate behind the
 *  floor, the floor plate under the people, a foreground plate near the lens. `base` = the folder URL (files_base or
 *  a staticFile folder). Prefer dolly, truck and crane moves over a big orbit with a painted place (its plates are
 *  flat). Put people and props on top with <SpaceItem>. */
export type PlaceDepth = { schema?: string; source?: string; p0?: number; size?: [number, number]; feet_row?: number;
    layers: { file: string; z: number; box: [number, number, number, number] }[]; grid: { w: number; h: number; z: number[] } };
export type SpacePlace = { layers?: { id: string; file: string }[]; planes?: Record<string, string>; horizon?: number; fog?: { color?: string } | null;
    /** tools/place_depth.py: real depth layers and a z grid */ depth?: PlaceDepth | null; base?: string; life?: PlaceLifeMap | null };

/** How a painted place sits in the frame (both modes): 5 % past every side, so camera moves never show an edge. */
export const PLACE_BOX = { x: -0.05, y: -0.05, s: 1.1 };
/** A point of the place's picture (0..1) -> the frame (0..1), and back. */
export const placeToFrame = (u: number, v: number) => ({ x: PLACE_BOX.x + PLACE_BOX.s * u, y: PLACE_BOX.y + PLACE_BOX.s * v });
export const frameToPlace = (x: number, y: number) => ({ u: (x - PLACE_BOX.x) / PLACE_BOX.s, v: (y - PLACE_BOX.y) / PLACE_BOX.s });
/** The place's horizon as a part of the frame's height: pass it to <DepthSpace horizon> with a depth place. */
export const placeHorizon = (place: SpacePlace) => placeToFrame(0.5, place.horizon ?? 0.46).y;
/** z (px at 1920 wide) of the place at a point of its picture (0..1), from its depth grid; 0 without depth. */
export const placeZ = (place: SpacePlace, u: number, v: number) => {
    const g = place.depth?.grid;
    if (!g || !g.z?.length) return 0;
    const gx = Math.min(g.w - 1, Math.max(0, Math.floor(u * g.w)));
    const gy = Math.min(g.h - 1, Math.max(0, Math.floor(v * g.h)));
    return g.z[gy * g.w + gx] ?? 0;
};
/**
 * Where to put someone (or something) standing on a depth place so their feet stay on the painted floor in every
 * camera move: `fx`, `fy` = where the feet are in the FRAME at rest (0..1, what the stills show). Returns the props of
 * a <SpaceItem>: x, y, z (the floor's own depth there) and `scale`, the factor to multiply a size you want ON SCREEN
 * by (w={300 * p.scale} looks 300 px wide). `horizon` = the DepthSpace's (placeHorizon(place) by default).
 */
export const placeOn = (place: SpacePlace, fx: number, fy: number, width: number, height: number, horizon = placeHorizon(place)) => {
    const { u, v } = frameToPlace(fx, fy);
    const z = placeZ(place, u, Math.min(0.999, v)) * (width / 1920);
    const P0 = BASE_P(width);
    const k = (P0 + z) / P0;
    return { x: (fx - 0.5) * width * k, y: (fy - horizon) * height * k, z, scale: k };
};
const PLACE_Z: Record<string, number> = { far: 5200, sky: 5200, distant: 2200, mid: 2200, middle: 900, floor: 260, ground: 260, foreground: -520, fore: -520 };
export const SpaceLocation: React.FC<{ place: SpacePlace; base: string; mode?: 'painting' | 'plates'; z?: number; soft?: number; life?: boolean }> = ({ place, base, mode = 'painting', z: zPaint = 1400, soft = 0, life = true }) => {
    const st = useSpace();
    if (!st) return null;
    const url = (f: string) => `${base.replace(/\/+$/, '')}/${f}`;
    const fill: React.CSSProperties = { position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover' };
    if (mode === 'painting' && place.depth?.layers?.length) {
        // REAL depth (tools/place_depth.py): each depth layer at its own z, stacked they are the picture at rest, and
        // every layer continues (painted-looking) behind nearer things, so a dolly reveals no hole. Effects from the
        // place's animation map (life) sit on the layer of their own depth. Use <DepthSpace painted="depth">.
        const k = st.width / 1920;
        const sx = st.width * PLACE_BOX.s / 1920, sy = st.height * PLACE_BOX.s / 1080;
        return (
            <>
                {place.depth.layers.map((L, i) => {
                    const [x, y, w, h] = L.box;
                    return (
                        <SpaceLayer key={L.file} z={L.z * k} clipToFloor={false} atmosphere={false} sharp blur={i === 0 ? soft * 0.5 : 0} bleed={Math.round(st.width * 0.08)}>
                            <Img src={url(L.file)} style={{ position: 'absolute', left: st.width * PLACE_BOX.x + x * sx, top: st.height * PLACE_BOX.y + y * sy, width: w * sx, height: h * sy }} />
                        </SpaceLayer>
                    );
                })}
                {life && place.life?.spots?.length ? <PlaceLife place={place} base={base} /> : null}
            </>
        );
    }
    if (mode === 'painting') {
        // ONE picture at one depth behind the people: its plates stacked back into the painting, never pulled apart (a
        // painting has nothing painted behind its walls and tables, so split plates tear on any move). No fog (the
        // painting has its own light), sharp (3 Dec 2026: the soft lens blurred the whole place; soft={1} only on purpose). Overscan 5 % a side (PLACE_BOX). Use
        // <DepthSpace painted>. Without depth layers (tools/place_depth.py make) the place is flat: run it.
        return (
            <>
            <SpaceLayer z={zPaint} clipToFloor={false} atmosphere={false} sharp blur={soft} bleed={Math.round(st.width * 0.08)}>
                <div style={{ position: 'absolute', left: `${PLACE_BOX.x * 100}%`, top: `${PLACE_BOX.y * 100}%`, width: `${PLACE_BOX.s * 100}%`, height: `${PLACE_BOX.s * 100}%` }}>
                    {(place.layers ?? []).map((L) => <Img key={L.id} src={url(L.file)} style={{ ...fill, objectPosition: 'center bottom' }} />)}
                </div>
            </SpaceLayer>
            {life && place.life?.spots?.length ? <PlaceLife place={place} base={base} flatZ={zPaint} /> : null}
            </>
        );
    }
    return (
        <>
            {(place.layers ?? []).map((L) => {
                const plane = place.planes?.[L.id] ?? L.id;
                const z = PLACE_Z[plane] ?? 900;
                // mode="plates": a Place painted AS separate layers (each with its own hidden parts); never for one split picture
                return (
                    <SpaceLayer key={L.id} z={z} clipToFloor={false} atmosphere={z > 0} sharp={z >= 0 && z < 400} bleed={Math.round(st.width * 0.06)}>
                        <div style={{ position: 'absolute', left: '-6%', top: '-6%', width: '112%', height: '112%' }}><Img src={url(L.file)} style={fill} /></div>
                    </SpaceLayer>
                );
            })}
        </>
    );
};
