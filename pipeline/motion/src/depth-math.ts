// Look: 2.5D Depth, the maths (no React, no Remotion: tested by depth-math_test.ts with Deno).
//
// A scene is a stage of up to five planes (far 0.15, distant 0.35, middle 0.6, subject 1.0, foreground 1.4: the
// parallax speed relative to the camera) under one eased virtual camera: a 2–4 % push and a truck of 40–120 px on
// the subject plane, at most one tilt per video (<= 10 deg, perspective 1200 px), an occasional rack focus and at
// most one foreground crossing (occlusion) per scene. The numbers come from tools/depth_look.py
// (depth-rules.generated.ts), so the plan check and the render agree.
import { DEPTH_RULES } from './depth-rules.generated';

export type PlaneName = 'far' | 'distant' | 'middle' | 'subject' | 'foreground';
export const PLANE_ORDER: PlaneName[] = DEPTH_RULES.planes.map((p) => p.id as PlaneName);
export const PLANE_SPEED = Object.fromEntries(DEPTH_RULES.planes.map((p) => [p.id, p.speed])) as Record<PlaneName, number>;
const C = DEPTH_RULES.camera;

const clampN = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
const lerpN = (a: number, b: number, t: number) => a + (b - a) * t;

/** A CSS cubic-bezier(x1, y1, x2, y2) easing (Newton + bisection), the same curve Remotion's Easing.bezier gives. */
export const bezier = (x1: number, y1: number, x2: number, y2: number) => {
    const ax = 1 - 3 * x2 + 3 * x1, bx = 3 * x2 - 6 * x1, cx = 3 * x1;
    const ay = 1 - 3 * y2 + 3 * y1, by = 3 * y2 - 6 * y1, cy = 3 * y1;
    const sx = (t: number) => ((ax * t + bx) * t + cx) * t;
    const sy = (t: number) => ((ay * t + by) * t + cy) * t;
    const dx = (t: number) => (3 * ax * t + 2 * bx) * t + cx;
    return (x: number) => {
        if (x <= 0) return 0;
        if (x >= 1) return 1;
        let t = x;
        for (let i = 0; i < 8; i += 1) {
            const e = sx(t) - x, d = dx(t);
            if (Math.abs(e) < 1e-7) return sy(t);
            if (Math.abs(d) < 1e-6) break;
            t -= e / d;
        }
        let lo = 0, hi = 1;
        t = x;
        for (let i = 0; i < 40; i += 1) {
            const v = sx(t);
            if (Math.abs(v - x) < 1e-7) break;
            if (v < x) lo = t; else hi = t;
            t = (lo + hi) / 2;
        }
        return sy(t);
    };
};
/** Camera moves: ease-in-out (never linear: linear moves look mechanical). */
export const EASES = { inOut: bezier(0.65, 0, 0.35, 1), smooth: bezier(0.45, 0, 0.55, 1) } as const;
export type DepthEase = keyof typeof EASES;

/** Eased 0 -> 1 between frames a and b, clamped. */
export const eased = (f: number, a: number, b: number, e: DepthEase = 'inOut') => (b <= a ? (f >= a ? 1 : 0) : EASES[e](clampN((f - a) / (b - a), 0, 1)));

// ── a scene's depth block (the plan's `depth`, the same shape tools/depth_look.py checks) ─────────────────────

export type SceneDepth = {
    planes?: PlaneName[];
    camera?: { push?: number; truck?: number; rise?: number; ease?: DepthEase; from_s?: number; to_s?: number };
    tilt?: { deg: number; axis?: 'x' | 'y'; at_s?: number; for_s?: number; hold_s?: number } | null;
    rack?: { to: PlaneName; from?: PlaneName; at_s: number; frames?: number; px?: number } | Array<{ to: PlaneName; from?: PlaneName; at_s: number; frames?: number; px?: number }> | null;
    occlusion?: { at_s: number; for_s?: number; from?: 'left' | 'right'; y?: number } | Array<{ at_s: number; for_s?: number; from?: 'left' | 'right'; y?: number }> | null;
    /** the point the push moves toward (parts of the frame), default the middle a little low */
    focus?: { x: number; y: number };
};

