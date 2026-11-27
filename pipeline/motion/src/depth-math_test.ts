// Look: 2.5D Depth maths (contract 29). Run:
//   deno test --no-check --sloppy-imports --allow-read pipeline/motion/src/depth-math_test.ts
// (tools/tests/test_depth_look.py runs it.) Parallax speeds and ratios, the camera rules (push, truck, one tilt,
// rack focus, occlusion), the stage cover (no edge ever shows, also under the tilt), the floor (the subject stays
// planted on its row), the atmosphere matrix, the flicker (never a flash) and the light filter, run pixel by pixel
// by a small SVG filter emulator: every light lands inside the character's alpha, the lit side is the key's side
// and in its color, the rim is on the edge facing the rim light.
import {
    EASES, PLANE_ORDER, PLANE_SPEED, applyColorMatrix, applyMatrix, atmosphereMatrix, contactShadow, depthCameraAt, eased, floorMatrix,
    floorSpeedAt, lightFlicker, lightsFromLocation, litFilter, normalizeDepth, occlusionAt, planePoint, planeTransform,
    rackBlur, stageCover, tiltCover, videoTilts, type FilterPrim, type SceneLights,
} from './depth-math.ts';
import { DEPTH_RULES } from './depth-rules.generated.ts';

const assert = (ok: unknown, msg: string) => { if (!ok) throw new Error(msg); };
const near = (a: number, b: number, eps = 1e-6) => Math.abs(a - b) <= eps;
const W = 1920, H = 1080, FPS = 30;

Deno.test('the five planes, back to front, at the skill speeds 0.15 / 0.35 / 0.6 / 1.0 / 1.4', () => {
    assert(PLANE_ORDER.join() === 'far,distant,middle,subject,foreground', PLANE_ORDER.join());
    assert(PLANE_SPEED.far === 0.15 && PLANE_SPEED.distant === 0.35 && PLANE_SPEED.middle === 0.6 && PLANE_SPEED.subject === 1 && PLANE_SPEED.foreground === 1.4, JSON.stringify(PLANE_SPEED));
});

Deno.test('parallax: each plane moves its speed times the subject, far planes scale less on the push', () => {
    const plan = normalizeDepth({ camera: { push: 0.03, truck: 100 } }, FPS, 120);
    const cam = depthCameraAt(plan, 120);
    assert(near(cam.p, 1) && near(cam.truck, 100) && near(cam.push, 0.03), JSON.stringify(cam));
    const sub = planeTransform(1, cam, W);
    for (const p of PLANE_ORDER) {
        const t = planeTransform(PLANE_SPEED[p], cam, W);
        assert(near(t.x / sub.x, PLANE_SPEED[p]), `${p}: x ratio ${t.x / sub.x}`);
        assert(near(t.scale - 1, 0.03 * PLANE_SPEED[p]), `${p}: scale ${t.scale}`);
    }
    assert(near(planeTransform(1, cam, W).scale, 1.03) && near(planeTransform(0.15, cam, W).scale, 1.0045), 'subject 1.00 -> 1.03, far ~1.00 -> 1.005');
    assert(sub.x < 0, 'a truck right moves the planes left');
    // the 720p sample: the same move, in proportion
    assert(near(planeTransform(1, cam, 1280).x / sub.x, 1280 / 1920), 'scaled with the frame');
});

Deno.test('the camera eases (never linear): still at both ends, monotonic, done at the end', () => {
    for (const e of Object.values(EASES)) {
        let prev = 0;
        for (let i = 1; i <= 100; i += 1) { const v = e(i / 100); assert(v >= prev - 1e-9, 'monotonic'); prev = v; }
        assert(e(0.01) < 0.01 && 1 - e(0.99) < 0.01, 'slow in and out');
    }
    assert(eased(0, 0, 90) === 0 && eased(90, 0, 90) === 1 && eased(200, 0, 90) === 1, 'clamped');
    const plan = normalizeDepth({ camera: { truck: 80 } }, FPS, 90);
    const v1 = depthCameraAt(plan, 1).truck - depthCameraAt(plan, 0).truck;
    const vm = depthCameraAt(plan, 46).truck - depthCameraAt(plan, 45).truck;
    assert(v1 < vm / 10, `starts slowly (${v1} vs ${vm})`);
});

