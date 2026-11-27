// Entrances and exits. Nothing appears or leaves in one frame: every element
// goes through <Enter> (or <Stagger>, <DrawOn>, or a text component built on
// them). `at` and `out` are frames inside the current <Sequence>.
import React from 'react';
import { spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { clamp, EaseFn, EaseName, ramp, springs, SpringName } from './ease';
import { useTheme } from './theme';

export type EnterType =
    | 'fade'   // opacity only: quiet labels, ambient props
    | 'slide'  // fade + travel along `dir`
    | 'rise'   // fade + travel + a little scale (the workhorse)
    | 'scale'  // fade + scale from 0.85
    | 'pop'    // spring scale with overshoot: icons, numbers, stamps
    | 'mask'   // clipped reveal along `dir` with a small travel: headlines, cards
    | 'wipe'   // clipped reveal along `dir`, no travel: maps, bars, panels
    | 'blur'   // fade + blur + slight scale: memories, soft focus pulls
    | 'drop';  // falls from above and settles: title letters, props

export type ExitType = EnterType | 'with_scene';
export type Dir = 'up' | 'down' | 'left' | 'right';

export const MIN_FRAMES = 6;

/** Unit vector of travel for a direction (the way the element moves). */
const vec = (dir: Dir) => ({ up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] }[dir]);

/** Clip for a reveal travelling along `dir`; `hidden` = 1 fully hidden, 0 fully shown.
 *  `leaving` clips from the other side so an exit continues the same way. */
const clipFor = (dir: Dir, hidden: number, leaving: boolean) => {
    const h = `${(clamp(hidden) * 100).toFixed(3)}%`;
    // Entering 'up' reveals bottom → top, so the hidden part is the top.
    // Leaving 'up' hides bottom → top, so the hidden part is the bottom.
    const side = leaving
        ? ({ up: 'bottom', down: 'top', left: 'right', right: 'left' } as const)[dir]
        : ({ up: 'top', down: 'bottom', left: 'left', right: 'right' } as const)[dir];
    const inset = { top: `${h} 0 0 0`, right: `0 ${h} 0 0`, bottom: `0 0 ${h} 0`, left: `0 0 0 ${h}` }[side];
    return `inset(${inset})`;
};

/**
 * The style of an element `hidden` (0 = in place, 1 = gone) for a motion
 * type. `leaving` = an exit (it keeps travelling the same way).
 */
export const motionStyle = (
    type: EnterType, hidden: number, dir: Dir = 'up', distance = 40, leaving = false,
): React.CSSProperties => {
    const [vx, vy] = vec(dir);
    // entering: starts behind its travel (−v·d) and arrives; leaving: goes on (+v·d)
    const sign = leaving ? 1 : -1;
    const tx = (k: number) => `translate(${vx * distance * k * sign}px, ${vy * distance * k * sign}px)`;
    const h = hidden;
    const o = clamp(1 - h);
    switch (type) {
        case 'fade': return { opacity: o };
        case 'slide': return { opacity: o, transform: tx(h) };
        case 'rise': return { opacity: o, transform: `${tx(h)} scale(${1 - 0.06 * h})` };
        case 'scale': return { opacity: clamp(1 - h * 1.6), transform: `scale(${1 - 0.15 * h})` };
        // from 40 % size, not 0: a spring from nothing covers most of its area in 2 frames
        case 'pop': return { opacity: clamp((1 - h) * 2.5), transform: `scale(${Math.max(0, 1 - h * 0.6)})` };
        case 'mask': return { clipPath: clipFor(dir, h, leaving), transform: tx(h * 0.35) };
        case 'wipe': return { clipPath: clipFor(dir, h, leaving) };
        case 'blur': return { opacity: o, filter: `blur(${(h * 14).toFixed(2)}px)`, transform: `scale(${1 + 0.05 * h})` };
        case 'drop': return { opacity: clamp((1 - h) * 3), transform: `translate(0px, ${-(leaving ? -1 : 1) * distance * 1.6 * h}px) rotate(${h * 8}deg)` };
    }
};

export type EnterOpts = {
    /** Frame the entrance starts. */
    at: number;
    type?: EnterType;
    /** Entrance length in frames (≥ 6; theme default). */
    frames?: number;
    dir?: Dir;
    /** Travel in px for slide / rise / mask / drop. */
    distance?: number;
    /** Use a spring instead of an eased curve (pop and drop always do). */
    spring?: SpringName | false;
    ease?: EaseName | EaseFn;
    /** Frame the exit starts (none = stays until the scene leaves). */
    out?: number;
    outType?: ExitType;
    outFrames?: number;
    outDir?: Dir;
};

