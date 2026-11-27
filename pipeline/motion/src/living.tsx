// Living frames: low-amplitude secondary motion so no shot looks frozen.
// Float, sway, breathe, flicker; particles (snow, dust, sparks, embers);
// glows and light rays; grain, vignette and texture overlays from the theme.
// Everything is deterministic (seeded), so re-renders and chunks match.
import React from 'react';
import { AbsoluteFill, random, useCurrentFrame, useVideoConfig } from 'remotion';
import { clamp, lerp, noise1, ramp, wander } from './ease';
import { useTheme } from './theme';

type As = 'div' | 'g';

const wrap = (as: As, style: React.CSSProperties, children: React.ReactNode, origin = 'center') =>
    as === 'g'
        ? <g style={{ ...style, transformBox: 'fill-box', transformOrigin: origin } as React.CSSProperties}>{children}</g>
        : <div style={{ ...style, transformOrigin: origin }}>{children}</div>;

/** Vertical bob in px: `amp` px over `period` frames, with a seeded phase. */
export const useFloat = (seed: string | number = 'f', amp = 6, period = 90) => {
    const f = useCurrentFrame();
    const phase = random(`float${seed}`) * Math.PI * 2;
    return Math.sin((f / period) * Math.PI * 2 + phase) * amp + wander(`float${seed}`, f / period) * amp * 0.25;
};

export const Float: React.FC<{ amp?: number; period?: number; seed?: string | number; as?: As; children: React.ReactNode }> = ({ amp = 6, period = 90, seed = 'f', as = 'div', children }) => {
    const y = useFloat(seed, amp, period);
    return wrap(as, { transform: `translateY(${y}px)` }, children);
};

/** Rotation in degrees swinging around `origin` (signs, lanterns, plants, hanging things). */
export const Sway: React.FC<{ deg?: number; period?: number; seed?: string | number; origin?: string; as?: As; children: React.ReactNode }> = ({ deg = 3, period = 110, seed = 's', origin = '50% 0%', as = 'div', children }) => {
    const f = useCurrentFrame();
    const phase = random(`sway${seed}`) * Math.PI * 2;
    const r = Math.sin((f / period) * Math.PI * 2 + phase) * deg + noise1(`sway${seed}`, f / 40) * deg * 0.2;
    return wrap(as, { transform: `rotate(${r}deg)` }, children, origin);
};

/** A slow scale pulse anchored at the bottom (a sleeping chest, a resting figure). */
export const Breathe: React.FC<{ amount?: number; period?: number; seed?: string | number; origin?: string; as?: As; children: React.ReactNode }> = ({ amount = 0.015, period = 100, seed = 'b', origin = '50% 100%', as = 'div', children }) => {
    const f = useCurrentFrame();
    const phase = random(`br${seed}`) * Math.PI * 2;
    const s = 1 + Math.sin((f / period) * Math.PI * 2 + phase) * amount;
    return wrap(as, { transform: `scale(${1 + (s - 1) * 0.4}, ${s})` }, children, origin);
};

/** A flame or bulb flicker multiplier in [1 − amount, 1]. */
export const useFlicker = (seed: string | number = 'fl', amount = 0.15, speed = 1) => {
    const f = useCurrentFrame() * speed;
    // soft, not jittery: no component faster than ~2.5 frames (frame-to-frame
    // jumps on a big glow read as flashing, and QC counts them as pops)
    const n = noise1(`fl${seed}`, f / 5) * 0.55 + noise1(`fl2${seed}`, f / 2.5) * 0.3 + noise1(`fl3${seed}`, f / 13) * 0.15;
    return 1 - amount * (0.5 + 0.5 * n);
};

export const Flicker: React.FC<{ amount?: number; speed?: number; seed?: string | number; as?: As; children: React.ReactNode }> = ({ amount = 0.15, speed = 1, seed = 'fl', as = 'div', children }) => {
    const k = useFlicker(seed, amount, speed);
    return wrap(as, { opacity: k }, children);
};

export type ParticleKind = 'snow' | 'dust' | 'sparks' | 'embers' | 'rain';

/**
 * Particles over the frame (or a box). Snow falls and sways, dust drifts and
 * twinkles in light, sparks shoot from `emitter` with gravity, embers rise
 * and flicker, rain streaks. `at`/`out` fade the whole system in and out;
 * `burst` fires sparks once at `at` instead of looping.
 */