Deno.test('the rules hold every number: push 2-4 %, truck 0 or 40-120 px, tilt <= 10 deg, rack 2-6 px over 10-15 frames', () => {
    const p = normalizeDepth({ camera: { push: 0.08, truck: 300 }, tilt: { deg: 15 }, rack: { to: 'subject', at_s: 1, px: 12, frames: 40 } }, FPS, 150);
    assert(p.push === 0.04 && p.truck === 120 && p.tilt?.deg === 10, JSON.stringify(p));
    assert(p.rack?.px === 6 && p.rack?.frames === 15 && p.rack.from === 'foreground', JSON.stringify(p.rack));
    assert(normalizeDepth({ camera: { push: 0.001, truck: 5 } }, FPS, 90).push === 0.02, 'push at least 2 %');
    assert(normalizeDepth({ camera: { truck: 5 } }, FPS, 90).truck === 0 && normalizeDepth({ camera: { truck: -25 } }, FPS, 90).truck === -40, 'tiny trucks');
    assert(normalizeDepth({ tilt: { deg: -30, axis: 'x' } }, FPS, 90).tilt?.deg === -10, 'negative tilt');
    assert(normalizeDepth(undefined, FPS, 90).planes.length === 5 && normalizeDepth(undefined, FPS, 90).tilt === null, 'defaults: full stage, no tilt');
    assert(DEPTH_RULES.camera.tilts_per_video === 1, 'one tilt per video');
    assert(videoTilts([{ tilt: { deg: 6 } }, null, { tilt: { deg: 4 } }, {}]).join() === '0', 'only the first tilt of a video is kept');
});

Deno.test('the tilt eases in, holds and comes back; never over 10 deg', () => {
    const p = normalizeDepth({ tilt: { deg: 8, at_s: 1, for_s: 1, hold_s: 1 } }, FPS, 150);
    let most = 0;
    for (let f = 0; f <= 150; f += 1) most = Math.max(most, Math.abs(depthCameraAt(p, f).tilt));
    assert(near(most, 8, 1e-6) && depthCameraAt(p, 0).tilt === 0 && near(depthCameraAt(p, 75).tilt, 8) && near(depthCameraAt(p, 150).tilt, 0), `tilt ${most}`);
});

Deno.test('the stage cover: no plane edge ever shows, at any frame of the move', () => {
    for (const truck of [40, 80, 120, -120]) {
        for (const focus of [{ x: 0.5, y: 0.55 }, { x: 0.3, y: 0.4 }]) {
            const plan = normalizeDepth({ camera: { push: 0.04, truck, rise: 30 }, focus }, FPS, 120);
            const C = stageCover(plan, W, H, 1.4);
            for (let f = 0; f <= 120; f += 6) {
                const cam = depthCameraAt(plan, f);
                for (const p of PLANE_ORDER) {
                    const s = PLANE_SPEED[p];
                    const tl = planePoint(s, cam, plan, W, H, C, 0, 0), br = planePoint(s, cam, plan, W, H, C, W, H);
                    assert(tl.x <= 1e-6 && tl.y <= 1e-6 && br.x >= W - 1e-6 && br.y >= H - 1e-6, `truck ${truck} ${p} f${f}: ${JSON.stringify([tl, br])}`);
                }
            }
        }
    }
    const still = normalizeDepth({ camera: { truck: 0 } }, FPS, 90);
    assert(stageCover(still, W, H, 1.4) < 1.001, 'a push alone needs no cover (it only grows)');
});