/** Progress and style of one element's entrance and exit at the current frame. */
export const useEnter = (o: EnterOpts) => {
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();
    const theme = useTheme();
    const type = o.type ?? 'rise';
    const frames = Math.max(MIN_FRAMES, o.frames ?? theme.motion.enter);
    const springName = o.spring ?? (type === 'pop' || type === 'drop' ? 'bouncy' : false);
    const pIn = springName
        ? spring({ frame: frame - o.at, fps, config: springs[springName], durationInFrames: frames })
        // wipes and masks start slowly: a fast edge crosses a whole region in one frame
        : ramp(frame, o.at, o.at + frames, o.ease ?? (type === 'mask' || type === 'wipe' ? 'inOut' : 'out'));
    let style = motionStyle(type, 1 - pIn, o.dir ?? 'up', o.distance ?? 40, false);
    // A spring shoots up in 2–3 frames; its opacity gets its own eased ramp
    // (≥ 6 frames) so the element never pops in, however snappy the spring.
    if (springName && style.opacity !== undefined) {
        style = { ...style, opacity: ramp(frame, o.at, o.at + Math.max(MIN_FRAMES, Math.round(frames * 0.6)), 'smooth') };
    }
    let pOut = 0;
    if (o.out !== undefined && (o.outType ?? 'fade') !== 'with_scene') {
        const outFrames = Math.max(MIN_FRAMES, o.outFrames ?? theme.motion.exit);
        pOut = ramp(frame, o.out, o.out + outFrames, 'in');
        if (frame >= o.out) {
            const ot = (o.outType ?? 'fade') as EnterType;
            style = motionStyle(ot, pOut, o.outDir ?? o.dir ?? 'up', o.distance ?? 40, true);
        }
    }
    const visible = frame >= o.at && pOut < 1;
    return { pIn, pOut, style, visible };
};

type EnterProps = EnterOpts & {
    children: React.ReactNode;
    /** 'div' (default), 'span' (inline text) or 'g' (inside an <svg>). */
    as?: 'div' | 'span' | 'g';
    /** Layout styles. Motion properties (opacity, transform, filter, clipPath) are set by the entrance; style them on a child. */
    style?: React.CSSProperties;
    /** Transform origin, e.g. 'center', '50% 100%'. */
    origin?: string;
    /** Absolute position (px) for a div, handy for labels on a scene. */
    x?: number;
    y?: number;
};

/** Wraps one element with an eased entrance (and exit, when `out` is set). */
export const Enter: React.FC<EnterProps> = ({ children, as = 'div', style, origin = 'center', x, y, ...o }) => {
    const { style: m } = useEnter(o);
    if (as === 'g') {
        return <g style={{ ...style, ...m, transformBox: 'fill-box', transformOrigin: origin } as React.CSSProperties}>{children}</g>;
    }
    const pos: React.CSSProperties = x !== undefined || y !== undefined ? { position: 'absolute', left: x, top: y } : {};
    const base: React.CSSProperties = as === 'span' ? { display: 'inline-block' } : {};
    const Tag = as;
    // The motion wins over `style`, so a caller can never cancel an entrance by
    // setting opacity / transform / filter / clipPath (put those on a child).
    return <Tag style={{ ...base, ...pos, ...style, ...m, transformOrigin: origin }}>{children}</Tag>;
};

/** Enters each child in order, `each` frames apart (exits in the same order). */
export const Stagger: React.FC<Omit<EnterProps, 'children'> & {
    children: React.ReactNode;
    /** Frames between children (theme default 4). */
    each?: number;
    /** Frames between exits (default: half of `each`). */
    outEach?: number;
}> = ({ children, each, outEach, at, out, ...rest }) => {
    const theme = useTheme();
    const step = each ?? theme.motion.stagger;
    const outStep = outEach ?? Math.max(1, Math.round(step / 2));
    const items = React.Children.toArray(children);
    return (
        <>
            {items.map((child, i) => (
                <Enter key={i} at={at + i * step} out={out === undefined ? undefined : out + i * outStep} {...rest}>
                    {child}
                </Enter>
            ))}
        </>
    );
};

/** An SVG path that draws itself on (and off, from its start, when `out` is set). */
export const DrawOn: React.FC<React.SVGProps<SVGPathElement> & {
    d: string;
    at: number;
    frames?: number;
    out?: number;
    outFrames?: number;
    ease?: EaseName | EaseFn;
}> = ({ d, at, frames = 18, out, outFrames = 12, ease: e = 'inOut', ...rest }) => {
    const frame = useCurrentFrame();
    const p = ramp(frame, at, at + Math.max(MIN_FRAMES, frames), e);
    const q = out === undefined ? 0 : ramp(frame, out, out + Math.max(MIN_FRAMES, outFrames), 'in');
    if (p <= 0.001 || q >= 0.999) return null;
    return (
        <path d={d} pathLength={1} fill="none" strokeDasharray="1 1"
            strokeDashoffset={q > 0 ? -q : 1 - p} {...rest} />
    );
};
