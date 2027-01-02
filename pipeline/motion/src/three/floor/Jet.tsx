import React from 'react';
import { useCurrentFrame, interpolate } from 'remotion';
import { At, Ball, Block, Clouds, Copies, Cut, Loft, Mat, Pipe, Space3D, Terrain, Trail, Turned, Weather, Wing, fbm, mix, ridge, scatter, smooth, type Light3 } from '@motion/three';
// 1970, a pilotless jet belly-lands on a Montana snowfield: cold noon, big sky, one orange accent.
const light: Light3 = { top: '#3f7fc4', horizon: '#d5e4ee', ground: '#b9c4cc', sun: '#fff4e2', sunPower: 3.2, elevation: 32, azimuth: 60, fill: 0.85, haze: 0.2, exposure: 0.95 };
const h = (x: number, z: number) => { const r = Math.hypot(x, z); return 7 * fbm(x / 200, z / 200, 4) * smooth((r - 110) / 160) + 620 * ridge(x / 1300, z / 1300, 21) * smooth((r - 900) / 1300); };
const Jet = () => <group>
    <Turned color="#c3c8cc" is="metal" squash={1.08} profile={[[9.2, 0.16], [7.5, 0.5], [5, 0.82], [2, 0.95], [-1, 0.86], [-4, 0.9], [-7.5, 0.95], [-9.2, 0.78]]} />
    <Turned color="#22262b" is="matte" profile={[[11.2, 0.01], [10.4, 0.1], [9.2, 0.165]]} /><Pipe path={[[0, 0, 11], [0, 0, 12.7]]} r={0.035} thin={0.4} color="#22262b" />
    <Ball size={[0.5, 0.5, 1.5]} at={[0, 0.72, 4.4]} color="#2b2a28" />
    <Turned color="#e2601f" squash={1.09} profile={[[-5.6, 0.945], [-6.1, 0.965], [-6.6, 0.965], [-7.1, 0.97]]} />
    {[1, -1].map((s) => <group key={s}><Loft color="#b8bec3" is="metal" ribs={[{ z: 4.2, w: 0.6, h: 1.2, x: s * 1.0 }, { z: 2.5, w: 0.9, h: 1.35, x: s * 0.95 }, { z: -2, w: 0.5, h: 0.8, x: s * 0.75 }]} /><Ball size={[0.23, 0.48, 0.05]} at={[s * 1.0, 0, 4.2]} color="#0f1113" /></group>)}
    <Wing root={[2.8, -7.6]} tip={[-6.4, -7.8]} span={5.9} thick={0.035} at={[0, -0.25, 0]} color="#c3c8cc" tipColor="#e2601f" is="metal" />
    <Wing upright root={[-2.6, -8.2]} tip={[-6.6, -8.6]} span={4.3} thick={0.05} at={[0, 0.6, 0]} color="#c3c8cc" tipColor="#e2601f" is="metal" />
    <Turned color="#38332f" is="metal" profile={[[-9, 0.8], [-9.8, 0.66]]} /></group>;
const wood = scatter({ count: 260, inner: 90, outer: 430, seed: 5, height: h, clump: 0.42, size: [0.7, 1.6], keep: (x, z) => Math.abs(x) > 34 || z < -300, color: (r) => (r > 0.5 ? '#50685f' : '#43594f') });
export const JetShot = () => { const f = useCurrentFrame(), z = (x: number) => interpolate(x, [0, 90], [-62, 10], { extrapolateRight: 'clamp', easing: (t) => 1 - (1 - t) ** 2.2 });
    return <Space3D lens={{ focus: [0, 2, z(f)], blur: 0.006, sharp: 0.35, glow: 0.15 }} light={light} sight={3600} shadow={{ size: 36, at: [0, 0, 0] }} camera={[{ f: 0, pos: [22, 2.6, 28], look: [0, 2, -40], fov: 38 }, { f: 90, pos: [17, 2.1, 24], look: [-3, 2.2, 4], fov: 42 }]}>
        <Terrain id="montana" height={h} size={15000} grain={0.5} color={(x, zz, y, s) => (s + fbm(x / 60, zz / 60, 3) * 0.6 > 0.95 ? '#7c8694' : fbm(x / 40, zz / 9, 8) > 0.34 ? '#dcd8cc' : '#f1f5f9')} />
        <Copies list={wood}><coneGeometry args={[2, 9, 14, 6]} /><meshStandardMaterial roughness={1} /></Copies>
        <Clouds count={14} area={5200} clear={1500} height={760} size={240} heap={0.35} seed={9} />
        <At at={[-42, 0, -30]} turn={38}><Cut outline={[[-6, 0], [6, 0], [6, 4.6], [3.9, 8], [0, 9.6], [-3.9, 8], [-6, 4.6]]} thick={19} color="#9a2f24" /><Block at={[0, 0, 9.5]} size={[4.4, 4.2, 0.2]} color="#7d241c" />{[41, -41].map((r) => <mesh key={r} position={[0, 2.1, 9.66]} rotation={[0, 0, (r * Math.PI) / 180]}><boxGeometry args={[0.2, 5.4, 0.06]} /><Mat color="#e9e2d4" /></mesh>)}
            {[1, -1].map((s) => <React.Fragment key={s}><Pipe straight path={[[s * 6.3, 4.4, 9.9], [s * 4, 8.2, 9.9], [0, 9.95, 9.9]]} r={0.2} color="#eef2f5" /><mesh position={[s * 5.05, 6.35, 0]} rotation={[0, 0, s * -1.02]}><boxGeometry args={[4.3, 0.3, 19.8]} /><Mat color="#f2f6f9" /></mesh><mesh position={[s * 2, 8.95, 0]} rotation={[0, 0, s * -0.4]}><boxGeometry args={[4.4, 0.3, 19.8]} /><Mat color="#f2f6f9" /></mesh></React.Fragment>)}</At>
        <At at={[0, 0.8, z(f)]} turn={mix(2, 9, smooth(f / 90))} tilt={-1}><Jet /></At>
        <Trail from={(x) => (x < 90 ? [-0.6, 0.2, z(x) - 5] : null)} size={1.2} life={2.8} every={0.18} spread={2.6} rise={0.5} alpha={0.55} /><Weather kind="snow" amount={0.35} /></Space3D>; };
