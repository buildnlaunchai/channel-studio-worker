// Kinetic text: words on their spoken word, line and mask reveals, marker
// highlights, drawn underlines, counters, typewriter, quote cards, title
// cards, lower thirds, callouts and Shorts captions. Fonts and colors come
// from the kit's theme. Every piece enters and leaves with an eased motion.
import React from 'react';
import { interpolate, interpolateColors, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { clamp, ease, ramp, springs } from './ease';
import { Dir, DrawOn, Enter, EnterType, ExitType, MIN_FRAMES, motionStyle, useEnter } from './enter';
import { useTheme } from './theme';

/** A spoken word with its time in seconds (pipeline/vo alignment, VO cue sheet). */
export type Word = { text: string; start: number; end: number };

const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9$%]+/g, '');

/**
 * Finds a label's words in the voice-over's word timings, so the label can
 * appear on its spoken words. Returns the label's own words (its spelling
 * and punctuation) with the matched times, or null when it is not spoken.
 * `after` (seconds) skips earlier mentions.
 */
export const matchWords = (label: string, vo: Word[], after = 0): Word[] | null => {
    const want = label.split(/\s+/).filter(Boolean);
    const keys = want.map(norm);
    for (let i = 0; i + keys.length <= vo.length; i++) {
        if (vo[i].start < after) continue;
        if (keys.every((k, j) => norm(vo[i + j].text) === k)) {
            return want.map((text, j) => ({ text, start: vo[i + j].start, end: vo[i + j].end }));
        }
    }
    return null;
};

/** Spreads a text's words evenly over [start, end] seconds (no VO timing yet). */
export const spreadWords = (text: string, start: number, end: number): Word[] => {
    const ws = text.split(/\s+/).filter(Boolean);
    const weights = ws.map((w) => Math.max(2, w.length));
    const total = weights.reduce((a, b) => a + b, 0);
    let t = start;
    return ws.map((w, i) => {
        const d = ((end - start) * weights[i]) / total;
        const word = { text: w, start: t, end: t + d * 0.9 };
        t += d;
        return word;
    });
};

const textCase = (s: string, upper: boolean) => (upper ? s.toUpperCase() : s);

/**
 * Each word enters on its spoken word (`lead` frames early so the eye lands
 * with the voice). Key words take the accent color and a small push.
 */
export const SpokenWords: React.FC<{
    words: Word[];
    type?: EnterType;
    frames?: number;
    dir?: Dir;
    /** Frames before the spoken start (default 2). */
    lead?: number;
    /** Words to emphasize (compared without case or punctuation). */
    keyWords?: string[];
    /** Key word color (default: the theme's highlight). */
    keyColor?: string;
    out?: number;
    outType?: ExitType;
    font?: 'title' | 'label' | 'body';
    size?: number;
    color?: string;
    upper?: boolean;
    align?: 'left' | 'center' | 'right';
    style?: React.CSSProperties;
}> = ({ words, type = 'rise', frames = 10, dir = 'up', lead = 2, keyWords = [], keyColor, out, outType = 'fade', font = 'title', size = 84, color, upper, align = 'center', style }) => {
    const theme = useTheme();
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();
    const keys = new Set(keyWords.map(norm));
    const family = theme.fonts[font];
    const weight = font === 'title' ? theme.fonts.titleWeight : theme.fonts.labelWeight;
    return (
        <div style={{
            display: 'flex', flexWrap: 'wrap', columnGap: size * 0.26, rowGap: size * 0.05,
            justifyContent: align === 'center' ? 'center' : align === 'right' ? 'flex-end' : 'flex-start',
            fontFamily: family, fontWeight: weight, fontSize: size, lineHeight: 1.08,
            color: color ?? theme.colors.text, textShadow: font === 'title' ? theme.text.titleShadow || undefined : undefined,
            ...style,
        }}>
            {words.map((w, i) => {
                const at = Math.round(w.start * fps) - lead;
                const isKey = keys.has(norm(w.text));
                const kick = isKey ? spring({ frame: frame - at - 4, fps, config: springs.bouncy, durationInFrames: 16 }) : 0;
                const push = isKey ? 1 + 0.1 * Math.sin(Math.PI * clamp(kick)) : 1;
                return (
                    <Enter key={i} as="span" at={at} type={type} frames={frames} dir={dir} distance={size * 0.45}
                        out={out} outType={outType}>
                        <span style={{ display: 'inline-block', transform: `scale(${push})`, color: isKey ? keyColor ?? theme.colors.highlight : undefined }}>
                            {textCase(w.text, upper ?? theme.text.upper)}
                        </span>
                    </Enter>
                );
            })}
        </div>
    );
};

