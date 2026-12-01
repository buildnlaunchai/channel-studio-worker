// Place life (Snowy Studio): a painted place comes alive from its ANIMATION MAP (location.json "life", written once by
// Claude after looking at the picture: tools/place_anim.py). Every spot is where something in the painting would
// move: a lamp or a window glows and breathes, a fire burns, a flag or a banner waves, trees and grass sway, water
// ripples, smoke and steam rise, embers drift up, dust floats in the light, snow or rain falls, a light shaft slowly
// breathes. The warp kinds (flag, foliage, water) move the PAINTING ITSELF there (a soft-edged copy of that part of
// base.png pushed by moving noise), so the place's own flag waves, not a new one drawn on top.
//
// On a depth place (tools/place_depth.py) each effect sits on the layer of its own depth, so it moves with the
// painting in every camera move. Brightness never changes faster than ~1.5 times a second (never a flicker; the
// photosensitivity gate is 3 flashes a second).
//
//   <SpaceLocation place={place} base="locations/forge" />          // draws place.life by itself
//   <PlaceLife place={place} base="locations/forge" />              // or on its own (a flat frame works too)
import React, { useId } from 'react';
import { Img, useCurrentFrame, useVideoConfig } from 'remotion';
import { PLACE_BOX, SpaceLayer, placeToFrame, placeZ, type SpacePlace } from './space';

export type LifeKind = 'glow' | 'flame' | 'flag' | 'foliage' | 'water' | 'smoke' | 'steam' | 'embers' | 'dust' | 'snow' | 'rain' | 'sparkle' | 'rays';
export const LIFE_KINDS: LifeKind[] = ['glow', 'flame', 'flag', 'foliage', 'water', 'smoke', 'steam', 'embers', 'dust', 'snow', 'rain', 'sparkle', 'rays'];
/** One spot: `box` = [x, y, w, h] as parts of the place's picture (0..1); `strength` 0..1 (default 0.7). */
export type LifeSpot = { kind: LifeKind; box: [number, number, number, number]; color?: string; strength?: number; note?: string };
export type PlaceLifeMap = { schema?: string; spots: LifeSpot[] };

const DEFAULT_COLOR: Record<LifeKind, string> = {
    glow: '#ffc874', flame: '#ff9a3c', flag: '#ffffff', foliage: '#ffffff', water: '#cfe8ff', smoke: '#8a8a8f', steam: '#f2f4f8',
    embers: '#ff8a2a', dust: '#fff1d0', snow: '#ffffff', rain: '#c8d6ea', sparkle: '#fff6c8', rays: '#fff0c8',
};

/** A repeatable random number in 0..1 for (seed, i). */
export const rnd = (seed: number, i: number) => {
    const x = Math.sin(seed * 127.1 + i * 311.7) * 43758.5453;
    return x - Math.floor(x);
};
/** Smooth noise in -1..1: a few slow sines (never a jump). */
export const wobble = (t: number, seed: number, speed = 1) =>
    (Math.sin(t * 1.7 * speed + seed * 3.1) * 0.5 + Math.sin(t * 2.9 * speed + seed * 7.3) * 0.3 + Math.sin(t * 4.3 * speed + seed * 1.9) * 0.2);