Deno.test('the tilt cover: the rotated stage still fills the frame (perspective 1200 px)', () => {
    const P = DEPTH_RULES.camera.perspective;
    for (const deg of [4, 8, 10]) {
        for (const axis of ['x', 'y'] as const) {
            const s = tiltCover(deg, axis, W, H);
            const half = (axis === 'y' ? W : H) / 2, other = (axis === 'y' ? H : W) / 2;
            const a = (deg * Math.PI) / 180;
            // the far edge of the scaled stage, projected: it must reach the frame edge, and its height the frame's
            const z = half * s * Math.sin(a);
            const k = P / (P + z);
            assert(half * s * Math.cos(a) * k >= half - 1e-6, `${axis} ${deg}: far edge ${half * s * Math.cos(a) * k} < ${half}`);
            assert(other * s * k >= other - 1e-6, `${axis} ${deg}: far edge height`);
        }
    }
    assert(tiltCover(0, 'y', W, H) === 1, 'no tilt, no cover');
});

Deno.test('the floor: horizon at the distant speed, the feet row exactly with the subject, nearer rows faster', () => {
    const floor = { horizon: 0.55, feet: 0.9 };
    assert(near(floorSpeedAt(floor, 0.55), PLANE_SPEED.distant) && near(floorSpeedAt(floor, 0.9), 1) && floorSpeedAt(floor, 1) > 1, 'speeds');
    const plan = normalizeDepth({ camera: { push: 0.03, truck: 90, rise: 10 } }, FPS, 120);
    for (const f of [0, 40, 80, 120]) {
        const cam = depthCameraAt(plan, f);
        const m = floorMatrix(floor, cam, plan, W, H);
        for (const x of [100, 960, 1700]) {
            const y = 0.9 * H;
            const onFloor = { x: m.a * x + m.c * y + m.e, y: m.b * x + m.d * y + m.f };
            const onSubject = planePoint(1, cam, plan, W, H, 1, x, y);
            assert(near(onFloor.x, onSubject.x, 1e-6) && near(onFloor.y, onSubject.y, 1e-6), `f${f} x${x}: floor ${JSON.stringify(onFloor)} subject ${JSON.stringify(onSubject)}`);
            const hz = { x: m.a * x + m.c * 0.55 * H + m.e };
            const dist = planePoint(PLANE_SPEED.distant, cam, plan, W, H, 1, x, 0.55 * H);
            // the horizon row shifts like the distant plane (its scale is the subject's: within the push difference)
            assert(Math.abs(hz.x - dist.x) <= Math.abs(x - W / 2) * 0.03 + 1e-6, `horizon row ${hz.x} vs distant ${dist.x}`);
        }
    }
});

Deno.test('rack focus and the foreground crossing', () => {
    const p = normalizeDepth({ planes: ['far', 'middle', 'subject', 'foreground'], rack: { to: 'subject', at_s: 1, px: 4 }, occlusion: { at_s: 2, for_s: 2 } }, FPS, 150);
    assert(rackBlur(p, 'subject', 0) === 4 && rackBlur(p, 'foreground', 0) === 0, 'before: the subject soft');
    assert(rackBlur(p, 'subject', 60) === 0 && rackBlur(p, 'foreground', 60) === 4, 'after: the foreground soft');
    assert(rackBlur(p, 'far', 45) === 0, 'other planes untouched');
    const r = p.rack!;
    assert(r.frames >= 10 && r.frames <= 15, 'over 10-15 frames');
    assert(occlusionAt(p, 59) === null && occlusionAt(p, 121) === null, 'once, only in its window');
    const a = occlusionAt(p, 60)!, m = occlusionAt(p, 90)!, b = occlusionAt(p, 120)!;
    assert(a > 1.2 && b < -0.2 && Math.abs(m - 0.5) < 0.05, `crosses the frame: ${a} ${m} ${b}`);
    assert(normalizeDepth({ planes: ['far', 'subject'], rack: { to: 'foreground', at_s: 1 } }, FPS, 90).rack === null, 'no rack to a plane the scene lacks');
});

