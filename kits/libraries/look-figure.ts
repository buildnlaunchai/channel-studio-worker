// look-figure: a Guide cast member with no Character, drawn in code from its
// Look (tools/look_figures.py turns the Look, age and role into a spec, once
// per video, into characters.json → `figures`). figureManifest(spec) builds a
// one-character parts library for rig-core, so a figure is drawn by the same
// RigFigure / RigActor as every library character: it blinks, its mouth
// moves with the voice-over (speech spans), it sways a little, it changes
// pose without a pop, and it walks, runs, turns, hops and does its actions.
//
// One look, a few poses: the body part has the poses FIGURE_POSES (stand,
// explain, point, wave, think, cross_arms — no cross_arms while it holds a
// prop); hair, face, glasses and hat never change, so the person looks the
// same in every shot. Flat cut-out shapes in the Guide's style (the spec's
// `style`: outline colour and weight, flat or shaded; its colours were
// already put in the Guide's palette by look_figures.py).
//
// Pure data, no React, no Remotion: <FigureRig> / <FigureActor>
// (LibraryRig.tsx) draw it in a video; anything else with rig-core can too.
import type { Layer, RigAction, RigManifest, RigPart, RigType, TreeNode } from './rig-core';

export const FIGURE_SCHEMA = 'ytch.figure/1';
/** Kept equal to POSES in tools/look_figures.py (a test reads this line). */
export const FIGURE_POSES = ['stand', 'explain', 'point', 'wave', 'think', 'cross_arms'] as const;
export const FIGURE_EXPRESSIONS = ['neutral', 'calm', 'happy', 'serious', 'worried', 'surprised', 'explaining'] as const;
export type FigurePose = (typeof FIGURE_POSES)[number];

export type FigureSpec = {
    schema: string; key: string; name: string; role?: string | null; seed: number;
    gender: 'female' | 'male' | 'neutral'; age: 'child' | 'teen' | 'adult' | 'older' | 'elder'; build: 'slim' | 'average' | 'broad';
    skin: string; hair: { style: string; color: string }; facial_hair: string | null; glasses: boolean;
    headwear: { kind: string; color: string } | null;
    top: { kind: string; color: string }; layer: { kind: string; color: string } | null;
    bottom: { kind: string; color: string | null }; shoes: string; tie: string | null; scarf: string | null; chest: string | null;
    prop: { kind: string; color: string } | null;
    style: { outline: string | null; line: number; shade: boolean; ink: string };
    poses?: string[]; actions?: string[];
    from?: { look?: string; role?: string | null; age?: string | null }; unshown?: string[];
};

export class FigureError extends Error {}

// ---------------------------------------------------------------- small helpers

type P = [number, number];
const r1 = (v: number) => Math.round(v * 10) / 10;
const pt = ([x, y]: P) => `${r1(x)} ${r1(y)}`;
const hexOk = (c: unknown): c is string => typeof c === 'string' && /^#[0-9a-fA-F]{6}$/.test(c);
const tone = (hex: string, f: number): string => {
    const n = parseInt(hex.slice(1), 16);
    const ch = (v: number) => {
        const x = f >= 1 ? v + (255 - v) * Math.min(1, f - 1) : v * f;
        return Math.max(0, Math.min(255, Math.round(x))).toString(16).padStart(2, '0');
    };
    return `#${ch((n >> 16) & 255)}${ch((n >> 8) & 255)}${ch(n & 255)}`.toUpperCase();
};
const mix = (a: string, b: string, t: number): string => {
    const A = parseInt(a.slice(1), 16), B = parseInt(b.slice(1), 16);
    const c = (s: number) => Math.round(((A >> s) & 255) + (((B >> s) & 255) - ((A >> s) & 255)) * t).toString(16).padStart(2, '0');
    return `#${c(16)}${c(8)}${c(0)}`.toUpperCase();
};
const lum = (hex: string): number => {
    const n = parseInt(hex.slice(1), 16);
    return (0.2126 * ((n >> 16) & 255) + 0.7152 * ((n >> 8) & 255) + 0.0722 * (n & 255)) / 255;
};
/** An ellipse as a path (so a silhouette, a clip and even-odd holes all work the same). */
const ell = (cx: number, cy: number, rx: number, ry: number): string =>
    `M${r1(cx - rx)} ${r1(cy)}A${r1(rx)} ${r1(ry)} 0 1 0 ${r1(cx + rx)} ${r1(cy)}A${r1(rx)} ${r1(ry)} 0 1 0 ${r1(cx - rx)} ${r1(cy)}Z`;
const rrect = (x: number, y: number, w: number, h: number, r: number): string => {
    const q = Math.min(r, w / 2, h / 2);
    return `M${r1(x + q)} ${r1(y)}H${r1(x + w - q)}Q${r1(x + w)} ${r1(y)} ${r1(x + w)} ${r1(y + q)}V${r1(y + h - q)}Q${r1(x + w)} ${r1(y + h)} ${r1(x + w - q)} ${r1(y + h)}H${r1(x + q)}Q${r1(x)} ${r1(y + h)} ${r1(x)} ${r1(y + h - q)}V${r1(y + q)}Q${r1(x)} ${r1(y)} ${r1(x + q)} ${r1(y)}Z`;
};
const lens = (a: P, b: P, bulge: number, thick: number): string => {
    // a filled crescent from a to b: the outer curve bulges by `bulge`, the inner by bulge - thick
    const m: P = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    return `M${pt(a)}Q${r1(m[0])} ${r1(m[1] + bulge * 2)} ${pt(b)}Q${r1(m[0])} ${r1(m[1] + (bulge - thick) * 2)} ${pt(a)}Z`;
};

/** Two-bone reach: the elbow between shoulder s and hand target t (lengths a, b), the side `pick` prefers. */
const elbowFor = (s: P, t: P, a: number, b: number, pick: (e: P) => number): { e: P; h: P } => {
    let dx = t[0] - s[0], dy = t[1] - s[1];
    let d = Math.hypot(dx, dy);
    const max = a + b - 0.5;
    if (d > max) { dx *= max / d; dy *= max / d; d = max; }
    const h: P = [s[0] + dx, s[1] + dy];
    const along = (a * a - b * b + d * d) / (2 * d);
    const off = Math.sqrt(Math.max(0, a * a - along * along));
    const ux = dx / d, uy = dy / d;
    const e1: P = [s[0] + ux * along - uy * off, s[1] + uy * along + ux * off];
    const e2: P = [s[0] + ux * along + uy * off, s[1] + uy * along - ux * off];
    return { e: pick(e1) >= pick(e2) ? e1 : e2, h };
};

// ---------------------------------------------------------------- the figure

const G = 1000;                         // the ground line
const VIEW: [number, number, number, number] = [-320, -50, 640, 1070];

type Ctx = {
    s: FigureSpec; ol: string | null; lw: number; ink: string; shade: boolean;
    S: number; Sx: number; H: number;
    Y: (v: number) => number;
    sw: number; ww: number; hw: number; legW: number; aw: number; ua: number; fa: number; hr: number; nw: number;
    shY: number; waistY: number; hipY: number; kneeY: number; ankleY: number; chinY: number;
    cy: number; rx: number; ry: number; hemTop: number;
};

const AGE_S: Record<string, number> = { child: 0.64, teen: 0.9, adult: 1, older: 0.99, elder: 0.96 };
const AGE_H: Record<string, number> = { child: 1.02, teen: 1, adult: 1, older: 1, elder: 1 };
const BUILD_W: Record<string, number> = { slim: 0.88, average: 1, broad: 1.2 };

