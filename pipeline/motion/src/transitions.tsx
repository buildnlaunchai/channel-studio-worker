// Scene timeline with transitions, match-cut helpers and shape morphs.
//
// <Scenes> lays scenes on the voice-over's timeline. A scene's `in`
// transition starts at its `from` frame; the previous scene keeps playing
// under it for the transition's length, so scene starts stay on the VO.
import React from 'react';
import { AbsoluteFill, interpolateColors, Sequence, useCurrentFrame, useVideoConfig } from 'remotion';
import { clamp, EaseName, lerp, ramp } from './ease';
import type { Dir } from './enter';
import { useTheme } from './theme';

export type Box = { x: number; y: number; w: number; h: number };

export type TransitionType =
    | 'cut'       // a hard cut (only where the plan says so)
    | 'dissolve'  // cross-dissolve
    | 'push'      // both scenes travel along `dir`, with motion blur
    | 'slide'     // the new scene slides over, the old one drifts and dims
    | 'wipe'      // a hard-edged reveal along `dir` with an accent edge
    | 'liquid'    // a wavy color blob rises over the frame and retreats (cut hidden under it)
    | 'iris'      // a circle opens from `center` (a lamp, an eye, a coin)
    | 'zoom'      // zoom-through: the old scene blows past the camera into the new one
    | 'whip'      // a very fast push with heavy blur
    | 'flare'     // a light flare peaks and the scene changes inside it
    | 'match';    // match dissolve: the old scene moves so box `from` lands on box `to`

export type Transition = {
    type: TransitionType;
    /** Length in frames (0 for a cut; ≥ 6 otherwise). */
    frames: number;
    dir?: Dir;
    /** Blob / flare / edge color (theme accent or glow by default). */
    color?: string;
    /** Iris / zoom center, as fractions of the frame (0–1). */
    center?: { x: number; y: number };
    /** Match: the element's box in the old scene and in the new one (px). */
    from?: Box;
    to?: Box;
    ease?: EaseName;
};

export type SceneProps = {
    id: string;
    /** First frame of the scene (from the VO cue sheet). */
    from: number;
    /** Frames until the next scene starts. */
    dur: number;
    /** Transition into this scene. */
    in?: Transition;
    children: React.ReactNode;
};

/** A scene inside <Scenes>. Its children see frame 0 at `from`. */
export const Scene: React.FC<SceneProps> = () => null;

const vec = (dir: Dir) => ({ up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] }[dir]);

type Look = { style: React.CSSProperties; blur: number; z: number };

/** How the incoming scene looks at progress p (0 → 1). */
const enterLook = (t: Transition, p: number, W: number, H: number): Look => {
    const [vx, vy] = vec(t.dir ?? 'left');
    switch (t.type) {
        case 'cut': return { style: {}, blur: 0, z: 1 };
        case 'dissolve': return { style: { opacity: p }, blur: 0, z: 1 };
        case 'push':
        case 'whip': {
            const k = 1 - p;
            return { style: { transform: `translate(${-vx * W * k}px, ${-vy * H * k}px)` }, blur: Math.sin(Math.PI * p) * (t.type === 'whip' ? 40 : 14), z: 1 };
        }
        case 'slide': {
            const k = 1 - p;
            return { style: { transform: `translate(${-vx * W * k}px, ${-vy * H * k}px)`, boxShadow: `0 0 80px rgba(0,0,0,${0.5 * Math.sin(Math.PI * p)})` }, blur: 0, z: 1 };
        }
        case 'wipe': {
            // `dir` = the way the edge travels; 'left' reveals the new scene from the right
            const h = `${((1 - p) * 100).toFixed(3)}%`;
            const inset = { left: `0 0 0 ${h}`, right: `0 ${h} 0 0`, up: `${h} 0 0 0`, down: `0 0 ${h} 0` }[t.dir ?? 'left'];
            return { style: { clipPath: `inset(${inset})` }, blur: 0, z: 1 };
        }
        case 'liquid':
        case 'flare':
            return { style: { opacity: clamp((p - 0.42) / 0.16) }, blur: 0, z: 1 };
        case 'iris': {
            const c = t.center ?? { x: 0.5, y: 0.5 };
            const far = Math.hypot(Math.max(c.x, 1 - c.x) * W, Math.max(c.y, 1 - c.y) * H);
            const r = p * far * 1.02;
            return { style: { clipPath: `circle(${r.toFixed(2)}px at ${c.x * 100}% ${c.y * 100}%)` }, blur: 0, z: 1 };
        }
        case 'zoom':
            return { style: { transform: `scale(${0.82 + 0.18 * p})`, opacity: clamp((p - 0.15) / 0.5) }, blur: (1 - p) * 6, z: 0 };
        case 'match':
            return { style: { opacity: clamp((p - 0.35) / 0.5), transform: `scale(${1.03 - 0.03 * p})` }, blur: 0, z: 1 };
    }
};

