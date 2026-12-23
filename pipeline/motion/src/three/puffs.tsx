// Look: 3D: soft things. Clouds, smoke, dust, snow and rain are many soft puffs that always face the camera, lit by the
// shot's sun and lost in its haze. One draw call, sorted back to front, the same in every browser tab.
import React, { useEffect, useMemo } from 'react';
import * as THREE from 'three';
import { useWorld } from './world';
import { clamp, noise2, rnd, type V3 } from './math3';

export type Puff = { at: V3; size: number; alpha?: number; color?: string; seed?: number; stretch?: number };
const V = `attribute vec3 iAt; attribute vec4 iS; attribute vec3 iC; uniform float round_; varying vec2 vUv; varying vec4 vS; varying vec3 vC; varying float vD; varying vec3 vR, vU, vF;
void main(){ vUv = uv * 2.0 - 1.0; vS = iS; vC = iC;
  vR = vec3(viewMatrix[0][0], viewMatrix[1][0], viewMatrix[2][0]); vU = vec3(viewMatrix[0][1], viewMatrix[1][1], viewMatrix[2][1]); vF = vec3(viewMatrix[0][2], viewMatrix[1][2], viewMatrix[2][2]);
  float a = round_ * iS.z * 6.2831; vec2 p = mat2(cos(a), sin(a), -sin(a), cos(a)) * (position.xy * vec2(1.0, iS.w));
  vec4 mv = viewMatrix * vec4(iAt, 1.0); mv.xy += p * iS.x; vD = -mv.z; gl_Position = projectionMatrix * mv; }`;