Deno.test('atmosphere: far planes lighter, lower contrast, tinted to the haze; alpha untouched', () => {
    const A = DEPTH_RULES.atmosphere;
    const haze = '#aabbdd';
    const far = atmosphereMatrix(A.far.haze, A.far.contrast, A.far.saturate, haze);
    assert(far.slice(15).join() === '0,0,0,1,0', 'alpha row');
    const dark: [number, number, number, number] = [0.05, 0.05, 0.1, 0.4], light: [number, number, number, number] = [0.9, 0.85, 0.8, 0.4];
    const d2 = applyColorMatrix(far, dark), l2 = applyColorMatrix(far, light);
    assert(d2[3] === 0.4 && l2[3] === 0.4, 'alpha kept');
    assert(d2[0] > dark[0] && d2[1] > dark[1], 'darks lifted (lighter)');
    assert(l2[0] - d2[0] < light[0] - dark[0], 'lower contrast');
    const id = atmosphereMatrix(0, 1, 1, haze);
    assert(id.every((v, i) => near(v, [1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0][i], 1e-5)), 'the subject plane: identity');
    const full = atmosphereMatrix(1, 1, 1, haze);
    const h = applyColorMatrix(full, [0.2, 0.9, 0.1, 1]);
    assert(near(h[0], 0xaa / 255, 1e-3) && near(h[2], 0xdd / 255, 1e-3), 'all haze = the haze color');
    assert(A.far.haze >= 0.05 && A.far.haze <= 0.15 && A.far.blur >= 1 && A.far.blur <= 2, 'the skill: 5-15 % haze, 1-2 px blur on plane 1');
    assert(A.far.haze > A.distant.haze && A.distant.haze > A.middle.haze && A.subject.haze === 0, 'the farther, the hazier');
});

Deno.test('the light flicker is gentle: within 3 %, slow, never a flash', () => {
    let lo = 1, hi = 0, turns = 0, dir = 0, prev = lightFlicker(0, FPS);
    for (let f = 1; f <= FPS * 20; f += 1) {
        const v = lightFlicker(f, FPS);
        lo = Math.min(lo, v); hi = Math.max(hi, v);
        assert(Math.abs(v - prev) < 0.004, `frame ${f}: a jump of ${Math.abs(v - prev)}`);
        const d = Math.sign(v - prev);
        if (d && dir && d !== dir) turns += 1;
        if (d) dir = d;
        prev = v;
    }
    assert(lo >= 1 - DEPTH_RULES.finish.flicker - 1e-9 && hi <= 1, `range ${lo}..${hi}`);
    assert(turns / 20 < 3, `${turns / 20} swings a second (3 flashes a second is the limit)`);
});

Deno.test('lights from a location: the key is the biggest spot, the rim on the other side, the bounce next', () => {
    const loc = { night: true, fog: { color: '#1b1a44' }, lights: [
        { x: 0.2, y: 0.3, r: 0.16, color: '#ffcf73' }, { x: 0.86, y: 0.46, r: 0.12, color: '#9be0e6' }, { x: 0.3, y: 0.7, r: 0.05, color: '#b07cff' }] };
    const L = lightsFromLocation(loc, W, H, 0.55);
    assert(L.key.color === '#ffcf73' && near(L.key.x, 0.2 * W), 'key');
    assert(L.rim.x > 0.55 * W, 'rim on the other side');
    assert(L.bounce?.color === '#b07cff', 'bounce');
    assert(L.ambient === '#1b1a44', 'night shade = the fog');
    const none = lightsFromLocation({ night: false, fog: { color: '#88aacc' }, lights: [] }, W, H);
    assert(none.key && none.rim && none.rim.x !== none.key.x, 'a day location still gets a key and a rim');
    const sh = contactShadow(900, 1000, 300, L.key);
    assert(sh.cx > 900 && sh.cy === 1000 && sh.opacity === DEPTH_RULES.light.shadow, 'the shadow falls away from the key');
});

// ── a small SVG filter emulator (premultiplied RGBA, sRGB, px = user space) ──────────────────────────────────────

