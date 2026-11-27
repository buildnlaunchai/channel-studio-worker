// Hub batch 3, phase 4: layout rules every video follows, as pure functions (no React, no Remotion), so the
// components (layout-components.tsx: <FitBox>, <FacadeSign>, <Door>, <EndHold>) and the layout gate
// (kits/libraries/layout-check.ts, run by tools/visual_gates.py) work from the same numbers.
//
// From the QC of DIT "The Case of the Lost Hour" V1: text ran out of its box and signs; a building's name sat at or
// under the ground; walking shots stood still while people crossed the frame; the final black was too short; a door
// was already open before anyone opened it.

export type Box = { x: number; y: number; w: number; h: number };

// ── text that always fits ───────────────────────────────────────────────────

export type FontKind = 'mono' | 'sans' | 'serif' | 'display';
/** Glyph widths in em (a little generous, so a "fits" here fits in the real font): mono is exact (0.6 em). */
const NARROW = new Set('iljI.,:;!|\'`'.split(''));
const WIDE = new Set('mwMW@%&'.split(''));
export const glyphWidth = (ch: string, font: FontKind = 'sans'): number => {
    if (font === 'mono') return 0.6;
    if (ch === ' ') return 0.28;
    const base = font === 'display' ? 0.62 : font === 'serif' ? 0.56 : 0.56;
    const upper = ch >= 'A' && ch <= 'Z';
    const k = NARROW.has(ch) ? 0.45 : WIDE.has(ch) ? 1.5 : upper ? 1.18 : ch >= '0' && ch <= '9' ? 1.0 : 1;
    return base * k;
};
/** A line's width (px) at a font size, with letter spacing (em) between glyphs. */
export const lineWidth = (text: string, size: number, font: FontKind = 'sans', tracking = 0): number =>
    [...text].reduce((w, ch) => w + (glyphWidth(ch, font) + tracking) * size, 0);

export type FitOpts = {
    font?: FontKind; max?: number; min?: number; lineHeight?: number;
    /** inner padding, a part of the box's smaller side (default 0.08: text never touches the edge) */
    padding?: number; tracking?: number; upper?: boolean; maxLines?: number;
};
export type Fit = { size: number; lines: string[]; inner: Box; fits: boolean; overflow: number; padding: number };

const wrap = (words: string[], width: number, size: number, font: FontKind, tracking: number): string[] | null => {
    const lines: string[] = [];
    let cur = '';
    for (const w of words) {
        const next = cur ? `${cur} ${w}` : w;
        if (lineWidth(next, size, font, tracking) <= width) { cur = next; continue; }
        if (!cur) return null;                                   // one word wider than the box
        lines.push(cur);
        cur = w;
        if (lineWidth(cur, size, font, tracking) > width) return null;
    }
    if (cur) lines.push(cur);
    return lines;
};

/**
 * The biggest size (max … min) at which the text, wrapped on words, fits inside the box with its padding. A text
 * that does not fit even at `min` is `fits: false` with `overflow` = how many px it runs out (the gate fails it).
 * Lines the writer broke by hand (\n) stay broken.
 */
export const fitText = (text: string, box: { w: number; h: number }, o: FitOpts = {}): Fit => {
    const font = o.font ?? 'sans';
    const max = o.max ?? 72, min = Math.min(o.min ?? 18, max);
    const lh = o.lineHeight ?? 1.18, tracking = o.tracking ?? 0;
    const padding = Math.max(0.04, o.padding ?? 0.08);
    const p = padding * Math.min(box.w, box.h);
    const inner: Box = { x: p, y: p, w: Math.max(1, box.w - 2 * p), h: Math.max(1, box.h - 2 * p) };
    const src = (o.upper ? text.toUpperCase() : text).split('\n').map((l) => l.trim().split(/\s+/).filter(Boolean));
    let last: string[] = [];
    for (let size = max; size >= min - 1e-9; size = size > min ? Math.max(min, size * 0.96) : min - 1) {
        const lines: string[] = [];
        let ok = true;
        for (const para of src) {
            const w = wrap(para, inner.w, size, font, tracking);
            if (!w) { ok = false; break; }
            lines.push(...w);
        }
        if (ok) last = lines;
        if (ok && lines.length * size * lh <= inner.h && (!o.maxLines || lines.length <= o.maxLines)) {
            return { size: Math.round(size * 10) / 10, lines, inner, fits: true, overflow: 0, padding: p };
        }
        if (size === min) break;
    }
    // it does not fit: how far it runs out at the smallest size
    const lines = last.length ? last : src.map((ws) => ws.join(' '));
    const wide = Math.max(...lines.map((l) => lineWidth(l, min, font, tracking))) - inner.w;
    const tall = lines.length * min * lh - inner.h;
    return { size: min, lines, inner, fits: false, overflow: Math.max(0, Math.round(Math.max(wide, tall))), padding: p };
};