const ctxOf = (s: FigureSpec): Ctx => {
    const S = AGE_S[s.age] ?? 1;
    const H = AGE_H[s.age] ?? 1;
    const Sx = 0.5 + 0.5 * S;
    const Wb = BUILD_W[s.build] ?? 1;
    const gs = s.gender === 'female' ? 0.9 : s.gender === 'male' ? 1.05 : 1;
    const gh = s.gender === 'female' ? 1.08 : s.gender === 'male' ? 0.95 : 1;
    const Y = (v: number) => G - (G - v) * S;
    const chinY = Y(268);
    const rx = 64 * H, ry = 76 * H;
    const st = s.style || { outline: '#1E1E24', line: 6, shade: false, ink: '#1E1E24' };
    const hipY = Y(598);
    const top = s.top.kind;
    return {
        s, ol: hexOk(st.outline) ? st.outline : null, lw: hexOk(st.outline) ? Math.max(0, Math.min(16, st.line || 0)) : 0,
        ink: hexOk(st.ink) ? st.ink : '#1E1E24', shade: !!st.shade,
        S, Sx, H, Y,
        sw: 90 * Wb * gs * Sx, ww: 68 * Wb * Sx * (s.gender === 'female' ? 0.9 : 1), hw: 76 * Wb * gh * Sx,
        legW: 31 * Wb * Sx, aw: 27 * Wb * Sx * (s.gender === 'male' ? 1.06 : 1), ua: 150 * S, fa: 140 * S, hr: 17 * Sx,
        nw: 21 * Sx * (s.gender === 'male' ? 1.12 : 1),
        shY: Y(304), waistY: Y(530), hipY, kneeY: Y(800), ankleY: Y(962), chinY,
        cy: chinY - ry * 0.95, rx, ry,
        hemTop: top === 'dress' ? Y(812) : top === 'hoodie' || top === 'sweater' ? hipY + 26 * S : hipY + 8 * S,
    };
};

// a path with the figure's outline
const shape = (c: Ctx, d: string, fill: string, extra: Record<string, string> = {}): TreeNode => ({
    el: 'path',
    a: { d, fill, ...(c.ol && c.lw ? { stroke: c.ol, strokeWidth: String(c.lw), strokeLinejoin: 'round' } : {}), ...extra },
});
const flat = (d: string, fill: string, extra: Record<string, string> = {}): TreeNode => ({ el: 'path', a: { d, fill, ...extra } });
const line = (c: Ctx, d: string, color: string, width: number): TreeNode => ({
    el: 'path', a: { d, fill: 'none', stroke: color, strokeWidth: String(r1(width)), strokeLinecap: 'round', strokeLinejoin: 'round' },
});
/** A thick limb (or strap): the outline as a wider stroke under the colour. */
const limb = (c: Ctx, d: string, color: string, width: number): TreeNode[] => [
    ...(c.ol && c.lw ? [line(c, d, c.ol, width + 2 * c.lw)] : []),
    line(c, d, color, width),
];
/** A filled shape with, when the Guide shades, a darker band down its right side (clipped to it). */
let clipN = 0;
const shaded = (c: Ctx, d: string, fill: string, bandFrom: number, top = -100, bottom = 1100): TreeNode[] => {
    if (!c.shade) return [shape(c, d, fill)];
    const id = `fc${clipN++}`;
    return [
        { el: 'clipPath', a: { id }, c: [{ el: 'path', a: { d } }] },
        flat(d, fill),
        flat(`M${r1(bandFrom)} ${top}H400V${bottom}H${r1(bandFrom)}Z`, tone(fill, 0.86), { clipPath: `url(#${id})` }),
        ...(c.ol && c.lw ? [{ el: 'path', a: { d, fill: 'none', stroke: c.ol, strokeWidth: String(c.lw), strokeLinejoin: 'round' } } as TreeNode] : []),
    ];
};

// ---------------------------------------------------------------- the body (legs, clothes, arms, prop) per pose

const SLEEVED_LAYERS = ['jacket', 'coat', 'blazer', 'cardigan', 'lab_coat'];
const SHORT_SLEEVES = ['tshirt', 'dress', 'scrubs'];
const HANG_PROPS = ['briefcase', 'bag', 'umbrella', 'cane', 'laptop'];

type Arm = { s: P; e: P; h: P; side: -1 | 1; hand: 'fist' | 'open' | 'point' };

const armsFor = (c: Ctx, pose: string): { right: Arm; left: Arm; order: 'rl' | 'lr' } => {
    const { sw, shY, ua, fa, S } = c;
    const sR: P = [-(sw - 13), shY + 16 * S];
    const sL: P = [sw - 13, shY + 16 * S];
    const out = (side: number) => (e: P) => side * e[0];
    const down = (e: P) => e[1];
    const reach = (s: P, t: P, side: -1 | 1, pick: (e: P) => number, hand: Arm['hand']): Arm => {
        const { e, h } = elbowFor(s, t, ua, fa, pick);
        return { s, e, h, side, hand };
    };
    const hold = !!c.s.prop && !HANG_PROPS.includes(c.s.prop.kind);
    const hang = (s: P, side: -1 | 1): Arm => reach(s, [side * (sw + 6 * S), shY + (ua + fa) * 0.997], side, out(side), 'fist');
    // a prop held in front: the elbow down by the side, the forearm up, the hand at the waist
    const carry = (s: P, side: -1 | 1): Arm => reach(s, [side * (sw * 0.42), c.Y(520)], side, (e) => e[1] + side * e[0] * 0.15, 'fist');
    const leftFree = (): Arm => (hold ? carry(sL, 1) : hang(sL, 1));
    switch (pose) {
        case 'explain':
            return { right: reach(sR, [-(sw + 70 * S), c.Y(468)], -1, down, 'open'), left: leftFree(), order: 'rl' };
        case 'point':
            return { right: reach(sR, [-(sw + 205 * S), shY + 52 * S], -1, (e) => e[1] * 0.2 - e[0], 'point'), left: leftFree(), order: 'rl' };
        case 'wave':
            return { right: reach(sR, [-(sw + 105 * S), shY - 118 * S], -1, (e) => -e[0] + e[1] * 0.8, 'open'), left: leftFree(), order: 'rl' };
        case 'think':
            return {
                right: reach(sR, [-6 * c.Sx, c.chinY + 16 * S], -1, down, 'fist'),
                left: hold ? carry(sL, 1) : c.s.prop ? hang(sL, 1) : reach(sL, [-(sw * 0.28), c.Y(478)], 1, down, 'fist'),
                order: 'lr',
            };
        case 'cross_arms':
            return {
                right: reach(sR, [sw * 0.62, c.Y(418)], -1, (e) => e[1] - e[0] * 0.4, 'fist'),
                left: reach(sL, [-(sw * 0.62), c.Y(430)], 1, (e) => e[1] + e[0] * 0.4, 'fist'),
                order: 'rl',
            };
        default:
            return { right: hang(sR, -1), left: leftFree(), order: 'rl' };
    }
};

const armNodes = (c: Ctx, a: Arm): TreeNode[] => {
    const s = c.s;
    const sleeveCol = s.layer && SLEEVED_LAYERS.includes(s.layer.kind) ? s.layer.color : s.top.color;
    const short = !(s.layer && SLEEVED_LAYERS.includes(s.layer.kind)) && SHORT_SLEEVES.includes(s.top.kind);
    const d = `M${pt(a.s)}L${pt(a.e)}L${pt(a.h)}`;
    const out: TreeNode[] = [];
    if (short) {
        out.push(...limb(c, d, s.skin, c.aw * 0.86));
        const m: P = [a.s[0] + (a.e[0] - a.s[0]) * 0.55, a.s[1] + (a.e[1] - a.s[1]) * 0.55];
        out.push(...limb(c, `M${pt(a.s)}L${pt(m)}`, sleeveCol, c.aw + 6 * c.Sx));
    } else {
        out.push(...limb(c, d, sleeveCol, c.aw));
        if (s.top.kind === 'sweater' || s.top.kind === 'hoodie') {
            // a ribbed cuff
            const ux = a.h[0] - a.e[0], uy = a.h[1] - a.e[1];
            const L = Math.hypot(ux, uy) || 1;
            const k: P = [a.h[0] - (ux / L) * 16 * c.S, a.h[1] - (uy / L) * 16 * c.S];
            out.push(line(c, `M${pt(k)}L${pt([a.h[0] - (ux / L) * 4, a.h[1] - (uy / L) * 4])}`, tone(sleeveCol, 0.85), c.aw - 2));
        }
    }
    // the hand, a little past the wrist
    const ux = a.h[0] - a.e[0], uy = a.h[1] - a.e[1];
    const L = Math.hypot(ux, uy) || 1;
    const hc: P = [a.h[0] + (ux / L) * c.hr * 0.55, a.h[1] + (uy / L) * c.hr * 0.55];
    if (a.hand === 'point') out.push(...limb(c, `M${pt(hc)}L${pt([hc[0] + (ux / L) * c.hr * 2.1, hc[1] + (uy / L) * c.hr * 2.1])}`, c.s.skin, c.hr * 0.62));
    if (a.hand === 'open') {
        out.push(shape(c, ell(hc[0], hc[1], c.hr * 1.05, c.hr * 1.25), c.s.skin));
        out.push(shape(c, ell(hc[0] - a.side * c.hr * 0.95, hc[1] + c.hr * 0.35, c.hr * 0.42, c.hr * 0.36), c.s.skin));
    } else out.push(shape(c, ell(hc[0], hc[1], c.hr, c.hr), c.s.skin));
    return out;
};