/** Lines slide up out of their own masks, one after another (the classic reveal). */
export const LineReveal: React.FC<{
    lines: string[];
    at: number;
    /** Frames between lines. */
    each?: number;
    frames?: number;
    out?: number;
    font?: 'title' | 'label' | 'body';
    size?: number;
    color?: string;
    upper?: boolean;
    align?: React.CSSProperties['textAlign'];
    style?: React.CSSProperties;
}> = ({ lines, at, each = 6, frames = 18, out, font = 'title', size = 96, color, upper, align = 'center', style }) => {
    const theme = useTheme();
    const frame = useCurrentFrame();
    const weight = font === 'title' ? theme.fonts.titleWeight : theme.fonts.labelWeight;
    return (
        <div style={{ fontFamily: theme.fonts[font], fontWeight: weight, fontSize: size, lineHeight: 1.05, color: color ?? theme.colors.text, textAlign: align, ...style }}>
            {lines.map((line, i) => {
                const p = ramp(frame, at + i * each, at + i * each + Math.max(MIN_FRAMES, frames), 'inOut');
                const q = out === undefined ? 0 : ramp(frame, out + i * 3, out + i * 3 + 12, 'inOut');
                const y = (1 - p) * 110 - q * 110;
                return (
                    <div key={i} style={{ overflow: 'hidden', paddingBottom: size * 0.12, marginBottom: -size * 0.12 }}>
                        <div style={{ transform: `translateY(${y}%) rotate(${(1 - p) * 3}deg)`, transformOrigin: '0 100%', textShadow: font === 'title' ? theme.text.titleShadow || undefined : undefined }}>
                            {textCase(line, upper ?? (font === 'title' && theme.text.upper))}
                        </div>
                    </div>
                );
            })}
        </div>
    );
};

/** A soft-edged wipe across a line of text (or anything), left to right by default. */
export const MaskWipe: React.FC<{ at: number; frames?: number; out?: number; dir?: 'right' | 'left'; children: React.ReactNode; style?: React.CSSProperties }> = ({ at, frames = 18, out, dir = 'right', children, style }) => {
    const frame = useCurrentFrame();
    const p = ramp(frame, at, at + Math.max(MIN_FRAMES, frames), 'inOut');
    const q = out === undefined ? 0 : ramp(frame, out, out + 20, 'inOut');
    const edge = p * 130 - 15;
    const tail = q * 130 - 15;
    const g = dir === 'right' ? '90deg' : '270deg';
    const mask = q > 0
        ? `linear-gradient(${g}, transparent ${tail - 15}%, #000 ${tail}%)`
        : `linear-gradient(${g}, #000 ${edge - 15}%, transparent ${edge}%)`;
    return <div style={{ WebkitMaskImage: mask, maskImage: mask, ...style }}>{children}</div>;
};

/** A marker sweep behind a word, drawn on at `at`. */
export const Highlight: React.FC<{ at: number; frames?: number; color?: string; children: React.ReactNode; style?: React.CSSProperties }> = ({ at, frames = 12, color, children, style }) => {
    const theme = useTheme();
    const frame = useCurrentFrame();
    const p = ramp(frame, at, at + Math.max(MIN_FRAMES, frames), 'out');
    return (
        <span style={{ position: 'relative', display: 'inline-block', ...style }}>
            <span style={{
                position: 'absolute', left: '-0.12em', right: '-0.12em', top: '0.18em', bottom: '0.02em',
                background: color ?? theme.colors.highlight, borderRadius: '0.12em',
                transform: `scaleX(${p}) skewX(-8deg) rotate(-1deg)`, transformOrigin: '0 50%', zIndex: 0,
            }} />
            <span style={{ position: 'relative', zIndex: 1 }}>{children}</span>
        </span>
    );
};

