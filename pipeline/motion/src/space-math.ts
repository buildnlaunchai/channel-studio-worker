// Look: 2.5D Depth, the real camera (Snowy Studio): the maths behind space.tsx. Pure functions, no React.
//
// The scene is a real 3D space. The camera looks down -z; the subject plane is z = 0 (a thing drawn there appears at
// its drawn size), farther is z > 0, nearer (foreground) is z < 0. The browser does the perspective (CSS
// `perspective` = the camera's distance to the subject plane, `P`), so parallax, growth on a dolly and the turn of
// a box on an orbit all come from the same projection, never from hand-made speed factors.
//
//   apparent scale of something at depth z  =  P / (P + z - dz)          (dz = how far the camera has moved in)
//   apparent shift on a truck of x           =  -x * P / (P + z - dz)
//
// A flat layer at depth z is drawn in frame px and pre-scaled by (P0 + z) / P0, so at rest (the base camera P0) it
// covers the frame exactly as drawn; when the camera moves, it moves and grows as a real thing at that depth does.

export type SpaceEase = 'linear' | 'in' | 'out' | 'inOut' | 'smooth';

export type SpaceCam = {
    /** truck (px, + = camera right), crane (px, + = camera up), dolly (px, + = camera moves in) */
    x: number; y: number; dz: number;
    /** orbit around the subject (deg, + = camera moves right around it), pitch (deg, + = camera looks down) */
    yaw: number; pitch: number; roll: number;
    /** perspective distance (px): bigger = longer lens. A dolly zoom animates it against dz. */
    P: number;
    /** the depth in focus (px, same axis as z), and the lens opening (blur px per unit of defocus) */
    focusZ: number; aperture: number;
};

export type SpaceKey = Partial<SpaceCam> & { at: number; ease?: SpaceEase };

/** A move the plan names (a scene's `depth.move`): what it does to the camera from `from` to `to` (0..1 of the
 *  scene, or seconds when the caller converts). `amount` is 0..1 strength (0.5 = a normal, readable move). */
export type MoveType = 'still' | 'dolly_in' | 'dolly_out' | 'truck_left' | 'truck_right' | 'crane_up' | 'crane_down'
    | 'orbit_left' | 'orbit_right' | 'dolly_zoom' | 'push_through' | 'tilt_down' | 'tilt_up';

export type SceneMove = { type: MoveType; amount?: number; from?: number; to?: number; ease?: SpaceEase; scale?: number };

/** A painted place (one picture, e.g. an OpenAI Place) is a single flat plate: big moves tear it or show its edges.
 *  Only still, dolly in/out and a short truck; everything else becomes a gentle dolly in; strength at most 0.4 and
 *  half the distance (`scale` 0.5). */
export const PAINTED_MOVES: MoveType[] = ['still', 'dolly_in', 'dolly_out', 'truck_left', 'truck_right'];
export const paintedMove = (m: SceneMove): SceneMove => ({
    ...m,
    type: PAINTED_MOVES.includes(m.type) ? m.type : 'dolly_in',
    amount: Math.min(0.4, m.amount ?? 0.3),
    scale: Math.min(0.5, m.scale ?? 0.5),
});

/** A painted place WITH real depth (tools/place_depth.py: depth layers): the 3D-photo moves. A dolly in is the big one
 *  (near things grow and slide past far ones); a dolly out and a truck stay small so no layer's edge shows; anything
 *  else becomes a dolly in. */
export const depthPlaceMove = (m: SceneMove): SceneMove => {
    const t = m.type;
    if (t === 'still') return m;
    if (t === 'dolly_in') return { ...m, amount: Math.min(0.6, m.amount ?? 0.45), scale: Math.min(1, m.scale ?? 1) };
    if (t === 'dolly_out') return { ...m, amount: Math.min(0.35, m.amount ?? 0.3), scale: Math.min(0.4, m.scale ?? 0.4) };
    if (t === 'truck_left' || t === 'truck_right') return { ...m, amount: Math.min(0.4, m.amount ?? 0.3), scale: Math.min(0.25, m.scale ?? 0.25) };
    return { ...m, type: 'dolly_in', amount: Math.min(0.5, m.amount ?? 0.4), scale: Math.min(1, m.scale ?? 1) };
};

export const BASE_P = (width: number) => Math.round(width * 0.9);

export const restCam = (width: number): SpaceCam => ({ x: 0, y: 0, dz: 0, yaw: 0, pitch: 0, roll: 0, P: BASE_P(width), focusZ: 0, aperture: 0 });

