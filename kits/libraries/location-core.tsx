// location-core: draws one of a channel's BACKGROUNDS (a location built by tools/backgrounds.py, hub batch 1,
// phase 5) at a given frame. Pure React, no Remotion, like rig-core: a video (<LocationPlate> inside a Remotion
// scene) and the Hub's Backgrounds preview (copied by `npm run sync-libraries`) draw with this one file.
//
// A location is four image plates (caparison.location/1): sky (far), mid (the buildings), ground (the floor
// the characters stand on) and fore (one prop near the camera), each with a parallax depth. The camera may pan
// (-1 … 1) and push in (0 … 1): every plate moves by its depth around the horizon line, so the far sky barely
// moves and the foreground prop moves most; the plates are scaled just enough that an edge never shows.
//
// Living, never flashing: the light spots the build found (lit windows, a neon sign) glow and breathe slowly
// (a period of 2.6 s or more, ±20 % — far under the 3-flashes-a-second limit; never a flicker), fog lies on the
// horizon and drifts, a night location gets a soft vignette. Characters go in `children`: they are drawn
// between the ground and the foreground prop; `groundAt` / `placeOnGround` say where a character stands
// (depth 0 = the back of the floor band, 1 = the front) and how big it is there.

import React from 'react';

export interface LocationLayer { id: string; file: string; depth: number }
export interface LocationLight { x: number; y: number; r: number; color: string }
export interface Location {
    schema: string; key: string; name: string; words?: string; size: [number, number];
    layers: LocationLayer[];
    /** the horizon line, a part of the height from the top */
    horizon: number;
    /** the floor band characters stand in (parts of the height): back = far, front = near */
    floor: { back: number; front: number };
    fore?: { box: [number, number, number, number]; side: 'left' | 'right' } | null;
    fog: { color: string; amount: number };
    lights: LocationLight[];
    night?: boolean;
}
export interface LocationCamera {
    /** -1 (left) … 1 (right) */
    pan?: number;
    /** 0 … 1: pushes in toward the horizon */
    push?: number;
    /** Hub batch 3: a tracking camera that follows someone walking: how far the world has moved this frame (px of
     *  the ground plane, + = the camera moved right; `followShift` works it out) … */
    shift?: number;
    /** … and the most it moves in the whole shot (px): the plates are made big enough for it once, so they never
     *  pump in size and their edges never show. */
    reach?: number;
}
export type LocationAssetUrl = (file: string) => string;
export type LocationImg = (p: { src: string; alt: string; style: React.CSSProperties }) => React.ReactElement;

/** How far a pan of 1 moves a plate of depth 1, as a part of the width. */
export const PAN = 0.045;
/** How much a push of 1 grows a plate of depth 1. */
export const PUSH = 0.14;
/** The slowest breathing light period; every light is at least this slow (seconds). */
export const LIGHT_PERIOD_MIN = 2.6;

const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));

/** Hub batch 3: every plate is drawn this much bigger on each side than its moves need (a part of the width): a
 *  camera drift, a shake or a rounding never shows a dark strip at the frame's edge. */
export const OVERSCAN = 0.02;
/** The most a tracking shot moves the ground plane, a part of the width (a plate grows to cover it: 1 + 2·this). */
export const TRACK_MAX = 0.18;

/** A plate's place for the camera: its sideways shift (px) and scale around the horizon line. The scale covers the
 *  pan, the tracking reach and the overscan margin, so no edge of the plate ever shows. */
export const plateTransform = (depth: number, cam: LocationCamera | undefined, width: number): { x: number; scale: number } => {
    const pan = clamp(cam?.pan ?? 0, -1, 1);
    const push = clamp(cam?.push ?? 0, 0, 1);
    const reach = clamp(Math.abs(cam?.reach ?? 0), 0, TRACK_MAX * width);
    const shift = clamp(cam?.shift ?? 0, -reach, reach);
    return {
        x: -pan * PAN * depth * width - shift * depth,
        scale: 1 + 2 * PAN * depth + 2 * (reach / width) * depth + 2 * OVERSCAN + PUSH * push * depth,
    };
};

/** The smallest share of each plate that is past the frame's edges at this camera (px of the frame, per side):
 *  never below 0 — the gate in tests and tools/visual_gates.py. */
export const plateMargins = (depth: number, cam: LocationCamera | undefined, width: number, height: number, horizon: number) => {
    const t = plateTransform(depth, cam, width);
    const left = width / 2 - (width / 2) * t.scale + t.x;
    const right = width / 2 + (width / 2) * t.scale + t.x;
    const hz = horizon * height;
    const top = hz - hz * t.scale, bottom = hz + (height - hz) * t.scale;
    return { left: -left, right: right - width, top: -top, bottom: bottom - height };
};