// ── a building's name sign ──────────────────────────────────────────────────

/**
 * Where a name sign goes on a facade: centered over the entrance, its bottom a little above the top of the door
 * (never at or under the ground, never on the door), inside the facade, as wide as the entrance or a little wider.
 * facade / entrance: boxes in the same px; ground = the street's y under the entrance.
 */
export const facadeSign = (facade: Box, entrance: Box, o: { aspect?: number; widthOf?: number } = {}): Box => {
    const aspect = o.aspect ?? 4.2;
    const w = Math.min(facade.w * 0.86, Math.max(entrance.w * (o.widthOf ?? 1.5), entrance.w));
    const h = w / aspect;
    const gap = Math.max(4, entrance.h * 0.08);
    let y = entrance.y - gap - h;
    y = Math.max(facade.y + facade.h * 0.02, y);
    const x = Math.min(facade.x + facade.w - w, Math.max(facade.x, entrance.x + entrance.w / 2 - w / 2));
    return { x, y, w, h: Math.min(h, entrance.y - gap - y) };
};

/** What is wrong with a sign's place (empty = fine): under the door's top, near the ground, off the facade. */
export const signProblems = (sign: Box, entrance: Box, ground: number, facade?: Box): string[] => {
    const p: string[] = [];
    if (sign.y + sign.h > entrance.y - 1) p.push('the sign is not above the entrance (it reaches the door)');
    if (sign.y + sign.h > ground - entrance.h * 0.9) p.push('the sign is near the ground: a name sign sits above the door, at about 1.1× the door\'s height');
    if (sign.h <= 0) p.push('there is no room for the sign above the door');
    if (facade && (sign.x < facade.x - 1 || sign.x + sign.w > facade.x + facade.w + 1 || sign.y < facade.y - 1)) p.push('the sign hangs off the facade');
    return p;
};

// ── a camera that follows someone walking (code-drawn sets; locations use location-core followShift) ──

/** The camera's x (world px at the frame's middle) that follows `xAt(f)`: a dead zone in the middle of the frame, a
 *  critically damped follow (no overshoot), the world's edges never shown (stageW = the set's width). */
export const followCenter = (xAt: (f: number) => number, frame: number, o: {
    w: number; stageW: number; from?: number; deadZone?: number; lag?: number;
}): number => {
    const lo = o.w / 2, hi = Math.max(lo, o.stageW - o.w / 2);
    const dz = (o.deadZone ?? 0.2) * o.w / 2;
    const k = 1 / Math.max(1, o.lag ?? 10);
    const from = o.from ?? 0;
    const want = (f: number, cam: number) => {
        const off = xAt(f) - cam;
        return Math.min(hi, Math.max(lo, off > dz ? xAt(f) - dz : off < -dz ? xAt(f) + dz : cam));
    };
    let cam = Math.min(hi, Math.max(lo, xAt(from)));
    let vel = 0;
    for (let f = from + 1; f <= frame; f++) {
        const t = want(f, cam);
        vel += k * k * (t - cam) - 2 * k * vel;
        cam = Math.min(hi, Math.max(lo, cam + vel));
    }
    return cam;
};
/** Camera keys (for <Camera keys>) every `every` frames along followCenter. */
export const followKeys = (xAt: (f: number) => number, from: number, to: number, o: { w: number; h: number; stageW: number; every?: number; deadZone?: number; lag?: number; y?: number; zoom?: number }) => {
    const out: Array<{ at: number; x: number; y: number; zoom: number; ease: 'linear' }> = [];
    const every = Math.max(1, o.every ?? 3);
    for (let f = from; f <= to; f += every) out.push({ at: f, x: followCenter(xAt, f, { ...o, from }), y: o.y ?? o.h / 2, zoom: o.zoom ?? 1, ease: 'linear' });
    if (out[out.length - 1].at !== to) out.push({ at: to, x: followCenter(xAt, to, { ...o, from }), y: o.y ?? o.h / 2, zoom: o.zoom ?? 1, ease: 'linear' });
    return out;
};