/** A hand-drawn underline that draws itself under a word. */
export const Underline: React.FC<{ at: number; frames?: number; color?: string; thickness?: number; children: React.ReactNode; out?: number }> = ({ at, frames = 14, color, thickness = 0.09, children, out }) => {
    const theme = useTheme();
    return (
        <span style={{ position: 'relative', display: 'inline-block' }}>
            {children}
            <svg viewBox="0 0 100 10" preserveAspectRatio="none" style={{ position: 'absolute', left: '-2%', width: '104%', bottom: '-0.12em', height: '0.32em', overflow: 'visible' }}>
                <DrawOn d="M 2 6 C 25 3, 50 8, 70 5 S 92 4, 98 6" at={at} frames={frames} out={out} stroke={color ?? theme.colors.accent}
                    strokeWidth={thickness * 60} strokeLinecap="round" vectorEffect="non-scaling-stroke" />
            </svg>
        </span>
    );
};

const ODO_MASK = 'linear-gradient(180deg, transparent 0%, #000 14%, #000 86%, transparent 100%)';

/**
 * A number that rolls to its value like an odometer (each digit column
 * slides, so nothing swaps in one frame), US formatting, then lands with a
 * small pulse.
 */
export const Counter: React.FC<{
    to: number;
    from?: number;
    at: number;
    frames?: number;
    decimals?: number;
    prefix?: string;
    suffix?: string;
    font?: 'title' | 'label';
    size?: number;
    color?: string;
    style?: React.CSSProperties;
    /** Frame the number fades in (default just before it rolls). */
    showFrom?: number;
}> = ({ showFrom, to, from = 0, at, frames = 36, decimals = 0, prefix = '', suffix = '', font = 'title', size = 160, color, style }) => {
    const theme = useTheme();
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();
    const valueAt = (fr: number) => Math.abs(from + (to - from) * ramp(fr, at, at + Math.max(MIN_FRAMES, frames), 'out')) * 10 ** decimals;
    const v = valueAt(frame); // in units of the last shown digit
    const vPrev = valueAt(frame - 1);
    const land = spring({ frame: frame - at - frames, fps, config: springs.bouncy, durationInFrames: 14 });
    const pulse = 1 + 0.08 * Math.sin(Math.PI * clamp(land));
    const shown = ramp(frame, (showFrom ?? at - 6), (showFrom ?? at - 6) + 8, 'smooth');
    const big = Math.max(Math.abs(from), Math.abs(to)) * 10 ** decimals;
    const places = Math.max(decimals + 1, String(Math.round(big)).length);
    // Odometer: the last column rolls with the value; each higher column holds its
    // digit and only turns while the column below goes from 9 to 0 (the carry).
    const posOf = (val: number) => {
        const out: number[] = [];
        for (let k = 0; k < places; k++) {
            const below = k === 0 ? 0 : out[k - 1];
            out.push(k === 0 ? val % 10 : (Math.floor(val / 10 ** k) % 10) + Math.max(0, below - 9));
        }
        return out;
    };
    const posNow = posOf(v);
    const posPrev = posOf(vPrev);
    const cols: React.ReactNode[] = [];
    for (let k = places - 1; k >= 0; k--) {
        const pos = posNow[k]; // digit position 0–10 (10 = the 0 after 9)
        const lead = k > decimals && v < 10 ** k ? clamp(v / 10 ** k) : 1; // fade in leading digits
        const speed = Math.min(Math.abs(pos - posPrev[k]), Math.abs(10 - Math.abs(pos - posPrev[k]))); // digits per frame
        const smear = Math.min(0.12, speed * 0.05); // a light motion blur (em) while it spins
        cols.push(
            <span key={`d${k}`} style={{ display: 'inline-block', position: 'relative', height: '1em', overflow: 'hidden', opacity: lead, width: `${0.62 * lead}em`, verticalAlign: 'top', WebkitMaskImage: ODO_MASK, maskImage: ODO_MASK }}>
                <span style={{ position: 'absolute', left: 0, top: 0, transform: `translateY(${-pos}em)`, display: 'flex', flexDirection: 'column', filter: smear > 0.005 ? `blur(${(smear * size).toFixed(1)}px)` : undefined, opacity: 1 - smear }}>
                    {[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0].map((d, i) => <span key={i} style={{ height: '1em', lineHeight: '1em', textAlign: 'center', width: '0.62em' }}>{d}</span>)}
                </span>
            </span>,
        );
        if (k === decimals && decimals > 0) cols.push(<span key="dot">.</span>);
        if (k > decimals && (k - decimals) % 3 === 0) cols.push(<span key={`c${k}`} style={{ opacity: v >= 10 ** k ? 1 : 0 }}>,</span>);
    }
    return (
        <div style={{
            fontFamily: theme.fonts[font], fontWeight: font === 'title' ? theme.fonts.titleWeight : theme.fonts.labelWeight,
            fontSize: size, color: color ?? theme.colors.text, fontVariantNumeric: 'tabular-nums', lineHeight: 1, display: 'flex', alignItems: 'flex-start',
            textShadow: font === 'title' ? theme.text.titleShadow || undefined : undefined,
            opacity: shown, transform: `scale(${pulse * (0.9 + 0.1 * shown)})`, ...style,
        }}>
            {to < 0 ? '-' : ''}{prefix}{cols}{suffix}
        </div>
    );
};

