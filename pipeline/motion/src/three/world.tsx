// Look: 3D (Snowy Studio): the stage. <Space3D> is one shot: a sky, a sun with soft shadows, haze and a real camera,
// drawn with three.js. Everything inside it is a real solid in metres. Captions and titles go OVER it, as flat '@motion'
// text, never inside. Everything comes from the frame number.
import React, { createContext, useContext, useLayoutEffect, useMemo } from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { ThreeCanvas } from '@remotion/three';
import { useThree } from '@react-three/fiber';
import * as THREE from 'three';
import { camAtKeys, camOfMove, handheld3, type Cam, type CamKey, type Lens3, type Move3, type V3 } from './math3';
import { LensPass } from './lens';

/** The light of one shot: YOURS, chosen for this story's place, hour and weather. There are no ready moods on purpose. */
export type Light3 = {
    /** The sky's colours: overhead, at the horizon (also the haze), and below it. */
    top: string; horizon: string; ground: string;
    /** The sun (or moon, or the one big lamp): colour, strength (about 0.5 to 5), height and direction in degrees. */
    sun: string; sunPower: number; elevation: number; azimuth: number;
    /** How strongly the sky fills the shadows (about 0.3 to 2), the haze 0..1, stars 0..1, exposure (about 0.8 to 1.4). */
    fill: number; haze: number; stars?: number; exposure: number;
};

const rad = (d: number) => (d * Math.PI) / 180;
export const sunDir = (m: Light3) => new THREE.Vector3(Math.cos(rad(m.elevation)) * Math.sin(rad(m.azimuth)), Math.sin(rad(m.elevation)), Math.cos(rad(m.elevation)) * Math.cos(rad(m.azimuth)));

export type World = { mood: Light3; sun: THREE.Vector3; fog: THREE.Color; density: number; cam: Cam; frame: number; fps: number };
const Ctx = createContext<World | null>(null);
/** The shot's light, haze, camera and frame, for your own 3D parts. */
export const useWorld = (): World => {
    const w = useContext(Ctx);
    if (!w) throw new Error('This part goes inside <Space3D>.');
    return w;
};

const SKY_V = 'varying vec3 vDir; void main(){ vDir = position; vec4 p = projectionMatrix * mat4(mat3(modelViewMatrix)) * vec4(position, 1.0); gl_Position = p.xyww; }';
const SKY_F = `varying vec3 vDir; uniform vec3 top, horizon, ground, sunCol, sunDir; uniform float stars, haze, out3;
float h(vec3 p){ return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453); }
void main(){
  vec3 d = normalize(vDir); float y = d.y;
  vec3 c = y > 0.0 ? mix(horizon, top, pow(smoothstep(0.0, 0.75, y), mix(0.55, 0.9, haze))) : mix(horizon, ground, smoothstep(0.0, 0.35, -y));
  float s = max(0.0, dot(d, sunDir));
  c += sunCol * (pow(s, 6.0) * 0.16 + pow(s, 90.0) * 0.35 * (1.0 - haze * 0.6));
  c += sunCol * smoothstep(0.99955, 0.9998, s) * 3.0 * (1.0 - haze);
  if (stars > 0.0 && y > 0.02) { vec3 g = floor(d * 260.0); float r = h(g); vec3 q = fract(d * 260.0) - 0.5; c += stars * step(0.9965, r) * smoothstep(0.4, 0.05, length(q)) * smoothstep(0.02, 0.3, y) * (0.4 + 0.6 * h(g + 1.0)); }
  gl_FragColor = vec4(c, 1.0);
  if (out3 > 0.5) {
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
}`;
const skyMaterial = (m: Light3, sun: THREE.Vector3, screen: boolean) => new THREE.ShaderMaterial({
    vertexShader: SKY_V, fragmentShader: SKY_F, side: THREE.BackSide, depthWrite: false, depthTest: screen,
    uniforms: { top: { value: new THREE.Color(m.top) }, horizon: { value: new THREE.Color(m.horizon) }, ground: { value: new THREE.Color(m.ground) },
        sunCol: { value: new THREE.Color(m.sun) }, sunDir: { value: sun }, stars: { value: screen ? m.stars ?? 0 : 0 }, haze: { value: m.haze }, out3: { value: screen ? 1 : 0 } },
});