export const Particles: React.FC<{
    kind: ParticleKind;
    count?: number;
    seed?: string | number;
    color?: string;
    /** Size multiplier. */
    size?: number;
    /** Speed multiplier. */
    speed?: number;
    /** Horizontal wind in px per frame. */
    wind?: number;
    /** Area (px); default the whole frame. */
    box?: { x: number; y: number; w: number; h: number };
    emitter?: { x: number; y: number };
    at?: number;
    out?: number;
    burst?: boolean;
    opacity?: number;
    blend?: React.CSSProperties['mixBlendMode'];
}> = ({ kind, count = 60, seed = 'p', color, size = 1, speed = 1, wind = 0, box, emitter, at = 0, out, burst = false, opacity = 1, blend }) => {
    const f = useCurrentFrame();
    const { width, height } = useVideoConfig();
    const theme = useTheme();
    const B = box ?? { x: 0, y: 0, w: width, h: height };
    const sys = ramp(f, at, at + 20, 'out') * (out === undefined ? 1 : 1 - ramp(f, out, out + 20, 'in'));
    if (sys <= 0 && !burst) return null;
    const col = color ?? (kind === 'sparks' || kind === 'embers' ? theme.colors.glow : '#FFFFFF');
    const r = (i: number, k: string) => random(`${seed}-${kind}-${i}-${k}`);
    const els: React.ReactNode[] = [];
    for (let i = 0; i < count; i++) {
        if (kind === 'snow' || kind === 'rain') {
            const depth = lerp(0.4, 1.4, r(i, 'd'));
            const v = (kind === 'rain' ? 18 : 1.6) * depth * speed;
            const H = B.h + 80;
            const y = ((r(i, 'y') * H + f * v) % H) - 40 + B.y;
            const W = B.w + 80;
            const sway = kind === 'snow' ? Math.sin(f / lerp(40, 80, r(i, 'p')) + r(i, 'ph') * 6) * 22 * depth : 0;
            const x = (((r(i, 'x') * W + f * wind * depth + sway) % W) + W) % W - 40 + B.x;
            if (kind === 'snow') {
                els.push(<circle key={i} cx={x} cy={y} r={lerp(1.6, 4.6, r(i, 's')) * depth * size} fill={col} opacity={lerp(0.45, 0.95, r(i, 'o')) * sys * opacity} />);
            } else {
                els.push(<line key={i} x1={x} y1={y} x2={x - wind * 2} y2={y - 26 * depth * size} stroke={col} strokeWidth={1.5 * size} opacity={0.35 * sys * opacity} strokeLinecap="round" />);
            }
        } else if (kind === 'dust') {
            const W = B.w + 40;
            const H = B.h + 40;
            const x = ((((r(i, 'x') * W + wander(`${seed}dx${i}`, f / 120) * 60 + f * (0.15 + wind) * speed) % W) + W) % W) - 20 + B.x;
            const y = ((((r(i, 'y') * H + wander(`${seed}dy${i}`, f / 140) * 50 - f * 0.08 * speed) % H) + H) % H) - 20 + B.y;
            const tw = 0.5 + 0.5 * Math.sin(f / lerp(18, 40, r(i, 't')) + r(i, 'ph') * 6);
            els.push(<circle key={i} cx={x} cy={y} r={lerp(0.8, 2.6, r(i, 's')) * size} fill={col} opacity={lerp(0.15, 0.7, tw) * sys * opacity} />);
        } else if (kind === 'sparks' || kind === 'embers') {
            const e = emitter ?? { x: B.x + B.w / 2, y: B.y + B.h };
            const life = kind === 'sparks' ? lerp(14, 34, r(i, 'l')) : lerp(60, 140, r(i, 'l'));
            const age = burst ? f - at - r(i, 'b') * 4 : (f - at + r(i, 'b') * life * 3) % life;
            if (age < 0 || age > life) continue;
            const t = age / life;
            const a = (kind === 'sparks' ? lerp(-150, -30, r(i, 'a')) : lerp(-110, -70, r(i, 'a'))) * (Math.PI / 180);
            const v = (kind === 'sparks' ? lerp(4, 11, r(i, 'v')) : lerp(0.6, 1.6, r(i, 'v'))) * speed;
            const g = kind === 'sparks' ? 0.35 : -0.004;
            const x = e.x + Math.cos(a) * v * age + (kind === 'embers' ? wander(`${seed}e${i}`, age / 30) * 30 : 0) + wind * age;
            const y = e.y + Math.sin(a) * v * age + 0.5 * g * age * age;
            const fade = clamp(age / 3) * (1 - t * t);
            const flick = kind === 'embers' ? 0.6 + 0.4 * noise1(`${seed}fl${i}`, f / 4) : 1;
            const rad = (kind === 'sparks' ? lerp(1.5, 3.4, r(i, 's')) * (1 - t * 0.6) : lerp(1.5, 3.5, r(i, 's'))) * size;
            els.push(<circle key={i} cx={x} cy={y} r={rad} fill={col} opacity={fade * flick * (burst ? 1 : sys) * opacity} />);
        }
    }
    return (
        <svg width={width} height={height} style={{ position: 'absolute', inset: 0, mixBlendMode: blend ?? (kind === 'sparks' || kind === 'embers' ? 'screen' : undefined), pointerEvents: 'none', overflow: 'visible' }}>
            {kind === 'sparks' || kind === 'embers' ? <defs><filter id={`pg-${seed}`}><feGaussianBlur stdDeviation="1.2" /></filter></defs> : null}
            <g filter={kind === 'sparks' || kind === 'embers' ? `url(#pg-${seed})` : undefined}>{els}</g>
        </svg>
    );
};

