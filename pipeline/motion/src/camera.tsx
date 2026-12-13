// A 2D camera over parallax layers: eased moves between keys, speed ramps
// (per-key easing), a subtle handheld drift, and decaying impact shakes.
//
// World coordinates = the subject layer's own coordinates (depth 1). The
// camera's (x, y) is the world point at the center of the frame. A layer at
// depth d moves d times as much as the subject layer: 0 = fixed (sky),
// 0.2–0.5 = far, 1 = subject, 1.2–1.8 = foreground.
import React, { createContext, useContext } from 'react';
import { useCurrentFrame, useVideoConfig } from 'remotion';
import { EaseFn, EaseName, easeOf, lerp, ramp, shakeAt, wander } from './ease';

export type CamKey = {
    /** Frame this key is reached. */
    at: number;
    x?: number;
    y?: number;
    zoom?: number;
    /** Roll in degrees. */
    rotate?: number;
    /** Curve from the previous key to this one ('ramp' = speed ramp into it). */
    ease?: EaseName | EaseFn;
};

export type Shake = { at: number; amp?: number; frames?: number };

export type CamState = { x: number; y: number; zoom: number; rotate: number; dx: number; dy: number; w: number; h: number };

/** Camera state at a frame, from keys (values carry forward when a key omits them). */
export const cameraAt = (frame: number, keys: CamKey[], w: number, h: number, shakes: Shake[] = [], drift = 0, seed = 'cam'): CamState => {
    const ks = [...keys].sort((a, b) => a.at - b.at);
    const val = (prop: 'x' | 'y' | 'zoom' | 'rotate', dflt: number) => {
        let prevAt = -Infinity;
        let prevV = dflt;
        let seen = false;
        for (const k of ks) {
            const v = k[prop];
            if (v === undefined) continue;
            if (!seen) { prevV = v; prevAt = k.at; seen = true; if (frame <= k.at) return v; continue; }
            if (frame <= k.at) return lerp(prevV, v, ramp(frame, prevAt, k.at, easeOf(k.ease ?? 'smooth')));
            prevV = v;
            prevAt = k.at;
        }
        return prevV;
    };
    let dx = 0;
    let dy = 0;
    for (const s of shakes) {
        const o = shakeAt(frame - s.at, s.amp ?? 8, s.frames ?? 10, `${seed}${s.at}`);
        dx += o.x;
        dy += o.y;
    }
    if (drift > 0) {
        dx += wander(`${seed}dx`, frame / 45) * drift;
        dy += wander(`${seed}dy`, frame / 55) * drift * 0.7;
    }
    return { x: val('x', w / 2), y: val('y', h / 2), zoom: val('zoom', 1), rotate: val('rotate', 0), dx, dy, w, h };
};

/** Transform (origin 0 0) for a layer at `depth` under camera state `c`. */
export const layerTransform = (c: CamState, depth: number, svg = false) => {
    const cx = c.w / 2 + (c.x - c.w / 2) * depth;
    const cy = c.h / 2 + (c.y - c.h / 2) * depth;
    const z = Math.max(0.05, 1 + (c.zoom - 1) * depth);
    const sx = c.dx * Math.min(1, depth + 0.3);
    const sy = c.dy * Math.min(1, depth + 0.3);
    return svg
        ? `translate(${c.w / 2 + sx} ${c.h / 2 + sy}) rotate(${c.rotate}) scale(${z}) translate(${-cx} ${-cy})`
        : `translate(${c.w / 2 + sx}px, ${c.h / 2 + sy}px) rotate(${c.rotate}deg) scale(${z}) translate(${-cx}px, ${-cy}px)`;
};

/** Where a world point lands on screen (to place a label on a moving subject). */
export const toScreen = (c: CamState, p: { x: number; y: number }, depth = 1) => {
    const cx = c.w / 2 + (c.x - c.w / 2) * depth;
    const cy = c.h / 2 + (c.y - c.h / 2) * depth;
    const z = 1 + (c.zoom - 1) * depth;
    const r = (c.rotate * Math.PI) / 180;
    const ux = (p.x - cx) * z;
    const uy = (p.y - cy) * z;
    return { x: c.w / 2 + c.dx + ux * Math.cos(r) - uy * Math.sin(r), y: c.h / 2 + c.dy + ux * Math.sin(r) + uy * Math.cos(r) };
};

const Ctx = createContext<CamState | null>(null);

export const useCamera = () => {
    const c = useContext(Ctx);
    const { width, height } = useVideoConfig();
    return c ?? { x: width / 2, y: height / 2, zoom: 1, rotate: 0, dx: 0, dy: 0, w: width, h: height };
};

/**
 * The camera. Put <Layer>s (HTML) inside it, or an <svg> with <LayerG>s.
 * `drift` adds a slow handheld wander in px (0 = locked off).
 */
export const Camera: React.FC<{
    keys: CamKey[];
    shake?: Shake[];
    drift?: number;
    seed?: string;
    children: React.ReactNode;
}> = ({ keys, shake = [], drift = 0, seed = 'cam', children }) => {
    const frame = useCurrentFrame();
    const { width, height } = useVideoConfig();
    const c = cameraAt(frame, keys, width, height, shake, drift, seed);
    return <Ctx.Provider value={c}><div style={{ position: 'absolute', inset: 0, overflow: 'hidden' }}>{children}</div></Ctx.Provider>;
};

/** An HTML parallax layer. `blur` (px) softens far or near layers for depth of field. */
export const Layer: React.FC<{ depth?: number; blur?: number; children: React.ReactNode; style?: React.CSSProperties }> = ({ depth = 1, blur = 0, children, style }) => {
    const c = useCamera();
    return (
        <div data-camera="layer" style={{ position: 'absolute', left: 0, top: 0, width: c.w, height: c.h, transformOrigin: '0 0', transform: layerTransform(c, depth), filter: blur ? `blur(${blur}px)` : undefined, ...style }}>
            {children}
        </div>
    );
};

/** An SVG parallax layer (a <g>), for kits that draw a whole scene in one <svg>. */
export const LayerG: React.FC<{ depth?: number; children: React.ReactNode }> = ({ depth = 1, children }) => {
    const c = useCamera();
    return <g transform={layerTransform(c, depth, true)}>{children}</g>;
};
