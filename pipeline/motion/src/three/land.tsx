// Look: 3D: ground and water. The place itself is yours: you write its height and its colours from what the story's real
// place looks like (fbm, ridge and noise2 in math3 help), so no two videos stand on the same land.
import React, { useMemo } from 'react';
import * as THREE from 'three';
import { useWorld } from './world';
import { type V3 } from './math3';

/** `height(x, z)` in metres and `color(x, z, y, slope)` (slope 1 = 45 degrees). `id` changes when either function does. `grain` 0..2 = fine roughness close to the lens. */
export const Terrain: React.FC<{ id: string; height: (x: number, z: number) => number; color: (x: number, z: number, y: number, slope: number) => string; size?: number; detail?: number; grain?: number; rough?: number; at?: V3 }> = ({ id, height, color, size = 9000, detail = 340, grain = 1, rough = 0.95, at = [0, 0, 0] }) => {
    const geo = useMemo(() => {
        const n = detail, pos = new Float32Array((n + 1) ** 2 * 3), col = new Float32Array((n + 1) ** 2 * 3), idx: number[] = [], c = new THREE.Color();
        const place = (i: number) => { const u = (i / n) * 2 - 1; return Math.sign(u) * (0.2 * Math.abs(u) + 0.8 * Math.abs(u) ** 1.8) * size / 2; };   // finer near the middle
        for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++) {
            const x = place(i), z = place(j);
            pos.set([x, height(x, z), z], (j * (n + 1) + i) * 3);
            if (i < n && j < n) { const q = j * (n + 1) + i; idx.push(q, q + n + 1, q + 1, q + 1, q + n + 1, q + n + 2); }
        }
        const at3 = (i: number, j: number) => { const k = (Math.min(n, Math.max(0, j)) * (n + 1) + Math.min(n, Math.max(0, i))) * 3; return [pos[k], pos[k + 1], pos[k + 2]]; };
        for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++) {
            const [x, y, z] = at3(i, j), l = at3(i - 1, j), r = at3(i + 1, j), u = at3(i, j - 1), d = at3(i, j + 1);
            c.set(color(x, z, y, Math.hypot((r[1] - l[1]) / (r[0] - l[0]), (d[1] - u[1]) / (d[2] - u[2]))));
            col.set([c.r, c.g, c.b], (j * (n + 1) + i) * 3);
        }
        const g = new THREE.BufferGeometry();
        g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.BufferAttribute(col, 3)); g.setIndex(idx); g.computeVertexNormals();
        return g;
    }, [id, size, detail]); // eslint-disable-line react-hooks/exhaustive-deps
    // close to the lens the ground has a fine grain (bumps from noise, no picture files)
    const mat = useMemo(() => {
        const m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: rough });
        m.onBeforeCompile = (s) => {
            s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vW;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvW = (modelMatrix * vec4(position, 1.0)).xyz;');
            s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vW;
float gh(vec2 p){ return fract(sin(dot(p, vec2(41.3, 289.1))) * 45758.5); }
float gn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f); return mix(mix(gh(i), gh(i+vec2(1,0)), f.x), mix(gh(i+vec2(0,1)), gh(i+vec2(1,1)), f.x), f.y); }
float gg(vec2 p){ return gn(p) * 0.5 + gn(p * 2.7) * 0.3 + gn(p * 7.3) * 0.2; }`)
                .replace('#include <color_fragment>', `#include <color_fragment>\nfloat gd = length(vW - cameraPosition); diffuseColor.rgb *= 1.0 + (gg(vW.xz * 0.9) - 0.5) * ${(0.34 * grain).toFixed(3)} * exp(-gd / 70.0) + (gg(vW.xz * 0.05) - 0.5) * ${(0.16 * grain).toFixed(3)};`)
                .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>\nfloat gk = exp(-length(vW - cameraPosition) / 45.0) * 0.55 * ${grain.toFixed(3)}; vec2 gp = vW.xz * 1.6; float g0 = gg(gp); normal = normalize(normal + (viewMatrix * vec4(g0 - gg(gp + vec2(0.12, 0.0)), 0.0, g0 - gg(gp + vec2(0.0, 0.12)), 0.0)).xyz * gk * 3.0);\nfloat fk = (1.0 - gk) * smoothstep(20.0, 90.0, vW.y); vec2 fp = vW.xz * 0.018 + vW.y * 0.011; float f0 = gg(fp); normal = normalize(normal + (viewMatrix * vec4(f0 - gg(fp + vec2(0.1, 0.0)), 0.0, f0 - gg(fp + vec2(0.0, 0.1)), 0.0)).xyz * fk * 3.2 * ${grain.toFixed(3)});`);
        };
        return m;
    }, [rough, grain]);
    return <mesh geometry={geo} material={mat} position={at} receiveShadow />;
};

/** Sea, a lake or a river: ripples that move, the sky in them. */
export const Water: React.FC<{ at?: V3; size?: [number, number]; color: string; rough?: number; waves?: number }> = ({ at = [0, 0, 0], size = [8000, 8000], color, rough = 0.16, waves = 1 }) => {
    const { frame, fps } = useWorld();
    const mat = useMemo(() => {
        const m = new THREE.MeshPhysicalMaterial({ color, roughness: rough, metalness: 0, envMapIntensity: 1.3 });
        m.onBeforeCompile = (s) => {
            s.uniforms.uT = { value: 0 }; m.userData.s = s;
            s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vW;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvW = (modelMatrix * vec4(position, 1.0)).xyz;');
            s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vW; uniform float uT;')
                .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
vec2 wn = vec2(0.0); float wd = length(vW - cameraPosition); vec2 wp = vW.xz + 9.0 * vec2(sin(vW.z * 0.021 + 1.0) + sin(vW.x * 0.037), sin(vW.x * 0.019) + sin(vW.z * 0.043 + 2.0));
for (int i = 0; i < 12; i++) { float fi = float(i), a = fi * 2.399 + 0.5, k = 0.07 * pow(1.55, fi); vec2 d = vec2(cos(a), sin(a)); wn += d * cos(dot(d, wp) * k + uT * sqrt(9.8 * k) + fi * 5.0) * 0.05 * exp(-wd * k / 90.0); }
normal = normalize(normal + (viewMatrix * vec4(wn.x, 0.0, wn.y, 0.0)).xyz * ${waves.toFixed(3)});`);
        };
        m.onBeforeRender = () => { if (m.userData.s) m.userData.s.uniforms.uT.value = m.userData.t; };
        return m;
    }, [color, rough, waves]);
    mat.userData.t = frame / fps;
    return <mesh position={at} rotation={[-Math.PI / 2, 0, 0]} material={mat} receiveShadow><planeGeometry args={size} /></mesh>;
};