const F = `varying vec2 vUv; varying vec4 vS; varying vec3 vC; varying float vD; varying vec3 vR, vU, vF; uniform vec3 sun, sunCol, skyCol, lowCol, fogCol; uniform float density, wisp, nearFade, round_;
float h(vec2 p){ return fract(sin(dot(p, vec2(41.3, 289.1))) * 45758.5); }
float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f); return mix(mix(h(i), h(i+vec2(1,0)), f.x), mix(h(i+vec2(0,1)), h(i+vec2(1,1)), f.x), f.y); }
void main(){ float r = length(vUv); if (r > 1.0) discard;
  float a = 1.0 - smoothstep(0.1, 1.0, r);
  if (wisp > 0.0) { vec2 q = vUv * 1.7 + vS.z * 91.0; float f = n(q) * 0.5 + n(q * 2.3) * 0.28 + n(q * 5.1) * 0.15 + n(q * 11.0) * 0.07; a *= smoothstep(0.18, 0.72, f * wisp + a * 1.05 - r * 0.35 + (1.0 - wisp) * 0.4); }
  float fog = 1.0 - exp(-density * density * vD * vD);
  a *= vS.y * smoothstep(0.0, nearFade, vD); if (a < 0.003) discard;
  vec2 e = vUv; float c = 6.2831 * vS.z * round_; e = mat2(cos(c), sin(c), -sin(c), cos(c)) * e;
  vec3 N = normalize(vR * e.x + vU * e.y + vF * sqrt(max(0.05, 1.0 - r * r)));
  float l = clamp(dot(N, sun) * 0.5 + 0.5, 0.0, 1.0), up = N.y * 0.5 + 0.5;
  float back = pow(max(0.0, dot(-vF, sun)), 5.0) * (1.0 - a) * 0.7;
  vec3 col = vC * (mix(lowCol, skyCol, up) + sunCol * (l * l + back));
  gl_FragColor = vec4(mix(col, fogCol, fog), a);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;
/** Any soft puffs you like: a list of places and sizes (metres) made from the frame. `wisp` 0 = round dots, 1 = torn smoke. */
export const Puffs: React.FC<{ list: Puff[]; wisp?: number; color?: string; light?: number; nearFade?: number; turning?: boolean; order?: number }> = ({ list, wisp = 1, color = '#ffffff', light = 1, nearFade = 1, turning = true, order = 5 }) => {
    const w = useWorld();
    const mat = useMemo(() => new THREE.ShaderMaterial({
        vertexShader: V, fragmentShader: F, transparent: true, depthWrite: false,
        uniforms: { sun: { value: w.sun }, sunCol: { value: new THREE.Color(w.mood.sun).multiplyScalar(w.mood.sunPower * 0.24 * light) }, skyCol: { value: new THREE.Color(w.mood.top).lerp(new THREE.Color('#ffffff'), 0.35).multiplyScalar(0.62 * w.mood.fill * light) },
            lowCol: { value: new THREE.Color(w.mood.horizon).lerp(new THREE.Color(w.mood.top), 0.45).multiplyScalar(0.42 * light) }, fogCol: { value: w.fog }, density: { value: w.density }, wisp: { value: wisp }, nearFade: { value: nearFade }, round_: { value: turning ? 1 : 0 } },
    }), [w.sun, w.mood, w.fog, w.density, wisp, light, nearFade, turning]);
    const geo = useMemo(() => {
        const [cx, cy, cz] = w.cam.pos;
        const far = (p: Puff) => (p.at[0] - cx) ** 2 + (p.at[1] - cy) ** 2 + (p.at[2] - cz) ** 2;
        const s = list.filter((p) => p.size > 0 && (p.alpha ?? 1) > 0.002).map((p) => ({ p, d: far(p) })).sort((a, b) => b.d - a.d).map((x) => x.p);
        const g = new THREE.InstancedBufferGeometry(), q = new THREE.PlaneGeometry(2, 2);
        g.index = q.index; g.setAttribute('position', q.getAttribute('position')); g.setAttribute('uv', q.getAttribute('uv'));
        const at = new Float32Array(s.length * 3), sz = new Float32Array(s.length * 4), co = new Float32Array(s.length * 3), c = new THREE.Color();
        s.forEach((p, i) => { at.set(p.at, i * 3); sz.set([p.size, p.alpha ?? 1, p.seed ?? rnd(i), p.stretch ?? 1], i * 4); c.set(p.color ?? color); co.set([c.r, c.g, c.b], i * 3); });
        g.setAttribute('iAt', new THREE.InstancedBufferAttribute(at, 3)); g.setAttribute('iS', new THREE.InstancedBufferAttribute(sz, 4)); g.setAttribute('iC', new THREE.InstancedBufferAttribute(co, 3));
        g.instanceCount = s.length;
        return g;
    }, [list, color, w.frame]); // eslint-disable-line react-hooks/exhaustive-deps
    useEffect(() => () => geo.dispose(), [geo]);
    return <mesh geometry={geo} material={mat} frustumCulled={false} renderOrder={order} />;
};

/** Heaped clouds: `count` of them over an area (metres), flat underneath, drifting with `wind` (metres a second). */
export const Clouds: React.FC<{ count: number; area: number; height: number; size: number; /** how tall a heap is: 0.2 = a flat sheet, 1.5 = a tower */ heap?: number; at?: V3; wind?: V3; seed?: number; alpha?: number; clear?: number; color?: string }> = ({ count, area, height, size, heap: tall = 0.75, at = [0, 0, 0], wind = [4, 0, 0], seed = 1, alpha = 0.9, clear = 0, color }) => {
    const { frame, fps } = useWorld();
    const still = useMemo(() => {
        const out: Puff[] = [];
        for (let i = 0; i < count; i++) {
            const r = (k: number) => rnd(seed * 7919 + i * 131 + k);
            const far = Math.sqrt(clear * clear + r(2) * (area * area - clear * clear)), dir = r(1) * Math.PI * 2;   // `clear` metres stay open in the middle
            const cx = Math.cos(dir) * far, cz = Math.sin(dir) * far, cy = height + (r(3) - 0.5) * size, s = size * (0.6 + r(4) * 0.9), n = 26;
            for (let j = 0; j < n; j++) {
                const q = (k: number) => rnd(seed * 104729 + i * 997 + j * 13 + k);
                const a = q(1) * Math.PI * 2, d = Math.sqrt(q(2)), heap = 1 - d * d;
                out.push({ at: [cx + Math.cos(a) * d * s * 1.5, cy + q(3) * heap * s * tall, cz + Math.sin(a) * d * s], size: s * (0.28 + 0.34 * heap * (0.6 + q(4) * 0.6)), alpha: alpha * (0.55 + 0.45 * heap), seed: q(5) });
            }
        }
        return out;
    }, [count, area, height, size, seed, alpha, clear, tall]);
    const t = frame / fps;
    const list = useMemo(() => still.map((p) => ({ ...p, at: [p.at[0] + at[0] + wind[0] * t, p.at[1] + at[1] + wind[1] * t, p.at[2] + at[2] + wind[2] * t] as V3 })), [still, t, at[0], at[1], at[2], wind[0], wind[1], wind[2]]); // eslint-disable-line react-hooks/exhaustive-deps
    return <Puffs list={list} color={color} nearFade={size * 0.5} />;
};

/** Smoke, dust, steam or a vapour trail behind a moving thing. `from(f)` = where it comes out at frame f (null = nothing then). */
export const Trail: React.FC<{ from: (frame: number) => V3 | null; life?: number; every?: number; size?: number; grow?: number; rise?: number; drift?: V3; spread?: number; alpha?: number; color?: string; seed?: number; light?: number }> = ({ from, life = 2.5, every = 0.5, size = 0.5, grow = 4, rise = 0.6, drift = [0, 0, 0], spread = 0.4, alpha = 0.5, color = '#ffffff', seed = 1, light = 1 }) => {
    const { frame, fps } = useWorld();
    const list: Puff[] = [];
    const last = Math.floor(frame / every);
    for (let i = Math.ceil(Math.max(0, frame - life * fps) / every); i <= last; i++) {
        const born = i * every, p = from(born);
        if (!p) continue;
        const age = (frame - born) / fps, t = age / life, q = (k: number) => rnd(seed * 7907 + i * 17 + k) - 0.5, out = Math.sqrt(t) * spread * 2;
        list.push({ at: [p[0] + q(1) * out + drift[0] * age, p[1] + Math.abs(q(2)) * out * 0.7 + rise * age, p[2] + q(3) * out + drift[2] * age], size: size * (1 + grow * Math.sqrt(t)) * (0.75 + q(4) * 0.5), alpha: alpha * clamp(t * 12) * (1 - t) ** 1.3, seed: q(5) + 0.5 });
    }
    return <Puffs list={list} color={color} light={light} nearFade={size * 2} />;
};

/** Snow, rain, dust or embers in the air round the camera. `amount` 0..1. */
export const Weather: React.FC<{ kind: 'snow' | 'rain' | 'dust' | 'embers'; color?: string; amount?: number; box?: number; seed?: number; wind?: number }> = ({ kind, color, amount = 0.6, box = 26, seed = 4, wind = 1 }) => {
    const { cam, frame, fps } = useWorld();
    const K = { snow: { n: 1500, fall: 1.5, size: 0.034, a: 0.9, c: '#ffffff', s: 1 }, rain: { n: 1600, fall: 13, size: 0.006, a: 0.4, c: '#dbe7f5', s: 42 }, dust: { n: 420, fall: 0.06, size: 0.012, a: 0.5, c: '#ffedd0', s: 1 }, embers: { n: 260, fall: -1.1, size: 0.018, a: 1, c: '#ff8a3a', s: 1 } }[kind];
    const t = frame / fps, list: Puff[] = [], wrap = (v: number, c: number) => c + ((((v - c) % box) + box * 1.5) % box) - box / 2;
    for (let i = 0; i < K.n * amount; i++) {
        const r = (k: number) => rnd(seed * 6151 + i * 7 + k);
        const sway = kind === 'rain' ? 0 : noise2(t * 0.5 + r(4) * 50, i * 0.7, seed) * 0.7;
        list.push({ at: [wrap(r(1) * box + t * wind * 0.8 + sway, cam.pos[0]), wrap(r(2) * box - t * K.fall * (0.7 + r(5) * 0.6), cam.pos[1]), wrap(r(3) * box + sway, cam.pos[2])], size: K.size * (0.6 + r(6) * 0.9), alpha: K.a, stretch: K.s });
    }
    return <Puffs list={list} wisp={0} color={color ?? K.c} nearFade={1.2} turning={false} light={kind === 'embers' ? 3 : 1.5} order={8} />;
};