/** Typed text for documents, letters and screens. Each letter fades in over a few frames. */
export const Typewriter: React.FC<{
    text: string;
    at: number;
    /** Characters per second. */
    cps?: number;
    caret?: boolean;
    size?: number;
    color?: string;
    style?: React.CSSProperties;
}> = ({ text, at, cps = 20, caret = true, size = 40, color, style }) => {
    const theme = useTheme();
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();
    const perChar = fps / cps;
    const typed = (frame - at) / perChar;
    const done = typed >= text.length;
    const caretOn = caret && frame >= at && (!done || frame - at - text.length * perChar < fps * 1.2) && Math.floor(frame / 15) % 2 === 0;
    const caretIn = ramp(frame, at - 8, at, 'out');
    // the caret sits right after the last typed letter (a zero-width span with a left border)
    const caretEl = <span style={{ opacity: caretOn ? caretIn : 0, borderLeft: `${Math.max(2, size * 0.08)}px solid currentColor`, marginRight: -Math.max(2, size * 0.08) }}>&#8203;</span>;
    return (
        <div style={{ fontFamily: theme.fonts.mono, fontSize: size, color: color ?? theme.colors.ink, lineHeight: 1.35, whiteSpace: 'pre-wrap', ...style }}>
            {text.split('').map((ch, i) => (
                <React.Fragment key={i}>
                    {caret && i === Math.max(0, Math.min(text.length, Math.ceil(typed))) ? caretEl : null}
                    <span style={{ opacity: clamp((typed - i) / 3) }}>{ch}</span>
                </React.Fragment>
            ))}
            {caret && Math.ceil(typed) >= text.length ? caretEl : null}
        </div>
    );
};

/** A drawn opening quote mark (fonts differ too much to rely on the glyph). */
export const QuoteMark: React.FC<{ size?: number; color?: string }> = ({ size = 80, color = '#000' }) => (
    <svg width={size * 1.3} height={size} viewBox="0 0 130 100">
        {[0, 66].map((dx) => (
            <path key={dx} transform={`translate(${dx} 0)`} fill={color}
                d="M 4 72 C 4 40 20 16 50 4 L 56 18 C 40 27 33 38 32 48 A 24 24 0 1 1 4 72 Z" />
        ))}
    </svg>
);