// props, drawn in the hand at h (the left hand, the viewer's right)
const propNodes = (c: Ctx, a: Arm): TreeNode[] => {
    const p = c.s.prop;
    if (!p) return [];
    const k = c.Sx;
    const [x, y] = a.h;
    const col = p.color;
    const dk = tone(col, 0.72);
    const lt = tone(col, 1.35);
    const S = (d: string, f = col) => shape(c, d, f);
    switch (p.kind) {
        case 'clipboard': return [S(rrect(x - 44 * k, y - 70 * k, 76 * k, 100 * k, 6)), flat(rrect(x - 36 * k, y - 58 * k, 60 * k, 82 * k, 2), '#F7F5EF'),
            S(rrect(x - 22 * k, y - 76 * k, 32 * k, 14 * k, 4), '#9AA0A8'), line(c, `M${r1(x - 28 * k)} ${r1(y - 38 * k)}h${r1(42 * k)}M${r1(x - 28 * k)} ${r1(y - 24 * k)}h${r1(36 * k)}M${r1(x - 28 * k)} ${r1(y - 10 * k)}h${r1(40 * k)}`, '#9AA0A8', 3)];
        case 'phone': return [S(rrect(x - 12 * k, y - 34 * k, 26 * k, 46 * k, 5)), flat(rrect(x - 8 * k, y - 29 * k, 18 * k, 34 * k, 2), '#8EC2E6')];
        case 'mug': return [S(`M${r1(x - 18 * k)} ${r1(y - 36 * k)}h${r1(36 * k)}l${r1(-3 * k)} ${r1(44 * k)}h${r1(-30 * k)}Z`),
            ...limb(c, `M${r1(x + 17 * k)} ${r1(y - 26 * k)}q${r1(14 * k)} ${r1(2 * k)} ${r1(10 * k)} ${r1(18 * k)}`, col, 6 * k), flat(rrect(x - 18 * k, y - 36 * k, 36 * k, 7 * k, 2), dk)];
        case 'laptop': return [S(rrect(x - 8 * k, y - 10 * k, 98 * k, 14 * k, 4)), S(rrect(x - 6 * k, y + 4 * k, 94 * k, 8 * k, 3), dk)];
        case 'briefcase': return [S(rrect(x - 52 * k, y + 14 * k, 104 * k, 74 * k, 8)), S(rrect(x - 18 * k, y + 2 * k, 36 * k, 16 * k, 6), dk), line(c, `M${r1(x - 52 * k)} ${r1(y + 40 * k)}h${r1(104 * k)}`, dk, 3)];
        case 'book': return [S(rrect(x - 38 * k, y - 56 * k, 60 * k, 82 * k, 4)), flat(rrect(x + 16 * k, y - 52 * k, 4 * k, 74 * k, 1), lt)];
        case 'tablet': return [S(rrect(x - 42 * k, y - 62 * k, 66 * k, 90 * k, 8)), flat(rrect(x - 36 * k, y - 56 * k, 54 * k, 78 * k, 3), '#8EC2E6')];
        case 'wrench': return [...limb(c, `M${r1(x)} ${r1(y + 4 * k)}L${r1(x + 4 * k)} ${r1(y + 82 * k)}`, col, 12 * k), S(`${ell(x + 4 * k, y + 92 * k, 16 * k, 14 * k)}${rrect(x - 2 * k, y + 92 * k, 12 * k, 16 * k, 2)}`, col)];
        case 'pen': return [...limb(c, `M${r1(x - 4 * k)} ${r1(y - 30 * k)}L${r1(x + 6 * k)} ${r1(y + 16 * k)}`, col, 7 * k)];
        case 'bag': return [...limb(c, `M${r1(x - 18 * k)} ${r1(y + 30 * k)}Q${r1(x)} ${r1(y - 12 * k)} ${r1(x + 18 * k)} ${r1(y + 30 * k)}`, dk, 6 * k),
            S(`M${r1(x - 40 * k)} ${r1(y + 30 * k)}h${r1(80 * k)}l${r1(8 * k)} ${r1(62 * k)}h${r1(-96 * k)}Z`)];
        case 'cane': return [...limb(c, `M${r1(x)} ${r1(y)}L${r1(x + 10 * k)} ${r1(G - 4)}`, col, 9 * k), ...limb(c, `M${r1(x)} ${r1(y)}q${r1(-6 * k)} ${r1(-20 * k)} ${r1(-24 * k)} ${r1(-8 * k)}`, col, 9 * k)];
        case 'folder': return [S(rrect(x - 44 * k, y - 52 * k, 70 * k, 74 * k, 3)), flat(rrect(x - 40 * k, y - 58 * k, 30 * k, 10 * k, 2), dk)];
        case 'flashlight': return [S(rrect(x - 8 * k, y - 40 * k, 16 * k, 56 * k, 4)), S(rrect(x - 12 * k, y - 52 * k, 24 * k, 16 * k, 4), dk), flat(ell(x, y - 54 * k, 9 * k, 3 * k), '#FFF4B8')];
        case 'umbrella': return [...limb(c, `M${r1(x)} ${r1(y)}L${r1(x + 4 * k)} ${r1(G - 12)}`, col, 12 * k), ...limb(c, `M${r1(x)} ${r1(y)}q${r1(-4 * k)} ${r1(-18 * k)} ${r1(-18 * k)} ${r1(-12 * k)}`, '#3A3C42', 6 * k)];
        case 'microphone': return [S(rrect(x - 6 * k, y - 34 * k, 12 * k, 46 * k, 4), '#3A3C42'), S(ell(x, y - 44 * k, 14 * k, 15 * k), col)];
        case 'magnifier': return [...limb(c, `M${r1(x)} ${r1(y + 6 * k)}L${r1(x - 8 * k)} ${r1(y - 34 * k)}`, '#5A3D2B', 9 * k),
            { el: 'path', a: { d: ell(x - 14 * k, y - 62 * k, 26 * k, 26 * k), fill: '#CFE6F2', stroke: col, strokeWidth: String(r1(8 * k)) } }];
        case 'camera': return [S(rrect(x - 40 * k, y - 34 * k, 76 * k, 50 * k, 7)), S(ell(x - 2 * k, y - 9 * k, 15 * k, 15 * k), '#3A3C42'), flat(ell(x - 2 * k, y - 9 * k, 7 * k, 7 * k), '#8EC2E6')];
        case 'calculator': return [S(rrect(x - 26 * k, y - 44 * k, 48 * k, 64 * k, 5)), flat(rrect(x - 20 * k, y - 38 * k, 36 * k, 14 * k, 2), '#C9E3C0')];
        default: return [];
    }
};