const Rig: React.FC<{ cam: Cam; world: World; near: number; far: number; shadowSize: number; shadowAt: V3; shadowMap: number; children: React.ReactNode }> = ({ cam, world, near, far, shadowSize, shadowAt, shadowMap, children }) => {
    const { gl, scene, camera, size } = useThree();
    const { mood, sun } = world;
    // the camera first: the parts below read it when they draw
    const c = camera as THREE.PerspectiveCamera;
    c.fov = cam.fov; c.near = near; c.far = far; c.aspect = size.width / size.height;
    c.position.set(...cam.pos); c.up.set(0, 1, 0); c.lookAt(...cam.look); c.rotateZ(rad(cam.roll));
    c.updateProjectionMatrix(); c.updateMatrixWorld();
    const sky = useMemo(() => skyMaterial(mood, sun, true), [mood, sun]);
    useLayoutEffect(() => {
        gl.toneMapping = THREE.ACESFilmicToneMapping; gl.toneMappingExposure = mood.exposure;
        // the sky lights the solids too: metal and glass reflect it
        const s = new THREE.Scene();
        s.add(new THREE.Mesh(new THREE.SphereGeometry(10, 48, 24), skyMaterial(mood, sun, false)));
        const pm = new THREE.PMREMGenerator(gl);
        const env = pm.fromScene(s, 0.02);
        scene.environment = env.texture; scene.environmentIntensity = mood.fill;
        scene.fog = new THREE.FogExp2(world.fog, world.density);
        return () => { scene.environment = null; env.dispose(); pm.dispose(); };
    }, [gl, scene, mood, sun, world.fog, world.density]);
    const light = useMemo(() => {
        const l = new THREE.DirectionalLight(mood.sun, mood.sunPower);
        l.castShadow = true; l.shadow.mapSize.set(shadowMap, shadowMap); l.shadow.radius = 3; l.shadow.normalBias = shadowSize / 500; l.shadow.bias = -0.0004;
        return l;
    }, [mood, shadowMap, shadowSize]);
    const s = light.shadow.camera;
    s.left = s.bottom = -shadowSize; s.right = s.top = shadowSize; s.near = 1; s.far = shadowSize * 8; s.updateProjectionMatrix();
    light.position.copy(sun).multiplyScalar(shadowSize * 4).add(new THREE.Vector3(...shadowAt));
    light.target.position.set(...shadowAt); light.target.updateMatrixWorld();
    return (
        <Ctx.Provider value={world}>
            <mesh material={sky} frustumCulled={false} renderOrder={-10}><sphereGeometry args={[1, 48, 24]} /></mesh>
            <primitive object={light} /><primitive object={light.target} />
            {children}
        </Ctx.Provider>
    );
};