/** A quote on a card: the card rises, the quote mark pops, the lines reveal, the name follows. */
export const QuoteCard: React.FC<{
    lines: string[];
    by?: string;
    at: number;
    out?: number;
    width?: number;
    size?: number;
    style?: React.CSSProperties;
}> = ({ lines, by, at, out, width = 1100, size = 56, style }) => {
    const theme = useTheme();
    return (
        <Enter at={at} type="rise" frames={18} distance={50} out={out} outType="fade" style={{ width, ...style }}>
            <div style={{ position: 'relative', background: theme.colors.paper, borderRadius: theme.text.radius * 1.5, padding: `${size * 1.1}px ${size * 1.2}px ${size * 0.9}px`, boxShadow: `0 30px 60px -20px ${theme.colors.shadow}AA` }}>
                <Enter at={at + 6} type="pop" frames={14} style={{ position: 'absolute', left: size * 0.7, top: -size * 0.75 }}>
                    <QuoteMark size={size * 1.5} color={theme.colors.accent} />
                </Enter>
                <LineReveal lines={lines} at={at + 10} each={7} font="body" size={size} color={theme.colors.ink} upper={false} align="left" out={out} />
                {by ? (
                    <Enter at={at + 12 + lines.length * 7} type="slide" dir="right" distance={24} out={out}>
                        <div style={{ marginTop: size * 0.5, fontFamily: theme.fonts.label, fontWeight: theme.fonts.labelWeight, fontSize: size * 0.5, color: theme.colors.muted, letterSpacing: `${theme.text.tracking}em`, textTransform: 'uppercase' }}>— {by}</div>
                    </Enter>
                ) : null}
            </div>
        </Enter>
    );
};

/** Letters that drop (or rise) in one by one with a little tilt, then settle. */
export const Letters: React.FC<{
    text: string;
    at: number;
    /** Frames between letters. */
    each?: number;
    type?: 'drop' | 'rise' | 'pop';
    out?: number;
    size?: number;
    color?: string;
    style?: React.CSSProperties;
}> = ({ text, at, each = 1.5, type = 'drop', out, size = 128, color, style }) => {
    const theme = useTheme();
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();
    const chars = textCase(text, theme.text.upper).split('');
    return (
        <div style={{ display: 'flex', justifyContent: 'center', fontFamily: theme.fonts.title, fontWeight: theme.fonts.titleWeight, fontSize: size, lineHeight: 1, color: color ?? theme.colors.text, whiteSpace: 'pre', ...style }}>
            {chars.map((ch, i) => {
                const s = spring({ frame: frame - at - i * each, fps, config: springs.bouncy, durationInFrames: 20 });
                const q = out === undefined ? 0 : ramp(frame, out + i * 0.6, out + i * 0.6 + 8, 'in');
                const tilt = (1 - s) * (i % 2 ? 14 : -14);
                const y = type === 'drop' ? -(1 - s) * size * 0.6 : type === 'rise' ? (1 - s) * size * 0.5 : 0;
                const sc = type === 'pop' ? s : 1;
                return (
                    <span key={i} style={{
                        display: 'inline-block', opacity: ramp(frame, at + i * each, at + i * each + MIN_FRAMES, 'smooth') * (1 - q),
                        transform: `translateY(${y - q * size * 0.3}px) rotate(${tilt}deg) scale(${sc})`,
                        textShadow: theme.text.titleShadow || undefined,
                    }}>{ch}</span>
                );
            })}
        </div>
    );
};

/** A title with letters dropping in and a subtitle pill rising under it. */
export const TitleCard: React.FC<{
    title: string;
    sub?: string;
    at: number;
    out?: number;
    size?: number;
    type?: 'drop' | 'rise' | 'pop';
    style?: React.CSSProperties;
}> = ({ title, sub, at, out, size = 128, type = 'drop', style }) => {
    const theme = useTheme();
    const subAt = at + Math.round(title.length * 1.5) + 8;
    return (
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: size * 0.22, ...style }}>
            <Letters text={title} at={at} type={type} size={size} out={out} />
            {sub ? (
                <Enter at={subAt} type="rise" frames={14} distance={20} out={out} outType="fade">
                    <div style={{ background: theme.colors.ink, color: '#FFFFFF', borderRadius: 999, padding: `${size * 0.1}px ${size * 0.3}px`, fontFamily: theme.fonts.label, fontWeight: theme.fonts.labelWeight, fontSize: size * 0.27 }}>{sub}</div>
                </Enter>
            ) : null}
        </div>
    );
};

