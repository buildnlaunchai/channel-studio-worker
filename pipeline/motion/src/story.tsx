// Story elements (Snowy Studio): the things a SCRIPT makes happen, drawn and animated by Claude in code on top of a
// place (painted or drawn): water that bursts out and floods, a crack that opens, a thing that splits in two, smoke,
// a dust burst on landing, a rocket's thruster, flying debris, a camera shake. Each is a building block in frame px
// and seconds (`at` = when it starts, `dur` = how long); combine them and draw the object itself (the tank, the
// rocket) in the Guide's style.
//
// In 2.5D Depth put each one in a <SpaceLayer z={…}> (or a <SpaceItem>) at the depth where it happens: on a depth
// place, placeOn(place, fx, fy, …).z gives the floor's depth at a point, and the place's nearer layers then cover it
// by themselves (flood water rises BEHIND a near wall and in front of a far one).
//
//   <SpaceLayer z={p.z}><WaterRise at={3} dur={6} from={1.02} to={0.55} /></SpaceLayer>
//   <WaterGush at={2.2} dur={5} from={{ x: 900, y: 420 }} to={{ x: 1100, y: 900 }} width={70} />
//   <CrackOpen at={1.5} dur={0.8} x={960} y={400} size={260} />
//   <SplitApart at={2} gap={140} angle={9}><Tank /></SplitApart>
//   <Thruster x={960} y={520} length={260} at={0} throttle={0.8} />   <DustBurst at={4} x={960} y={780} size={600} />
//   <Debris at={2} x={960} y={420} count={18} />                      <Shake at={4} dur={0.6} amp={14}>{scene}</Shake>
import React, { useId } from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { rnd, wobble } from './life';

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const smooth = (v: number) => { const x = clamp01(v); return x * x * (3 - 2 * x); };
const useT = () => { const f = useCurrentFrame(); const { fps } = useVideoConfig(); return f / fps; };
type Pt = { x: number; y: number };

/** Water filling a place: its surface rises from `from` to `to` (parts of the frame's height) between at and at+dur. */
export const WaterRise: React.FC<{ at: number; dur: number; from?: number; to: number; color?: string; deep?: string; opacity?: number }> = ({ at, dur, from = 1.02, to, color = '#3d7fb3', deep = '#123a5c', opacity = 0.88 }) => {
    const t = useT();
    const uid = 'wr' + useId().replace(/[^a-zA-Z0-9_-]/g, '');
    const { width, height } = useVideoConfig();
    const p = smooth((t - at) / Math.max(0.01, dur));
    if (t < at) return null;
    const level = (from + (to - from) * p) * height;
    const pts: string[] = [];
    for (let i = 0; i <= 48; i++) {
        const x = (i / 48) * width;
        const y = level + 10 * Math.sin(x / 90 + t * 2.4) + 6 * Math.sin(x / 37 - t * 3.1) + 4 * wobble(t + i * 0.2, 3);
        pts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
    }
    const surf = `M 0 ${height} L ${pts.join(' L ')} L ${width} ${height} Z`;
    return (
        <AbsoluteFill style={{ pointerEvents: 'none' }}>
            <svg width={width} height={height}>
                <defs>
                    <linearGradient id={`${uid}g`} x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor={color} stopOpacity={opacity} />
                        <stop offset="100%" stopColor={deep} stopOpacity={Math.min(1, opacity + 0.08)} />
                    </linearGradient>
                </defs>
                <path d={surf} fill={`url(#${uid}g)`} />
                <polyline points={pts.join(' ')} fill="none" stroke="#e9f6ff" strokeOpacity={0.75} strokeWidth={4} strokeLinejoin="round" />
                {Array.from({ length: 14 }, (_, i) => {
                    const x = ((rnd(7, i) * width + t * 40 * (0.5 + rnd(3, i))) % width);
                    const y = level + 30 + rnd(5, i) * Math.max(0, height - level - 40);
                    return <line key={i} x1={x} y1={y} x2={x + 40 + 60 * rnd(9, i)} y2={y} stroke="#ffffff" strokeOpacity={0.18} strokeWidth={2} strokeLinecap="round" />;
                })}
            </svg>
        </AbsoluteFill>
    );
};