const bodyLayers = (c: Ctx, pose: string): Layer[] => {
    const s = c.s;
    const { sw, ww, hw, shY, waistY, hipY, kneeY, ankleY, legW, S, Sx, nw } = c;
    const n: TreeNode[] = [];
    const lay = s.layer;
    const top = s.top;
    const bottomKind = s.bottom.kind;
    const bottomCol = s.bottom.color || top.color;
    const legX = legW + 4 * Sx;

    // hoodie hood and long coats' back go first
    if (top.kind === 'hoodie' && !(lay && SLEEVED_LAYERS.includes(lay.kind))) n.push(shape(c, ell(0, shY + 4 * S, nw + 34 * Sx, 30 * S), tone(top.color, 0.82)));

    // legs: trousers / jeans to the ankle; shorts and skirts show skin below
    const legsTo = (fromY: number, col: string, w: number) => {
        for (const side of [-1, 1]) {
            const x = side * legX;
            n.push(...shaded(c, `M${r1(x - w)} ${r1(fromY)}L${r1(x - w * 0.86)} ${r1(ankleY)}L${r1(x + w * 0.86)} ${r1(ankleY)}L${r1(x + w)} ${r1(fromY)}Z`, col, x + w * 0.35));
        }
    };
    const skinLegs = (fromY: number) => legsTo(fromY, s.skin, legW * 0.74);
    if (top.kind === 'dress') skinLegs(c.hemTop - 20 * S);
    else if (bottomKind === 'skirt') skinLegs(kneeY - 30 * S);
    else if (bottomKind === 'shorts') {
        skinLegs(c.Y(690));
        legsTo(hipY - 10 * S, bottomCol, legW * 1.12);
    } else legsTo(hipY - 10 * S, bottomCol, legW);
    if (bottomKind === 'shorts') {
        // the shorts' legs end above the knee
        for (const side of [-1, 1]) {
            const x = side * legX;
            n.push(shape(c, `M${r1(x - legW * 1.14)} ${r1(hipY)}L${r1(x - legW * 1.1)} ${r1(c.Y(700))}L${r1(x + legW * 1.1)} ${r1(c.Y(700))}L${r1(x + legW * 1.14)} ${r1(hipY)}Z`, bottomCol));
        }
    }
    // jeans: a lighter seam and cuffs
    if (bottomKind === 'jeans') for (const side of [-1, 1]) n.push(line(c, `M${r1(side * legX)} ${r1(hipY + 40 * S)}L${r1(side * legX)} ${r1(ankleY - 6)}`, tone(bottomCol, 1.18), 2.5));
    // shoes, toes turned a little out
    for (const side of [-1, 1]) {
        const x = side * legX;
        const w = legW * 1.05;
        n.push(shape(c, `M${r1(x - w)} ${r1(ankleY - 4)}Q${r1(x - w)} ${r1(G - 30 * S)} ${r1(x - w + side * 6)} ${r1(G)}H${r1(x + w + side * 22 * Sx)}Q${r1(x + w + side * 30 * Sx)} ${r1(G - 14 * S)} ${r1(x + w + side * 10)} ${r1(ankleY - 2)}Z`, s.shoes));
    }
    // the hips (trousers) and the skirt
    if (top.kind !== 'dress') {
        if (bottomKind === 'skirt') n.push(...shaded(c, `M${r1(-ww)} ${r1(waistY)}L${r1(-hw * 1.32)} ${r1(kneeY)}H${r1(hw * 1.32)}L${r1(ww)} ${r1(waistY)}Z`, bottomCol, hw * 0.5));
        else n.push(...shaded(c, `M${r1(-ww)} ${r1(waistY)}L${r1(-hw)} ${r1(hipY + 34 * S)}L${r1(-legX * 0.2)} ${r1(hipY + 44 * S)}L${r1(legX * 0.2)} ${r1(hipY + 44 * S)}L${r1(hw)} ${r1(hipY + 34 * S)}L${r1(ww)} ${r1(waistY)}Z`, bottomCol, hw * 0.35));
    }
    // the neck
    n.push(shape(c, rrect(-nw, c.chinY - 24 * S, nw * 2, shY - c.chinY + 34 * S, nw * 0.6), s.skin));

    // the top
    const hem = c.hemTop;
    const hemW = top.kind === 'dress' ? hw * 1.42 : hw * 1.02;
    const torso = `M${r1(-sw + 20 * Sx)} ${r1(shY)}Q${r1(-sw)} ${r1(shY)} ${r1(-sw)} ${r1(shY + 28 * S)}L${r1(-ww)} ${r1(waistY)}L${r1(-hemW)} ${r1(hem)}H${r1(hemW)}L${r1(ww)} ${r1(waistY)}L${r1(sw)} ${r1(shY + 28 * S)}Q${r1(sw)} ${r1(shY)} ${r1(sw - 20 * Sx)} ${r1(shY)}Z`;
    n.push(...shaded(c, torso, top.color, sw * 0.3));
    const dark = tone(top.color, 0.8);
    if (top.kind === 'hoodie' || top.kind === 'sweater') n.push(flat(rrect(-hemW + 3, hem - 16 * S, hemW * 2 - 6, 14 * S, 4), dark));
    if (top.kind === 'hoodie') {
        n.push(line(c, `M${r1(-10 * Sx)} ${r1(shY + 8 * S)}v${r1(70 * S)}M${r1(10 * Sx)} ${r1(shY + 8 * S)}v${r1(64 * S)}`, mix(top.color, '#FFFFFF', 0.55), 3.5));
        n.push(shape(c, `M${r1(-ww * 0.62)} ${r1(waistY - 6 * S)}H${r1(ww * 0.62)}L${r1(ww * 0.72)} ${r1(hem - 22 * S)}H${r1(-ww * 0.72)}Z`, tone(top.color, 0.9)));
    }
    if (top.kind === 'shirt' || top.kind === 'uniform') {
        // the collar points
        const cc = top.kind === 'uniform' ? tone(top.color, 0.88) : mix(top.color, '#FFFFFF', 0.2);
        n.push(shape(c, `M${r1(-nw - 6)} ${r1(shY - 6 * S)}L${r1(-2)} ${r1(shY + 26 * S)}L${r1(-nw - 14 * Sx)} ${r1(shY + 22 * S)}Z`, cc));
        n.push(shape(c, `M${r1(nw + 6)} ${r1(shY - 6 * S)}L${r1(2)} ${r1(shY + 26 * S)}L${r1(nw + 14 * Sx)} ${r1(shY + 22 * S)}Z`, cc));
        if (!s.tie) for (let i = 0; i < 4; i++) n.push(flat(ell(0, shY + 48 * S + i * 46 * S, 3.4 * Sx, 3.4 * Sx), dark));
    }
    if (top.kind === 'uniform') {
        n.push(shape(c, rrect(-sw * 0.62, shY + 56 * S, 34 * Sx, 30 * S, 3), tone(top.color, 0.9)));
        for (const side of [-1, 1]) n.push(flat(rrect(side > 0 ? sw - 46 * Sx : -sw + 6 * Sx, shY + 2, 40 * Sx, 12 * S, 4), tone(top.color, 0.72)));
    }
    if (top.kind === 'scrubs') {
        n.push(shape(c, `M${r1(-nw - 4)} ${r1(shY - 2)}L0 ${r1(shY + 52 * S)}L${r1(nw + 4)} ${r1(shY - 2)}Z`, s.skin));
        n.push(shape(c, rrect(sw * 0.2, shY + 70 * S, 36 * Sx, 34 * S, 3), tone(top.color, 0.9)));
    }
    if (top.kind === 'tshirt' || top.kind === 'sweater' || top.kind === 'dress') n.push(line(c, `M${r1(-nw - 6)} ${r1(shY + 1)}Q0 ${r1(shY + 24 * S)} ${r1(nw + 6)} ${r1(shY + 1)}`, dark, 5));
    if (top.kind === 'dress') n.push(line(c, `M${r1(-ww)} ${r1(waistY)}H${r1(ww)}`, dark, 5));

    // the layer: jacket, coat, blazer, cardigan, lab coat (open fronts); vest; apron; overalls
    if (lay) {
        const L = lay.color;
        const ldk = tone(L, 0.8);
        if (['jacket', 'coat', 'blazer', 'cardigan', 'lab_coat', 'vest'].includes(lay.kind)) {
            const long = lay.kind === 'coat' || lay.kind === 'lab_coat';
            const lHem = long ? c.Y(lay.kind === 'coat' ? 790 : 810) : lay.kind === 'vest' ? hipY + 6 * S : hipY + 30 * S;
            const lHemW = long ? hw * 1.34 : hw * 1.08;
            const gap = lay.kind === 'blazer' ? 4 * Sx : lay.kind === 'vest' ? 10 * Sx : 15 * Sx;
            const vY = lay.kind === 'blazer' ? c.Y(452) : lay.kind === 'vest' ? c.Y(430) : shY + 30 * S;
            const inset = lay.kind === 'vest' ? 18 * Sx : 0;
            for (const side of [-1, 1]) {
                const x = (v: number) => r1(side * v);
                const d = `M${x(sw - 20 * Sx - inset)} ${r1(shY)}Q${x(sw - inset)} ${r1(shY)} ${x(sw - inset)} ${r1(shY + 28 * S)}L${x(ww + 2 - inset * 0.5)} ${r1(waistY)}L${x(lHemW)} ${r1(lHem)}H${x(gap)}V${r1(vY)}L${x(nw + 4)} ${r1(shY - 4)}Z`;
                n.push(...shaded(c, d, L, side > 0 ? sw * 0.3 : 400));
                if (lay.kind === 'blazer' || lay.kind === 'coat' || lay.kind === 'lab_coat') {
                    n.push(shape(c, `M${x(nw + 4)} ${r1(shY - 4)}L${x(gap + 2)} ${r1(vY)}L${x(nw + 30 * Sx)} ${r1(shY + 70 * S)}L${x(nw + 20 * Sx)} ${r1(shY + 10 * S)}Z`, ldk));
                }
                if (long) n.push(shape(c, rrect(side > 0 ? ww * 0.35 : -ww * 0.35 - 36 * Sx, hipY - 6 * S, 36 * Sx, 30 * S, 3), tone(L, 0.92)));
            }
            if (lay.kind === 'blazer') n.push(flat(ell(gap + 8, c.Y(486), 4 * Sx, 4 * Sx), ldk));
            if (lay.kind === 'vest' && (lum(L) > 0.6 && /E8E23A|D6E53A/i.test(L))) {
                for (const yy of [c.Y(450), c.Y(500)]) for (const side of [-1, 1]) n.push(flat(rrect(side > 0 ? gap : -ww - 4, yy, ww - gap + 4, 9 * S, 2), '#D8DADD'));
            }
        } else if (lay.kind === 'apron') {
            n.push(line(c, `M${r1(-nw - 2)} ${r1(shY - 6)}L${r1(-ww * 0.55)} ${r1(c.Y(392))}M${r1(nw + 2)} ${r1(shY - 6)}L${r1(ww * 0.55)} ${r1(c.Y(392))}`, ldk, 5));
            n.push(...shaded(c, `M${r1(-ww * 0.6)} ${r1(c.Y(392))}H${r1(ww * 0.6)}L${r1(ww * 0.7)} ${r1(waistY)}L${r1(hw * 1.05)} ${r1(c.Y(770))}H${r1(-hw * 1.05)}L${r1(-ww * 0.7)} ${r1(waistY)}Z`, L, ww * 0.25));
            n.push(line(c, `M${r1(-ww - 4)} ${r1(waistY)}H${r1(ww + 4)}`, ldk, 6));
            n.push(shape(c, rrect(-ww * 0.4, c.Y(560), ww * 0.8, 40 * S, 4), tone(L, 0.92)));
        } else if (lay.kind === 'overalls') {
            n.push(...shaded(c, `M${r1(-ww * 0.62)} ${r1(c.Y(408))}H${r1(ww * 0.62)}V${r1(hipY + 34 * S)}H${r1(-ww * 0.62)}Z`, L, ww * 0.2));
            for (const side of [-1, 1]) n.push(...limb(c, `M${r1(side * (sw - 30 * Sx))} ${r1(shY + 2)}L${r1(side * ww * 0.5)} ${r1(c.Y(412))}`, L, 12 * Sx));
            for (const side of [-1, 1]) n.push(flat(ell(side * ww * 0.45, c.Y(420), 5 * Sx, 5 * Sx), '#D9B26A'));
        }
    }
    // tie, chest accessory, scarf
    if (s.tie) {
        n.push(shape(c, `M${r1(-9 * Sx)} ${r1(shY + 6 * S)}H${r1(9 * Sx)}L${r1(6 * Sx)} ${r1(shY + 22 * S)}H${r1(-6 * Sx)}Z`, s.tie));
        n.push(shape(c, `M${r1(-6 * Sx)} ${r1(shY + 22 * S)}H${r1(6 * Sx)}L${r1(13 * Sx)} ${r1(c.Y(468))}L0 ${r1(c.Y(482))}L${r1(-13 * Sx)} ${r1(c.Y(468))}Z`, s.tie));
    }
    if (s.chest === 'badge') n.push(shape(c, rrect(sw * 0.36, c.Y(372), 30 * Sx, 18 * S, 3), '#F7F5EF'), flat(rrect(sw * 0.36 + 4, c.Y(372) + 4, 22 * Sx, 4 * S, 1), '#3C6BB0'));
    if (s.chest === 'lanyard') {
        n.push(line(c, `M${r1(-nw - 4)} ${r1(shY - 2)}L0 ${r1(c.Y(420))}L${r1(nw + 4)} ${r1(shY - 2)}`, '#3C6BB0', 4));
        n.push(shape(c, rrect(-15 * Sx, c.Y(420), 30 * Sx, 40 * S, 3), '#F7F5EF'), flat(rrect(-10 * Sx, c.Y(420) + 6, 20 * Sx, 12 * S, 2), '#8EC2E6'));
    }
    if (s.chest === 'stethoscope') {
        n.push(line(c, `M${r1(-nw - 6)} ${r1(shY - 4)}Q${r1(-nw - 18)} ${r1(c.Y(390))} ${r1(-8)} ${r1(c.Y(420))}M${r1(nw + 6)} ${r1(shY - 4)}Q${r1(nw + 18)} ${r1(c.Y(390))} ${r1(8)} ${r1(c.Y(420))}`, '#3A3C42', 5));
        n.push(shape(c, ell(0, c.Y(436), 12 * Sx, 12 * Sx), '#BFC2C7'));
    }
    if (s.scarf) {
        n.push(shape(c, rrect(-nw - 18 * Sx, shY - 16 * S, (nw + 18 * Sx) * 2, 30 * S, 12), s.scarf));
        n.push(shape(c, rrect(6 * Sx, shY + 6 * S, 26 * Sx, 120 * S, 8), tone(s.scarf, 0.9)));
    }

    // arms, hands and the prop
    const arms = armsFor(c, pose);
    const first = arms.order === 'rl' ? arms.right : arms.left;
    const second = arms.order === 'rl' ? arms.left : arms.right;
    const propArm = arms.left;
    const hangs = !!s.prop && HANG_PROPS.includes(s.prop.kind);
    for (const a of [first, second]) {
        if (a === propArm && s.prop && hangs) n.push(...propNodes(c, a));
        n.push(...armNodes(c, a));
        if (a === propArm && s.prop && !hangs) n.push(...propNodes(c, a));
    }
    return [{ el: 'g', a: {}, c: n }];
};