const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));

export const spaceEase = (t: number, e: SpaceEase = 'smooth'): number => {
    const x = clamp(t, 0, 1);
    switch (e) {
        case 'linear': return x;
        case 'in': return x * x * x;
        case 'out': return 1 - Math.pow(1 - x, 3);
        case 'inOut': return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
        default: return x * x * x * (x * (x * 6 - 15) + 10); // smootherstep: no jolt at either end
    }
};

const KEYS: (keyof SpaceCam)[] = ['x', 'y', 'dz', 'yaw', 'pitch', 'roll', 'P', 'focusZ', 'aperture'];

/** The camera at time `t` from keyframes (sorted by `at`; each key's `ease` shapes the way INTO it). */
export const camAt = (keys: SpaceKey[], t: number, base: SpaceCam): SpaceCam => {
    const ks = [...keys].sort((a, b) => a.at - b.at);
    const out: SpaceCam = { ...base };
    for (const k of KEYS) {
        const pts = ks.filter((q) => typeof q[k] === 'number');
        if (!pts.length) continue;
        if (t <= pts[0].at) { out[k] = pts[0][k] as number; continue; }
        const last = pts[pts.length - 1];
        if (t >= last.at) { out[k] = last[k] as number; continue; }
        for (let i = 1; i < pts.length; i++) {
            const a = pts[i - 1], b = pts[i];
            if (t <= b.at) {
                const u = spaceEase((t - a.at) / Math.max(1e-6, b.at - a.at), b.ease ?? 'smooth');
                out[k] = (a[k] as number) + ((b[k] as number) - (a[k] as number)) * u;
                break;
            }
        }
    }
    return out;
};

/** A named move as two camera keys (start, end) on top of `base`, in the same time unit as from/to. Sizes scale
 *  with the frame width so a 720p and a 1080p render move the same. */
export const moveKeys = (m: SceneMove, width: number, base?: SpaceCam): SpaceKey[] => {
    const b = base ?? restCam(width);
    const a = clamp(m.amount ?? 0.5, 0, 1);
    const from = m.from ?? 0, to = m.to ?? 1, e = m.ease ?? 'smooth';
    const W = (width / 1920) * clamp(m.scale ?? 1, 0, 1);
    const end: Partial<SpaceCam> = {};
    switch (m.type) {
        case 'dolly_in': end.dz = b.dz + (120 + 380 * a) * W; break;               // 6-26 % bigger subject
        case 'dolly_out': end.dz = b.dz - (120 + 380 * a) * W; break;
        case 'truck_left': end.x = b.x - (120 + 420 * a) * W; break;
        case 'truck_right': end.x = b.x + (120 + 420 * a) * W; break;
        case 'crane_up': end.y = b.y + (80 + 300 * a) * W; end.pitch = b.pitch + 2 + 4 * a; break;
        case 'crane_down': end.y = b.y - (80 + 300 * a) * W; end.pitch = b.pitch - (2 + 4 * a); break;
        case 'orbit_left': end.yaw = b.yaw - (6 + 16 * a); break;
        case 'orbit_right': end.yaw = b.yaw + (6 + 16 * a); break;
        case 'tilt_down': end.pitch = b.pitch + 3 + 7 * a; break;
        case 'tilt_up': end.pitch = b.pitch - (3 + 7 * a); break;
        case 'dolly_zoom': {                                                         // vertigo: subject holds, the world stretches
            const k = 1 + 1.4 * a;
            end.P = b.P * k;
            break;
        }
        case 'push_through': end.dz = b.dz + (700 + 900 * a) * W; break;            // flies through the foreground
        default: break;
    }
    return [{ ...pick(b), at: from }, { ...pick(b), ...end, at: to, ease: e }];
};

const pick = (c: SpaceCam): Partial<SpaceCam> => ({ x: c.x, y: c.y, dz: c.dz, yaw: c.yaw, pitch: c.pitch, roll: c.roll, P: c.P, focusZ: c.focusZ, aperture: c.aperture });

/** Handheld: slow, layered noise (never a shake): `amount` 0..1 → about 3-9 px drift and 0.1-0.4 deg roll. */
export const handheld = (t: number, amount: number, seed = 1) => {
    if (amount <= 0) return { x: 0, y: 0, roll: 0 };
    const n = (f: number, p: number) => Math.sin(t * f * 2 * Math.PI + p * seed) * 0.6 + Math.sin(t * f * 4.7 + p * 1.7 * seed) * 0.4;
    const a = clamp(amount, 0, 1);
    return { x: n(0.31, 1.1) * (3 + 6 * a), y: n(0.27, 2.3) * (2 + 5 * a), roll: n(0.19, 3.7) * (0.1 + 0.3 * a) };
};