export type StagePlan = {
    planes: PlaneName[];
    push: number; truck: number; rise: number; ease: DepthEase; from: number; to: number;
    tilt: { deg: number; axis: 'x' | 'y'; at: number; frames: number; hold: number } | null;
    rack: { to: PlaneName; from: PlaneName; at: number; frames: number; px: number } | null;
    occlusion: { at: number; frames: number; from: 'left' | 'right'; y: number } | null;
    focus: { x: number; y: number };
};

const first = <T>(v: T | T[] | null | undefined): T | null => (Array.isArray(v) ? (v[0] ?? null) : v ?? null);

/** A scene's depth block -> the stage's plan in frames, every number held inside the rules (a push of 0.08 becomes
 * 0.04, a 15 deg tilt becomes 10, a 3 px truck becomes none). `dur` is the scene's length in frames. */
export const normalizeDepth = (d: SceneDepth | undefined | null, fps: number, dur: number): StagePlan => {
    const cam = d?.camera ?? {};
    const planes = (d?.planes && d.planes.length ? d.planes : PLANE_ORDER).filter((p) => PLANE_ORDER.includes(p));
    const push = clampN(cam.push ?? C.push_default, C.push_min, C.push_max);
    const t0 = cam.truck ?? 0;
    const truck = Math.abs(t0) < C.truck_min / 2 ? 0 : Math.sign(t0) * clampN(Math.abs(t0), C.truck_min, C.truck_max);
    const rise = clampN(cam.rise ?? 0, -C.truck_max / 2, C.truck_max / 2);
    const from = Math.round(clampN((cam.from_s ?? 0) * fps, 0, dur));
    const to = Math.round(clampN(cam.to_s !== undefined ? cam.to_s * fps : dur, from + 1, Math.max(from + 1, dur)));
    let tilt: StagePlan['tilt'] = null;
    if (d?.tilt && d.tilt.deg) {
        const frames = Math.max(C.tilt_frames_min, Math.round((d.tilt.for_s ?? 1.2) * fps));
        tilt = { deg: Math.sign(d.tilt.deg) * Math.min(C.tilt_max_deg, Math.abs(d.tilt.deg)), axis: d.tilt.axis === 'x' ? 'x' : 'y',
            at: Math.round((d.tilt.at_s ?? 0) * fps), frames, hold: Math.round((d.tilt.hold_s ?? 1) * fps) };
    }
    const r = first(d?.rack);
    const rack = r && planes.includes(r.to) ? {
        to: r.to, from: r.from ?? (r.to === 'foreground' ? 'subject' : 'foreground'), at: Math.round(r.at_s * fps),
        frames: Math.round(clampN(r.frames ?? 12, C.rack_frames_min, C.rack_frames_max)), px: clampN(r.px ?? 4, C.rack_px_min, C.rack_px_max),
    } as StagePlan['rack'] : null;
    const o = first(d?.occlusion);
    const occlusion = o ? { at: Math.round(o.at_s * fps), frames: Math.max(30, Math.round((o.for_s ?? 2) * fps)), from: o.from === 'left' ? 'left' : 'right', y: o.y ?? 0.62 } as StagePlan['occlusion'] : null;
    return { planes, push, truck, rise, ease: cam.ease ?? 'inOut', from, to, tilt, rack, occlusion, focus: d?.focus ?? { x: 0.5, y: 0.55 } };
};

/** The whole video's tilts: at most DEPTH_RULES.camera.tilts_per_video (one). Returns the scene indexes that keep
 * their tilt: the first one; any later tilt is dropped (the plan check already refuses it). */
export const videoTilts = (scenes: Array<SceneDepth | null | undefined>): number[] => {
    const out: number[] = [];
    scenes.forEach((s, i) => { if (s?.tilt && s.tilt.deg && out.length < C.tilts_per_video) out.push(i); });
    return out;
};

// ── the camera ───────────────────────────────────────────────────────────────

export type DepthCam = { p: number; push: number; truck: number; rise: number; tilt: number; axis: 'x' | 'y' };

/** The camera at a frame: p = eased progress of the move; push (part), truck / rise (px at 1920 wide on the subject
 * plane), tilt (deg: eases in, holds, eases back). */