/** A soft light pool (screen blend): lamps, windows, the moon, a glowing object. */
export const Glow: React.FC<{
    x: number;
    y: number;
    r: number;
    color?: string;
    /** 0–1 brightness. */
    intensity?: number;
    /** Flicker amount (0 = steady). */
    flicker?: number;
    seed?: string | number;
    blend?: React.CSSProperties['mixBlendMode'];
}> = ({ x, y, r, color, intensity = 0.8, flicker = 0, seed = 'g', blend = 'screen' }) => {
    const theme = useTheme();
    const k = useFlicker(seed, flicker);
    const c = color ?? theme.colors.glow;
    return (
        <div style={{
            position: 'absolute', left: x - r, top: y - r, width: r * 2, height: r * 2, borderRadius: '50%',
            background: `radial-gradient(circle, ${c} 0%, ${c}AA 18%, ${c}33 48%, transparent 70%)`,
            opacity: intensity * k, mixBlendMode: blend, pointerEvents: 'none',
        }} />
    );
};

/** The same light pool inside an <svg> world (it moves with its <LayerG>). */
export const GlowSvg: React.FC<{
    x: number;
    y: number;
    r: number;
    color?: string;
    intensity?: number;
    flicker?: number;
    seed?: string | number;
}> = ({ x, y, r, color, intensity = 0.8, flicker = 0, seed = 'g' }) => {
    const theme = useTheme();
    const k = useFlicker(seed, flicker);
    const c = color ?? theme.colors.glow;
    const id = `glow-${seed}`;
    return (
        <>
            <defs>
                <radialGradient id={id}>
                    <stop offset="0" stopColor={c} stopOpacity={1} />
                    <stop offset="0.2" stopColor={c} stopOpacity={0.65} />
                    <stop offset="0.5" stopColor={c} stopOpacity={0.2} />
                    <stop offset="1" stopColor={c} stopOpacity={0} />
                </radialGradient>
            </defs>
            <circle cx={x} cy={y} r={r} fill={`url(#${id})`} opacity={intensity * k} style={{ mixBlendMode: 'screen' }} />
        </>
    );
};

/** Light rays fanning from a source (god rays through a window, a lamp's beams). */
export const LightRays: React.FC<{
    x: number;
    y: number;
    /** Direction in degrees (90 = straight down). */
    angle?: number;
    spread?: number;
    count?: number;
    length?: number;
    color?: string;
    intensity?: number;
    seed?: string | number;
}> = ({ x, y, angle = 90, spread = 50, count = 7, length = 900, color, intensity = 0.35, seed = 'r' }) => {
    const f = useCurrentFrame();
    const { width, height } = useVideoConfig();
    const theme = useTheme();
    const c = color ?? theme.colors.glow;
    const id = `rays-${seed}`;
    return (
        <svg width={width} height={height} style={{ position: 'absolute', inset: 0, mixBlendMode: 'screen', pointerEvents: 'none', filter: 'blur(6px)' }}>
            <defs>
                <radialGradient id={id} cx={x} cy={y} r={length} gradientUnits="userSpaceOnUse">
                    <stop offset="0" stopColor={c} stopOpacity={1} />
                    <stop offset="1" stopColor={c} stopOpacity={0} />
                </radialGradient>
            </defs>
            {Array.from({ length: count }).map((_, i) => {
                const base = angle - spread / 2 + (spread * (i + 0.5)) / count;
                const a = (base + noise1(`${seed}a${i}`, f / 90) * 3) * (Math.PI / 180);
                const w = (lerp(1.5, 5, random(`${seed}w${i}`)) * Math.PI) / 180;
                const o = intensity * (0.45 + 0.55 * (0.5 + 0.5 * noise1(`${seed}o${i}`, f / 50)));
                const p1 = [x + Math.cos(a - w) * length, y + Math.sin(a - w) * length];
                const p2 = [x + Math.cos(a + w) * length, y + Math.sin(a + w) * length];
                return <polygon key={i} points={`${x},${y} ${p1[0]},${p1[1]} ${p2[0]},${p2[1]}`} fill={`url(#${id})`} opacity={o} />;
            })}
        </svg>
    );
};

