// Look: 3D (Snowy Studio): the maths behind the three.js kit. Pure functions, no React, no three (tested by
// math3_test.ts with Deno). 1 unit = 1 metre, y is up, a thing faces +z, frames are the scene's own frames.

export type V3 = [number, number, number];
/** One camera key: where it is (`pos`) and what it looks at (`look`) at frame `f`. */
export type CamKey = { f: number; pos: V3; look: V3; fov?: number; roll?: number };
export type Cam = { pos: V3; look: V3; fov: number; roll: number };
/** The lens of one shot. `focus` = what is sharp: a place ([x, y, z], follow a moving thing with it) or a distance in metres
 * (default: where the camera looks). `blur` = how strong (a share of the picture's height, default 0.012; about 0.006 to 0.02).
 * `sharp` = how deep the sharp zone is (default 0.1 = a tenth of the distance to each side). `glow` = how much bright things glow (0..1, default 0.2). */
export type Lens3 = { focus?: V3 | number; blur?: number; sharp?: number; glow?: number };
/** How far in front of the camera the focus lies, along the way it looks. */
export const focusOf = (lens: Lens3, cam: Cam): number => {
    if (typeof lens.focus === 'number') return Math.max(0.05, lens.focus);
    const at = lens.focus ?? cam.look, way = cam.look.map((v, i) => v - cam.pos[i]), long = Math.hypot(...way) || 1;
    return Math.max(0.05, way.reduce((s, v, i) => s + (v / long) * (at[i] - cam.pos[i]), 0));
};

export const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v));
export const mix = (a: number, b: number, t: number) => a + (b - a) * t;
export const mix3 = (a: V3, b: V3, t: number): V3 => [mix(a[0], b[0], t), mix(a[1], b[1], t), mix(a[2], b[2], t)];
export const smooth = (t: number) => { const x = clamp(t); return x * x * (3 - 2 * x); };
/** 0 → 1 between two frames, eased. */
export const during = (f: number, from: number, to: number) => smooth((f - from) / Math.max(1e-6, to - from));