/** A name strap: the accent bar wipes in, the panel unmasks, the lines follow; it leaves faster. */
export const LowerThird: React.FC<{
    name: string;
    role?: string;
    at: number;
    out?: number;
    x?: number;
    /** Distance from the bottom edge, px. */
    bottom?: number;
    size?: number;
}> = ({ name, role, at, out, x = 140, bottom = 150, size = 46 }) => {
    const theme = useTheme();
    const frame = useCurrentFrame();
    const bar = ramp(frame, at, at + 10, 'inOut');
    const barOut = out === undefined ? 0 : ramp(frame, out + 6, out + 16, 'inOut');
    const panel = motionStyle('wipe', 1 - ramp(frame, at + 4, at + 20, 'inOut'), 'right', 0, false);
    const panelOut = out === undefined ? {} : frame >= out ? motionStyle('wipe', ramp(frame, out, out + 12, 'inOut'), 'left', 0, true) : {};
    return (
        <div style={{ position: 'absolute', left: x, bottom, display: 'flex', alignItems: 'stretch' }}>
            <div style={{ width: size * 0.22, background: theme.colors.accent, transform: `scaleY(${bar * (1 - barOut)})`, transformOrigin: '50% 100%', borderRadius: 4 }} />
            <div style={{ background: theme.colors.paper, padding: `${size * 0.32}px ${size * 0.6}px`, borderRadius: `0 ${theme.text.radius}px ${theme.text.radius}px 0`, ...panel, ...panelOut }}>
                <Enter at={at + 10} type="slide" dir="right" distance={30} frames={12}>
                    <div style={{ fontFamily: theme.fonts.label, fontWeight: 800, fontSize: size, color: theme.colors.ink, letterSpacing: `${theme.text.tracking}em`, textTransform: 'uppercase', lineHeight: 1.05 }}>{name}</div>
                </Enter>
                {role ? (
                    <Enter at={at + 16} type="slide" dir="right" distance={30} frames={12}>
                        <div style={{ fontFamily: theme.fonts.label, fontWeight: theme.fonts.labelWeight, fontSize: size * 0.62, color: theme.colors.muted, marginTop: size * 0.12 }}>{role}</div>
                    </Enter>
                ) : null}
            </div>
        </div>
    );
};

/** A callout card joined to a point by a leader line that draws itself on. */
export const Callout: React.FC<{
    /** The point on the object (px). */
    point: { x: number; y: number };
    /** Where the card's anchor sits (px). */
    card: { x: number; y: number };
    lines: string[];
    at: number;
    out?: number;
    size?: number;
    color?: string;
}> = ({ point, card, lines, at, out, size = 34, color }) => {
    const theme = useTheme();
    const { width, height } = useVideoConfig();
    const frame = useCurrentFrame();
    const dot = spring({ frame: frame - at, fps: 30, config: springs.snappy, durationInFrames: 10 });
    const q = out === undefined ? 0 : ramp(frame, out, out + 10, 'in');
    return (
        <>
            <svg width={width} height={height} style={{ position: 'absolute', inset: 0, overflow: 'visible' }}>
                <circle cx={point.x} cy={point.y} r={9 * dot * (1 - q)} fill={theme.colors.paper} />
                <DrawOn d={`M ${point.x} ${point.y} L ${card.x} ${card.y}`} at={at + 2} frames={12} out={out} outFrames={8} stroke={theme.colors.paper} strokeWidth={4} strokeLinecap="round" />
            </svg>
            <Enter at={at + 10} type="rise" frames={14} distance={24} out={out} x={card.x} y={card.y}>
                <div style={{ transform: 'translate(-50%, -100%)', background: theme.colors.paper, borderRadius: theme.text.radius, padding: `${size * 0.5}px ${size * 0.8}px`, textAlign: 'center', whiteSpace: 'nowrap' }}>
                    {lines.map((l, i) => (
                        <div key={i} style={{ fontFamily: theme.fonts.label, fontWeight: i === 0 ? 800 : theme.fonts.labelWeight, fontSize: i === 0 ? size : size * 0.88, color: i === 0 ? theme.colors.ink : color ?? theme.colors.accent, letterSpacing: `${theme.text.tracking}em`, textTransform: 'uppercase' }}>{l}</div>
                    ))}
                </div>
            </Enter>
        </>
    );
};

/**
 * Word-by-word captions for 9:16 Shorts: 2–4 words a page, the spoken word
 * highlighted, pages popping in and easing out (never a one-frame swap).
 * Sits above YouTube's bottom 20 % and clear of the right 12 %.
 */