export const depthCameraAt = (plan: StagePlan, frame: number): DepthCam => {
    const p = eased(frame, plan.from, plan.to, plan.ease);
    let tilt = 0;
    const t = plan.tilt;
    if (t) {
        const inP = eased(frame, t.at, t.at + t.frames, 'inOut');
        const outP = eased(frame, t.at + t.frames + t.hold, t.at + 2 * t.frames + t.hold, 'inOut');
        tilt = t.deg * (inP - outP);
    }
    return { p, push: plan.push * p, truck: plan.truck * p, rise: plan.rise * p, tilt, axis: t?.axis ?? 'y' };
};

/** The stage's cover: one scale for the whole stage (around the focus point) so no plane's edge ever shows during
 * the move. A plane shifted by d px (its speed x the truck) keeps covering the frame when C >= 1 / (1 - d / m), m
 * the distance from the focus to the nearer frame edge. One scale for every plane keeps the planes' layout as drawn
 * (a subject stays on its floor row); `maxSpeed` = the fastest plane on the stage. */
export const stageCover = (plan: StagePlan, width: number, height: number, maxSpeed: number) => {
    const k = width / 1920;
    const fx = clampN(plan.focus.x, 0.05, 0.95) * width, fy = clampN(plan.focus.y, 0.05, 0.95) * height;
    const mx = Math.min(fx, width - fx), my = Math.min(fy, height - fy);
    const dx = Math.min(0.9 * mx, Math.abs(plan.truck) * k * maxSpeed), dy = Math.min(0.9 * my, Math.abs(plan.rise) * k * maxSpeed);
    return Math.max(1 / (1 - dx / mx), 1 / (1 - dy / my)) + 1e-4;
};

/** One plane's place inside the stage (before the stage's cover): shift (px) and scale around the focus point. A
 * plane at speed s moves s times the subject's truck and grows by push * s (the far plane barely, the foreground
 * most). */
export const planeTransform = (speed: number, cam: DepthCam, width: number) => {
    const k = width / 1920;
    return { x: -cam.truck * k * speed, y: -cam.rise * k * speed, scale: 1 + cam.push * speed };
};

/** Where a point of a plane (frame px, camera at rest) lands on screen: plane transform, then the stage cover. */
export const planePoint = (speed: number, cam: DepthCam, plan: StagePlan, width: number, height: number, cover: number, x: number, y: number) => {
    const t = planeTransform(speed, cam, width);
    const fx = plan.focus.x * width, fy = plan.focus.y * height;
    const px = fx + t.scale * (x - fx) + t.x, py = fy + t.scale * (y - fy) + t.y;
    return { x: fx + cover * (px - fx), y: fy + cover * (py - fy) };
};

/** The stage's extra scale under a tilt of `deg` (perspective P) so the far edge of the rotated stage still covers
 * the frame: P / (P cos a - half |sin a|), with half = half the width (rotateY) or height (rotateX). */
export const tiltCover = (deg: number, axis: 'x' | 'y', width: number, height: number, perspective = C.perspective) => {
    const a = (Math.abs(deg) * Math.PI) / 180;
    if (a === 0) return 1;
    const half = (axis === 'y' ? width : height) / 2;
    // the far edge at half * s from the axis recedes by half * s * sin(a): it projects to
    // half * s * cos(a) * P / (P + half * s * sin(a)) >= half  <=>  s >= P / (P cos a - half sin a)
    return perspective / Math.max(1e-3, perspective * Math.cos(a) - half * Math.sin(a));
};

// ── the floor: a ground plane with real perspective parallax ─────────────────
// On a ground plane seen from eye level, the parallax speed grows linearly with the distance below the horizon. The
// floor plate is sheared so its horizon row moves with the distant plane (the buildings stand on it) and the row
// where the subject's feet are moves at exactly 1.0 (the subject stands still on it), nearer rows faster.

export type Floor = { horizon: number; feet: number };

/** Parallax speed of the floor row at y (a part of the height). */
export const floorSpeedAt = (floor: Floor, y: number) => {
    const s0 = PLANE_SPEED.distant;
    const span = Math.max(1e-3, floor.feet - floor.horizon);
    return Math.max(s0, s0 + ((1 - s0) * (y - floor.horizon)) / span);
};