const hexA = (hex: string, a: number) => {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
    const n = m ? parseInt(m[1], 16) : 0xffffff;
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${Math.max(0, Math.min(1, a)).toFixed(3)})`;
};

type Box = { left: number; top: number; width: number; height: number };
type FxProps = { box: Box; color: string; s: number; t: number; seed: number; base: string; frameW: number; frameH: number; uid: string };

const Glow: React.FC<FxProps> = ({ box, color, s, t, seed }) => {
    const period = 2.8 + rnd(seed, 1) * 2.4;                 // seconds: slow breathing, never a flicker
    const a = (0.55 + 0.3 * s) * (0.82 + 0.18 * Math.sin((2 * Math.PI * t) / period + seed));
    const w = box.width * 2.2, h = box.height * 2.2;
    return <div style={{ position: 'absolute', left: box.left + box.width / 2 - w / 2, top: box.top + box.height / 2 - h / 2, width: w, height: h,
        borderRadius: '50%', mixBlendMode: 'screen', opacity: a,
        background: `radial-gradient(ellipse at center, ${hexA(color, 0.75)} 0%, ${hexA(color, 0.28)} 35%, ${hexA(color, 0)} 70%)` }} />;
};

const Flame: React.FC<FxProps> = ({ box, color, s, t, seed, uid }) => {
    const n = 4;
    const cx = box.left + box.width / 2, base = box.top + box.height;
    const tongues = Array.from({ length: n }, (_, i) => {
        const off = (i - (n - 1) / 2) / n;
        const hh = box.height * (0.6 + 0.35 * rnd(seed, i)) * (0.85 + 0.15 * wobble(t, seed + i, 2.2));
        const ww = box.width * (0.35 + 0.2 * rnd(seed, i + 9));
        const sway = box.width * 0.12 * wobble(t, seed + i * 3, 1.6);
        const x = cx + off * box.width * 0.6;
        const d = `M ${x - ww / 2} ${base} C ${x - ww / 2} ${base - hh * 0.45}, ${x + sway - ww * 0.15} ${base - hh * 0.7}, ${x + sway} ${base - hh}
                   C ${x + sway + ww * 0.15} ${base - hh * 0.7}, ${x + ww / 2} ${base - hh * 0.45}, ${x + ww / 2} ${base} Z`;
        return <path key={i} d={d} fill={`url(#${uid}f)`} opacity={0.75 + 0.2 * rnd(seed, i + 4)} />;
    });
    const sparks = Array.from({ length: 6 }, (_, i) => {
        const life = 1.2 + rnd(seed, i + 20);
        const p = ((t + rnd(seed, i + 30) * life) % life) / life;
        return <circle key={`s${i}`} cx={cx + (rnd(seed, i + 40) - 0.5) * box.width + 10 * wobble(t, i, 3)} cy={base - p * box.height * 1.8}
            r={1.2 + rnd(seed, i) * 1.5} fill={color} opacity={(1 - p) * 0.9} />;
    });
    return (
        <>
            <Glow box={{ ...box, top: box.top - box.height * 0.3, height: box.height * 1.3 }} color={color} s={s} t={t} seed={seed} base="" frameW={0} frameH={0} uid={uid} />
            <svg style={{ position: 'absolute', left: 0, top: 0, overflow: 'visible', mixBlendMode: 'screen' }} width={1} height={1}>
                <defs>
                    <linearGradient id={`${uid}f`} x1="0" y1="1" x2="0" y2="0">
                        <stop offset="0%" stopColor="#fff6d8" stopOpacity={0.95} />
                        <stop offset="45%" stopColor={color} stopOpacity={0.85} />
                        <stop offset="100%" stopColor={color} stopOpacity={0} />
                    </linearGradient>
                </defs>
                {tongues}{sparks}
            </svg>
        </>
    );
};

/** The painting itself, pushed by moving noise inside the spot (flag, foliage, water). */
const Warp: React.FC<FxProps & { kind: 'flag' | 'foliage' | 'water' }> = ({ box, s, t, seed, base, frameW, frameH, uid, kind }) => {
    const pad = Math.max(box.width, box.height) * 0.08;
    const L = box.left - pad, T = box.top - pad, Wd = box.width + 2 * pad, Ht = box.height + 2 * pad;
    const k = kind === 'flag' ? { fx: 0.012, fy: 0.03, amp: 10, sp: 1.4 } : kind === 'foliage' ? { fx: 0.02, fy: 0.02, amp: 5, sp: 0.5 } : { fx: 0.004, fy: 0.06, amp: 6, sp: 0.8 };
    const f = 1 + 0.18 * Math.sin(t * k.sp * 2 + seed);
    const bf = `${(k.fx * f).toFixed(5)} ${(k.fy * (2 - f)).toFixed(5)}`;
    const amp = k.amp * (0.5 + 0.7 * s) * (frameW / 1920);
    const mask = 'radial-gradient(ellipse at center, #000 55%, transparent 78%)';
    return (
        <div style={{ position: 'absolute', left: L, top: T, width: Wd, height: Ht, overflow: 'hidden', WebkitMaskImage: mask, maskImage: mask }}>
            <svg width={0} height={0} style={{ position: 'absolute' }} aria-hidden>
                <filter id={`${uid}w`} x="-10%" y="-10%" width="120%" height="120%">
                    <feTurbulence type="fractalNoise" baseFrequency={bf} numOctaves={2} seed={Math.round(seed * 97) % 1000} />
                    <feDisplacementMap in="SourceGraphic" scale={amp} xChannelSelector="R" yChannelSelector="G" />
                </filter>
            </svg>
            {/* the place's picture where the frame shows it (PLACE_BOX), so the copy lies exactly on the painting */}
            <Img src={base} style={{ position: 'absolute', left: PLACE_BOX.x * frameW - L, top: PLACE_BOX.y * frameH - T, width: PLACE_BOX.s * frameW,
                height: PLACE_BOX.s * frameH, filter: `url(#${uid}w)` }} />
        </div>
    );
};

