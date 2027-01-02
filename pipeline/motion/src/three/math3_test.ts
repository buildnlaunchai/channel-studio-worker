// Look: 3D maths. Run: deno test --no-check pipeline/motion/src/three/math3_test.ts
import { alongPath, camAtKeys, camOfMove, clamp, fbm, focusOf, gaitPose, handheld3, legDrop, MOVES3, noise2, ridge, rnd, type V3 } from './math3.ts';

const ok = (c: unknown, m: string) => { if (!c) throw new Error(m); };
const near = (a: number, b: number, e = 1e-6) => Math.abs(a - b) <= e;

Deno.test('random and noise are steady and in range', () => {
    let lo = 1, hi = 0;
    for (let i = 0; i < 4000; i++) { const r = rnd(i); lo = Math.min(lo, r); hi = Math.max(hi, r); ok(r === rnd(i), 'steady'); }
    ok(lo < 0.01 && hi > 0.99, `spread ${lo}..${hi}`);
    for (let i = 0; i < 400; i++) ok(Math.abs(noise2(i * 0.37, i * 0.11)) <= 1, 'noise range');
});

Deno.test('the camera passes through every key, never jumps and never overshoots', () => {
    const keys = [{ f: 0, pos: [0, 2, 10] as V3, look: [0, 0, 0] as V3 }, { f: 40, pos: [5, 4, 8] as V3, look: [0, 1, 0] as V3 },
        { f: 100, pos: [9, 4, 2] as V3, look: [0, 1, 0] as V3, fov: 30 }];
    for (const k of keys) camAtKeys(keys, k.f).pos.forEach((v, i) => ok(near(v, k.pos[i]), `key ${k.f}`));
    let prev = camAtKeys(keys, 0);
    for (let f = 1; f <= 100; f++) {
        const c = camAtKeys(keys, f);
        ok(Math.hypot(...c.pos.map((v, i) => v - prev.pos[i])) < 0.4, `jump at ${f}`);
        ok(c.pos[1] <= 4 + 1e-9 && c.pos[0] <= 9 + 1e-9, `overshoot at ${f}`);
        prev = c;
    }
    ok(camAtKeys(keys, -5).pos[2] === 10 && camAtKeys(keys, 500).fov === 30, 'held at the ends');
});

Deno.test('every named move is finite; a dolly in gets closer; a dolly zoom keeps the subject size', () => {
    const dist = (c: { pos: V3; look: V3 }) => Math.hypot(...c.pos.map((v, i) => v - c.look[i]));
    for (const type of MOVES3) for (const t of [0, 0.5, 1]) ok([...camOfMove({ type }, t).pos].every(Number.isFinite), type);
    ok(dist(camOfMove({ type: 'dolly_in' }, 1)) < dist(camOfMove({ type: 'dolly_in' }, 0)), 'closer');
    const size = (t: number) => { const c = camOfMove({ type: 'dolly_zoom', height: 0 }, t); return dist(c) * Math.tan((c.fov * Math.PI) / 360); };
    ok(near(size(0), size(1), 1e-6), 'same size');
    const s = camOfMove({ type: 'still' }, 0.2);
    ok(handheld3(s, 10, 30, 0) === s, 'no hand, no change');
});

Deno.test('ridges and hills stay in range and differ by seed', () => {
    let top = 0, same = 0;
    for (let a = 0; a < 200; a++) { const r = ridge(a * 0.31, a * 0.17, 3); top = Math.max(top, r); ok(r >= 0 && r <= 1.0001, `ridge ${r}`); if (near(fbm(a * 0.3, 1, 1), fbm(a * 0.3, 1, 2), 1e-3)) same++; }
    ok(top > 0.4 && same < 20, `top ${top}, same ${same}`);
});

Deno.test('two people with their own walk do not move the same way', () => {
    const a = gaitPose('walk', 0.6, 1.75), b = gaitPose('walk', 0.6, 1.75, { stride: 0.7, arms: 0.3, lean: 5 });
    ok(Math.abs(a.legL.hip - b.legL.hip) > 1 && b.lean > a.lean, 'different');
});

Deno.test('a walk swings the legs against each other and always has a foot near the floor', () => {
    for (const g of ['walk', 'run'] as const) for (let d = 0; d < 4; d += 0.1) {
        const p = gaitPose(g, d, 1.75);
        ok(near(p.legL.hip, -p.legR.hip, 1e-6), 'opposite legs');
        ok(Math.max(legDrop(p.legL, 0.42, 0.42), legDrop(p.legR, 0.42, 0.42)) > 0.55, `${g} foot at ${d}`);
    }
});

Deno.test('a path: start, end, and the way it faces', () => {
    const p: V3[] = [[0, 0, 0], [0, 0, 10], [10, 0, 10]];
    ok(alongPath(p, 0).at[2] === 0 && near(alongPath(p, 15).at[0], 5) && alongPath(p, 99).at[0] === 10, 'places');
    ok(near(alongPath(p, 5).turn, 0) && near(alongPath(p, 15).turn, Math.PI / 2) && alongPath(p, 0).length === 20, 'turns');
    ok(clamp(4) === 1, 'clamp');
});

Deno.test('the lens focuses on a place, a distance or where the camera looks', () => {
    const cam = { pos: [0, 0, 10] as V3, look: [0, 0, 4] as V3, fov: 40, roll: 0 };
    ok(near(focusOf({}, cam), 6), 'where it looks');
    ok(near(focusOf({ focus: [3, 0, 2] }, cam), 8), 'the depth of a place beside the axis');
    ok(near(focusOf({ focus: 2.5 }, cam), 2.5), 'metres');
    ok(focusOf({ focus: [0, 0, 20] }, cam) > 0, 'never behind the camera');
});