type Img = { w: number; h: number; d: Float64Array };
const blank = (w: number, h: number): Img => ({ w, h, d: new Float64Array(w * h * 4) });
const hex = (c: string) => { const n = parseInt(c.slice(1), 16); return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255]; };

const run = (prims: FilterPrim[], src: Img, ox: number, oy: number): Img => {
    const res: Record<string, Img> = {};
    const alpha = blank(src.w, src.h);
    for (let i = 0; i < src.w * src.h; i += 1) alpha.d[i * 4 + 3] = src.d[i * 4 + 3];
    const get = (n: string | number | undefined, last: Img) => n === 'SourceGraphic' ? src : n === 'SourceAlpha' ? alpha : n === undefined ? last : res[String(n)];
    let last = src;
    const map = (a: Img, fn: (px: number[], i: number) => number[]) => { const o = blank(a.w, a.h); for (let i = 0; i < a.w * a.h; i += 1) o.d.set(fn(Array.from(a.d.slice(i * 4, i * 4 + 4)), i), i * 4); return o; };
    const blur = (a: Img, s: number) => {
        if (s <= 0) return a;
        const r = Math.ceil(s * 3), k: number[] = [];
        for (let i = -r; i <= r; i += 1) k.push(Math.exp(-(i * i) / (2 * s * s)));
        const sum = k.reduce((x, y) => x + y, 0);
        const pass = (b: Img, dx: number, dy: number) => { const o = blank(b.w, b.h);
            for (let y = 0; y < b.h; y += 1) for (let x = 0; x < b.w; x += 1) for (let c = 0; c < 4; c += 1) {
                let v = 0;
                for (let i = -r; i <= r; i += 1) { const xx = x + i * dx, yy = y + i * dy; if (xx >= 0 && yy >= 0 && xx < b.w && yy < b.h) v += b.d[(yy * b.w + xx) * 4 + c] * k[i + r]; }
                o.d[(y * b.w + x) * 4 + c] = v / sum;
            } return o; };
        return pass(pass(a, 1, 0), 0, 1);
    };
    for (const p of prims) {
        const A = p.attrs;
        let o: Img;
        if (p.tag === 'feColorMatrix') {
            const m = String(A.values).split(/\s+/).map(Number);
            o = map(get(A.in, last), (px) => { const a = px[3]; const u = a > 0 ? [px[0] / a, px[1] / a, px[2] / a, a] : [0, 0, 0, 0];
                const r = [0, 1, 2, 3].map((k) => Math.min(1, Math.max(0, m[k * 5] * u[0] + m[k * 5 + 1] * u[1] + m[k * 5 + 2] * u[2] + m[k * 5 + 3] * u[3] + m[k * 5 + 4])));
                return [r[0] * r[3], r[1] * r[3], r[2] * r[3], r[3]]; });
        } else if (p.tag === 'feGaussianBlur') {
            o = blur(get(A.in, last), Number(A.stdDeviation));
        } else if (p.tag === 'feDiffuseLighting') {
            const inp = get(A.in, last), ss = Number(A.surfaceScale), kd = Number(A.diffuseConstant), col = hex(String(A['lighting-color']));
            const L = p.children![0].attrs;
            const Az = (x: number, y: number) => inp.d[(Math.min(inp.h - 1, Math.max(0, y)) * inp.w + Math.min(inp.w - 1, Math.max(0, x))) * 4 + 3];
            o = blank(inp.w, inp.h);
            for (let y = 0; y < inp.h; y += 1) for (let x = 0; x < inp.w; x += 1) {
                const sx = (Az(x + 1, y - 1) + 2 * Az(x + 1, y) + Az(x + 1, y + 1)) - (Az(x - 1, y - 1) + 2 * Az(x - 1, y) + Az(x - 1, y + 1));
                const sy = (Az(x - 1, y + 1) + 2 * Az(x, y + 1) + Az(x + 1, y + 1)) - (Az(x - 1, y - 1) + 2 * Az(x, y - 1) + Az(x + 1, y - 1));
                let nx = -ss * sx / 4, ny = -ss * sy / 4, nz = 1; const nn = Math.hypot(nx, ny, nz); nx /= nn; ny /= nn; nz /= nn;
                const ux = x + ox + 0.5, uy = y + oy + 0.5, z = ss * Az(x, y);
                let lx = Number(L.x) - ux, ly = Number(L.y) - uy, lz = Number(L.z) - z; const ln = Math.hypot(lx, ly, lz); lx /= ln; ly /= ln; lz /= ln;
                const ndl = Math.max(0, nx * lx + ny * ly + nz * lz) * kd;
                o.d.set([Math.min(1, ndl * col[0]), Math.min(1, ndl * col[1]), Math.min(1, ndl * col[2]), 1], (y * inp.w + x) * 4);
            }
        } else if (p.tag === 'feComposite') {
            const a = get(A.in, last), b = get(A.in2, last);
            o = map(a, (px, i) => { const q = Array.from(b.d.slice(i * 4, i * 4 + 4));
                if (A.operator === 'in') return px.map((v) => v * q[3]);
                if (A.operator === 'out') return px.map((v) => v * (1 - q[3]));
                const [k1, k2, k3, k4] = [A.k1, A.k2, A.k3, A.k4].map(Number);
                return px.map((v, c) => Math.min(1, Math.max(0, k1 * v * q[c] + k2 * v + k3 * q[c] + k4))); });
        } else if (p.tag === 'feBlend') {
            const a = get(A.in, last), b = get(A.in2, last);
            o = map(a, (px, i) => { const q = Array.from(b.d.slice(i * 4, i * 4 + 4)); return px.map((v, c) => v + q[c] - v * q[c]); });
        } else if (p.tag === 'feOffset') {
            const a = get(A.in, last), dx = Math.round(Number(A.dx)), dy = Math.round(Number(A.dy));
            o = blank(a.w, a.h);
            for (let y = 0; y < a.h; y += 1) for (let x = 0; x < a.w; x += 1) { const xx = x - dx, yy = y - dy; if (xx >= 0 && yy >= 0 && xx < a.w && yy < a.h) o.d.set(a.d.slice((yy * a.w + xx) * 4, (yy * a.w + xx) * 4 + 4), (y * a.w + x) * 4); }
        } else if (p.tag === 'feFlood') {
            const c = hex(String(A['flood-color'])), op = Number(A['flood-opacity']);
            o = map(src, () => [c[0] * op, c[1] * op, c[2] * op, op]);
        } else throw new Error(`emulator: ${p.tag}`);
        if (A.result) res[String(A.result)] = o;
        last = o;
    }
    return last;
};

