import React, { createContext, useContext } from 'react';
import { Img, staticFile, interpolate, Easing } from 'remotion';
import { ENV, SPK } from './data';

export const W = 1920, H = 1080;
export const SPK_ID: Record<string, number> = { dale: 1, rosa: 2, frank: 3, kyle: 4 };

/** talk amount for a character at a global frame (0 if not their line) */
export const talkAt = (who: string, g: number) => {
  const id = SPK_ID[who];
  if (!id || SPK[g] !== id) return 0;
  const v = ENV[g] ?? 0;
  return v < 0.12 ? 0 : Math.min(1, v * 1.15);
};
/** natural blink: returns 1 during blink frames */
export const blinkAt = (g: number, seed = 0) => {
  const period = 95 + (seed * 37) % 60;
  const ph = (g + seed * 53) % period;
  return ph < 3 ? 1 : ph < 5 ? 0.5 : 0;
};
export const ease = Easing.bezier(0.45, 0, 0.25, 1);
export const lerp = (f: number, a: number, b: number, from = 0, to = 1, e = ease) =>
  interpolate(f, [a, b], [from, to], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: e });

// ---------------- camera ----------------
type CamV = { x: number; y: number; z: number };
const CamCtx = createContext<CamV>({ x: 960, y: 540, z: 1 });
export const Cam: React.FC<{ f: number; d: number; a: CamV; b?: CamV; e?: (t: number) => number; children: React.ReactNode; shake?: number }> = ({ f, d, a, b, children, e, shake = 0 }) => {
  const t = d <= 1 ? 1 : Math.max(0, Math.min(1, f / (d - 1)));
  const k = (e ?? ease)(t);
  const B = b ?? a;
  let z = a.z + (B.z - a.z) * k;
  let x = a.x + (B.x - a.x) * k + (shake ? Math.sin(f * 1.7) * shake : 0);
  let y = a.y + (B.y - a.y) * k + (shake ? Math.cos(f * 2.3) * shake : 0);
  return <CamCtx.Provider value={{ x, y, z }}>{children}</CamCtx.Provider>;
};
/** A layer that follows the camera with a depth factor (1 = subject plane, <1 background, >1 foreground). */
export const Layer: React.FC<{ depth?: number; children: React.ReactNode; style?: React.CSSProperties }> = ({ depth = 1, children, style }) => {
  const c = useContext(CamCtx);
  const z = 1 + (c.z - 1) * depth;
  let x = 960 + (c.x - 960) * depth, y = 540 + (c.y - 540) * depth;
  const mx = 960 / z, my = 540 / z;
  if (depth <= 1) { x = Math.max(mx, Math.min(W - mx, x)); y = Math.max(my, Math.min(H - my, y)); }
  return (
    <div style={{ position: 'absolute', left: 0, top: 0, width: W, height: H, transformOrigin: '0 0', transform: `translate(${960 - x * z}px, ${540 - y * z}px) scale(${z})`, ...style }}>
      {children}
    </div>
  );
};
export const Svg: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => (
  <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', left: 0, top: 0, overflow: 'visible', ...style }}>{children}</svg>
);
export const Plate: React.FC<{ name: string; style?: React.CSSProperties }> = ({ name, style }) => (
  <Img src={staticFile(`sets/${name}.png`)} style={{ position: 'absolute', left: 0, top: 0, width: W, height: H, ...style }} />
);

// ---------------- UI bits ----------------
export const TimeTag: React.FC<{ text: string; f: number; x?: number; y?: number; r?: number; dark?: boolean }> = ({ text, f, x = 70, y = 70, r = -3, dark }) => {
  const w = Math.max(220, text.length * 19 + 70);
  const inT = lerp(f, 0, 14);
  return (
    <g transform={`translate(${x - (1 - inT) * 500} ${y}) rotate(${r})`} opacity={inT}>
      <g filter="url(#pp)"><path d={`M 0 0 L ${w} 0 L ${w + 22} 36 L ${w} 72 L 0 72 Z`} fill={dark ? '#2C1E17' : '#F4E7CB'} /></g>
      <circle cx={w - 8} cy={36} r={8} fill={dark ? '#F4E7CB' : '#6E4C2C'} />
      <text x={26} y={48} fontFamily="Fraunces" fontWeight={900} fontSize={32} fill={dark ? '#F4E7CB' : '#3A2418'}>{text}</text>
    </g>
  );
};