/** The floor plate's CSS matrix (transform-origin 0 0, inside the stage's cover): every row y shifts by
 * -truck * speed(y) and the plate grows like the subject plane (1 + push) around the focus point, so the feet row
 * lands exactly where the subject plane puts it. */
export const floorMatrix = (floor: Floor, cam: DepthCam, plan: StagePlan, width: number, height: number) => {
    const k = width / 1920;
    const s0 = PLANE_SPEED.distant;
    const hz = floor.horizon * height;
    const slope = (1 - s0) / Math.max(1, (floor.feet - floor.horizon) * height);       // speed per px below the horizon
    const S = 1 + cam.push;
    const fx = plan.focus.x * width, fy = plan.focus.y * height;
    const T = cam.truck * k, R = cam.rise * k;
    // x' = fx + S (x - fx) - T * (s0 + slope * (y - hz)),  y' = fy + S (y - fy) - R   (y = the row at rest)
    return { a: S, b: 0, c: -T * slope, d: S, e: fx * (1 - S) - T * (s0 - slope * hz), f: fy * (1 - S) - R, bottom: floorSpeedAt(floor, 1) };
};

/** Where a point on the floor plate (px, camera at rest) lands on screen. */
export const applyMatrix = (m: { a: number; b: number; c: number; d: number; e: number; f: number }, x: number, y: number) =>
    ({ x: m.a * x + m.c * y + m.e, y: m.b * x + m.d * y + m.f });

// ── rack focus and the foreground crossing ───────────────────────────────────

/** Blur (px) of a plane at a frame under the scene's rack focus: the plane that takes the focus sharpens, the one
 * that loses it softens, over 10–15 frames, eased. */
export const rackBlur = (plan: StagePlan, plane: PlaneName, frame: number) => {
    const r = plan.rack;
    if (!r) return 0;
    const p = eased(frame, r.at, r.at + r.frames, 'inOut');
    if (plane === r.to) return r.px * (1 - p);
    if (plane === r.from) return r.px * p;
    return 0;
};

/** The one foreground crossing of a scene: its x (part of the width, centre of the piece) at a frame, from 0.8 off
 * one side to 0.8 off the other, eased; null when it is not on the stage. */
export const occlusionAt = (plan: StagePlan, frame: number): number | null => {
    const o = plan.occlusion;
    if (!o || frame < o.at || frame > o.at + o.frames) return null;
    const p = eased(frame, o.at, o.at + o.frames, 'smooth');
    const dir = o.from === 'right' ? 1 : -1;
    return 0.5 + dir * lerpN(0.8, -0.8, p);
};

// ── atmosphere: far planes lighter, lower in contrast, tinted toward the haze ─

const hexRgb = (hex: string): [number, number, number] => {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
    const n = m ? parseInt(m[1], 16) : 0x8899aa;
    return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
};
export { hexRgb };

type M45 = number[];          // 4 x 5, row-major (feColorMatrix type="matrix")
const mul45 = (A: M45, B: M45): M45 => {           // A after B
    const o: number[] = [];
    for (let r = 0; r < 4; r += 1) {
        for (let c = 0; c < 5; c += 1) {
            let v = c === 4 ? A[r * 5 + 4] : 0;
            for (let k = 0; k < 4; k += 1) v += A[r * 5 + k] * B[k * 5 + c];
            o.push(v);
        }
    }
    return o;
};

/** The feColorMatrix of a plane's atmosphere: saturation s, contrast c around mid grey, then mixed toward the haze
 * color by h. Alpha is never touched (row 4 is 0 0 0 1 0), so only the plane's own pixels change. */
export const atmosphereMatrix = (haze: number, contrast: number, saturate: number, hazeColor: string): M45 => {
    const [lr, lg, lb] = [0.2126, 0.7152, 0.0722];
    const s = saturate;
    const S: M45 = [
        lr + (1 - lr) * s, lg - lg * s, lb - lb * s, 0, 0,
        lr - lr * s, lg + (1 - lg) * s, lb - lb * s, 0, 0,
        lr - lr * s, lg - lg * s, lb + (1 - lb) * s, 0, 0,
        0, 0, 0, 1, 0,
    ];
    const k = contrast, off = 0.5 * (1 - k);
    const K: M45 = [k, 0, 0, 0, off, 0, k, 0, 0, off, 0, 0, k, 0, off, 0, 0, 0, 1, 0];
    const [hr, hg, hb] = hexRgb(hazeColor);
    const h = haze;
    const Hm: M45 = [1 - h, 0, 0, 0, h * hr, 0, 1 - h, 0, 0, h * hg, 0, 0, 1 - h, 0, h * hb, 0, 0, 0, 1, 0];
    return mul45(Hm, mul45(K, S)).map((v) => +v.toFixed(5));
};

