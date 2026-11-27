// location-core (hub batch 1, phase 5): a channel's background drawn as plates. Run:
//   deno test --no-check --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/location-core_test.ts
// (tools/tests/test_backgrounds.py runs it when deno is installed.)
// The lights only breathe slowly (never a flash), a plate's edge never shows at any camera, characters stand on
// the floor band and get smaller toward the back, and the plate renders every layer with the cast between the
// ground and the foreground prop.
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { BACK_SCALE, LIGHT_PERIOD_MIN, LocationPlate, OVERSCAN, PAN, TRACK_MAX, followShift, groundAt, lightLevel, placeOnGround, plateMargins, plateTransform, type Location } from './location-core.tsx';

const assert = (ok: unknown, msg: string) => { if (!ok) throw new Error(msg); };
const LOC: Location = {
    schema: 'caparison.location/1', key: 'pizzeria_street', name: 'Pizzeria street', size: [1920, 1080],
    layers: [{ id: 'sky', file: 'sky.png', depth: 0.08 }, { id: 'mid', file: 'mid.png', depth: 0.35 }, { id: 'ground', file: 'ground.png', depth: 1 },
             { id: 'fore', file: 'fore.png', depth: 1.4 }],
    horizon: 0.55, floor: { back: 0.604, front: 0.973 }, fog: { color: '#1b1a44', amount: 0.35 }, night: true,
    lights: [{ x: 0.39, y: 0.24, r: 0.09, color: '#ff5fb0' }, { x: 0.86, y: 0.46, r: 0.16, color: '#9be0e6' }],
};

Deno.test('the lights breathe slowly: never more than one swing in LIGHT_PERIOD_MIN seconds, never dark', () => {
    const fps = 30;
    for (let i = 0; i < 8; i += 1) {
        let turns = 0, prev = lightLevel(i, 0, fps), dir = 0;
        for (let f = 1; f <= fps * 10; f += 1) {
            const v = lightLevel(i, f, fps);
            assert(v >= 0.6 - 1e-9 && v <= 1 + 1e-9, `light ${i} level ${v}`);
            const d = Math.sign(v - prev);
            if (d && dir && d !== dir) turns += 1;
            if (d) dir = d;
            prev = v;
        }
        // a flash is a pair of opposite changes: at most 3 a second is the limit; a breath is far slower
        assert(turns / 10 <= 2 / LIGHT_PERIOD_MIN + 0.1, `light ${i}: ${turns} turns in 10 s`);
    }
});

Deno.test('a plate never shows its edge at any pan or push', () => {
    const W = 1920;
    for (const depth of [0.08, 0.35, 1, 1.4]) {
        for (const pan of [-1, -0.5, 0, 0.5, 1]) {
            for (const push of [0, 1]) {
                const t = plateTransform(depth, { pan, push }, W);
                const spare = ((t.scale - 1) * W) / 2;          // how far the scaled plate reaches past each side
                assert(Math.abs(t.x) <= spare + 1e-6, `depth ${depth} pan ${pan} push ${push}: shift ${t.x} > spare ${spare}`);
            }
        }
    }
    assert(Math.abs(plateTransform(1.4, { pan: 1 }, W).x) > Math.abs(plateTransform(0.08, { pan: 1 }, W).x) * 10, 'the foreground moves far more than the sky');
    assert(Math.abs(plateTransform(1, { pan: 1 }, W).x + PAN * W) < 1e-6, 'a pan of 1 moves the ground by PAN of the width');
});

Deno.test('characters stand on the floor band, smaller at the back, and move with the ground', () => {
    const back = groundAt(LOC, 0, 1080), front = groundAt(LOC, 1, 1080);
    assert(Math.abs(back.y - LOC.floor.back * 1080) < 1e-6 && Math.abs(front.y - LOC.floor.front * 1080) < 1e-6, 'the floor band');
    assert(Math.abs(back.scale - BACK_SCALE) < 1e-9 && front.scale === 1 && back.person < front.person, 'smaller at the back');
    const still = placeOnGround(LOC, undefined, 1920, 1080, 0.5, 0.5);
    const panned = placeOnGround(LOC, { pan: 1 }, 1920, 1080, 0.5, 0.5);
    assert(panned.x < still.x, 'a pan right moves the ground (and who stands on it) left');
});