/** How the outgoing scene looks at progress q (0 → 1). */
const exitLook = (t: Transition, q: number, W: number, H: number): Look => {
    const [vx, vy] = vec(t.dir ?? 'left');
    switch (t.type) {
        case 'push':
        case 'whip':
            return { style: { transform: `translate(${vx * W * q}px, ${vy * H * q}px)` }, blur: Math.sin(Math.PI * q) * (t.type === 'whip' ? 40 : 14), z: 0 };
        case 'slide':
            return { style: { transform: `translate(${vx * W * q * 0.3}px, ${vy * H * q * 0.3}px)`, filter: `brightness(${1 - 0.35 * q})` }, blur: 0, z: 0 };
        case 'zoom': {
            const c = t.center ?? { x: 0.5, y: 0.5 };
            return { style: { transform: `scale(${1 + q * q * 2.2})`, transformOrigin: `${c.x * 100}% ${c.y * 100}%`, opacity: 1 - clamp((q - 0.35) / 0.55) }, blur: q * 10, z: 2 };
        }
        case 'match': {
            if (!t.from || !t.to) return { style: {}, blur: 0, z: 0 };
            return { style: { transform: matchTransform(t.from, t.to, q), transformOrigin: '0 0' }, blur: 0, z: 0 };
        }
        default:
            return { style: {}, blur: 0, z: 0 };
    }
};

/**
 * CSS transform (origin 0 0) that moves box `a` toward box `b` by t (0–1).
 * Use it to push into an element so it lands exactly where the next shot's
 * matching element sits (a match cut that hides the cut).
 */
export const matchTransform = (a: Box, b: Box, t: number) => {
    const s = lerp(1, b.w / a.w, t);
    const ax = a.x + a.w / 2;
    const ay = a.y + a.h / 2;
    const bx = lerp(ax, b.x + b.w / 2, t);
    const by = lerp(ay, b.y + b.h / 2, t);
    return `translate(${bx - ax * s}px, ${by - ay * s}px) scale(${s})`;
};

const typeEase = (t: Transition): EaseName =>
    t.ease ?? (t.type === 'liquid' || t.type === 'flare' ? 'smooth' : t.type === 'whip' ? 'whip' : t.type === 'zoom' ? 'ramp' : 'inOut');