/** How a flat layer at depth z is pre-scaled so it covers the frame as drawn at rest. */
export const restScale = (z: number, P0: number) => (P0 + z) / P0;

/** Distance from the camera to depth z (px); <= 0 means behind the camera. */
export const camDistance = (z: number, cam: SpaceCam) => cam.P + z - cam.dz;

/** Apparent scale of something at depth z (1 = drawn size at rest). */
export const apparentScale = (z: number, cam: SpaceCam) => cam.P / Math.max(1, camDistance(z, cam));

/** Depth-of-field blur (px) at depth z: the circle of confusion grows with the distance from the focus depth. */
export const defocus = (z: number, cam: SpaceCam, maxBlur = 14) => {
    if (cam.aperture <= 0) return 0;
    const d = Math.max(1, camDistance(z, cam)), f = Math.max(1, camDistance(cam.focusZ, cam));
    return clamp((cam.aperture * Math.abs(d - f)) / d, 0, maxBlur);
};

/** Atmospheric perspective at depth z: far things lighter (toward the haze color), lower in contrast, less
 *  saturated. `zFar` = the depth where it is at its strongest. */
export const atmosphereAt = (z: number, zFar = 6000, strength = 1) => {
    const u = clamp(z / zFar, 0, 1) * clamp(strength, 0, 2);
    const k = Math.pow(u, 0.8);
    return { haze: +(0.55 * k).toFixed(3), contrast: +(1 - 0.35 * k).toFixed(3), saturate: +(1 - 0.4 * k).toFixed(3) };
};

/** Opacity of a near layer as the camera reaches it (push-through): it fades in the last stretch before the lens
 *  instead of filling the frame with a giant blur, and is gone once passed. */
export const nearFade = (z: number, cam: SpaceCam, start = 260, end = 60) => {
    const d = camDistance(z, cam);
    if (d <= end) return 0;
    if (d >= start) return 1;
    return (d - end) / (start - end);
};

/** The world's CSS transform for a camera (applied to the container that holds every layer; preserve-3d). The
 *  orbit and the pitch turn the world around the subject's center; the truck, crane and dolly then move it. */
export const worldTransform = (cam: SpaceCam) =>
    `translate3d(${(-cam.x).toFixed(2)}px, ${cam.y.toFixed(2)}px, ${cam.dz.toFixed(2)}px) rotateZ(${cam.roll.toFixed(3)}deg) rotateX(${(-cam.pitch).toFixed(3)}deg) rotateY(${(-cam.yaw).toFixed(3)}deg)`;

/** A layer's CSS transform: pushed back to depth z and pre-scaled to its rest size (base P0). */
export const spaceLayerTransform = (z: number, P0: number, x = 0, y = 0) =>
    `translate3d(${x.toFixed(2)}px, ${y.toFixed(2)}px, ${(-z).toFixed(2)}px) scale(${restScale(z, P0).toFixed(5)})`;

/** How much past the frame a layer at depth z must be drawn so no edge shows while the camera moves by `reach`
 *  (the most truck / crane in px, the most dolly-out, the most orbit). Returns a px margin on each side. */
export const bleedFor = (z: number, width: number, reach: { x?: number; y?: number; out?: number; yaw?: number } = {}) => {
    const P0 = BASE_P(width);
    const s = P0 / (P0 + Math.max(z, -P0 * 0.8));
    const yaw = Math.abs(reach.yaw ?? 0) * Math.PI / 180;
    const fromYaw = Math.tan(yaw) * Math.max(0, z + P0 * 0.2);
    const fromOut = Math.max(0, reach.out ?? 0) * 0.6;
    return Math.ceil((Math.max(Math.abs(reach.x ?? 0), Math.abs(reach.y ?? 0)) * s + fromYaw + fromOut) * 1.1 + 40);
};

/** The depths the worker uses by default for a scene's layers (px). Far things far, so parallax is strong. */
export const DEPTHS = { sky: 9000, far: 5200, distant: 2600, middle: 900, subject: 0, near: -350, foreground: -650 } as const;

/** A deterministic random in 0..1 (for particles, so every render is the same). */
export const rand = (i: number, seed = 1) => {
    const x = Math.sin(i * 127.1 * seed + seed * 311.7) * 43758.5453;
    return x - Math.floor(x);
};