/** A gush of water (or anything poured) from one point arcing to another, with a splash where it lands. */
export const WaterGush: React.FC<{ at: number; dur: number; from: Pt; to: Pt; width?: number; color?: string; arc?: number }> = ({ at, dur, from, to, width: wd = 60, color = '#6fa9d6', arc = 0.25 }) => {
    const t = useT();
    const { width, height } = useVideoConfig();
    if (t < at) return null;
    const grow = smooth((t - at) / 0.5), fade = 1 - smooth((t - at - dur) / 0.8);
    if (fade <= 0) return null;
    const mid = { x: (from.x + to.x) / 2, y: Math.min(from.y, to.y) - Math.abs(to.x - from.x) * arc };
    const end = { x: from.x + (to.x - from.x) * grow, y: from.y + (to.y - from.y) * grow };
    const path = `M ${from.x} ${from.y} Q ${mid.x} ${mid.y} ${end.x} ${end.y}`;
    return (
        <svg width={width} height={height} style={{ position: 'absolute', left: 0, top: 0, opacity: fade, pointerEvents: 'none' }}>
            <path d={path} fill="none" stroke={color} strokeWidth={wd} strokeLinecap="round" opacity={0.85} />
            <path d={path} fill="none" stroke="#e8f6ff" strokeWidth={wd * 0.25} strokeLinecap="round" strokeDasharray={`${wd * 0.8} ${wd * 1.4}`}
                strokeDashoffset={-t * wd * 9} opacity={0.6} />
            {grow >= 1 && Array.from({ length: 16 }, (_, i) => {
                const life = 0.6 + rnd(11, i) * 0.5, p = ((t + rnd(13, i) * life) % life) / life;
                const ang = Math.PI * (1.05 + 0.9 * rnd(17, i)), sp = wd * (2 + 3 * rnd(19, i));
                const x = to.x + Math.cos(ang) * sp * p, y = to.y + Math.sin(ang) * sp * p + 0.5 * 900 * p * p * 0.25;
                return <circle key={i} cx={x} cy={y} r={wd * 0.08 * (1 - p) + 2} fill="#e8f6ff" opacity={0.8 * (1 - p)} />;
            })}
        </svg>
    );
};

/** Cracks spreading from a point over `dur` seconds (on a wall, a tank, the ground). */
export const CrackOpen: React.FC<{ at: number; dur?: number; x: number; y: number; size?: number; seed?: number; color?: string; width?: number }> = ({ at, dur = 0.8, x, y, size = 240, seed = 3, color = '#1b1410', width: sw = 3 }) => {
    const t = useT();
    const { width, height } = useVideoConfig();
    const p = smooth((t - at) / Math.max(0.01, dur));
    if (p <= 0) return null;
    const lines: string[] = [];
    const walk = (sx: number, sy: number, ang: number, len: number, depth: number, k: number) => {
        let px = sx, py = sy; const pts = [`M ${px.toFixed(1)} ${py.toFixed(1)}`];
        const steps = 6;
        for (let i = 1; i <= steps; i++) {
            ang += (rnd(seed + k, i) - 0.5) * 0.9;
            px += Math.cos(ang) * len / steps; py += Math.sin(ang) * len / steps;
            pts.push(`L ${px.toFixed(1)} ${py.toFixed(1)}`);
            if (depth < 2 && rnd(seed + k * 7, i) > 0.72) walk(px, py, ang + (rnd(seed, k + i) > 0.5 ? 0.8 : -0.8), len * 0.45, depth + 1, k * 10 + i);
        }
        lines.push(pts.join(' '));
    };
    for (let k = 0; k < 5; k++) walk(x, y, (k / 5) * Math.PI * 2 + rnd(seed, k), size * (0.6 + 0.4 * rnd(seed, k + 5)), 0, k + 1);
    return (
        <svg width={width} height={height} style={{ position: 'absolute', left: 0, top: 0, pointerEvents: 'none' }}>
            {lines.map((d, i) => <path key={i} d={d} fill="none" stroke={color} strokeWidth={sw} strokeLinecap="round" pathLength={1}
                strokeDasharray="1 1" strokeDashoffset={1 - p} />)}
        </svg>
    );
};

