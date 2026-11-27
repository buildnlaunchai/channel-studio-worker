// Vertical Shorts toolkit (Remotion 4). One file, no dependencies besides
// react and remotion, so it can be copied into any kit (see README.md).
//
//   SHORT            1080 × 1920, 30 fps, under 60 s
//   SAFE             keep clear for YouTube's Shorts UI: bottom 20 %, right 12 %
//   VerticalReframe  shows a 1920 × 1080 scene in 9:16 with a moving crop that
//                    follows the speaker and the action — always filled, never
//                    black bars
//   WordCaptions     big word-by-word captions inside the safe area (kept for old
//                    scenes; the Short composition now uses ShortsCaptions from
//                    pipeline/motion, which follows the kit's theme)
//   SafeBox          places re-laid titles, numbers and on-screen text inside
//                    the safe area
//   SafeGuides       draws the safe area (for stills only, never in a render)

import React from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';

export const SHORT = { width: 1080, height: 1920, fps: 30, maxSeconds: 59 } as const;

/** Fractions of the frame to keep clear (YouTube draws its UI there). */
export const SAFE = { top: 0.06, bottom: 0.2, left: 0.05, right: 0.12 } as const;

/** A crop key: at `frame`, centre the window on (x, y) of the 1920 × 1080 scene.
 *  `zoom` ≥ 1 tightens the crop (1 = the scene's full height). */
export type CropKey = { frame: number; x: number; y?: number; zoom?: number };

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

const keyed = (frame: number, keys: CropKey[], pick: (k: CropKey) => number) => {
    if (keys.length === 1) return pick(keys[0]);
    return interpolate(frame, keys.map(k => k.frame), keys.map(pick), {
        extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.inOut(Easing.cubic),
    });
};

export const VerticalReframe: React.FC<{
    track: CropKey[];
    children: React.ReactNode;
    sceneWidth?: number;
    sceneHeight?: number;
}> = ({ track, children, sceneWidth = 1920, sceneHeight = 1080 }) => {
    const frame = useCurrentFrame();
    const { width, height } = useVideoConfig();
    // Strictly increasing frames (interpolate needs them); an empty track = centre.
    const keys = [...(track.length ? track : [{ frame: 0, x: sceneWidth / 2 }])]
        .sort((a, b) => a.frame - b.frame)
        .filter((k, i, all) => i === 0 || k.frame > all[i - 1].frame);
    const x = keyed(frame, keys, k => k.x);
    const y = keyed(frame, keys, k => k.y ?? sceneHeight / 2);
    const zoom = Math.max(1, keyed(frame, keys, k => k.zoom ?? 1));
    // Cover: the scene always fills the frame, so there are never bars.
    const scale = Math.max(width / sceneWidth, height / sceneHeight) * zoom;
    const cw = width / scale;
    const ch = height / scale;
    const left = clamp(x - cw / 2, 0, Math.max(0, sceneWidth - cw));
    const top = clamp(y - ch / 2, 0, Math.max(0, sceneHeight - ch));
    return (
        <AbsoluteFill style={{ overflow: 'hidden', backgroundColor: '#000' }}>
            <div style={{
                position: 'absolute', left: 0, top: 0, width: sceneWidth, height: sceneHeight,
                transformOrigin: '0 0', transform: `scale(${scale}) translate(${-left}px, ${-top}px)`,
            }}>
                {children}
            </div>
        </AbsoluteFill>
    );
};

/** A spoken word with its time in seconds (from the VO cue sheet / forced alignment). */
export type Word = { text: string; start: number; end: number };

export const WordCaptions: React.FC<{
    words: Word[];
    /** Words shown together (2–4 reads best). */
    perLine?: number;
    fontFamily?: string;
    fontSize?: number;
    color?: string;
    highlight?: string;
    stroke?: string;
}> = ({ words, perLine = 3, fontFamily = 'Inter', fontSize = 92, color = '#FFFFFF', highlight = '#FFD84D', stroke = '#111111' }) => {
    const frame = useCurrentFrame();
    const { fps, width, height } = useVideoConfig();
    const t = frame / fps;
    const groups: Word[][] = [];
    for (let i = 0; i < words.length; i += perLine) groups.push(words.slice(i, i + perLine));
    const group = groups.find(g => t >= g[0].start - 0.05 && t <= g[g.length - 1].end + 0.15);
    if (!group) return null;
    return (
        <div style={{
            position: 'absolute',
            left: width * SAFE.left, right: width * SAFE.right,
            bottom: height * SAFE.bottom + 48,
            display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: '0 0.28em',
            fontFamily, fontWeight: 900, fontSize, lineHeight: 1.08, textAlign: 'center',
            textTransform: 'uppercase', WebkitTextStroke: `${Math.round(fontSize / 9)}px ${stroke}`, paintOrder: 'stroke fill',
        }}>
            {group.map((w, i) => {
                const on = t >= w.start && t <= w.end + 0.05;
                const pop = on ? interpolate(t - w.start, [0, 0.08, 0.16], [0.86, 1.08, 1], { extrapolateRight: 'clamp' }) : 1;
                return (
                    <span key={`${w.start}-${i}`} style={{ color: on ? highlight : color, transform: `scale(${pop})`, display: 'inline-block' }}>
                        {w.text}
                    </span>
                );
            })}
        </div>
    );
};

/** Places children inside the safe area: top, middle or above the captions. */
export const SafeBox: React.FC<{ at?: 'top' | 'middle' | 'lower'; children: React.ReactNode; style?: React.CSSProperties }> = ({ at = 'top', children, style }) => {
    const { width, height } = useVideoConfig();
    const pos: React.CSSProperties = at === 'top'
        ? { top: height * SAFE.top }
        : at === 'middle' ? { top: height * 0.38 } : { bottom: height * SAFE.bottom + 260 };
    return (
        <div style={{ position: 'absolute', left: width * SAFE.left, right: width * SAFE.right, display: 'flex', justifyContent: 'center', ...pos, ...style }}>
            {children}
        </div>
    );
};

/** The safe area as an outline, for checking stills. Never leave it in a render. */
export const SafeGuides: React.FC = () => {
    const { width, height } = useVideoConfig();
    return (
        <AbsoluteFill style={{ pointerEvents: 'none' }}>
            <div style={{
                position: 'absolute', left: width * SAFE.left, right: width * SAFE.right,
                top: height * SAFE.top, bottom: height * SAFE.bottom, border: '4px dashed rgba(255,0,255,0.8)',
            }} />
        </AbsoluteFill>
    );
};