/** Overlays drawn above both scenes during some transitions. */
const Overlay: React.FC<{ t: Transition; p: number; W: number; H: number; accent: string; glow: string; id: string }> = ({ t, p, W, H, accent, glow, id }) => {
    if (p <= 0 || p >= 1) return null;
    if (t.type === 'liquid') {
        const up = ramp(p, 0, 0.5, 'inOut');
        const off = ramp(p, 0.5, 1, 'inOut');
        const top = lerp(H + 120, -220, up);
        const bottom = lerp(H + 260, -320, off);
        const n = 9;
        const amp = 70 * (1 - Math.abs(up - 0.5) * 1.3) * (1 - off * 0.6);
        let d = `M -60 ${bottom} L -60 ${top}`;
        for (let i = 0; i <= n; i++) {
            const x = -60 + ((W + 120) / n) * i;
            const wav = Math.sin(i * 1.7 + p * 12) * amp;
            d += ` Q ${x - (W + 120) / n / 2} ${top + wav - 70} ${x} ${top + wav}`;
        }
        d += ` L ${W + 60} ${bottom} Z`;
        return <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}><path d={d} fill={t.color ?? accent} /></svg>;
    }
    if (t.type === 'flare') {
        const k = Math.sin(Math.PI * p);
        const c = t.center ?? { x: 0.5, y: 0.5 };
        const col = t.color ?? glow;
        return (
            <AbsoluteFill style={{ mixBlendMode: 'screen', pointerEvents: 'none' }}>
                <AbsoluteFill style={{ background: `radial-gradient(circle at ${c.x * 100}% ${c.y * 100}%, ${col} 0%, ${col} ${k * 55}%, transparent ${15 + k * 95}%)`, opacity: Math.pow(k, 0.6) }} />
                <AbsoluteFill style={{ background: col, opacity: clamp((k - 0.88) / 0.12) }} />
            </AbsoluteFill>
        );
    }
    if (t.type === 'wipe') {
        const dir = t.dir ?? 'left';
        const [vx, vy] = vec(dir);
        const pos = vx !== 0 ? (vx < 0 ? (1 - p) * W : p * W) : vy < 0 ? (1 - p) * H : p * H;
        const s: React.CSSProperties = vx !== 0
            ? { left: pos - 6, top: 0, width: 12, height: H }
            : { top: pos - 6, left: 0, height: 12, width: W };
        return <div key={id} style={{ position: 'absolute', background: t.color ?? accent, ...s }} />;
    }
    return null;
};

/** Horizontal/vertical motion blur as an SVG filter (CSS blur() is round). */
const MotionBlurDef: React.FC<{ id: string; amount: number; dir: Dir }> = ({ id, amount, dir }) => {
    const horiz = dir === 'left' || dir === 'right';
    return (
        <svg width={0} height={0} style={{ position: 'absolute' }}>
            <filter id={id} x="-10%" y="-10%" width="120%" height="120%">
                <feGaussianBlur stdDeviation={horiz ? `${amount} 0` : `0 ${amount}`} />
            </filter>
        </svg>
    );
};

/** The VO-timed scene list. Children are <Scene> elements, in order. */
export const Scenes: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    const frame = useCurrentFrame();
    const { width: W, height: H } = useVideoConfig();
    const theme = useTheme();
    const items = React.Children.toArray(children).filter(React.isValidElement) as React.ReactElement<SceneProps>[];
    const overlays: React.ReactNode[] = [];
    const layers = items.map((el, i) => {
        const s = el.props;
        const next = items[i + 1]?.props;
        const nin = next?.in && next.in.type !== 'cut' ? next.in : undefined;
        const end = Math.max(s.from + s.dur, next ? next.from + (nin?.frames ?? 0) : s.from + s.dur);
        if (frame < s.from || frame >= end) return null;
        const tin = s.in && s.in.type !== 'cut' ? s.in : undefined;
        let style: React.CSSProperties = {};
        let blur = 0;
        let blurDir: Dir = 'left';
        let z = 1;
        if (tin && frame < s.from + tin.frames) {
            const p = ramp(frame, s.from, s.from + tin.frames, typeEase(tin));
            const lk = enterLook(tin, p, W, H);
            style = { ...style, ...lk.style };
            blur = Math.max(blur, lk.blur);
            blurDir = tin.dir ?? 'left';
            z = lk.z;
            overlays.push(<Overlay key={`o${i}`} id={`o${i}`} t={tin} p={ramp(frame, s.from, s.from + tin.frames, 'smooth')} W={W} H={H} accent={theme.colors.accent} glow={theme.colors.glow} />);
        }
        if (nin && next && frame >= next.from) {
            const q = ramp(frame, next.from, next.from + nin.frames, typeEase(nin));
            const lk = exitLook(nin, q, W, H);
            style = { ...style, ...lk.style };
            blur = Math.max(blur, lk.blur);
            blurDir = nin.dir ?? 'left';
            z = lk.z;
        }
        const fid = `mb-${s.id}`;
        return (
            <AbsoluteFill key={s.id} style={{ zIndex: z * 1000 + i }}>
                {blur > 0.3 ? <MotionBlurDef id={fid} amount={blur} dir={blurDir} /> : null}
                <AbsoluteFill style={{ ...style, filter: [style.filter, blur > 0.3 ? `url(#${fid})` : ''].filter(Boolean).join(' ') || undefined }}>
                    <Sequence from={s.from} durationInFrames={end - s.from} name={s.id} layout="none">
                        <AbsoluteFill>{s.children}</AbsoluteFill>
                    </Sequence>
                </AbsoluteFill>
            </AbsoluteFill>
        );
    });
    return (
        // isolation: the scenes' z-order stays inside <Scenes>, so text and badges
        // drawn after it are always on top
        <AbsoluteFill style={{ overflow: 'hidden', isolation: 'isolate' }}>
            {layers}
            <AbsoluteFill style={{ zIndex: 100000, pointerEvents: 'none' }}>{overlays}</AbsoluteFill>
        </AbsoluteFill>
    );
};