/** Its children (the tank, a wall, a rock) split in two along a jagged line at `at` and come apart. */
export const SplitApart: React.FC<{ at: number; dur?: number; gap?: number; angle?: number; seed?: number; children: React.ReactNode }> = ({ at, dur = 0.9, gap = 120, angle = 8, seed = 5, children }) => {
    const t = useT();
    const p = smooth((t - at) / Math.max(0.01, dur));
    const jag = Array.from({ length: 9 }, (_, i) => `${50 + (rnd(seed, i) - 0.5) * 10}% ${(i / 8) * 100}%`);
    const left = `polygon(0% 0%, ${jag.join(', ')}, 0% 100%)`;
    const right = `polygon(100% 0%, ${jag.join(', ')}, 100% 100%)`;
    const half = (clip: string, dir: number) => (
        <div style={{ position: 'absolute', inset: 0, clipPath: clip, transformOrigin: '50% 100%',
            transform: `translateX(${(dir * gap * p).toFixed(1)}px) rotate(${(dir * angle * p).toFixed(2)}deg)` }}>{children}</div>
    );
    if (p <= 0) return <div style={{ position: 'absolute', inset: 0 }}>{children}</div>;
    return <div style={{ position: 'absolute', inset: 0 }}>{half(left, -1)}{half(right, 1)}</div>;
};