export const ShortsCaptions: React.FC<{
    words: Word[];
    perPage?: number;
    size?: number;
    /** Fraction of the height kept clear at the bottom (YouTube UI). */
    bottomSafe?: number;
    rightSafe?: number;
    leftSafe?: number;
    /** A soft dark plate behind each page (default on). */
    plate?: boolean;
}> = ({ words, perPage = 3, size = 88, bottomSafe = 0.2, rightSafe = 0.14, leftSafe = 0.08, plate = true }) => {
    const theme = useTheme();
    const frame = useCurrentFrame();
    const { fps, width, height } = useVideoConfig();
    const t = frame / fps;
    // pages: break on count, on a pause over 0.35 s, or after . , ? !
    const pages: Word[][] = [];
    let cur: Word[] = [];
    words.forEach((w, i) => {
        cur.push(w);
        const next = words[i + 1];
        if (cur.length >= perPage || !next || next.start - w.end > 0.35 || /[.,?!]$/.test(w.text)) {
            // no orphan: a lone last word joins the page before it when it follows closely
            const prev = pages[pages.length - 1];
            if (cur.length === 1 && prev && prev.length <= perPage && w.start - prev[prev.length - 1].end < 0.3 && !/[.?!]$/.test(prev[prev.length - 1].text)) prev.push(w);
            else pages.push(cur);
            cur = [];
        }
    });
    const edge = 8 / fps; // 8-frame entrances and exits
    return (
        <>
            {pages.map((pg, i) => {
                const s = pg[0].start - 0.1;
                const nextStart = pages[i + 1]?.[0].start ?? Infinity;
                const e = Math.min(pg[pg.length - 1].end + 0.35, nextStart - 0.1);
                if (t < s - 0.02 || t > e + edge) return null;
                const pin = spring({ frame: frame - Math.round(s * fps), fps, config: springs.snappy, durationInFrames: 10 });
                const fade = ramp(frame, Math.round(s * fps), Math.round(s * fps) + 8, 'smooth');
                const pout = interpolate(t, [e, e + edge], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: ease.smooth });
                return (
                    <div key={i} style={{ position: 'absolute', left: width * leftSafe, right: width * rightSafe, bottom: height * bottomSafe + 40, display: 'flex', justifyContent: 'center' }}>
                        <div style={{
                            display: 'flex', flexWrap: 'wrap', justifyContent: 'center', columnGap: size * 0.26,
                            fontFamily: theme.fonts.caption, fontWeight: theme.fonts.captionWeight, fontSize: size, lineHeight: 1.08,
                            textTransform: 'uppercase', WebkitTextStroke: `${Math.round(size / 9)}px ${theme.colors.ink}`, paintOrder: 'stroke fill',
                            // a soft plate keeps the words readable over any background
                            // the plate also blurs and dims what is behind it, so no other text shows through
                            background: plate ? `${theme.colors.shadow}C7` : undefined, borderRadius: size * 0.3, padding: plate ? `${size * 0.16}px ${size * 0.3}px` : undefined,
                            backdropFilter: plate ? 'blur(14px) brightness(0.6)' : undefined, WebkitBackdropFilter: plate ? 'blur(14px) brightness(0.6)' : undefined,
                            opacity: fade * (1 - pout), transform: `translateY(${(1 - pin) * 30 - pout * 20}px) scale(${0.85 + 0.15 * pin})`,
                        }}>
                            {pg.map((w, j) => {
                                // only the word being spoken is highlighted
                                const wf = Math.round(w.start * fps) - 1;
                                const nf = j + 1 < pg.length ? Math.round(pg[j + 1].start * fps) - 1 : Infinity;
                                const on = ramp(frame, wf, wf + 4, 'out') * (1 - ramp(frame, nf, nf + 4, 'smooth'));
                                const k = spring({ frame: frame - wf, fps, config: springs.snappy, durationInFrames: 8 });
                                return (
                                    <span key={j} style={{ display: 'inline-block', color: interpolateColors(on, [0, 1], [theme.colors.text, theme.colors.highlight]), transform: `scale(${1 + 0.1 * Math.sin(Math.PI * clamp(k))})` }}>{w.text.replace(/[.,]$/, '')}</span>
                                );
                            })}
                        </div>
                    </div>
                );
            })}
        </>
    );
};