const Puffs: React.FC<FxProps & { steam: boolean }> = ({ box, color, s, t, seed, steam }) => {
    const n = steam ? 9 : 12;
    return (
        <>
            {Array.from({ length: n }, (_, i) => {
                const life = (steam ? 2.6 : 4.5) + rnd(seed, i) * 2;
                const p = ((t + rnd(seed, i + 50) * life) % life) / life;
                const size = box.width * (0.25 + 0.9 * p) * (0.7 + 0.5 * rnd(seed, i + 7));
                const x = box.left + box.width * (0.5 + (rnd(seed, i + 3) - 0.5) * 0.4) + box.width * 0.35 * p * wobble(t * 0.4, seed + i);
                const y = box.top + box.height - p * box.height * (steam ? 1.2 : 2.2);
                const a = (steam ? 0.35 : 0.45) * s * Math.sin(Math.PI * p);
                return <div key={i} style={{ position: 'absolute', left: x - size / 2, top: y - size / 2, width: size, height: size, borderRadius: '50%',
                    opacity: a, background: `radial-gradient(circle, ${hexA(color, 0.8)} 0%, ${hexA(color, 0.35)} 45%, ${hexA(color, 0)} 70%)` }} />;
            })}
        </>
    );
};

const Particles: React.FC<FxProps & { kind: 'embers' | 'dust' | 'snow' | 'rain' | 'sparkle' }> = ({ box, color, s, t, seed, kind, frameW }) => {
    const n = Math.round((kind === 'rain' ? 70 : kind === 'snow' ? 55 : kind === 'sparkle' ? 14 : 26) * (0.5 + s));
    const px = frameW / 1920;
    return (
        <>
            {Array.from({ length: n }, (_, i) => {
                const r0 = rnd(seed, i), r1 = rnd(seed, i + 101), r2 = rnd(seed, i + 202);
                if (kind === 'rain') {
                    const life = 0.45 + r1 * 0.25, p = ((t + r2 * life) % life) / life;
                    const x = box.left + r0 * box.width - p * 30 * px, y = box.top + p * box.height;
                    return <div key={i} style={{ position: 'absolute', left: x, top: y, width: 1.4 * px, height: 26 * px, background: hexA(color, 0.45 * s), transform: 'rotate(12deg)' }} />;
                }
                if (kind === 'snow') {
                    const life = 5 + r1 * 4, p = ((t + r2 * life) % life) / life;
                    const x = box.left + r0 * box.width + 25 * px * wobble(t * 0.5, i), y = box.top + p * box.height;
                    const r = (1.5 + r1 * 2.5) * px;
                    return <div key={i} style={{ position: 'absolute', left: x - r, top: y - r, width: 2 * r, height: 2 * r, borderRadius: '50%', background: hexA(color, 0.85 * s) }} />;
                }
                if (kind === 'sparkle') {
                    const period = 1.8 + r1 * 1.6, ph = Math.max(0, Math.sin((2 * Math.PI * t) / period + r2 * 6.28));
                    const r = (3 + r1 * 4) * px * ph;
                    return <div key={i} style={{ position: 'absolute', left: box.left + r0 * box.width - r, top: box.top + r2 * box.height - r, width: 2 * r, height: 2 * r,
                        borderRadius: '50%', mixBlendMode: 'screen', background: `radial-gradient(circle, ${hexA(color, 0.95)} 0%, ${hexA(color, 0)} 70%)` }} />;
                }
                // embers rise, dust floats in the light
                const ember = kind === 'embers';
                const life = ember ? 2.2 + r1 * 1.8 : 9 + r1 * 6, p = ((t + r2 * life) % life) / life;
                const x = box.left + r0 * box.width + (ember ? 30 : 40) * px * wobble(t * (ember ? 0.9 : 0.2), i + seed);
                const y = ember ? box.top + box.height - p * box.height * 1.3 : box.top + ((r2 + 0.15 * wobble(t * 0.1, i)) % 1) * box.height;
                const r = (ember ? 1.2 + r1 * 1.8 : 1 + r1 * 1.6) * px;
                const a = ember ? (1 - p) * 0.9 * s : (0.25 + 0.35 * Math.sin(Math.PI * p)) * s;
                return <div key={i} style={{ position: 'absolute', left: x - r, top: y - r, width: 2 * r, height: 2 * r, borderRadius: '50%', opacity: a,
                    background: hexA(color, 1), boxShadow: ember ? `0 0 ${6 * px}px ${hexA(color, 0.8)}` : undefined }} />;
            })}
        </>
    );
};