/** A rocket's (or a jet's) flame: a bright core in a soft cone; its length breathes, its brightness stays steady. */
export const Thruster: React.FC<{ x: number; y: number; length?: number; width?: number; angle?: number; at?: number; until?: number; throttle?: number; color?: string }> = ({ x, y, length = 240, width: wd = 70, angle = 90, at = 0, until = 1e9, throttle = 1, color = '#ff9a3c' }) => {
    const t = useT();
    const uid = 'th' + useId().replace(/[^a-zA-Z0-9_-]/g, '');
    if (t < at || t > until) return null;
    const L = length * throttle * (0.9 + 0.1 * wobble(t, 4, 6));
    return (
        <svg style={{ position: 'absolute', left: x, top: y, overflow: 'visible', mixBlendMode: 'screen', pointerEvents: 'none', transform: `rotate(${angle - 90}deg)`, transformOrigin: '0 0' }} width={1} height={1}>
            <defs>
                <linearGradient id={`${uid}c`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#ffffff" />
                    <stop offset="25%" stopColor="#ffe9a8" />
                    <stop offset="60%" stopColor={color} stopOpacity={0.8} />
                    <stop offset="100%" stopColor={color} stopOpacity={0} />
                </linearGradient>
                <radialGradient id={`${uid}g`}><stop offset="0%" stopColor={color} stopOpacity={0.55} /><stop offset="100%" stopColor={color} stopOpacity={0} /></radialGradient>
            </defs>
            <ellipse cx={0} cy={L * 0.25} rx={wd * 1.6} ry={L * 0.45} fill={`url(#${uid}g)`} />
            <path d={`M ${-wd / 2} 0 Q ${-wd * 0.3} ${L * 0.6} 0 ${L} Q ${wd * 0.3} ${L * 0.6} ${wd / 2} 0 Z`} fill={`url(#${uid}c)`} />
        </svg>
    );
};

/** A ring of dust thrown out along the ground (a landing, a heavy fall, an explosion's foot). */
export const DustBurst: React.FC<{ at: number; x: number; y: number; size?: number; dur?: number; color?: string }> = ({ at, x, y, size = 500, dur = 2.4, color = '#bfb2a0' }) => {
    const t = useT();
    const p = (t - at) / dur;
    if (p < 0 || p > 1) return null;
    return (
        <>
            {Array.from({ length: 14 }, (_, i) => {
                const side = i % 2 ? 1 : -1;
                const reach = size * 0.5 * (0.3 + 0.7 * rnd(21, i)) * (1 - Math.pow(1 - p, 3));
                const r = size * (0.08 + 0.12 * rnd(23, i)) * (0.6 + p);
                const cx = x + side * reach, cy = y - r * 0.4 - p * size * 0.05 * rnd(25, i);
                return <div key={i} style={{ position: 'absolute', left: cx - r, top: cy - r, width: 2 * r, height: 2 * r, borderRadius: '50%', pointerEvents: 'none',
                    opacity: 0.55 * (1 - p), background: `radial-gradient(circle, ${color} 0%, ${color}66 45%, ${color}00 70%)` }} />;
            })}
        </>
    );
};

/** Smoke rising from a point (a fire, a crash, a chimney): `rate` 0..1. */
export const SmokePlume: React.FC<{ x: number; y: number; width?: number; height?: number; at?: number; color?: string; rate?: number }> = ({ x, y, width: wd = 160, height: ht = 520, at = 0, color = '#5c5a5e', rate = 0.7 }) => {
    const t = useT();
    if (t < at) return null;
    const n = Math.round(8 + 10 * rate);
    return (
        <>
            {Array.from({ length: n }, (_, i) => {
                const life = 4 + rnd(31, i) * 2.5, p = ((t - at + rnd(33, i) * life) % life) / life;
                const r = wd * (0.3 + 1.1 * p) * (0.7 + 0.5 * rnd(35, i));
                const cx = x + wd * 0.6 * p * wobble(t * 0.3, i), cy = y - p * ht;
                return <div key={i} style={{ position: 'absolute', left: cx - r, top: cy - r, width: 2 * r, height: 2 * r, borderRadius: '50%', pointerEvents: 'none',
                    opacity: 0.5 * Math.sin(Math.PI * p), background: `radial-gradient(circle, ${color}dd 0%, ${color}66 45%, ${color}00 70%)` }} />;
            })}
        </>
    );
};

/** Pieces flying out from a point and falling (a burst tank, a breaking wall). */
export const Debris: React.FC<{ at: number; x: number; y: number; count?: number; spread?: number; color?: string; size?: number; gravity?: number }> = ({ at, x, y, count = 16, spread = 520, color = '#5b4a3e', size = 22, gravity = 1400 }) => {
    const t = useT();
    const dt = t - at;
    if (dt < 0 || dt > 3) return null;
    return (
        <>
            {Array.from({ length: count }, (_, i) => {
                const ang = -Math.PI * (0.1 + 0.8 * rnd(41, i)), sp = spread * (0.5 + rnd(43, i));
                const px = x + Math.cos(ang) * sp * dt, py = y + Math.sin(ang) * sp * dt + 0.5 * gravity * dt * dt;
                const s = size * (0.5 + rnd(45, i)), rot = dt * 360 * (rnd(47, i) - 0.5) * 2;
                return <div key={i} style={{ position: 'absolute', left: px - s / 2, top: py - s / 2, width: s, height: s * (0.6 + 0.6 * rnd(49, i)), background: color,
                    clipPath: 'polygon(10% 0%, 90% 15%, 100% 70%, 40% 100%, 0% 60%)', transform: `rotate(${rot.toFixed(1)}deg)`, opacity: 1 - smooth((dt - 2.2) / 0.8), pointerEvents: 'none' }} />;
            })}
        </>
    );
};

/** A camera shake that dies away: the offset in px at time t (use it on a whole scene, or <Shake>). */
export const shakeAt = (t: number, at: number, dur: number, amp: number) => {
    const p = (t - at) / Math.max(0.01, dur);
    if (p < 0 || p > 1) return { x: 0, y: 0, r: 0 };
    const k = amp * Math.pow(1 - p, 2);
    return { x: k * wobble(t * 9, 1, 2), y: k * wobble(t * 9, 2, 2), r: 0.08 * k * wobble(t * 7, 3, 2) };
};
export const Shake: React.FC<{ at: number; dur?: number; amp?: number; children: React.ReactNode }> = ({ at, dur = 0.6, amp = 12, children }) => {
    const t = useT();
    const s = shakeAt(t, at, dur, amp);
    return <AbsoluteFill style={{ transform: `translate(${s.x.toFixed(2)}px, ${s.y.toFixed(2)}px) rotate(${s.r.toFixed(3)}deg) scale(1.02)` }}>{children}</AbsoluteFill>;
};