/** A steady random number for a seed (never Math.random: every frame is drawn by a different browser tab). */
export function rnd(seed: number): number {
    let t = (Math.imul(Math.floor(seed) ^ 0x9e3779b9, 0x85ebca6b) + 0x6d2b79f5) | 0;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

/** Smooth value noise, about -1..1. */
export function noise2(x: number, y: number, seed = 0): number {
    const xi = Math.floor(x), yi = Math.floor(y), u = smooth(x - xi), v = smooth(y - yi);
    const h = (a: number, b: number) => rnd(a * 73856093 + b * 19349663 + seed * 83492791) * 2 - 1;
    return mix(mix(h(xi, yi), h(xi + 1, yi), u), mix(h(xi, yi + 1), h(xi + 1, yi + 1), u), v);
}
export function fbm(x: number, y: number, seed = 0, octaves = 5): number {
    let s = 0, a = 0.5, k = 1;
    for (let i = 0; i < octaves; i++) { s += a * noise2(x * k, y * k, seed + i * 17); a *= 0.5; k *= 2.03; }
    return s;
}
/** Mountain ridges, 0..1. */
export function ridge(x: number, y: number, seed = 0, octaves = 6): number {
    let s = 0, a = 0.5, k = 1, w = 1;
    for (let i = 0; i < octaves; i++) {
        const n = (1 - Math.abs(noise2(x * k, y * k, seed + i * 31))) ** 2 * w;
        s += n * a; w = clamp(n * 1.8); a *= 0.5; k *= 2.07;
    }
    return s;
}

/** Keys → the camera at frame f: one flowing move through every key (no stop at a key), eased at both ends. */
export function camAtKeys(keys: CamKey[], f: number): Cam {
    if (!keys.length) throw new Error('Space3D: the camera needs at least one key');
    const k = [...keys].sort((a, b) => a.f - b.f);
    const val = (i: number) => [...k[i].pos, ...k[i].look, k[i].fov ?? 40, k[i].roll ?? 0];
    const out = (v: number[]): Cam => ({ pos: [v[0], v[1], v[2]], look: [v[3], v[4], v[5]], fov: v[6], roll: v[7] });
    if (f <= k[0].f) return out(val(0));
    const n = k.length - 1;
    if (f >= k[n].f) return out(val(n));
    let i = 0;
    while (f > k[i + 1].f) i++;
    const h = k[i + 1].f - k[i].f, t = (f - k[i].f) / h;
    const a = val(i), b = val(i + 1);
    const slope = (j: number, c: number) => {       // the speed through a key; 0 at the first and last, never an overshoot
        if (j === 0 || j === n) return 0;
        const l = (val(j)[c] - val(j - 1)[c]) / (k[j].f - k[j - 1].f), r = (val(j + 1)[c] - val(j)[c]) / (k[j + 1].f - k[j].f);
        return l * r <= 0 ? 0 : (2 * l * r) / (l + r);
    };
    const t2 = t * t, t3 = t2 * t;
    return out(a.map((_, c) => (2 * t3 - 3 * t2 + 1) * a[c] + (t3 - 2 * t2 + t) * h * slope(i, c) + (-2 * t3 + 3 * t2) * b[c] + (t3 - t2) * h * slope(i + 1, c)));
}

/** The named moves of the 2.5D camera, made in real 3D round a subject. */
export type Move3 = {
    type: 'still' | 'dolly_in' | 'dolly_out' | 'truck_left' | 'truck_right' | 'crane_up' | 'crane_down' | 'orbit_left' | 'orbit_right' | 'dolly_zoom';
    target?: V3; distance?: number; height?: number; angle?: number; amount?: number; fov?: number;
};
export const MOVES3 = ['still', 'dolly_in', 'dolly_out', 'truck_left', 'truck_right', 'crane_up', 'crane_down', 'orbit_left', 'orbit_right', 'dolly_zoom'] as const;
/** t 0..1 over the scene. `angle` in degrees round the subject (0 = in front of it), `amount` 0..1 = how big the move is. */
export function camOfMove(m: Move3, t: number): Cam {
    const { type, target = [0, 1, 0], distance = 12, height = 2, angle = 25, amount = 0.4, fov = 40 } = m;
    const e = smooth(t), s = e - 0.5;
    let d = distance, a = (angle * Math.PI) / 180, h = height, f = fov, side = 0;
    if (type === 'dolly_in') d *= 1 - amount * e;
    if (type === 'dolly_out') d *= 1 - amount * (1 - e);
    if (type === 'truck_left') side = -s * amount * distance;
    if (type === 'truck_right') side = s * amount * distance;
    if (type === 'crane_up') h += amount * distance * e;
    if (type === 'crane_down') h += amount * distance * (1 - e);
    if (type === 'orbit_left') a -= s * amount * Math.PI;
    if (type === 'orbit_right') a += s * amount * Math.PI;
    if (type === 'dolly_zoom') {
        d *= 1 - 0.6 * amount * e;
        f = (2 * Math.atan((Math.tan((fov * Math.PI) / 360) * distance) / d) * 180) / Math.PI;    // the subject keeps its size
    }
    const rx = Math.cos(a), rz = -Math.sin(a);       // the camera's right hand
    return {
        pos: [target[0] + Math.sin(a) * d + rx * side, target[1] + h, target[2] + Math.cos(a) * d + rz * side],
        look: [target[0] + rx * side, target[1], target[2] + rz * side], fov: f, roll: 0,
    };
}

/** A slow hand drift; strength 0..1. The shift is a share of the distance to the subject. */
export function handheld3(c: Cam, f: number, fps: number, strength: number, seed = 3): Cam {
    if (!strength) return c;
    const t = f / fps, d = Math.hypot(c.pos[0] - c.look[0], c.pos[1] - c.look[1], c.pos[2] - c.look[2]);
    const n = (i: number, sp: number) => (noise2(t * sp, i * 9.7, seed) + 0.4 * noise2(t * sp * 2.6, i * 5.1, seed + 1)) * strength;
    return {
        ...c, roll: c.roll + n(1, 0.5) * 0.9,
        look: [c.look[0] + n(2, 0.6) * d * 0.018, c.look[1] + n(3, 0.7) * d * 0.014, c.look[2] + n(4, 0.6) * d * 0.018],
        pos: [c.pos[0] + n(5, 0.35) * d * 0.012, c.pos[1] + n(6, 0.4) * d * 0.01, c.pos[2] + n(7, 0.35) * d * 0.012],
    };
}

// ── walking: the legs are driven by the distance walked, so a planted foot stays planted ──
export type Gait = 'walk' | 'run';
/** How THIS person walks, each 1 = ordinary: a tired shuffle is { stride: 0.7, knee: 0.6, arms: 0.4, lean: 3 }. */
export type Walk = { stride?: number; knee?: number; arms?: number; lean?: number; twist?: number };
export const strideOf = (gait: Gait, height: number, w: Walk = {}) => height * (gait === 'run' ? 1.35 : 0.78) * (w.stride ?? 1);   // metres per full step cycle ÷ 2
/** Joint angles in degrees after `dist` metres. A leg swings forward for a positive angle. */
export function gaitPose(gait: Gait, dist: number, height: number, w: Walk = {}) {
    const ph = (dist / (2 * strideOf(gait, height, w))) * Math.PI * 2, run = gait === 'run', s = w.stride ?? 1, a = w.arms ?? 1;
    const hip = (run ? 42 : 25) * s, knee = (run ? 85 : 48) * (w.knee ?? 1), arm = (run ? 45 : 24) * a, elbow = run ? 85 : 16;
    const leg = (p: number) => ({ hip: hip * Math.sin(p), knee: 6 + knee * Math.max(0, Math.cos(p)) ** 1.4 });
    return {
        legL: leg(ph), legR: leg(ph + Math.PI),
        armL: { shoulder: -arm * Math.sin(ph), elbow }, armR: { shoulder: arm * Math.sin(ph), elbow },
        lean: (run ? 11 : 2.5) + (w.lean ?? 0), twist: 5 * (w.twist ?? 1) * Math.sin(ph),
    };
}
/** How far the feet reach below the hips (thigh and shin lengths), so the body sits on its lower foot. */
export const legDrop = (l: { hip: number; knee: number }, thigh: number, shin: number) =>
    thigh * Math.cos((l.hip * Math.PI) / 180) + shin * Math.cos(((l.hip - l.knee) * Math.PI) / 180);

/** A point on a path of places (metres along it), and the way it faces (y turn, radians). */
export function alongPath(path: V3[], dist: number): { at: V3; turn: number; length: number } {
    const seg = path.slice(1).map((p: V3, i: number) => Math.hypot(p[0] - path[i][0], p[1] - path[i][1], p[2] - path[i][2]));
    const length = seg.reduce((a, b) => a + b, 0);
    let d = clamp(dist, 0, length), i = 0;
    while (i < seg.length - 1 && d > seg[i]) d -= seg[i++];
    const a = path[i], b = path[Math.min(i + 1, path.length - 1)];
    return { at: mix3(a, b, seg[i] ? d / seg[i] : 0), turn: Math.atan2(b[0] - a[0], b[2] - a[2]), length };
}