/** The part of a layer at `depth` the camera shows (in the layer's own px), with a margin: draw the layer at least this
 *  big. cam = {x, y, zoom} as camera.tsx cameraAt; w, h = the frame. */
export const visibleRect = (cam: { x: number; y: number; zoom: number; dx?: number; dy?: number }, depth: number, w: number, h: number, margin = 0.02): Box => {
    const cx = w / 2 + (cam.x - w / 2) * depth, cy = h / 2 + (cam.y - h / 2) * depth;
    const z = Math.max(0.05, 1 + (cam.zoom - 1) * depth);
    const hw = (w / 2 + Math.abs(cam.dx ?? 0) + margin * w) / z, hh = (h / 2 + Math.abs(cam.dy ?? 0) + margin * h) / z;
    return { x: cx - hw, y: cy - hh, w: 2 * hw, h: 2 * hh };
};
/** How far (px) a layer drawn over `layer` falls short of what the camera shows; 0 = covered (the edge never shows). */
export const coverGap = (layer: Box, need: Box): number =>
    Math.max(0, layer.x - need.x, need.x + need.w - (layer.x + layer.w), layer.y - need.y, need.y + need.h - (layer.y + layer.h));

// ── doors ───────────────────────────────────────────────────────────────────

/** A door that someone opens at `openAt` (frames): shut before, then it swings open (eased, `frames` long, a small
 *  settle), never already open. -> {angle (degrees, 0 = shut), open (0-1)}. */
export const doorAt = (frame: number, openAt: number, o: { frames?: number; max?: number; closeAt?: number } = {}) => {
    const n = Math.max(6, o.frames ?? 18), max = o.max ?? 78;
    const ease = (t: number) => { const x = Math.min(1, Math.max(0, t)); return 1 - Math.pow(1 - x, 3); };
    let open = frame < openAt ? 0 : ease((frame - openAt) / n);
    if (frame >= openAt + n) open = 1 + 0.03 * Math.sin(Math.min(1, (frame - openAt - n) / 8) * Math.PI);   // a small settle
    if (o.closeAt !== undefined && frame >= o.closeAt) open = Math.max(0, 1 - ease((frame - o.closeAt) / n));
    return { angle: max * Math.min(1.03, open), open: Math.min(1, open) };
};

// ── endings ─────────────────────────────────────────────────────────────────

/** Every video ends on at least this much black (seconds), after its last picture has faded out. */
export const ENDING_BLACK_S = 2.0;
/** The fade from the last picture into that black (seconds). */
export const ENDING_FADE_S = 0.8;
/** How black the frame is at `frame` of a video `total` frames long (0 = picture, 1 = black). */
export const endBlackAt = (frame: number, total: number, fps: number, blackS = ENDING_BLACK_S, fadeS = ENDING_FADE_S): number => {
    const black = Math.round(blackS * fps), fade = Math.max(1, Math.round(fadeS * fps));
    const start = total - black - fade;
    if (frame < start) return 0;
    if (frame >= total - black) return 1;
    const t = (frame - start) / fade;
    return t * t * (3 - 2 * t);
};
/** The frames a video needs past its last spoken word for its ending (a short breath, the fade, the black). */
export const endingFrames = (fps: number, breathS = 0.6) => Math.round((breathS + ENDING_FADE_S + ENDING_BLACK_S) * fps);