/** Apply a 4 x 5 matrix to one (unpremultiplied) RGBA pixel in 0..1. */
export const applyColorMatrix = (m: M45, px: [number, number, number, number]): [number, number, number, number] => {
    const o = [0, 1, 2, 3].map((r) => m[r * 5] * px[0] + m[r * 5 + 1] * px[1] + m[r * 5 + 2] * px[2] + m[r * 5 + 3] * px[3] + m[r * 5 + 4]);
    return o.map((v) => clampN(v, 0, 1)) as [number, number, number, number];
};

// ── light on a cut-out character ─────────────────────────────────────────────

export type SceneLight = { x: number; y: number; color: string; strength?: number };
export type SceneLights = {
    /** the key: the scene's main light source (a lamp, a glowing object), frame px */
    key: SceneLight;
    /** the rim: a light behind / beside the character on the other side (the window, the moon, a neon sign) */
    rim: SceneLight;
    /** a second colored source that spills on the near side (a glowing object), optional */
    bounce?: SceneLight | null;
    /** a second, weaker rim from another side (the moon on the far edge), optional */
    rim2?: SceneLight | null;
    /** the shade color the unlit side falls to (night: a cool blue) */
    ambient: string;
};

/** The lights a location's measured light spots give (location.json: lights [{x, y, r, color}] in parts of the
 * frame, fog, night): the biggest spot is the key, the biggest one on the other side of the frame's middle (else
 * the fog / sky color, brightened: moon or window light) the rim, a second spot near the key the bounce. */
export const lightsFromLocation = (loc: { lights?: Array<{ x: number; y: number; r: number; color: string }>; fog?: { color: string }; night?: boolean },
    width: number, height: number, subjectX = 0.5): SceneLights => {
    const spots = [...(loc.lights || [])].sort((a, b) => b.r - a.r);
    const fog = loc.fog?.color || '#2a3350';
    const brighten = (hex: string, t: number) => {
        const [r, g, b] = hexRgb(hex);
        const f = (v: number) => Math.round(lerpN(v, 1, t) * 255).toString(16).padStart(2, '0');
        return `#${f(r)}${f(g)}${f(b)}`;
    };
    const k0 = spots[0];
    const key: SceneLight = k0 ? { x: k0.x * width, y: k0.y * height, color: k0.color } : { x: 0.15 * width, y: 0.2 * height, color: loc.night ? '#ffcf8a' : '#fff4dc' };
    const keySide = Math.sign(key.x / width - subjectX) || -1;
    const r0 = spots.find((s) => s !== k0 && Math.sign(s.x - subjectX) === -keySide);
    const rim: SceneLight = r0 ? { x: r0.x * width, y: r0.y * height, color: brighten(r0.color, 0.25) }
        : { x: (subjectX - keySide * 0.45) * width, y: 0.25 * height, color: brighten(fog, loc.night ? 0.55 : 0.75) };
    const b0 = spots.find((s) => s !== k0 && s !== r0);
    const bounce = b0 ? { x: b0.x * width, y: b0.y * height, color: b0.color } : null;
    return { key, rim, bounce, ambient: loc.night ? fog : brighten(fog, 0.5) };
};

/** One SVG filter primitive (tag + attributes) of the light filter; LitFigure draws them, the test runs them. */
export type FilterPrim = { tag: string; attrs: Record<string, string | number>; children?: FilterPrim[] };

export type LitParams = {
    /** the filtered element's box on screen (px): its top-left corner and size */
    box: { x: number; y: number; w: number; h: number };
    /** the figure itself on screen (px), when it is not the whole box (a moving actor on a stage-sized layer) */
    figure?: { x: number; y: number; w: number; h: number };
    lights: SceneLights;
    /** 0..1+, the light's flicker multiplier (1 = steady) */
    level?: number;
    /** frame height, for the rim width (px at 1080 tall) */
    frameHeight?: number;
};