/**
 * Hub batch 3: a camera that tracks someone walking across a location. `xAt(f)` = where they stand (px of the
 * stage) at frame f; the camera keeps them inside the middle `deadZone` of the frame, follows a little behind (lag,
 * in frames) and never moves the ground more than `reach` px: -> the shift for this frame. Same frames, same shift.
 */
export const followShift = (xAt: (f: number) => number, frame: number, opts: {
    width: number; from?: number; reach?: number; deadZone?: number; lag?: number;
}): number => {
    const { width } = opts;
    const reach = Math.min(opts.reach ?? TRACK_MAX * width, TRACK_MAX * width);
    const dz = (opts.deadZone ?? 0.2) * width / 2;
    const lag = Math.max(1, opts.lag ?? 10);
    const from = opts.from ?? 0;
    const wantAt = (f: number) => {
        const off = xAt(f) - width / 2;                       // where the subject is from the middle of the stage
        return clamp(off > dz ? off - dz : off < -dz ? off + dz : 0, -reach, reach);
    };
    let cam = wantAt(from), vel = 0;                          // the shot opens with the camera already on its subject
    const k = 1 / lag;
    for (let f = from + 1; f <= frame; f++) {
        const want = wantAt(f);
        // a critically damped follow: no overshoot, no jerk
        const acc = k * k * (want - cam) - 2 * k * vel;
        vel += acc;
        cam += vel;
    }
    return clamp(cam, -reach, reach);
};

/** A standing person's height at the front of the floor band, a part of the frame's height (a cartoon street:
 * at the back, near the building fronts, about a door's height). */
export const PERSON_FRONT = 0.42;
/** A person at the back of the floor band is this much of their front size (the horizon a location measures is
 * where the ground meets the buildings, not the camera's eye line, so the drawing's perspective is mild). */
export const BACK_SCALE = 0.55;

/** Where a character stands: depth 0 (the back of the floor band) … 1 (the front) -> the floor y (px, camera
 * at rest), its scale (1 at the front, BACK_SCALE at the back) and a standing person's height there (px). */
export const groundAt = (loc: Location, depth: number, height: number): { y: number; scale: number; person: number } => {
    const d = clamp(depth, 0, 1);
    const yf = loc.floor.back + (loc.floor.front - loc.floor.back) * d;
    const scale = BACK_SCALE + (1 - BACK_SCALE) * d;
    return { y: yf * height, scale, person: PERSON_FRONT * height * scale };
};

/** The characters' layer: its children (absolute, in the plate's px, camera at rest) move with the ground plane. */
export const OnGround: React.FC<{ location: Location; camera?: LocationCamera; width: number; children?: React.ReactNode }> = ({ location, camera, width, children }) => {
    const t = plateTransform(1, camera, width);
    return (
        <div style={{ position: 'absolute', inset: 0, transform: `translateX(${t.x.toFixed(2)}px) scale(${t.scale.toFixed(4)})`,
            transformOrigin: `50% ${(location.horizon * 100).toFixed(2)}%` }}>
            {children}
        </div>
    );
};

/** A point on the ground plane (x a part of the width, depth as in groundAt) seen through the camera -> px. */
export const placeOnGround = (loc: Location, cam: LocationCamera | undefined, width: number, height: number, x: number, depth: number):
    { x: number; y: number; scale: number } => {
    const g = groundAt(loc, depth, height);
    const t = plateTransform(1, cam, width);
    const hz = loc.horizon * height;
    return { x: width / 2 + (x * width - width / 2) * t.scale + t.x, y: hz + (g.y - hz) * t.scale, scale: g.scale * t.scale };
};

/** A slow camera drift for a held shot (pan from `from` to `to` over `seconds`, eased). */
export const driftCamera = (frame: number, fps: number, seconds: number, from = -0.6, to = 0.6, push = 0): LocationCamera => {
    const t = clamp(frame / Math.max(1, seconds * fps), 0, 1);
    const e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
    return { pan: from + (to - from) * e, push: push * e };
};

/** A light's brightness at a frame (0.6 … 1): a slow breath, its own period and phase; never a flicker. */
export const lightLevel = (i: number, frame: number, fps: number): number => {
    const period = LIGHT_PERIOD_MIN + (i % 4) * 0.7;
    return 0.8 + 0.2 * Math.sin((2 * Math.PI * frame) / (period * fps) + i * 1.7);
};