// a figure: an upright ellipse of mid grey in a 40 x 60 box; the filter region is the box plus margins
const figure = () => {
    const box = { x: 500, y: 300, w: 40, h: 60 };
    const lights: SceneLights = { key: { x: 300, y: 300, color: '#ffc070' }, rim: { x: 900, y: 280, color: '#9fc0ff' }, bounce: null, ambient: '#2a3a7a' };
    const f = litFilter({ box, lights, frameHeight: 1080 });
    const ox = Math.round(f.region.x), oy = Math.round(f.region.y), w = Math.round(f.region.w), h = Math.round(f.region.h);
    const src = blank(w, h);
    const inside = (x: number, y: number) => ((x + ox + 0.5 - 20) / 18) ** 2 + ((y + oy + 0.5 - 30) / 28) ** 2 <= 1;
    for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) if (inside(x, y)) src.d.set([0.5, 0.5, 0.5, 1], (y * w + x) * 4);
    return { box, lights, f, ox, oy, w, h, src, inside };
};

Deno.test('the light filter: nothing lands outside the character, its alpha is kept', () => {
    const { f, ox, oy, w, h, src, inside } = figure();
    const out = run(f.prims, src, ox, oy);
    let spill = 0, kept = 0;
    for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
        const i = (y * w + x) * 4;
        if (!inside(x, y)) spill = Math.max(spill, out.d[i], out.d[i + 1], out.d[i + 2], out.d[i + 3]);
        else kept = Math.max(kept, Math.abs(out.d[i + 3] - src.d[i + 3]));
    }
    assert(spill === 0, `light outside the alpha: ${spill}`);
    assert(kept < 1e-9, `alpha changed inside: ${kept}`);
    // the last step is the mask, and every light pass goes through SourceAlpha
    const last = f.prims[f.prims.length - 1];
    assert(last.tag === 'feComposite' && last.attrs.operator === 'in' && last.attrs.in2 === 'SourceAlpha', 'ends masked to SourceAlpha');
    // light multiplies color: the lit image is the (opaque) source times the light map, never light added on its own
    const lit = f.prims.find((q) => q.attrs.result === 'lit0');
    assert(lit && lit.attrs.in === 'opq' && Number(lit.attrs.k1) === 2 && Number(lit.attrs.k2) === 0 && Number(lit.attrs.k3) === 0, 'source x map');
});

