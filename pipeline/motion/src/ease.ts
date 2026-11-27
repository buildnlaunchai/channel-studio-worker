// Easing curves, spring presets and small math helpers shared by every
// component. Nothing here is linear on purpose: linear motion reads as cheap.
import { Easing, interpolate, random } from 'remotion';

export type EaseFn = (t: number) => number;

/** Named curves. `out` for entrances, `in` for exits, `inOut` for moves. */
export const ease = {
    /** Entrances: quick start, soft landing (easeOutCubic). Softer than expo on
     *  purpose: expo moves ~60 % in two frames, which reads (and measures) as a pop. */
    out: Easing.bezier(0.33, 1, 0.68, 1),
    /** Exits: slow start, quick leave (easeInCubic). */
    in: Easing.bezier(0.32, 0, 0.67, 0),
    /** Moves between two rests. */
    inOut: Easing.bezier(0.65, 0, 0.35, 1),
    /** Gentle camera moves and drifts. */
    smooth: Easing.bezier(0.45, 0, 0.55, 1),
    /** Speed ramp: accelerates hard, lands softly (arriving at a reveal). */
    ramp: Easing.bezier(0.7, 0, 0.2, 1),
    /** Lands with a small overshoot. */
    back: Easing.out(Easing.back(1.5)),
    /** Starts fast, settles (a whip or a throw). */
    whip: Easing.bezier(0.2, 0.9, 0.1, 1),
} as const;

export type EaseName = keyof typeof ease;

export const easeOf = (e?: EaseName | EaseFn): EaseFn =>
    typeof e === 'function' ? e : ease[e ?? 'inOut'];

/** Spring presets (frame-based, 30 fps). */
export const springs = {
    /** Words, small UI, quick props. */
    snappy: { damping: 14, stiffness: 160, mass: 0.6 },
    /** Big elements, cards, panels. */
    smooth: { damping: 20, stiffness: 90, mass: 1 },
    /** Playful accents, title letters. */
    bouncy: { damping: 11, stiffness: 170, mass: 0.7 },
    /** Slow, heavy settles. */
    gentle: { damping: 26, stiffness: 60, mass: 1 },
} as const;

export type SpringName = keyof typeof springs;

export const clamp = (v: number, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v));
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

/** Eased 0 → 1 between frames a and b (clamped both sides). */
export const ramp = (f: number, a: number, b: number, e: EaseName | EaseFn = 'inOut') => {
    if (b <= a) return f >= a ? 1 : 0;
    return interpolate(f, [a, b], [0, 1], {
        extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOf(e),
    });
};

/** Seconds → frames (rounded). */
export const sec = (s: number, fps = 30) => Math.round(s * fps);

const smoothstep = (t: number) => t * t * (3 - 2 * t);

/** Smooth, deterministic value noise in −1…1. Same seed + x → same value. */
export const noise1 = (seed: string | number, x: number) => {
    const i = Math.floor(x);
    const t = smoothstep(x - i);
    const a = random(`${seed}:${i}`) * 2 - 1;
    const b = random(`${seed}:${i + 1}`) * 2 - 1;
    return lerp(a, b, t);
};

/** Two octaves of noise: a slow wander with a little detail, −1…1. */
export const wander = (seed: string | number, x: number) =>
    noise1(seed, x) * 0.7 + noise1(`${seed}~`, x * 2.3) * 0.3;

/** Decaying shake offset for `t` frames after a hit (0 when t < 0). */
export const shakeAt = (t: number, amp: number, frames: number, seed: string | number = 's') => {
    if (t < 0 || t > frames) return { x: 0, y: 0 };
    const k = Math.exp((-t / frames) * 4) * (1 - t / frames);
    return { x: noise1(`${seed}x`, t * 0.9) * amp * k, y: noise1(`${seed}y`, t * 0.9) * amp * k };
};