const hexA = (hex: string, a: number): string => {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
    const n = m ? parseInt(m[1], 16) : 0x202040;
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${clamp(a, 0, 1).toFixed(3)})`;
};

const PlainImg: LocationImg = ({ src, alt, style }) => <img src={src} alt={alt} style={style} draggable={false} />;

/** A place made from ONE picture (tools/depth_planes.py split: `synthetic`; OpenAI Places: `source.maker`). */
export const isPainted = (loc: Location): boolean => {
    const l = loc as Location & { synthetic?: unknown; source?: { maker?: string } | null };
    return !!l.synthetic || l.source?.maker === 'openai';
};
/** A painted place as one plate: every layer at the same depth, no fog, no added lights. */
export const paintedLocation = (loc: Location): Location =>
    (isPainted(loc) ? { ...loc, layers: loc.layers.map((l) => ({ ...l, depth: 0.35 })), fog: { ...loc.fog, amount: 0 }, lights: [] } : loc);

export const LocationPlate: React.FC<{
    location: Location; assetUrl: LocationAssetUrl; frame: number; fps?: number; width: number; height: number;
    camera?: LocationCamera;
    /** fog strength, a multiplier of the location's own (0 = none) */
    fog?: number;
    /** the lights glow (default true) */
    lights?: boolean;
    Img?: LocationImg;
    /** the characters: drawn between the ground and the foreground prop (absolute, in the plate's px) */
    children?: React.ReactNode;
    style?: React.CSSProperties;
}> = ({ location: given, assetUrl, frame, fps = 30, width, height, camera, fog = 1, lights = true, Img = PlainImg, children, style }) => {
    // A painted place (one picture split into plates, e.g. OpenAI Places): ONE picture that moves as one, no fog, no
    // added lights (it has its own); never its plates pulled apart (nothing is painted behind its walls and tables).
    const loc = paintedLocation(given);
    const hz = loc.horizon;
    const origin = `50% ${(hz * 100).toFixed(2)}%`;
    const layer = (id: string) => loc.layers.find((l) => l.id === id);
    const plate = (l: LocationLayer | undefined, extra?: React.ReactNode) => {
        if (!l) return null;
        const t = plateTransform(l.depth, camera, width);
        return (
            <div key={l.id} style={{ position: 'absolute', inset: 0, transform: `translateX(${t.x.toFixed(2)}px) scale(${t.scale.toFixed(4)})`, transformOrigin: origin }}>
                <Img src={assetUrl(l.file)} alt="" style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover' }} />
                {extra}
            </div>
        );
    };
    const t = frame / fps;
    const fogA = clamp(loc.fog.amount * fog, 0, 0.8) * (0.88 + 0.12 * Math.sin((2 * Math.PI * t) / 9));
    const glows = lights ? loc.lights.map((L, i) => {
        const size = L.r * 2 * width;
        return (
            <div key={`light-${i}`} style={{
                position: 'absolute', left: L.x * width - size / 2, top: L.y * height - size / 2, width: size, height: size, borderRadius: '50%',
                background: `radial-gradient(circle, ${hexA(L.color, 0.5)} 0%, ${hexA(L.color, 0.18)} 40%, ${hexA(L.color, 0)} 70%)`,
                opacity: lightLevel(i, frame, fps), mixBlendMode: 'screen', pointerEvents: 'none',
            }} />
        );
    }) : null;
    // fog: a band on the horizon (in front of the buildings, behind the floor) and two slow wisps over the floor
    const wisp = (k: number) => {
        const x = ((t / (24 + k * 9) + k * 0.37) % 1) * 1.6 - 0.3;
        return (
            <div key={`wisp-${k}`} style={{
                position: 'absolute', left: (x - 0.35) * width, top: (hz - 0.04 + k * 0.05) * height, width: 0.7 * width, height: 0.16 * height,
                background: `radial-gradient(ellipse at center, ${hexA(loc.fog.color, fogA * 0.55)} 0%, ${hexA(loc.fog.color, 0)} 70%)`, pointerEvents: 'none',
            }} />
        );
    };
    return (
        <div style={{ position: 'relative', width, height, overflow: 'hidden', background: '#000', ...style }} data-location={loc.key}>
            {plate(layer('sky'))}
            {plate(layer('mid'), glows)}
            {fog > 0 && (
                <div style={{
                    position: 'absolute', left: 0, right: 0, top: (hz - 0.2) * height, height: 0.3 * height, pointerEvents: 'none',
                    background: `linear-gradient(to bottom, ${hexA(loc.fog.color, 0)} 0%, ${hexA(loc.fog.color, fogA)} 66%, ${hexA(loc.fog.color, 0)} 100%)`,
                }} />
            )}
            {plate(layer('ground'))}
            {fog > 0 && [0, 1].map(wisp)}
            {children}
            {plate(layer('fore'))}
            {loc.night && (
                <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none', background: 'radial-gradient(ellipse at 50% 45%, rgba(0,0,0,0) 55%, rgba(5,6,25,0.38) 100%)' }} />
            )}
        </div>
    );
};