Deno.test('the light filter: the key side is brighter and warm, the shade side cool, the rim on the edge facing its light', () => {
    const { f, ox, oy, w, h, src, inside } = figure();
    const out = run(f.prims, src, ox, oy);
    const px = (x: number, y: number) => { const i = (y * w + x) * 4, a = out.d[i + 3]; return [out.d[i] / a, out.d[i + 1] / a, out.d[i + 2] / a]; };
    const row = Math.round(30 - oy);
    const xs: number[] = [];
    for (let x = 0; x < w; x += 1) if (inside(x, row)) xs.push(x);
    const left = xs[0], right = xs[xs.length - 1];
    const keySide = px(left + 3, row), shadeSide = px(right - 8, row), rimEdge = px(right, row), keyEdge = px(left, row);
    const lum = (c: number[]) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
    assert(lum(keySide) > lum(shadeSide) + 0.05, `key side ${lum(keySide)} vs shade side ${lum(shadeSide)}`);
    assert(keySide[0] > keySide[2], `the key side is warm (the key's color): ${keySide}`);
    assert(shadeSide[2] - shadeSide[0] > keySide[2] - keySide[0] + 0.05, `the shade side leans to the cool ambient: ${shadeSide} vs ${keySide}`);
    assert(lum(shadeSide) < 0.5, `the shade side is darker than drawn (0.5 grey): ${lum(shadeSide)}`);
    assert(rimEdge[2] > shadeSide[2] + 0.1, `a rim on the right edge (rim light on the right): ${rimEdge} vs ${shadeSide}`);
    assert(rimEdge[2] - rimEdge[0] > keyEdge[2] - keyEdge[0], 'the rim is the rim light\'s (cool) color, not on the key edge');
});

Deno.test('batch 2: a walker\'s planted foot stays planted under the 2.5D camera (the feet row moves exactly like the subject)', () => {
    // a foot planted at stage x (the subject plane, camera at rest) and the floor point under it stay one point on screen
    // in every frame of a push + truck + rise: the natural walk's foot lock holds on the Depth stage too
    for (const feet of [0.78, 0.86, 0.93]) {
        const floor = { horizon: 0.42, feet };
        const plan = normalizeDepth({ camera: { push: 0.035, truck: 120, rise: 20 } }, FPS, 240);
        for (let f = 0; f <= 240; f += 7) {
            const cam = depthCameraAt(plan, f);
            const m = floorMatrix(floor, cam, plan, W, H);
            for (const x of [100, 700, 1500, 1880]) {
                const y = feet * H;
                const t = planeTransform(PLANE_SPEED.subject, cam, W);
                const fx = plan.focus.x * W, fy = plan.focus.y * H;
                const sx = fx + t.scale * (x - fx) + t.x, sy = fy + t.scale * (y - fy) + t.y;
                const fl = applyMatrix(m, x, y);
                assert(near(sx, fl.x, 1e-6) && near(sy, fl.y, 1e-6), `frame ${f} x ${x}: foot (${sx}, ${sy}) vs floor (${fl.x}, ${fl.y})`);
            }
        }
    }
});