// ---------------------------------------------------------------- the head (and hair), the face, glasses and hats

const hairBack = (c: Ctx): Layer[] => {
    const { rx, ry, cy, S, Sx } = c;
    const h = c.s.hair;
    const col = tone(h.color, 0.88);
    const n: TreeNode[] = [];
    if (h.style === 'long') n.push(shape(c, `M${r1(-rx - 16)} ${r1(cy - ry * 0.2)}Q${r1(-rx - 26)} ${r1(c.shY + 90 * S)} ${r1(-rx - 8)} ${r1(c.shY + 120 * S)}H${r1(rx + 8)}Q${r1(rx + 26)} ${r1(c.shY + 90 * S)} ${r1(rx + 16)} ${r1(cy - ry * 0.2)}Z`, col));
    if (h.style === 'bob') n.push(shape(c, rrect(-rx - 14, cy - ry * 0.6, (rx + 14) * 2, ry * 1.42, rx * 0.5), col));
    if (h.style === 'afro') n.push(shape(c, ell(0, cy - ry * 0.22, rx * 1.58, ry * 1.38), h.color));
    if (h.style === 'bun') n.push(shape(c, ell(0, cy - ry * 1.12, ry * 0.4, ry * 0.36), h.color));
    if (h.style === 'ponytail') n.push(shape(c, `M${r1(rx * 0.5)} ${r1(cy - ry * 0.75)}Q${r1(rx + 46 * Sx)} ${r1(cy - ry * 0.5)} ${r1(rx + 22 * Sx)} ${r1(cy + ry * 1.25)}Q${r1(rx + 8)} ${r1(cy + ry * 0.4)} ${r1(rx * 0.7)} ${r1(cy - ry * 0.25)}Z`, col));
    if (c.s.headwear && c.s.headwear.kind === 'headscarf') {
        n.push(shape(c, `M${r1(-rx - 10)} ${r1(cy + ry * 0.4)}Q${r1(-rx - 30)} ${r1(c.shY + 60 * S)} ${r1(-rx - 6)} ${r1(c.shY + 70 * S)}H${r1(rx + 6)}Q${r1(rx + 30)} ${r1(c.shY + 60 * S)} ${r1(rx + 10)} ${r1(cy + ry * 0.4)}Z`, tone(c.s.headwear.color, 0.9)));
    }
    return n.length ? [{ el: 'g', a: {}, c: n }] : [];
};