// ---------- morph ----------

type Pt = [number, number];
const sampleCache = new Map<string, Pt[]>();

/** n points evenly spaced along an SVG path (measured in the browser). */
export const samplePath = (d: string, n = 120): Pt[] => {
    const key = `${n}|${d}`;
    const hit = sampleCache.get(key);
    if (hit) return hit;
    const el = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    el.setAttribute('d', d);
    const len = el.getTotalLength();
    const pts: Pt[] = [];
    for (let i = 0; i < n; i++) {
        const p = el.getPointAtLength((len * i) / n);
        pts.push([p.x, p.y]);
    }
    sampleCache.set(key, pts);
    return pts;
};

const alignCache = new Map<string, Pt[]>();

/** Rotates (and if needed reverses) b's points so they pair up with a's. */
const align = (a: Pt[], b: Pt[], key: string): Pt[] => {
    const hit = alignCache.get(key);
    if (hit) return hit;
    let best = b;
    let bestCost = Infinity;
    for (const cand of [b, [...b].reverse()]) {
        for (let k = 0; k < cand.length; k++) {
            let cost = 0;
            for (let i = 0; i < a.length; i += 4) {
                const q = cand[(i + k) % cand.length];
                cost += (a[i][0] - q[0]) ** 2 + (a[i][1] - q[1]) ** 2;
            }
            if (cost < bestCost) {
                bestCost = cost;
                best = cand.map((_, i) => cand[(i + k) % cand.length]);
            }
        }
    }
    alignCache.set(key, best);
    return best;
};

/** A closed shape that morphs from one SVG path into another (fill color too). */
export const Morph: React.FC<{
    from: string;
    to: string;
    at: number;
    frames?: number;
    fromColor?: string;
    toColor?: string;
    points?: number;
    ease?: EaseName;
} & Omit<React.SVGProps<SVGPathElement>, 'from' | 'to'>> = ({ from, to, at, frames = 24, fromColor, toColor, points = 120, ease: e = 'inOut', ...rest }) => {
    const frame = useCurrentFrame();
    const p = ramp(frame, at, at + Math.max(6, frames), e);
    const a = samplePath(from, points);
    const b = align(a, samplePath(to, points), `${points}|${from}|${to}`);
    const d = a.map((pt, i) => `${i ? 'L' : 'M'} ${lerp(pt[0], b[i][0], p).toFixed(2)} ${lerp(pt[1], b[i][1], p).toFixed(2)}`).join(' ') + ' Z';
    const fill = fromColor && toColor ? interpolateColors(p, [0, 1], [fromColor, toColor]) : rest.fill;
    return <path {...rest} d={d} fill={fill} />;
};