export type Space3DProps = {
    light: Light3;
    /** Camera keys in this shot's frames, a named move round a subject, or a function of the frame (to follow a thing). */
    camera: CamKey[] | Move3 | ((frame: number) => Partial<Cam> & { pos: V3; look: V3 });
    /** 0..1, only when the Guide's Camera is Handheld. */
    handheld?: number;
    /** The half size in metres of the area that gets shadows (small = sharp), and its middle (default: where the camera looks). */
    shadow?: { size?: number; at?: V3; map?: number };
    /** How far the haze lets you see, in metres. */
    sight?: number;
    near?: number; far?: number;
    /** Dark corners, 0..1. */
    vignette?: number;
    /** The lens: what is sharp, how blurred the rest is, how bright things glow. Every shot says it; `null` = all sharp, on purpose. */
    lens?: Lens3 | null;
    /** Flat text and captions over the picture ('@motion' text). */
    over?: React.ReactNode;
    children?: React.ReactNode;
};
/** One 3D shot. */
export const Space3D: React.FC<Space3DProps> = ({ light, camera, handheld = 0, shadow = {}, sight = 5000, near = 0.1, far = 30000, vignette = 0.35, lens = null, over, children }) => {
    const frame = useCurrentFrame();
    const { fps, width, height, durationInFrames } = useVideoConfig();
    const key = JSON.stringify(light);
    const still = useMemo(() => {
        const m = light;
        return { mood: m, sun: sunDir(m), fog: new THREE.Color(m.horizon), density: (0.5 + m.haze) * 1.6 / sight };
    }, [key, sight]); // eslint-disable-line react-hooks/exhaustive-deps
    const base: Cam = typeof camera === 'function' ? { fov: 40, roll: 0, ...camera(frame) }
        : Array.isArray(camera) ? camAtKeys(camera, frame) : camOfMove(camera, durationInFrames > 1 ? frame / (durationInFrames - 1) : 0);
    const cam = handheld3(base, frame, fps, handheld);
    const world: World = { ...still, cam, frame, fps };
    return (
        <AbsoluteFill style={{ background: still.mood.horizon }}>
            <ThreeCanvas width={width} height={height} shadows="percentage" gl={{ antialias: true, preserveDrawingBuffer: true, logarithmicDepthBuffer: false }}>
                <Rig cam={cam} world={world} near={near} far={far} shadowSize={shadow.size ?? 40} shadowAt={shadow.at ?? cam.look} shadowMap={shadow.map ?? 2048}>{children}{lens && <LensPass lens={lens} />}</Rig>
            </ThreeCanvas>
            {vignette > 0 && <AbsoluteFill style={{ background: `radial-gradient(ellipse at 50% 48%, transparent 55%, rgba(6,10,20,${vignette}) 118%)` }} />}
            {over ? <AbsoluteFill>{over}</AbsoluteFill> : null}
        </AbsoluteFill>
    );
};

/** A place, a turn (degrees) and a size for anything. */
export const At: React.FC<{ at?: V3; turn?: number; tilt?: number; bank?: number; size?: number; children: React.ReactNode }> = ({ at = [0, 0, 0], turn = 0, tilt = 0, bank = 0, size = 1, children }) => (
    <group position={at} rotation={new THREE.Euler(rad(tilt), rad(turn), rad(bank), 'YXZ')} scale={size}>{children}</group>
);
export type Finish = 'matte' | 'cloth' | 'paint' | 'metal' | 'glass' | 'skin' | 'glow';
const FINISH: Record<Finish, Partial<THREE.MeshPhysicalMaterialParameters>> = {
    matte: { roughness: 0.92 }, cloth: { roughness: 0.98, sheen: 0.25, sheenRoughness: 0.6 }, paint: { roughness: 0.38, clearcoat: 0.6, clearcoatRoughness: 0.2 },
    metal: { roughness: 0.32, metalness: 0.85 }, glass: { roughness: 0.06, metalness: 0.1, clearcoat: 1, envMapIntensity: 1.6 }, skin: { roughness: 0.62 }, glow: { roughness: 1 },
};
/** What a solid is made of: <mesh><boxGeometry /><Mat color="#a33" is="paint" /></mesh>. */
export const Mat: React.FC<{ color: string; is?: Finish; rough?: number; opacity?: number; glow?: number; double?: boolean; vertexColors?: boolean }> = ({ color, is = 'matte', rough, opacity, glow, double, vertexColors }) => (
    <meshPhysicalMaterial color={color} {...FINISH[is]} {...(rough == null ? {} : { roughness: rough })} vertexColors={!!vertexColors}
        {...(opacity == null ? {} : { transparent: true, opacity })} {...(is === 'glow' || glow ? { emissive: color, emissiveIntensity: glow ?? 2 } : {})}
        side={double ? THREE.DoubleSide : THREE.FrontSide} />
);
/** A box standing on its place. */
export const Block: React.FC<{ at?: V3; size: V3; turn?: number; color: string; is?: Finish; round?: number; glow?: number }> = ({ at = [0, 0, 0], size, turn = 0, color, is, glow }) => (
    <mesh position={[at[0], at[1] + size[1] / 2, at[2]]} rotation={[0, rad(turn), 0]} castShadow receiveShadow><boxGeometry args={size} /><Mat color={color} is={is} glow={glow} /></mesh>
);