const headLayers = (c: Ctx): Layer[] => {
    const s = c.s;
    const { rx, ry, cy, H } = c;
    const n: TreeNode[] = [];
    const hc = s.hair.color;
    // ears, then the head
    for (const side of [-1, 1]) n.push(shape(c, ell(side * rx * 0.98, cy + ry * 0.08, rx * 0.17, ry * 0.2), s.skin));
    n.push(...shaded(c, ell(0, cy, rx, ry), s.skin, rx * 0.45));
    // cheeks
    if (!c.shade) for (const side of [-1, 1]) n.push(flat(ell(side * rx * 0.5, cy + ry * 0.34, rx * 0.16, ry * 0.09), mix(s.skin, '#E8806F', 0.35)));
    // older faces: a line at each eye's outer corner
    if (s.age === 'elder' || s.age === 'older') for (const side of [-1, 1]) n.push(line(c, `M${r1(side * rx * 0.58)} ${r1(cy + ry * 0.1)}l${r1(side * rx * 0.1)} ${r1(ry * 0.05)}`, tone(s.skin, 0.72), 2.5));
    // facial hair (the mouth is drawn on top by the face)
    const my = cy + ry * 0.52;
    if (s.facial_hair === 'beard') n.push(shape(c, `M${r1(-rx + 3)} ${r1(cy + ry * 0.22)}Q${r1(-rx + 2)} ${r1(cy + ry * 1.16)} 0 ${r1(cy + ry * 1.14)}Q${r1(rx - 2)} ${r1(cy + ry * 1.16)} ${r1(rx - 3)} ${r1(cy + ry * 0.22)}Q${r1(rx * 0.62)} ${r1(cy + ry * 0.56)} 0 ${r1(cy + ry * 0.42)}Q${r1(-rx * 0.62)} ${r1(cy + ry * 0.56)} ${r1(-rx + 3)} ${r1(cy + ry * 0.22)}Z${ell(0, my + 2, rx * 0.3, ry * 0.12)}`, hc, { fillRule: 'evenodd' }));
    if (s.facial_hair === 'stubble') n.push(flat(`M${r1(-rx + 4)} ${r1(cy + ry * 0.2)}Q${r1(-rx)} ${r1(cy + ry * 1.0)} 0 ${r1(cy + ry * 0.99)}Q${r1(rx)} ${r1(cy + ry * 1.0)} ${r1(rx - 4)} ${r1(cy + ry * 0.2)}Q0 ${r1(cy + ry * 0.62)} ${r1(-rx + 4)} ${r1(cy + ry * 0.2)}Z`, mix(s.skin, hc, 0.28)));
    if (s.facial_hair === 'beard' || s.facial_hair === 'mustache') n.push(shape(c, lens([-rx * 0.36, my - ry * 0.06], [rx * 0.36, my - ry * 0.06], -ry * 0.1, ry * 0.07), hc));
    // the hair in front
    const st = s.hair.style;
    const cap = (dy: number, grow: number) => `M${r1(-rx - grow)} ${r1(cy + dy)}A${r1(rx + grow)} ${r1(ry + grow + 2)} 0 0 1 ${r1(rx + grow)} ${r1(cy + dy)}`;
    if (st === 'short' || st === 'curly') {
        const sideways = c.s.seed % 2 ? 1 : -1;
        n.push(shape(c, `${cap(-ry * 0.02, 4)}L${r1(rx - 5)} ${r1(cy - ry * 0.18)}Q${r1(sideways * rx * 0.25)} ${r1(cy - ry * 0.74)} ${r1(-rx * 0.62)} ${r1(cy - ry * 0.48)}Q${r1(-rx + 2)} ${r1(cy - ry * 0.38)} ${r1(-rx + 5)} ${r1(cy + ry * 0.02)}Z`, hc));
        if (st === 'curly') for (let i = 0; i < 9; i++) {
            const a = Math.PI * (1.05 + (i / 8) * 0.9);
            n.push(shape(c, ell(Math.cos(a) * (rx + 4), cy - ry * 0.05 + Math.sin(a) * (ry + 6), rx * 0.24, ry * 0.21), hc));
        }
    } else if (st === 'buzz') {
        n.push(flat(`${cap(-ry * 0.22, 1)}Q0 ${r1(cy - ry * 0.78)} ${r1(-rx - 1)} ${r1(cy - ry * 0.22)}Z`, mix(hc, s.skin, 0.35)));
    } else if (st === 'bald') {
        if (s.age === 'elder' || s.age === 'older') for (const side of [-1, 1]) n.push(shape(c, ell(side * rx * 0.94, cy - ry * 0.12, rx * 0.16, ry * 0.26), hc));
    } else if (st === 'afro') {
        n.push(shape(c, `${cap(-ry * 0.1, 6)}Q0 ${r1(cy - ry * 0.7)} ${r1(-rx - 6)} ${r1(cy - ry * 0.1)}Z`, hc));
    } else if (st === 'bob') {
        n.push(shape(c, `M${r1(-rx - 9)} ${r1(cy + ry * 0.72)}L${r1(-rx - 9)} ${r1(cy)}A${r1(rx + 9)} ${r1(ry + 9)} 0 0 1 ${r1(rx + 9)} ${r1(cy)}L${r1(rx + 9)} ${r1(cy + ry * 0.72)}L${r1(rx - 11)} ${r1(cy + ry * 0.72)}L${r1(rx - 13)} ${r1(cy - ry * 0.34)}L${r1(-rx + 13)} ${r1(cy - ry * 0.34)}L${r1(-rx + 11)} ${r1(cy + ry * 0.72)}Z`, hc));
    } else if (st === 'long') {
        n.push(shape(c, `M${r1(-rx - 10)} ${r1(cy + ry * 1.28)}L${r1(-rx - 10)} ${r1(cy)}A${r1(rx + 10)} ${r1(ry + 9)} 0 0 1 ${r1(rx + 10)} ${r1(cy)}L${r1(rx + 10)} ${r1(cy + ry * 1.28)}L${r1(rx - 9)} ${r1(cy + ry * 1.28)}L${r1(rx - 11)} ${r1(cy - ry * 0.12)}Q${r1(rx * 0.35)} ${r1(cy - ry * 0.72)} 0 ${r1(cy - ry * 0.76)}Q${r1(-rx * 0.35)} ${r1(cy - ry * 0.72)} ${r1(-rx + 11)} ${r1(cy - ry * 0.12)}L${r1(-rx + 9)} ${r1(cy + ry * 1.28)}Z`, hc));
    } else if (st === 'ponytail' || st === 'bun' || st === 'braids') {
        n.push(shape(c, `${cap(-ry * 0.05, 4)}L${r1(rx - 4)} ${r1(cy - ry * 0.2)}Q${r1(rx * 0.3)} ${r1(cy - ry * 0.72)} 0 ${r1(cy - ry * 0.7)}Q${r1(-rx * 0.3)} ${r1(cy - ry * 0.72)} ${r1(-rx + 4)} ${r1(cy - ry * 0.2)}Z`, hc));
        if (st === 'braids') for (const side of [-1, 1]) for (let i = 0; i < 6; i++) {
            n.push(shape(c, ell(side * (rx - 4), cy + ry * 0.2 + i * ry * 0.3 * H, rx * 0.17, ry * 0.18), i % 2 ? tone(hc, 0.9) : hc));
        }
    }
    return [{ el: 'g', a: {}, c: n }];
};

