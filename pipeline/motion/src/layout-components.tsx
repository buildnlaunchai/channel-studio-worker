// Hub batch 3, phase 4: the layout rules as components (the numbers are layout.ts, also used by the layout gate).
//   <FitBox text="DEPARTMENT OF IMPOSSIBLE THINGS" w={520} h={130} font="mono" upper />   always inside its box
//   <FacadeSign facade={…} entrance={…} text="CITY ARCHIVE" />                               above the door, on the wall
//   <Door at={45} w={180} h={360} hinge="left">{panel}</Door>                                 shut until someone opens it
//   <EndHold />                                                                                the last 2 s+ are black
import React from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { type Box, type FitOpts, type FontKind, doorAt, endBlackAt, facadeSign, fitText } from './layout';
import { Fit } from './fit';

const FAMILY: Record<FontKind, string> = { mono: 'JetBrains Mono, ui-monospace, monospace', sans: 'Inter, Helvetica, Arial, sans-serif', serif: 'Fraunces, Georgia, serif', display: 'Fraunces, Georgia, serif' };

/** Text that always fits its box: wrapped on words, shrunk only as much as needed, with padding (never touching the
 *  edge). `fontFamily` overrides the family the measure assumes (keep it the same kind). */
export const FitBox: React.FC<FitOpts & { text: string; w: number; h: number; color?: string; weight?: number; fontFamily?: string; align?: 'center' | 'left'; style?: React.CSSProperties }> = ({
    text, w, h, color = '#16120D', weight = 700, fontFamily, align = 'center', style, ...o
}) => {
    const fit = fitText(text, { w, h }, o);
    return (
        <div data-fit={fit.fits ? 'ok' : `overflow:${fit.overflow}`} style={{ position: 'relative', width: w, height: h, ...style }}>
            <div style={{ position: 'absolute', left: fit.inner.x, top: fit.inner.y, width: fit.inner.w, height: fit.inner.h, overflow: 'hidden',
                display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: align === 'center' ? 'center' : 'flex-start' }}>
                {/* 6 Dec 2026: the estimate above, then the browser's own measure (a heavy or condensed font) */}
                <Fit w={fit.inner.w} h={fit.inner.h} pad={0} min={0.4} align={align === 'center' ? 'center' : 'left'}>
                    <div style={{ display: 'flex', flexDirection: 'column', alignItems: align === 'center' ? 'center' : 'flex-start' }}>
                        {fit.lines.map((l, i) => (
                            <div key={i} style={{ fontFamily: fontFamily ?? FAMILY[o.font ?? 'sans'], fontWeight: weight, fontSize: fit.size, lineHeight: o.lineHeight ?? 1.18,
                                letterSpacing: `${o.tracking ?? 0}em`, color, whiteSpace: 'pre' }}>{l}</div>
                        ))}
                    </div>
                </Fit>
            </div>
        </div>
    );
};

/** A building's name sign: on the facade, centered above the entrance (never at or under the ground), its text
 *  always inside it. Boxes in the set's px. */
export const FacadeSign: React.FC<{ facade: Box; entrance: Box; text: string; aspect?: number; board?: string; ink?: string; font?: FontKind; children?: React.ReactNode }> = ({
    facade, entrance, text, aspect, board = '#2c2a25', ink = '#E0B35C', font = 'serif', children,
}) => {
    const s = facadeSign(facade, entrance, { aspect });
    return (
        <div data-sign={text} style={{ position: 'absolute', left: s.x, top: s.y, width: s.w, height: s.h, background: board, borderRadius: s.h * 0.08,
            boxShadow: `0 ${s.h * 0.06}px ${s.h * 0.18}px rgba(0,0,0,0.35)` }}>
            {children ?? <FitBox text={text} w={s.w} h={s.h} color={ink} font={font} upper padding={0.12} max={s.h * 0.62} min={10} />}
        </div>
    );
};

/** A door someone opens on the action: shut until `at` (frames), then it swings on its hinge with perspective. */
export const Door: React.FC<{ at: number; w: number; h: number; hinge?: 'left' | 'right'; frames?: number; max?: number; closeAt?: number; style?: React.CSSProperties; children: React.ReactNode; inside?: React.ReactNode }> = ({
    at, w, h, hinge = 'left', frames, max, closeAt, style, children, inside,
}) => {
    const frame = useCurrentFrame();
    const d = doorAt(frame, at, { frames, max, closeAt });
    return (
        <div data-door={d.open > 0 ? 'open' : 'shut'} style={{ position: 'absolute', width: w, height: h, perspective: w * 4, ...style }}>
            {inside ? <div style={{ position: 'absolute', inset: 0 }}>{inside}</div> : null}
            <div style={{ position: 'absolute', inset: 0, transformOrigin: hinge === 'left' ? '0% 50%' : '100% 50%',
                transform: `rotateY(${(hinge === 'left' ? -1 : 1) * d.angle}deg)`, backfaceVisibility: 'hidden' }}>{children}</div>
        </div>
    );
};

/** The ending: the picture fades into black, and the last ENDING_BLACK_S (2 s) are black. Put it on top of the last
 *  scene (it reads the composition's length). */
export const EndHold: React.FC<{ blackS?: number; fadeS?: number }> = ({ blackS, fadeS }) => {
    const frame = useCurrentFrame();
    const { fps, durationInFrames } = useVideoConfig();
    const a = endBlackAt(frame, durationInFrames, fps, blackS, fadeS);
    return a > 0 ? <AbsoluteFill data-end-black={a.toFixed(2)} style={{ background: '#000', opacity: a }} /> : null;
};
