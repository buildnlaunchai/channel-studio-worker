// Look: 3D: ways to MAKE a solid, never ready things. A plane, a house, a car, a tree or a lamp is designed for the one
// video that needs it, from its story, and built from these (and any three.js geometry). Nothing here has a look of its own.
import React, { useLayoutEffect, useMemo, useRef } from 'react';
import * as THREE from 'three';
import { Mat, type Finish } from './world';
import { clamp, fbm, mix, rnd, type V3 } from './math3';

/** A round body turned from a profile: [distance from the nose, radius][] along +z → −z. */
export const Turned: React.FC<{ profile: [number, number][]; color: string; is?: Finish; squash?: number; at?: V3; steps?: number }> = ({ profile, color, is = 'paint', squash = 1, at = [0, 0, 0], steps = 48 }) => {
    const geo = useMemo(() => {
        const curve = new THREE.CatmullRomCurve3(profile.map(([z, r]) => new THREE.Vector3(r, z, 0)), false, 'centripetal');
        const g = new THREE.LatheGeometry(curve.getPoints(steps * 2).map((p) => new THREE.Vector2(Math.max(0, p.x), p.y)), steps);
        g.rotateX(Math.PI / 2); g.scale(1, squash, 1); g.computeVertexNormals(); return g;
    }, [JSON.stringify(profile), squash, steps]); // eslint-disable-line react-hooks/exhaustive-deps
    return <mesh geometry={geo} position={at} castShadow receiveShadow><Mat color={color} is={is} double /></mesh>;
};
/** A wing or fin with a real aerofoil: root and tip chords as [front z, back z], span, thickness, rise of the tip. */
export const Wing: React.FC<{ root: [number, number]; tip: [number, number]; span: number; thick?: number; rise?: number; at?: V3; upright?: boolean; both?: boolean; color: string; tipColor?: string; is?: Finish }> = ({ root, tip, span, thick = 0.1, rise = 0, at = [0, 0, 0], upright, both = !upright, color, tipColor, is = 'paint' }) => {
    const make = (from: number, to: number) => {
        const N = 14, S = 6, pos: number[] = [], idx: number[] = [], ring = 2 * N;
        const foil = (u: number) => 2.6 * thick * (0.2969 * Math.sqrt(u) - 0.126 * u - 0.3516 * u * u + 0.2843 * u ** 3 - 0.1036 * u ** 4);
        for (let s = 0; s <= S; s++) { const k = mix(from, to, s / S), f = mix(root[0], tip[0], k), b = mix(root[1], tip[1], k), c = f - b;
            for (let i = 0; i < ring; i++) { const up = i <= N, u = (1 - Math.cos((Math.PI * (up ? i : ring - i)) / N)) / 2; pos.push(k * span, (up ? 1 : -1) * foil(u) * c + rise * k, f - u * c); } }
        for (let s = 0; s < S; s++) for (let i = 0; i < ring; i++) { const a = s * ring + i, n = s * ring + ((i + 1) % ring); idx.push(a, a + ring, n, n, a + ring, n + ring); }
        for (let i = 1; i < N; i++) { const o = S * ring; idx.push(o + i, o + ring - i, o + i + 1, o + ring - i, o + ((ring - i - 1) % ring), o + i + 1); }
        const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals(); return g;
    };
    const cut = tipColor ? 0.86 : 1;
    const [a, z] = useMemo(() => [make(0, cut), tipColor ? make(cut, 1) : null], [JSON.stringify([root, tip, span, thick, rise, cut])]); // eslint-disable-line react-hooks/exhaustive-deps
    const one = (m: number) => <group key={m} scale={[m, 1, 1]}><mesh geometry={a} castShadow receiveShadow><Mat color={color} is={is} double /></mesh>{z && <mesh geometry={z} castShadow receiveShadow><Mat color={tipColor!} is={is} double /></mesh>}</group>;
    return <group position={at} rotation={[0, 0, upright ? Math.PI / 2 : 0]}>{one(1)}{both && one(-1)}</group>;
};
/** One rib of a <Loft>: where it is along z, its width and height, its middle's height y, and how boxy it is (0 = an ellipse, 1 = nearly a box). */
export type Rib = { z: number; w: number; h: number; y?: number; x?: number; box?: number };
/** A skin over ribs: a hull, a car body, a fish, a shoe, a nose. Ends are closed. */
export const Loft: React.FC<{ ribs: Rib[]; color: string; is?: Finish; at?: V3; steps?: number; smooth?: boolean }> = ({ ribs, color, is = 'paint', at = [0, 0, 0], steps = 8, smooth: soft = true }) => {
    const geo = useMemo(() => {
        const N = 48, k = [...ribs].sort((a, b) => b.z - a.z), pos: number[] = [], idx: number[] = [];
        const val = (r: Rib) => [r.z, r.w, r.h, r.y ?? 0, r.x ?? 0, r.box ?? 0], v = k.map(val), rows: number[][] = [];
        for (let i = 0; i < v.length - 1; i++) for (let s = 0; s < steps; s++) {
            const t = s / steps, a = v[Math.max(0, i - 1)], b = v[i], c = v[i + 1], d = v[Math.min(v.length - 1, i + 2)];
            rows.push(b.map((_, q) => q === 0 || !soft ? mix(b[q], c[q], t) : 0.5 * (2 * b[q] + (c[q] - a[q]) * t + (2 * a[q] - 5 * b[q] + 4 * c[q] - d[q]) * t * t + (3 * b[q] - a[q] - 3 * c[q] + d[q]) * t ** 3)));
        }
        rows.push(v[v.length - 1]);
        for (const [z, w, h, y, x, box] of rows) { const e = 1 - 0.86 * clamp(box); for (let i = 0; i < N; i++) { const a = (i / N) * Math.PI * 2, c = Math.cos(a), s = Math.sin(a); pos.push(x + (Math.sign(c) * Math.abs(c) ** e * Math.max(0, w)) / 2, y + (Math.sign(s) * Math.abs(s) ** e * Math.max(0, h)) / 2, z); } }
        for (let r = 0; r < rows.length - 1; r++) for (let i = 0; i < N; i++) { const a = r * N + i, b = r * N + ((i + 1) % N); idx.push(a, a + N, b, b, a + N, b + N); }
        for (const [r, f] of [[0, 1], [rows.length - 1, 0]]) { const c = pos.length / 3; pos.push(rows[r][4], rows[r][3], rows[r][0]); for (let i = 0; i < N; i++) { const a = r * N + i, b = r * N + ((i + 1) % N); if (f) idx.push(c, a, b); else idx.push(c, b, a); } }
        const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals(); return g;
    }, [JSON.stringify(ribs), steps, soft]); // eslint-disable-line react-hooks/exhaustive-deps
    return <mesh geometry={geo} position={at} castShadow receiveShadow><Mat color={color} is={is} double /></mesh>;
};
/** A flat outline ([x, y] points in metres) given a thickness along z, with softened edges: a gable, a sign, a gear, a coast, a leaf. `holes` cut through. */
export const Cut: React.FC<{ outline: [number, number][]; holes?: [number, number][][]; thick: number; soft?: number; curved?: boolean; color: string; is?: Finish; at?: V3 }> = ({ outline, holes = [], thick, soft = 0, curved, color, is, at = [0, 0, 0] }) => {
    const geo = useMemo(() => {
        const v = (l: [number, number][]) => l.map(([x, y]) => new THREE.Vector2(x, y)), s = new THREE.Shape(curved ? new THREE.SplineCurve([...v(outline), v(outline)[0]]).getPoints(outline.length * 8) : v(outline));
        s.holes = holes.map((h) => new THREE.Path(v(h)));
        const g = new THREE.ExtrudeGeometry(s, { depth: Math.max(0.001, thick - 2 * soft), bevelEnabled: soft > 0, bevelSize: soft, bevelThickness: soft, bevelOffset: -soft, bevelSegments: 5 });
        g.translate(0, 0, -(thick - 2 * soft) / 2); return g;
    }, [JSON.stringify([outline, holes]), thick, soft, curved]); // eslint-disable-line react-hooks/exhaustive-deps
    return <mesh geometry={geo} position={at} castShadow receiveShadow><Mat color={color} is={is} /></mesh>;
};
/** A round line through points: a pipe, a cable, a railing, a route that draws itself (`drawn` 0..1). `thin` = its end's share of `r`. */
export const Pipe: React.FC<{ path: V3[]; r: number; thin?: number; drawn?: number; color: string; is?: Finish; glow?: number; straight?: boolean }> = ({ path, r, thin = 1, drawn = 1, color, is, glow, straight }) => {
    const geo = useMemo(() => {
        const n = Math.max(24, path.length * 14), M = 12, c = new THREE.CatmullRomCurve3(path.map((q) => new THREE.Vector3(...q)), false, 'catmullrom', straight ? 0 : 0.5), g = new THREE.TubeGeometry(c, n, r, M), a = g.getAttribute('position'), v = new THREE.Vector3();
        if (thin !== 1) for (let i = 0; i <= n; i++) { const o = c.getPointAt(i / n); for (let j = 0; j <= M; j++) { const k = i * (M + 1) + j; v.fromBufferAttribute(a, k).sub(o).multiplyScalar(mix(1, thin, i / n)).add(o); a.setXYZ(k, v.x, v.y, v.z); } }
        g.setDrawRange(0, Math.floor(n * clamp(drawn)) * M * 6); return g;
    }, [JSON.stringify(path), r, thin, drawn, straight]); // eslint-disable-line react-hooks/exhaustive-deps
    return drawn <= 0 ? null : <mesh geometry={geo} castShadow receiveShadow><Mat color={color} is={is} glow={glow} /></mesh>;
};
/** A ball pushed out of shape by noise: a rock, a bush, a hairdo, dough. `rough` = how far, `grain` = how fine. */
export const lumpGeometry = (size: V3, rough = 0.3, grain = 1.5, seed = 1, detail = 5) => {
    const g = new THREE.IcosahedronGeometry(1, detail * 4), a = g.getAttribute('position'), v = new THREE.Vector3(), nor = new Float32Array(a.count * 3);
    const push = (q: THREE.Vector3) => { const n = (a: number, b: number, k: number) => fbm(a * grain + seed * 3.7 + k, b * grain + seed + k * 2.3, seed + k), s = 1 + rough * 0.75 * (n(q.x, q.y, 0) + n(q.y, q.z, 5) + n(q.z, q.x, 11)); return new THREE.Vector3(q.x * s * size[0], q.y * s * size[1], q.z * s * size[2]); };
    for (let i = 0; i < a.count; i++) {        // the normal comes from the shape itself, so no facets show
        v.fromBufferAttribute(a, i).normalize();
        const t = new THREE.Vector3(Math.abs(v.y) > 0.9 ? 1 : 0, Math.abs(v.y) > 0.9 ? 0 : 1, 0).cross(v).normalize(), b = v.clone().cross(t), e = 0.02;
        const p0 = push(v), n = push(v.clone().addScaledVector(t, e).normalize()).sub(p0).cross(push(v.clone().addScaledVector(b, e).normalize()).sub(p0)).normalize();
        a.setXYZ(i, p0.x, p0.y, p0.z); nor.set([n.x, n.y, n.z], i * 3);
    }
    g.setAttribute('normal', new THREE.BufferAttribute(nor, 3)); return g;
};
export const Lump: React.FC<{ size: V3; rough?: number; grain?: number; seed?: number; color: string; is?: Finish; at?: V3 }> = ({ size, rough, grain, seed, color, is, at = [0, 0, 0] }) => {
    const geo = useMemo(() => lumpGeometry(size, rough, grain, seed), [size[0], size[1], size[2], rough, grain, seed]); // eslint-disable-line react-hooks/exhaustive-deps
    return <mesh geometry={geo} position={at} castShadow receiveShadow><Mat color={color} is={is} /></mesh>;
};
/** An egg, a ball or a disc: a ball with its own size on each side. */
export const Ball: React.FC<{ size: V3 | number; color: string; is?: Finish; at?: V3; rot?: V3; glow?: number; opacity?: number }> = ({ size, color, is, at = [0, 0, 0], rot = [0, 0, 0], glow, opacity }) => (
    <mesh position={at} rotation={rot} scale={size} castShadow={opacity == null} receiveShadow><sphereGeometry args={[1, 40, 28]} /><Mat color={color} is={is} glow={glow} opacity={opacity} /></mesh>
);
/** A tapered, round-ended limb hanging down from its joint (an arm, a leg, a finger, a tail). */
export const Limb: React.FC<{ r1: number; r2: number; len: number; color: string; is?: Finish }> = ({ r1, r2, len, color, is = 'cloth' }) => {
    const geo = useMemo(() => {        // a tapered, round-ended limb hanging down from its joint
        const p: THREE.Vector2[] = [];
        for (let i = 0; i <= 8; i++) { const a = (i / 8) * (Math.PI / 2); p.push(new THREE.Vector2(r2 * Math.sin(a), -len - r2 * Math.cos(a))); }
        for (let i = 1; i < 6; i++) p.push(new THREE.Vector2(mix(r2, r1, i / 6) * (1 + 0.07 * Math.sin((i / 6) * Math.PI)), -len + (len * i) / 6));
        for (let i = 0; i <= 8; i++) { const a = (i / 8) * (Math.PI / 2); p.push(new THREE.Vector2(r1 * Math.cos(a), r1 * Math.sin(a))); }
        return new THREE.LatheGeometry(p, 24);
    }, [r1, r2, len]);
    return <mesh geometry={geo} castShadow receiveShadow><Mat color={color} is={is} /></mesh>;
};