const extrasLayers = (c: Ctx): Layer[] => {
    const s = c.s;
    const { rx, ry, cy, Sx } = c;
    const n: TreeNode[] = [];
    if (s.glasses) {
        const ey = cy + ry * 0.05, ex = rx * 0.36, w = rx * 0.27, h = ry * 0.19;
        for (const side of [-1, 1]) n.push({ el: 'path', a: { d: rrect(side * ex - w, ey - h, w * 2, h * 2, 6), fill: '#FFFFFF', fillOpacity: '0.18', stroke: c.ink, strokeWidth: String(r1(4 * Sx)) } });
        n.push(line(c, `M${r1(-ex + w)} ${r1(ey - 2)}Q0 ${r1(ey - 8)} ${r1(ex - w)} ${r1(ey - 2)}`, c.ink, 3.5 * Sx));
    }
    const hw = s.headwear;
    if (hw) {
        const col = hw.color, dk = tone(col, 0.78);
        if (hw.kind === 'cap') {
            n.push(shape(c, `M${r1(-rx - 4)} ${r1(cy - ry * 0.3)}A${r1(rx + 4)} ${r1(ry * 0.86)} 0 0 1 ${r1(rx + 4)} ${r1(cy - ry * 0.3)}Z`, col));
            n.push(shape(c, `M${r1(-rx * 0.85)} ${r1(cy - ry * 0.34)}Q0 ${r1(cy - ry * 0.12)} ${r1(rx * 0.85)} ${r1(cy - ry * 0.34)}Q${r1(rx * 0.5)} ${r1(cy - ry * 0.02)} 0 ${r1(cy - ry * 0.0)}Q${r1(-rx * 0.5)} ${r1(cy - ry * 0.02)} ${r1(-rx * 0.85)} ${r1(cy - ry * 0.34)}Z`, dk));
        } else if (hw.kind === 'beanie') {
            n.push(shape(c, `M${r1(-rx - 4)} ${r1(cy - ry * 0.22)}A${r1(rx + 4)} ${r1(ry + 8)} 0 0 1 ${r1(rx + 4)} ${r1(cy - ry * 0.22)}Z`, col));
            n.push(shape(c, rrect(-rx - 6, cy - ry * 0.4, (rx + 6) * 2, ry * 0.26, 8), dk));
            n.push(shape(c, ell(0, cy - ry * 1.18, rx * 0.2, rx * 0.2), tone(col, 1.3)));
        } else if (hw.kind === 'hat') {
            n.push(shape(c, `M${r1(-rx * 0.78)} ${r1(cy - ry * 0.52)}L${r1(-rx * 0.66)} ${r1(cy - ry * 1.42)}Q0 ${r1(cy - ry * 1.62)} ${r1(rx * 0.66)} ${r1(cy - ry * 1.42)}L${r1(rx * 0.78)} ${r1(cy - ry * 0.52)}Z`, col));
            n.push(flat(rrect(-rx * 0.76, cy - ry * 0.74, rx * 1.52, ry * 0.16, 2), dk));
            n.push(shape(c, ell(0, cy - ry * 0.52, rx * 1.55, ry * 0.13), col));
        } else if (hw.kind === 'hard_hat') {
            n.push(shape(c, `M${r1(-rx - 6)} ${r1(cy - ry * 0.32)}A${r1(rx + 6)} ${r1(ry * 0.98)} 0 0 1 ${r1(rx + 6)} ${r1(cy - ry * 0.32)}Z`, col));
            n.push(shape(c, rrect(-rx - 16, cy - ry * 0.4, (rx + 16) * 2, ry * 0.15, 6), dk));
            n.push(line(c, `M0 ${r1(cy - ry * 1.24)}V${r1(cy - ry * 0.42)}`, dk, 8 * Sx));
        } else if (hw.kind === 'headscarf') {
            n.push(shape(c, `M${r1(-rx - 9)} ${r1(cy + ry * 0.9)}L${r1(-rx - 9)} ${r1(cy)}A${r1(rx + 9)} ${r1(ry + 10)} 0 0 1 ${r1(rx + 9)} ${r1(cy)}L${r1(rx + 9)} ${r1(cy + ry * 0.9)}Q0 ${r1(cy + ry * 1.32)} ${r1(-rx - 9)} ${r1(cy + ry * 0.9)}Z${ell(0, cy + ry * 0.16, rx * 0.8, ry * 0.86)}`, col, { fillRule: 'evenodd' }));
        }
    }
    return n.length ? [{ el: 'g', a: {}, c: n }] : [];
};

// the face: one ink colour; brows, eyes, nose and mouth as filled shapes (rig-core joins them into one path)
const faceParts = (c: Ctx): Record<string, RigPart> => {
    const { rx, ry, cy } = c;
    const big = c.s.age === 'child' ? 1.2 : 1;
    const ey = cy + ry * 0.05, ex = rx * 0.36;
    const eye = (sx: number) => ell(sx * ex, ey, 5.6 * big * c.H, 7.4 * big * c.H);
    const eyes = `${eye(-1)}${eye(1)}`;
    const closed = [-1, 1].map((sx) => lens([sx * ex - 8, ey], [sx * ex + 8, ey], 3.2, 2.6)).join('');
    const by = ey - ry * 0.27;
    const browsOf = (lift: number, inner: number) => [-1, 1].map((sx) => {
        // inner end raised by `inner` (worried), the whole brow raised by `lift`
        const a: P = [sx * ex - sx * 13 * c.H, by + lift];
        const b: P = [sx * ex + sx * 13 * c.H, by + lift];
        a[1] -= inner;              // a is the inner end (nearer the nose)
        return lens(a, b, -3, 3.4);
    }).join('');
    const ny = cy + ry * 0.29;
    const nose = lens([-6 * c.H, ny], [6 * c.H, ny], 3.6, 2.8);
    const my = cy + ry * 0.53;
    const w = rx * 0.3;
    const mouths: Record<string, string> = {
        calm: lens([-w, my], [w, my], w * 0.28, w * 0.16),
        happy: lens([-w * 1.12, my - 2], [w * 1.12, my - 2], w * 0.55, w * 0.38),
        serious: rrect(-w * 0.75, my, w * 1.5, 4.5, 2),
        worried: lens([-w * 0.8, my + 4], [w * 0.8, my + 4], -w * 0.22, -w * 0.12),
        surprised: ell(0, my + 2, w * 0.34, w * 0.44),
        explaining: ell(0, my + 3, w * 0.5, w * 0.32),
        say_a: ell(0, my + 3, w * 0.52, w * 0.48),
        say_e: ell(0, my + 2, w * 0.78, w * 0.26),
        say_o: ell(0, my + 3, w * 0.32, w * 0.4),
    };
    const browFor: Record<string, string> = {
        calm: browsOf(0, 0), happy: browsOf(-3, 0), serious: browsOf(5, -5), worried: browsOf(0, 7),
        surprised: browsOf(-10, 0), explaining: browsOf(-2, 0),
        say_a: browsOf(0, 0), say_e: browsOf(0, 0), say_o: browsOf(0, 0), eyes_closed: browsOf(0, 0),
    };
    const part = (id: string, mouth: string, e = eyes, blinkOk = true): RigPart => ({
        name: id, file: '', canvas: [VIEW[2], VIEW[3]], fill: c.ink, brows: browFor[id] || browsOf(0, 0), eyes: e, nose, mouth, blink_ok: blinkOk,
    });
    const out: Record<string, RigPart> = {};
    for (const [id, m] of Object.entries(mouths)) out[id] = part(id, m, id === 'surprised' ? `${ell(-ex, ey, 6.6 * big * c.H, 8.6 * big * c.H)}${ell(ex, ey, 6.6 * big * c.H, 8.6 * big * c.H)}` : eyes);
    out.eyes_closed = part('eyes_closed', mouths.calm, closed, false);
    return out;
};