/** The filter that lights a cut-out (any drawing: a rig, a picture) by its own alpha. Light multiplies color, so
 * the character's ink stays ink:
 *   1. a light map starts at the shade color (the unlit side falls to it: darker, toward the scene's ambient)
 *   2. the key (a point light just outside the figure, in the direction of the scene's source, over the figure's
 *      soft alpha: a pillow bump, so the edges facing the light catch it) adds its color; the bounce the same, weaker
 *   3. the figure's own colors (made opaque) x the map x 2 (a map of 0.5 = unchanged, up to twice as bright)
 *   4. the rims: the edge facing each rim light (its alpha minus itself shifted away from the light), soft, glowing
 *      in the rim's color (screen)
 *   5. everything composited IN SourceAlpha: no light ever lands outside the figure, its alpha is unchanged.
 * Coordinates are px in the element's box (filterUnits / primitiveUnits userSpaceOnUse). */
export const litFilter = (p: LitParams): { region: { x: number; y: number; w: number; h: number }; prims: FilterPrim[] } => {
    const L = DEPTH_RULES.light;
    const { box, lights } = p;
    const fig = p.figure ?? box;
    const lvl = p.level ?? 1;
    const fh = p.frameHeight ?? 1080;
    const m = Math.max(fig.w, fig.h) * 0.5;
    const region = { x: -m, y: -m, w: box.w + 2 * m, h: box.h + 2 * m };
    const [ar, ag, ab] = hexRgb(lights.ambient);
    const a = L.ambient;
    // the shade: the ambient color normalised (brightest channel 1), mixed in by `ambient`, at half scale (0.5 = as drawn)
    const mx = Math.max(ar, ag, ab, 1e-3);
    // darker by half the ambient strength, tinted toward the ambient's hue by its strength
    const shade = [ar / mx, ag / mx, ab / mx].map((v) => Math.round(255 * 0.5 * (1 - 0.5 * a) * (1 - a + a * v)));
    const toHex = (c: number[]) => '#' + c.map((v) => Math.max(0, Math.min(255, v)).toString(16).padStart(2, '0')).join('');
    const prims: FilterPrim[] = [
        { tag: 'feColorMatrix', attrs: { in: 'SourceGraphic', type: 'matrix', values: '1 0 0 0 0 0 1 0 0 0 0 0 1 0 0 0 0 0 0 1', result: 'opq' } },
        { tag: 'feFlood', attrs: { 'flood-color': toHex(shade), 'flood-opacity': 1, result: 'map0' } },
        { tag: 'feGaussianBlur', attrs: { in: 'SourceAlpha', stdDeviation: +(fig.w * 0.04).toFixed(2), result: 'bump' } },
    ];
    // a point light just outside the figure, in the direction of the scene's source: the side facing it catches the
    // light, falling off across the figure (a soft wrap, as a lamp a few feet away gives), whatever the frame distance
    const fcx = fig.x + fig.w / 2, fcy = fig.y + fig.h * 0.4;
    const addLight = (s: SceneLight, strength: number, name: string, prev: string) => {
        const ux0 = s.x - fcx, uy0 = s.y - fcy, un = Math.hypot(ux0, uy0) || 1;
        const reach = 0.5 * Math.max(fig.w, fig.h * 0.5);
        const lx = fcx + (ux0 / un) * reach - box.x, ly = fcy + (uy0 / un) * reach - box.y;
        const z = fig.w * 0.28;
        prims.push(
            { tag: 'feDiffuseLighting', attrs: { in: 'bump', surfaceScale: +(fig.w * 0.03).toFixed(2), diffuseConstant: 1, 'lighting-color': s.color, result: `${name}L` },
              children: [{ tag: 'fePointLight', attrs: { x: +lx.toFixed(1), y: +ly.toFixed(1), z: +z.toFixed(1) } }] },
            { tag: 'feComposite', attrs: { in: prev, in2: `${name}L`, operator: 'arithmetic', k1: 0, k2: 1, k3: +(0.5 * strength).toFixed(4), k4: 0, result: `${name}M` } },
        );
        return `${name}M`;
    };
    let map = addLight(lights.key, L.key * (lights.key.strength ?? 1) * lvl, 'key', 'map0');
    if (lights.bounce) map = addLight(lights.bounce, L.bounce * (lights.bounce.strength ?? 1) * lvl, 'bnc', map);
    prims.push({ tag: 'feComposite', attrs: { in: 'opq', in2: map, operator: 'arithmetic', k1: 2, k2: 0, k3: 0, k4: 0, result: 'lit0' } });
    let cur = 'lit0';
    // rim: the edge facing the rim light (the figure's alpha minus itself shifted away from the light), soft
    const cx = fig.x + fig.w / 2, cy = fig.y + fig.h * 0.4;
    const d = Math.max(2, (L.rim_px * fh) / 1080 * Math.max(0.6, fig.h / (fh * 0.8)));
    const rimPass = (r: SceneLight, strength: number, name: string, prev: string) => {
        const vx = r.x - cx, vy = r.y - cy;
        const n = Math.hypot(vx, vy) || 1;
        prims.push(
            { tag: 'feOffset', attrs: { in: 'SourceAlpha', dx: +(-(vx / n) * d).toFixed(2), dy: +(-(vy / n) * d).toFixed(2), result: `${name}S` } },
            { tag: 'feComposite', attrs: { in: 'SourceAlpha', in2: `${name}S`, operator: 'out', result: `${name}E` } },
            { tag: 'feGaussianBlur', attrs: { in: `${name}E`, stdDeviation: +(d * 0.25).toFixed(2), result: `${name}G` } },
            { tag: 'feFlood', attrs: { 'flood-color': r.color, 'flood-opacity': +Math.min(1, strength).toFixed(4), result: `${name}C` } },
            { tag: 'feComposite', attrs: { in: `${name}C`, in2: `${name}G`, operator: 'in', result: `${name}R` } },
            { tag: 'feBlend', attrs: { in: `${name}R`, in2: prev, mode: 'screen', result: `${name}B` } },
        );
        return `${name}B`;
    };
    cur = rimPass(lights.rim, L.rim * (lights.rim.strength ?? 1) * lvl, 'rim', cur);
    if (lights.rim2) cur = rimPass(lights.rim2, L.rim * 0.45 * (lights.rim2.strength ?? 1), 'rm2', cur);
    prims.push({ tag: 'feComposite', attrs: { in: cur, in2: 'SourceAlpha', operator: 'in', result: 'out' } });
    return { region, prims };
};

