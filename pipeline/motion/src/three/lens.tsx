// Look: 3D: the camera's lens (<Space3D lens>) and the light from behind (<BackLight>). The 3D picture is drawn once with
// its depths; what is nearer or farther than the focus is then blurred like in a real camera, and very bright things glow.
import React, { useEffect, useMemo } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import * as THREE from 'three';
import { focusOf, type Lens3, type V3 } from './math3';
import { useWorld } from './world';

const V = 'varying vec2 u; void main(){ u = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';
/** The colour at half size, and in alpha how far out of focus it is: -1 = right at the lens, 0 = sharp, 1 = far away. */
const SPREAD = `uniform sampler2D tex, depth; uniform float near, far, focus, sharp;
void main(){
  float z = texture2D(depth, u).x * 2.0 - 1.0, d = 2.0 * near * far / (far + near - z * (far - near));
  float c = (d - focus) / max(d, 0.05);
  gl_FragColor = vec4(min(texture2D(tex, u).rgb, vec3(14.0)), clamp(sign(c) * max(0.0, abs(c) - sharp), -1.0, 1.0));
}`;
/** 55 points in a round opening. A far point never bleeds over a sharp thing in front of it; a near one does, as in a lens. */
const BLUR = `uniform sampler2D tex; uniform float blur, aspect;
void main(){
  vec4 c = texture2D(tex, u); vec3 sum = c.rgb; float n = 1.0, front = 0.0;
  for (int i = 1; i < 56; i++) {
    float r = sqrt(float(i) / 56.0), a = float(i) * 2.39996;
    vec4 q = texture2D(tex, u + vec2(cos(a) / aspect, sin(a)) * r * blur);
    float reach = q.a > c.a ? min(abs(q.a), abs(c.a)) : abs(q.a), w = smoothstep(r - 0.12, r + 0.04, reach);
    sum += q.rgb * w; n += w; if (q.a < 0.0) front += w;
  }
  gl_FragColor = vec4(sum / n, clamp(max(abs(c.a) * 9.0, front / 16.0), 0.0, 1.0));
}`;
const GLOW = `uniform sampler2D tex; uniform vec2 dir; uniform float cut;
void main(){
  vec3 sum = vec3(0.0); float n = 0.0;
  for (int i = -10; i <= 10; i++) {
    float g = exp(-float(i * i) / 22.0); vec3 c = texture2D(tex, u + dir * float(i)).rgb;
    sum += (cut > 0.0 ? c * smoothstep(cut, cut * 2.5, max(c.r, max(c.g, c.b))) : c) * g; n += g;
  }
  gl_FragColor = vec4(sum / n, 1.0);
}`;
const PICTURE = `uniform sampler2D tex, soft, halo; uniform float glow;
void main(){
  vec4 s = texture2D(soft, u);
  gl_FragColor = vec4(mix(texture2D(tex, u).rgb, s.rgb, s.a) + texture2D(halo, u).rgb * glow, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;
const pass = (fragment: string, uniforms: Record<string, THREE.IUniform>, toneMapped = false) => new THREE.ShaderMaterial({
    vertexShader: V, fragmentShader: 'varying vec2 u;\n' + fragment, uniforms, depthTest: false, depthWrite: false, toneMapped });

/** Inside <Space3D>, last: draws the shot through the lens instead of straight to the screen. */
export const LensPass: React.FC<{ lens: Lens3 }> = ({ lens }) => {
    const { gl, scene, camera, size } = useThree();
    const { cam } = useWorld();
    const k = useMemo(() => {
        const w = Math.round(size.width * gl.getPixelRatio()), h = Math.round(size.height * gl.getPixelRatio());
        const target = (part: number, o: THREE.RenderTargetOptions = {}) => new THREE.WebGLRenderTarget(Math.ceil(w / part), Math.ceil(h / part), { type: THREE.HalfFloatType, ...o });
        const full = target(1, { samples: 4, depthTexture: new THREE.DepthTexture(w, h, THREE.UnsignedIntType) });
        const half = target(2), soft = target(2), g1 = target(8), g2 = target(8);
        const spread = pass(SPREAD, { tex: { value: full.texture }, depth: { value: full.depthTexture }, near: { value: 1 }, far: { value: 2 }, focus: { value: 1 }, sharp: { value: 0 } });
        const blur = pass(BLUR, { tex: { value: half.texture }, blur: { value: 0 }, aspect: { value: w / h } });
        const glow = pass(GLOW, { tex: { value: null }, dir: { value: new THREE.Vector2() }, cut: { value: 0 } });
        const picture = pass(PICTURE, { tex: { value: full.texture }, soft: { value: soft.texture }, halo: { value: g2.texture }, glow: { value: 0 } }, true);
        const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), spread); quad.frustumCulled = false;
        const flat = new THREE.Scene(); flat.add(quad);
        return { w, h, full, half, soft, g1, g2, spread, blur, glow, picture, quad, flat, eye: new THREE.Camera() };
    }, [gl, size.width, size.height]);
    useEffect(() => () => {
        k.full.depthTexture?.dispose(); k.quad.geometry.dispose();
        [k.full, k.half, k.soft, k.g1, k.g2, k.spread, k.blur, k.glow, k.picture].forEach((x) => x.dispose());
    }, [k]);
    // priority 1: fiber leaves the drawing to this pass
    useFrame(() => {
        const c = camera as THREE.PerspectiveCamera, u = k.spread.uniforms;
        u.near.value = c.near; u.far.value = c.far; u.focus.value = focusOf(lens, cam); u.sharp.value = lens.sharp ?? 0.1;
        k.blur.uniforms.blur.value = lens.blur ?? 0.012; k.picture.uniforms.glow.value = lens.glow ?? 0.2;
        const draw = (m: THREE.ShaderMaterial, to: THREE.WebGLRenderTarget | null) => { k.quad.material = m; gl.setRenderTarget(to); gl.render(k.flat, k.eye); };
        const g = k.glow.uniforms;
        gl.setRenderTarget(k.full); gl.render(scene, camera);
        draw(k.spread, k.half); draw(k.blur, k.soft);
        g.tex.value = k.soft.texture; g.dir.value.set(0.013 * (k.h / k.w), 0); g.cut.value = 0.9; draw(k.glow, k.g1);
        g.tex.value = k.g1.texture; g.dir.value.set(0, 0.013); g.cut.value = 0; draw(k.glow, k.g2);
        draw(k.picture, null);
    }, 1);
    return null;
};

/** A light behind a subject, always on the far side from the camera: a bright edge that lifts it off the background.
 * `at` = the middle of the subject, `far` = how far behind it, `side` = metres to the right (left is negative), `up` above it. */
export const BackLight: React.FC<{ at: V3; color: string; power?: number; far?: number; side?: number; up?: number; reach?: number }> = ({ at, color, power = 30, far = 1.4, side = 0.9, up = 1.1, reach = 5 }) => {
    const { cam } = useWorld();
    const x = at[0] - cam.pos[0], z = at[2] - cam.pos[2], d = Math.hypot(x, z) || 1;
    return <pointLight position={[at[0] + (x / d) * far - (z / d) * side, at[1] + up, at[2] + (z / d) * far + (x / d) * side]} color={color} intensity={power} distance={reach} />;
};