// ---------------------------------------------------------------- the manifest

const cache = new Map<string, RigManifest>();

/** Problems with a spec (what tools/look_figures.py check_figure checks, the parts a drawing needs). */
export const figureProblems = (s: FigureSpec): string[] => {
    const p: string[] = [];
    if (!s || typeof s !== 'object') return ['a figure spec must be an object'];
    if (s.schema !== FIGURE_SCHEMA) p.push(`schema must be ${FIGURE_SCHEMA}`);
    if (typeof s.key !== 'string' || !/^[a-z0-9_]{1,40}$/.test(s.key)) p.push('key: a Guide cast key (a-z 0-9 _)');
    for (const [k, v] of [['skin', s.skin], ['hair.color', s.hair && s.hair.color], ['top.color', s.top && s.top.color], ['shoes', s.shoes]] as const) {
        if (!hexOk(v)) p.push(`${k}: #RRGGBB`);
    }
    if (s.bottom && s.bottom.kind !== 'none' && !hexOk(s.bottom.color)) p.push('bottom.color: #RRGGBB');
    if (s.prop && !hexOk(s.prop.color)) p.push('prop.color: #RRGGBB');
    return p;
};

/** The poses this figure may take (every pose but cross_arms while it holds a prop). */
export const figurePoses = (s: FigureSpec): string[] => FIGURE_POSES.filter((p) => !(p === 'cross_arms' && s.prop));

/** A one-character parts library for rig-core, made from the spec (cached: the same spec, the same object). */
export const figureManifest = (s: FigureSpec): RigManifest => {
    const id = JSON.stringify(s);
    const hit = cache.get(id);
    if (hit) return hit;
    const problems = figureProblems(s);
    if (problems.length) throw new FigureError(`figure ${s && s.key}: ${problems.join('; ')} (python3 tools/look_figures.py figures … writes good specs)`);
    clipN = 0;
    const c = ctxOf(s);
    const fam = 'standing';
    const canvas: [number, number] = [VIEW[2], VIEW[3]];
    const poses = figurePoses(s);
    const body: Record<string, RigPart> = {};
    for (const pose of poses) body[pose] = { name: pose, file: '', canvas, family: fam, outfit: 'look', drop: 0, layers: bodyLayers(c, pose) };
    const one = (name: string, layers: Layer[]): RigPart => ({ name, file: '', canvas, layers });
    const back = hairBack(c);
    const extras = extrasLayers(c);
    const neck: [number, number] = [0, c.chinY];
    const types: RigType[] = [
        { id: 'hair_back', label: 'Hair (back)', root: false, optional: true, poseable: false, tilt_by: 'head', offset: { [fam]: [0, 0] } },
        { id: 'body', label: 'Pose and outfit', root: true, optional: false, poseable: true, offset: { [fam]: [0, 0] } },
        { id: 'head', label: 'Head and hair', root: false, optional: false, poseable: false, tilt: { pivot: neck }, tilt_by: 'head', offset: { [fam]: [0, 0] } },
        { id: 'face', label: 'Face', root: false, optional: false, poseable: false, tilt_by: 'head', offset: { [fam]: [0, 0] } },
        { id: 'extras', label: 'Glasses and hat', root: false, optional: true, poseable: false, tilt_by: 'head', offset: { [fam]: [0, 0] } },
    ];
    const actions: Record<string, RigAction> = { jump: { label: 'Jump', hop: true } };
    const label: Record<string, string> = { explain: 'Explain', point: 'Point', wave: 'Wave', think: 'Think', cross_arms: 'Cross arms' };
    for (const p of poses) if (p !== 'stand') actions[p] = { label: label[p], poses: { body: [p] } };
    const parts = {
        hair_back: { none: one('none', []), ...(back.length ? { hair: one('hair', back) } : {}) },
        body,
        head: { head: one('head', headLayers(c)) },
        face: faceParts(c),
        extras: { none: one('none', []), ...(extras.length ? { own: one('own', extras) } : {}) },
    };
    const defaults = { hair_back: back.length ? 'hair' : 'none', body: 'stand', head: 'head', face: 'calm', extras: extras.length ? 'own' : 'none' };
    const m: RigManifest = {
        version: 2, library: `figure-${s.key.replace(/_/g, '-')}`, name: `${s.name} (drawn from the Look)`,
        credit: '', kind: 'parts',
        license: { name: 'Drawn in code by the worker', url: '', commercial_use: true, attribution_required: false },
        parser: 'tree', views: ['front'], facing: 'front', canvas,
        families: { [fam]: { label: 'Standing', canvas, anchors: { hip: [0, c.hipY], neck }, lean: 0.4, ground: G, view: VIEW } },
        mix_families: false, types, draw_order: ['hair_back', 'body', 'head', 'face', 'extras'],
        sway: { pivot: 'hip', cut: false, upper: ['hair_back', 'head', 'face', 'extras'] },
        tint: null,
        face: {
            type: 'face',
            expressions: { neutral: 'calm', calm: 'calm', happy: 'happy', serious: 'serious', worried: 'worried', surprised: 'surprised', explaining: 'explaining' },
            blink: { face: 'eyes_closed', skip: ['eyes_closed'] },
            talk: { groups: { default: ['say_a', 'say_e', 'say_o', 'own'] } },
        },
        actions, defaults, silhouette: { ...defaults },
        parts,
    };
    cache.set(id, m);
    return m;
};

/** The parts a figure stands in (its manifest's defaults; `pose` changes only the body). */
export const figureParts = (s: FigureSpec, pose: string = 'stand'): Record<string, string> => {
    const m = figureManifest(s);
    if (!m.parts.body[pose]) throw new FigureError(`figure ${s.key}: no pose "${pose}" (its poses: ${figurePoses(s).join(', ')})`);
    return { ...m.defaults, body: pose };
};

/** The figure's view box [x, y, w, h] (every figure: the same box, the feet on y = 1000). */
export const FIGURE_VIEW = VIEW;

/**
 * Where the head is, as fractions of the rendered figure (0-1 of its width and height) and its
 * radius as a fraction of the height — to frame a close-up on the face.
 */
export const figureHead = (s: FigureSpec): { x: number; y: number; r: number } => {
    const c = ctxOf(s);
    return { x: (0 - VIEW[0]) / VIEW[2], y: (c.cy - VIEW[1]) / VIEW[3], r: c.ry / VIEW[3] };
};

/** The skin / hair / clothes colours, lightest first (for checks and contact sheets). */
export const figureColours = (s: FigureSpec): string[] =>
    [s.skin, s.hair.color, s.top.color, s.layer && s.layer.color, s.bottom.color, s.shoes].filter(hexOk).sort((a, b) => lum(b) - lum(a));