const NOISE = (seed: number) =>
    `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='256' height='256'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2' seed='${seed}' stitchTiles='stitch'/%3E%3CfeColorMatrix type='saturate' values='0'/%3E%3C/filter%3E%3Crect width='256' height='256' filter='url(%23n)'/%3E%3C/svg%3E")`;

/** Film grain from the theme (nothing when the look has no grain). */
export const Grain: React.FC<{ amount?: number }> = ({ amount }) => {
    const f = useCurrentFrame();
    const theme = useTheme();
    const a = amount ?? theme.texture.grain;
    if (a <= 0) return null;
    return (
        <AbsoluteFill style={{
            backgroundImage: NOISE(f % 4), backgroundSize: '256px',
            backgroundPosition: `${Math.floor(random(`gx${f}`) * 256)}px ${Math.floor(random(`gy${f}`) * 256)}px`,
            opacity: a * 0.22, mixBlendMode: theme.texture.grainBlend, pointerEvents: 'none',
        }} />
    );
};

/** Edge darkening from the theme (strength 0–1). */
export const Vignette: React.FC<{ strength?: number; color?: string }> = ({ strength, color }) => {
    const theme = useTheme();
    const s = strength ?? theme.texture.vignette;
    if (s <= 0) return null;
    const c = color ?? theme.colors.shadow;
    return <AbsoluteFill style={{ background: `radial-gradient(ellipse at center, transparent 55%, ${c} 140%)`, opacity: s * 1.6, pointerEvents: 'none' }} />;
};

const PAPER = `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='512' height='512'%3E%3Cfilter id='p'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.55' numOctaves='3' seed='7' stitchTiles='stitch'/%3E%3CfeColorMatrix type='saturate' values='0'/%3E%3CfeComponentTransfer%3E%3CfeFuncR type='linear' slope='1.6' intercept='-0.3'/%3E%3CfeFuncG type='linear' slope='1.6' intercept='-0.3'/%3E%3CfeFuncB type='linear' slope='1.6' intercept='-0.3'/%3E%3C/feComponentTransfer%3E%3C/filter%3E%3Crect width='512' height='512' filter='url(%23p)'/%3E%3C/svg%3E")`;

/** The look's still texture over the frame: procedural paper tooth ('noise') or the kit's image. */
export const Texture: React.FC<{ src?: string; opacity?: number; blend?: React.CSSProperties['mixBlendMode'] }> = ({ src, opacity, blend = 'soft-light' }) => {
    const theme = useTheme();
    const s = src ?? theme.texture.paper;
    const o = opacity ?? theme.texture.paperOpacity;
    if (!s || o <= 0) return null;
    const img = s === 'noise' ? PAPER : `url(${s})`;
    return <AbsoluteFill style={{ backgroundImage: img, backgroundSize: s === 'noise' ? '512px' : 'cover', opacity: o * (s === 'noise' ? 2.2 : 1), mixBlendMode: blend, pointerEvents: 'none' }} />;
};

/**
 * The look's finish over a whole composition, in order: still texture, moving
 * grain, vignette (each from the theme). Put it last, above every scene.
 */
export const Finish: React.FC<{ vignette?: number }> = ({ vignette }) => (
    <AbsoluteFill style={{ pointerEvents: 'none' }}>
        <Texture />
        <Grain />
        <Vignette strength={vignette} />
    </AbsoluteFill>
);

/** A soft dark gradient behind text over a busy area (top, bottom, left or right). */
export const Scrim: React.FC<{ side?: 'top' | 'bottom' | 'left' | 'right'; size?: number; strength?: number; color?: string; at?: number; out?: number }> = ({ side = 'top', size = 0.4, strength = 0.55, color, at, out }) => {
    const theme = useTheme();
    const f = useCurrentFrame();
    const c = color ?? theme.colors.shadow;
    const k = (at === undefined ? 1 : ramp(f, at, at + 14, 'smooth')) * (out === undefined ? 1 : 1 - ramp(f, out, out + 14, 'smooth'));
    if (k <= 0) return null;
    const dir = { top: '180deg', bottom: '0deg', left: '90deg', right: '270deg' }[side];
    return <AbsoluteFill style={{ background: `linear-gradient(${dir}, ${c} 0%, transparent ${size * 100}%)`, opacity: strength * k, pointerEvents: 'none' }} />;
};