const Rays: React.FC<FxProps> = ({ box, color, s, t, seed }) => {
    const a = (0.22 + 0.12 * s) * (0.8 + 0.2 * Math.sin((2 * Math.PI * t) / (5 + rnd(seed, 2) * 3)));
    const mask = 'linear-gradient(to bottom, #000 0%, #000 55%, transparent 100%)';
    return <div style={{ position: 'absolute', left: box.left, top: box.top, width: box.width, height: box.height, opacity: a, mixBlendMode: 'screen',
        WebkitMaskImage: mask, maskImage: mask,
        background: `linear-gradient(100deg, ${hexA(color, 0)} 10%, ${hexA(color, 0.7)} 35%, ${hexA(color, 0.2)} 55%, ${hexA(color, 0.6)} 70%, ${hexA(color, 0)} 90%)` }} />;
};

/** One spot's effect in frame px (box already in the frame). */
export const LifeEffect: React.FC<{ spot: LifeSpot; box: Box; t: number; seed: number; base: string; frameW: number; frameH: number; uid: string }> = ({ spot, ...p }) => {
    const color = spot.color || DEFAULT_COLOR[spot.kind];
    const s = Math.max(0, Math.min(1, spot.strength ?? 0.7));
    const q: FxProps = { ...p, color, s };
    switch (spot.kind) {
        case 'glow': return <Glow {...q} />;
        case 'flame': return <Flame {...q} />;
        case 'flag': case 'foliage': case 'water': return <Warp {...q} kind={spot.kind} />;
        case 'smoke': return <Puffs {...q} steam={false} />;
        case 'steam': return <Puffs {...q} steam />;
        case 'embers': case 'dust': case 'snow': case 'rain': case 'sparkle': return <Particles {...q} kind={spot.kind} />;
        case 'rays': return <Rays {...q} />;
        default: return null;
    }
};

/** The place's animation map, every spot on the layer of its own depth (or `flatZ` for a flat place). */
export const PlaceLife: React.FC<{ place: SpacePlace; base: string; flatZ?: number; only?: LifeKind[] }> = ({ place, base, flatZ, only }) => {
    const frame = useCurrentFrame();
    const { fps, width, height } = useVideoConfig();
    const uid = 'lf' + useId().replace(/[^a-zA-Z0-9_-]/g, '');
    const t = frame / fps;
    const spots = (place.life?.spots ?? []).filter((sp) => !only || only.includes(sp.kind));
    const baseUrl = `${base.replace(/\/+$/, '')}/${place.base || 'base.png'}`;
    return (
        <>
            {spots.map((sp, i) => {
                const [u, v, w, h] = sp.box;
                const a = placeToFrame(u, v), b = placeToFrame(u + w, v + h);
                const box = { left: a.x * width, top: a.y * height, width: (b.x - a.x) * width, height: (b.y - a.y) * height };
                const z = place.depth?.grid ? placeZ(place, u + w / 2, Math.min(0.999, v + h * 0.9)) * (width / 1920) : (flatZ ?? 0);
                const fx = <LifeEffect spot={sp} box={box} t={t} seed={i + 1} base={baseUrl} frameW={width} frameH={height} uid={`${uid}${i}`} />;
                return <SpaceLayer key={i} z={z} clipToFloor={false} atmosphere={false} sharp bleed={0}>{fx}</SpaceLayer>;
            })}
        </>
    );
};