export type Many = { at: V3; turn?: number; size?: number; color?: string }[];
/** The same solid many times in one go (trees, posts, seats, a crowd's chairs). */
export const Copies: React.FC<{ list: Many; children: React.ReactNode; shadow?: boolean }> = ({ list, children, shadow = true }) => {
    const ref = useRef<THREE.InstancedMesh>(null);
    useLayoutEffect(() => {
        const m = ref.current;
        if (!m) return;
        const o = new THREE.Object3D(), c = new THREE.Color();
        list.forEach((p, i) => { o.position.set(...p.at); o.rotation.set(0, ((p.turn ?? 0) * Math.PI) / 180, 0); o.scale.setScalar(p.size ?? 1); o.updateMatrix(); m.setMatrixAt(i, o.matrix); m.setColorAt(i, c.set(p.color ?? '#ffffff')); });
        m.instanceMatrix.needsUpdate = true; if (m.instanceColor) m.instanceColor.needsUpdate = true;
        m.computeBoundingSphere();
    }, [list]);
    return <instancedMesh key={list.length} ref={ref} args={[undefined, undefined, list.length]} castShadow={shadow} receiveShadow>{children}</instancedMesh>;
};

/** Places for many of one thing: `count` spots between `inner` and `outer` metres, on the ground's `height`, where `keep` says yes. */
export function scatter(o: { count: number; inner?: number; outer: number; seed: number; height?: (x: number, z: number) => number; keep?: (x: number, z: number) => boolean; size?: [number, number]; color?: (r: number) => string; clump?: number }): Many {
    const { count, inner = 0, outer, seed, height, keep, size = [0.7, 1.3], color, clump = 0 } = o, out: Many = [];
    for (let i = 0; out.length < count && i < count * 8; i++) {
        const r = (k: number) => rnd(seed * 3571 + i * 11 + k), a = r(1) * Math.PI * 2, d = Math.sqrt(inner * inner + r(2) * (outer * outer - inner * inner)), x = Math.cos(a) * d, z = Math.sin(a) * d;
        if ((keep && !keep(x, z)) || (clump && fbm((x / outer) * 4, (z / outer) * 4, seed) < clump - 0.5)) continue;
        out.push({ at: [x, height ? height(x, z) : 0, z], turn: r(3) * 360, size: mix(size[0], size[1], r(4)), color: color?.(r(5)) });
    }
    return out;
}