Deno.test('the plate draws its layers in order with the cast between the ground and the foreground prop', () => {
    const html = renderToStaticMarkup(React.createElement(LocationPlate, {
        location: LOC, assetUrl: (f: string) => `/loc/${f}`, frame: 12, width: 960, height: 540, camera: { pan: 0.3 },
        children: React.createElement('i', { id: 'cast' }),
    }));
    const at = (s: string) => html.indexOf(s);
    assert(at('/loc/sky.png') < at('/loc/mid.png') && at('/loc/mid.png') < at('/loc/ground.png'), 'sky, mid, ground');
    assert(at('/loc/ground.png') < at('id="cast"') && at('id="cast"') < at('/loc/fore.png'), 'the cast between the ground and the foreground');
    assert(html.includes('radial-gradient(circle, rgba(255, 95, 176'), 'the neon glows in its own color');
    assert(html.includes('data-location="pizzeria_street"'), 'tagged');
    const day = renderToStaticMarkup(React.createElement(LocationPlate, { location: { ...LOC, night: false, lights: [] }, assetUrl: (f: string) => f, frame: 0, width: 960, height: 540, fog: 0 }));
    assert(!day.includes('radial-gradient(circle'), 'no lights by day');
});

// ── hub batch 3: overscan (no dark strip at the frame's edge) and a camera that tracks a walk ──
Deno.test('overscan: at every pan, push and tracking shift, every plate reaches past every edge by the margin', () => {
    const W = 1920, H = 1080;
    for (const depth of [0.08, 0.35, 1, 1.4]) {
        for (const pan of [-1, 0, 1]) {
            for (const reach of [0, 200, TRACK_MAX * W]) {
                for (const shift of [-reach, 0, reach]) {
                    const m = plateMargins(depth, { pan, push: 0, shift, reach }, W, H, LOC.horizon);
                    for (const [side, v] of Object.entries(m)) {
                        assert(v >= OVERSCAN * W * 0.99 * (side === 'left' || side === 'right' ? 1 : 0.5), `depth ${depth} pan ${pan} shift ${shift}: ${side} margin ${v.toFixed(1)} px`);
                    }
                }
            }
        }
    }
});

Deno.test('tracking: the camera follows a walk across the frame smoothly, keeps the walker in frame, never overshoots', () => {
    const W = 1920;
    const xAt = (f: number) => (f < 20 ? 300 : f > 200 ? 1650 : 300 + ((f - 20) / 180) * 1350);   // a walk from left to right
    const reach = TRACK_MAX * W;
    let last = followShift(xAt, 0, { width: W, reach }), lastV = 0;
    for (let f = 1; f <= 260; f++) {
        const s = followShift(xAt, f, { width: W, reach });
        assert(Math.abs(s) <= reach + 1e-9, 'within reach');
        const v = s - last;
        assert(Math.abs(v - lastV) < 2.5, `f${f}: the camera jerks (${(v - lastV).toFixed(2)} px/frame²)`);
        lastV = v; last = s;
        const t = plateTransform(1, { shift: s, reach }, W);
        const onScreen = W / 2 + (xAt(f) - W / 2) * t.scale + t.x;   // the walker's feet on screen
        assert(onScreen > 0.12 * W && onScreen < 0.88 * W, `f${f}: the walker at ${onScreen.toFixed(0)} px leaves the frame`);
    }
    assert(followShift(xAt, 60, { width: W }) > followShift(xAt, 0, { width: W }) + 50, 'the camera moves the way they walk');
    assert(followShift(xAt, 260, { width: W }) <= reach + 1e-9 && followShift(xAt, 260, { width: W }) > reach * 0.9, 'and settles');
});