export const SideLabel: React.FC<{ text: string; f: number; color: string }> = ({ text, f, color }) => {
  const k = lerp(f, 4, 20);
  return (
    <g transform={`translate(${1920 - 70} 70) rotate(3)`} opacity={k}>
      <g filter="url(#pp)"><rect x={-text.length * 22 - 50} y={-(1 - k) * 60} width={text.length * 22 + 50} height={70} rx={4} fill={color} /></g>
      <text x={-25} y={46 - (1 - k) * 60} textAnchor="end" fontFamily="Fraunces" fontWeight={900} fontSize={34} fill="#FBF3E2" letterSpacing={3}>{text}</text>
    </g>
  );
};

/** Paper note / caption card */
export const Note: React.FC<{ x: number; y: number; w: number; h: number; r?: number; fill?: string; children?: React.ReactNode; k?: number }> = ({ x, y, w, h, r = 0, fill = '#F4E7CB', children, k = 1 }) => (
  <g transform={`translate(${x} ${y}) rotate(${r}) scale(${0.6 + 0.4 * k})`} opacity={k}>
    <g filter="url(#pp)"><rect x={-w / 2} y={-h / 2} width={w} height={h} rx={4} fill={fill} /></g>
    {children}
  </g>
);

export const Txt: React.FC<{ x: number; y: number; s: number; c?: string; font?: 'serif' | 'hand' | 'sans'; w?: number; anchor?: 'start' | 'middle' | 'end'; children: React.ReactNode; italic?: boolean; op?: number }> = ({ x, y, s, c = '#3A2418', font = 'serif', w = 900, anchor = 'middle', children, italic, op = 1 }) => (
  <text x={x} y={y} fontSize={s} fill={c} textAnchor={anchor} opacity={op} fontStyle={italic ? 'italic' : undefined}
    fontFamily={font === 'serif' ? 'Fraunces' : font === 'hand' ? 'Caveat' : 'Inter'} fontWeight={font === 'hand' ? 700 : w}>{children}</text>
);

/** stamp that slams in */
export const Stamp: React.FC<{ x: number; y: number; f: number; at: number; text: string; color?: string; r?: number; s?: number }> = ({ x, y, f, at, text, color = '#C8392F', r = -12, s = 1 }) => {
  if (f < at) return null;
  const k = lerp(f, at, at + 6, 0, 1, Easing.out(Easing.back(2)));
  const sc = (2.2 - 1.2 * k) * s;
  return (
    <g transform={`translate(${x} ${y}) rotate(${r}) scale(${sc})`} opacity={Math.min(1, k * 1.5) * 0.9}>
      <rect x={-text.length * 17 - 24} y={-40} width={text.length * 34 + 48} height={80} rx={8} fill="none" stroke={color} strokeWidth={7} />
      <text x={0} y={18} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={52} fill={color} letterSpacing={3}>{text}</text>
    </g>
  );
};

export const Vignette: React.FC = () => (
  <Svg><rect width={W} height={H} fill="url(#gradeWarm)" /><rect width={W} height={H} fill="url(#vig2)" /></Svg>
);

/** fade-in from black/paper at shot start */
export const FadeIn: React.FC<{ f: number; d?: number; color?: string }> = ({ f, d = 10, color = '#1a120c' }) => {
  const o = 1 - lerp(f, 0, d);
  return o > 0 ? <div style={{ position: 'absolute', inset: 0, background: color, opacity: o }} /> : null;
};
export const FadeOut: React.FC<{ f: number; dur: number; d?: number; color?: string }> = ({ f, dur, d = 10, color = '#1a120c' }) => {
  const o = lerp(f, dur - d, dur);
  return o > 0 ? <div style={{ position: 'absolute', inset: 0, background: color, opacity: o }} /> : null;
};