/** A soft contact shadow under a standing figure, pushed a little away from the key light. */
export const contactShadow = (feetX: number, feetY: number, width: number, key: SceneLight) => {
    const away = Math.sign(feetX - key.x) || 1;
    return { cx: feetX + away * width * 0.08, cy: feetY, rx: width * 0.55, ry: Math.max(4, width * 0.09), opacity: DEPTH_RULES.light.shadow };
};

// ── the finish: a gentle light flicker, never a flash ────────────────────────

const hash = (seed: string, i: number) => {
    let h = 2166136261;
    const s = `${seed}:${i}`;
    for (let k = 0; k < s.length; k += 1) { h ^= s.charCodeAt(k); h = Math.imul(h, 16777619); }
    return ((h >>> 0) % 100000) / 100000;
};
const smooth = (t: number) => t * t * (3 - 2 * t);
/** Smooth value noise in -1..1 (deterministic, no Remotion). */
export const noise = (seed: string, x: number) => {
    const i = Math.floor(x), t = smooth(x - i);
    return lerpN(hash(seed, i) * 2 - 1, hash(seed, i + 1) * 2 - 1, t);
};

/** A light's level at a frame: 1 - amount * (0.5 + 0.5 * noise), its noise no faster than flicker_period_s per knot,
 * so it drifts (a lamp's hum), never flashes. */
export const lightFlicker = (frame: number, fps: number, seed = 'lamp', amount: number = DEPTH_RULES.finish.flicker) => {
    const knot = Math.max(1, DEPTH_RULES.finish.flicker_period_s * fps);
    const n = noise(seed, frame / knot) * 0.75 + noise(`${seed}~`, frame / (knot * 2.6)) * 0.25;
    return 1 - amount * (0.5 + 0.5 * n);
};
