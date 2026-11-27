// Character helpers: blinks, talking from the voice-over, head tilts and
// nods, and pose-to-pose gestures. They return numbers; the kit's own rig
// draws the eyes, mouth and limbs from them.
import { random, useCurrentFrame, useVideoConfig } from 'remotion';
import { clamp, EaseFn, EaseName, easeOf, lerp, ramp, wander } from './ease';
import type { Word } from './text';

/**
 * Eyelid closure 0 (open) … 1 (shut) at `frame`: a natural blink every
 * `minGap`–`maxGap` seconds (seeded), closing fast and opening slower; now
 * and then a double blink.
 */
export const blinkAt = (frame: number, fps = 30, seed: string | number = 'eyes', minGap = 2, maxGap = 5) => {
    // blink start times: t0, t0 + gap0, … (seeded); find the last one at or before `frame`
    let t = Math.round(random(`${seed}-0`) * maxGap * fps);
    let k = 1;
    for (;;) {
        const next = t + Math.round(lerp(minGap, maxGap, random(`${seed}-${k}`)) * fps);
        if (next > frame) break;
        t = next;
        k++;
    }
    const shape = (d: number) => (d < 0 || d > 7 ? 0 : d <= 2 ? d / 2 : 1 - (d - 2) / 5);
    const d = frame - t;
    const twice = random(`${seed}-d${k}`) < 0.2;
    return Math.max(shape(d), twice ? shape(d - 9) : 0);
};

export const useBlink = (seed: string | number = 'eyes', minGap = 2, maxGap = 5) => {
    const f = useCurrentFrame();
    const { fps } = useVideoConfig();
    return blinkAt(f, fps, seed, minGap, maxGap);
};

/**
 * A per-frame loudness envelope (0–1) faked from word timings, for when the
 * real VO envelope (tools/envelope.py) is not at hand: syllable-like pulses
 * inside each word, closed between words.
 */
export const envelopeFromWords = (words: Word[], fps = 30, frames?: number): number[] => {
    const n = frames ?? Math.ceil(((words[words.length - 1]?.end ?? 0) + 1) * fps);
    const env = new Array(n).fill(0);
    for (const w of words) {
        const syl = Math.max(1, Math.round(w.text.replace(/[^a-z]/gi, '').length / 3));
        const a = Math.floor(w.start * fps);
        const b = Math.ceil(w.end * fps);
        for (let i = a; i <= b && i < n; i++) {
            const t = (i - a) / Math.max(1, b - a);
            env[i] = Math.max(env[i], 0.35 + 0.65 * Math.abs(Math.sin(Math.PI * syl * t)));
        }
    }
    return env;
};

/**
 * Mouth opening 0–1 at `frame` from an envelope (smoothed over 3 frames,
 * gated so breath noise does not flap the jaw). `offset` = the frame the
 * envelope starts at.
 */
export const mouthAt = (env: number[], frame: number, offset = 0, gate = 0.08, gain = 1.2) => {
    const i = frame - offset;
    const v = (k: number) => env[k] ?? 0;
    const s = v(i - 1) * 0.25 + v(i) * 0.5 + v(i + 1) * 0.25;
    return clamp(((s - gate) / (1 - gate)) * gain);
};

export const useTalk = (env: number[], offset = 0) => mouthAt(env, useCurrentFrame(), offset);

/** A slow head wander in degrees (alive while listening or thinking). */
export const headTiltAt = (frame: number, seed: string | number = 'head', deg = 3) =>
    wander(`tilt${seed}`, frame / 70) * deg;

/** A nod (head dips and comes back) starting at `at`, in degrees. */
export const nodAt = (frame: number, at: number, deg = 7, frames = 16) => {
    const t = (frame - at) / frames;
    if (t < 0 || t > 1) return 0;
    return Math.sin(Math.PI * t) * deg * (1 - t * 0.3);
};

export type PoseKey<T extends Record<string, number>> = {
    /** Frame the pose is reached. */
    at: number;
    pose: Partial<T>;
    ease?: EaseName | EaseFn;
    /** Frames the move takes (default: the gap to the previous key, 6–18). */
    frames?: number;
};

/**
 * Pose-to-pose: each numeric field moves from its last value to the next
 * key's value, eased (overshooting 'back' reads as a natural gesture).
 */
export const poseAt = <T extends Record<string, number>>(frame: number, base: T, keys: PoseKey<T>[]): T => {
    const out = { ...base };
    const ks = [...keys].sort((a, b) => a.at - b.at);
    (Object.keys(base) as (keyof T)[]).forEach((field) => {
        let prevAt = -Infinity;
        let prevV = base[field] as number;
        for (const k of ks) {
            const v = k.pose[field];
            if (v === undefined) continue;
            if (frame <= k.at) {
                const dur = k.frames ?? Math.max(6, Math.min(18, k.at - prevAt));
                (out as Record<string, number>)[field as string] = lerp(prevV, v as number, ramp(frame, k.at - dur, k.at, easeOf(k.ease ?? 'back')));
                return;
            }
            prevAt = k.at;
            prevV = v as number;
        }
        (out as Record<string, number>)[field as string] = prevV;
    });
    return out;
};

export const usePose = <T extends Record<string, number>>(base: T, keys: PoseKey<T>[]) => poseAt(useCurrentFrame(), base, keys);
