// The DIT night office (Department of Impossible Things), after the quality-ceiling sample S1: each piece is drawn
// on its own plane so the depth stage can move it at its own speed. Frame px (1920 x 1080), camera at rest.
import React from 'react';
import { interpolate } from 'remotion';

export const W = 1920, H = 1080;
export const rnd = (i: number) => { const x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;

/** The strange object's glow over time (0.35 … 1.3): a slow pulse with a surge. */
export const glowAt = (f: number, surge = [95, 120, 175, 190, 215, 300]) =>
  0.35 + 0.08 * Math.sin(f / 9) + interpolate(f, surge, [0, 0.35, 0.45, 1.0, 0.55, 0.45], clamp);

/** far: the night city through the window, the moon, rain. */
export const City: React.FC<{ f: number; id: string }> = ({ f, id }) => (
  <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
    <defs>
      <linearGradient id={`${id}sky`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#0b1230" /><stop offset="0.7" stopColor="#1d2350" /><stop offset="1" stopColor="#3a2a55" /></linearGradient>
      <radialGradient id={`${id}moon`} cx="0.5" cy="0.5" r="0.5"><stop offset="0" stopColor="#f3f0ff" stopOpacity="0.9" /><stop offset="0.2" stopColor="#c8ccff" stopOpacity="0.35" /><stop offset="1" stopColor="#8890ff" stopOpacity="0" /></radialGradient>
    </defs>
    <rect width="100%" height="100%" fill={`url(#${id}sky)`} />
    <circle cx={W * 0.34} cy={250} r={240} fill={`url(#${id}moon)`} />
    <circle cx={W * 0.34} cy={250} r={40} fill="#eef0ff" opacity={0.85} />
    {Array.from({ length: 34 }).map((_, i) => {
      const x = i * 60 + rnd(i) * 30, bw = 50 + rnd(i + 9) * 70, bh = 220 + rnd(i + 3) * 380;
      return (
        <g key={i}>
          <rect x={x} y={H - bh} width={bw} height={bh} fill={i % 3 ? '#0c1024' : '#121735'} />
          {Array.from({ length: 24 }).map((__, j) => {
            if (rnd(i * 31 + j) <= 0.62) return null;
            const wx = x + 6 + (j % 4) * (bw / 4.4), wy = H - bh + 14 + Math.floor(j / 4) * 26;
            return <rect key={j} x={wx} y={wy} width={7} height={10} fill={rnd(j + i) > 0.5 ? '#ffd28a' : '#9fc3ff'} opacity={0.55} />;
          })}
        </g>
      );
    })}
    {Array.from({ length: 90 }).map((_, i) => {
      const x = rnd(i) * W * 1.1, sp = 26 + rnd(i + 5) * 18, len = 30 + rnd(i + 2) * 40;
      const y = ((rnd(i + 11) * H + f * sp) % (H + 200)) - 100;
      return <line key={`r${i}`} x1={x - y * 0.12} y1={y} x2={x - (y + len) * 0.12} y2={y + len} stroke="#b8c8ff" strokeOpacity={0.12 + rnd(i + 1) * 0.14} strokeWidth={1.4} />;
    })}
  </svg>
);

/** distant: the back wall with the window (a hole the city shows through), blinds, shelves of case boxes, the
 * brass plaque, the clock, and the violet wash the object throws on it. */
export const BackWall: React.FC<{ f: number; glow: number; id: string; win?: [number, number, number, number] }> = ({ f, glow, id, win = [250, 170, 760, 560] }) => {
  const [wx, wy, ww, wh] = win;
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <defs>
        <linearGradient id={`${id}wall`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#141a2c" /><stop offset="1" stopColor="#1e2236" /></linearGradient>
        <linearGradient id={`${id}brass`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#d8b26a" /><stop offset="0.5" stopColor="#8c6a32" /><stop offset="1" stopColor="#c9a25a" /></linearGradient>
        <mask id={`${id}hole`}><rect width="100%" height="100%" fill="white" /><rect x={wx} y={wy} width={ww} height={wh} rx="6" fill="black" /></mask>
        <radialGradient id={`${id}wash`} cx="0.5" cy="0.5" r="0.5"><stop offset="0" stopColor="#9b5cff" stopOpacity="0.5" /><stop offset="1" stopColor="#9b5cff" stopOpacity="0" /></radialGradient>
        <radialGradient id={`${id}lampwash`} cx="0.5" cy="0.5" r="0.5"><stop offset="0" stopColor="#ffb860" stopOpacity="0.35" /><stop offset="1" stopColor="#ffb860" stopOpacity="0" /></radialGradient>
      </defs>
      <g mask={`url(#${id}hole)`}>
        <rect width="100%" height="100%" fill={`url(#${id}wall)`} />
        {Array.from({ length: 52 }).map((_, i) => <rect key={i} x={i * 38} y={0} width={2} height={H} fill="#ffffff" opacity={0.025} />)}
        <rect x="0" y={H * 0.78} width="100%" height={H * 0.4} fill="#191426" />
        <rect x="0" y={H * 0.78} width="100%" height="10" fill="#2a2036" />
        <ellipse cx={330} cy={560} rx={520} ry={420} fill={`url(#${id}lampwash)`} />
        <ellipse cx={W * 0.48} cy={H * 0.78} rx={800} ry={520} fill={`url(#${id}wash)`} opacity={0.4 * glow} />
      </g>
      <rect x={wx - 6} y={wy - 6} width={ww + 12} height={wh + 12} fill="none" stroke="#0a0d18" strokeWidth="18" />
      <rect x={wx + ww / 2 - 6} y={wy} width="12" height={wh} fill="#0a0d18" />
      <rect x={wx} y={wy + wh / 2 - 6} width={ww} height="12" fill="#0a0d18" />
      {Array.from({ length: 9 }).map((_, i) => <rect key={i} x={wx} y={wy + 6 + i * 20} width={ww} height="11" fill="#2b3148" opacity={0.92} />)}
      {[0, 1, 2].map((r) => (
        <g key={r}>
          <rect x={1300} y={470 + r * 190} width={760} height={14} fill="#2a1c18" />
          {Array.from({ length: 8 }).map((_, i) => {
            const bh = 120 + rnd(r * 20 + i) * 40, bw = 70 + rnd(i + r) * 20;
            return (
              <g key={i}>
                <rect x={1315 + i * 82} y={470 + r * 190 - bh} width={bw} height={bh} fill={['#3b2e25', '#4a3a2c', '#2e2b33'][i % 3]} />
                <rect x={1325 + i * 82} y={470 + r * 190 - bh + 20} width={bw - 20} height={24} fill="#cbbd9c" opacity={0.65} />
              </g>
            );
          })}
        </g>
      ))}
      <g transform="translate(1440,150) scale(0.8)">
        <rect width="560" height="92" rx="6" fill={`url(#${id}brass)`} />
        <rect x="8" y="8" width="544" height="76" rx="4" fill="#1a1410" opacity={0.88} />
        <text x="280" y="42" textAnchor="middle" fill="#d9b66e" fontFamily="Georgia, serif" fontSize="22" letterSpacing="5">DEPARTMENT OF</text>
        <text x="280" y="72" textAnchor="middle" fill="#d9b66e" fontFamily="Georgia, serif" fontSize="24" letterSpacing="4" fontWeight="bold">IMPOSSIBLE THINGS</text>
      </g>
      <g transform="translate(1130,330)">
        <circle r="58" fill="#e7dcc4" stroke="#2a1c18" strokeWidth="8" />
        <line x1="0" y1="0" x2="0" y2="-38" stroke="#1a1410" strokeWidth="4" transform={`rotate(${-30 + f * 0.02})`} />
        <line x1="0" y1="0" x2="0" y2="-48" stroke="#1a1410" strokeWidth="2.5" transform={`rotate(${90 + f * 1.2})`} />
        <circle r="4" fill="#1a1410" />
      </g>
    </svg>
  );
};

/** middle: moonlight shafts through the blinds and a tall filing cabinet against the left wall. */
export const MidRoom: React.FC<{ f: number }> = ({ f }) => (
  <>
    <div style={{ position: 'absolute', inset: 0, mixBlendMode: 'screen',
      background: 'linear-gradient(115deg, rgba(140,160,255,0) 22%, rgba(150,170,255,0.08) 30%, rgba(140,160,255,0) 38%, rgba(150,170,255,0.07) 44%, rgba(140,160,255,0) 52%)' }} />
    <div style={{ position: 'absolute', left: 40, top: 330, width: 200, height: 560, borderRadius: 6, background: 'linear-gradient(90deg,#2b2a33,#1a1920 85%)' }}>
      {[0, 1, 2, 3].map((i) => (
        <div key={i} style={{ position: 'absolute', left: 14, right: 14, top: 16 + i * 135, height: 118, borderRadius: 4, background: 'linear-gradient(180deg, rgba(255,255,255,0.05), rgba(0,0,0,0.25))' }}>
          <div style={{ position: 'absolute', left: '50%', top: 30, width: 62, height: 22, marginLeft: -31, background: '#c9b98a', opacity: 0.5, borderRadius: 2 }} />
        </div>
      ))}
    </div>
    <div style={{ position: 'absolute', left: 30, top: 300 + Math.sin(f / 40) * 0, width: 230, height: 34, borderRadius: 4, background: '#221f28' }} />
  </>
);

/** The impossible object: a brass-and-glass cube floating over the desk with a light inside. */
export const Cube: React.FC<{ f: number; glow: number; x: number; y: number; s?: number; id: string }> = ({ f, glow, x, y, s = 1, id }) => {
  const bob = Math.sin(f / 14) * 8 * s, ringRot = f * 1.6;
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0, overflow: 'visible' }}>
      <defs>
        <radialGradient id={`${id}halo`} cx="0.5" cy="0.5" r="0.5"><stop offset="0" stopColor="#ffffff" stopOpacity="1" /><stop offset="0.18" stopColor="#e3c6ff" stopOpacity="0.9" /><stop offset="0.45" stopColor="#9b5cff" stopOpacity="0.35" /><stop offset="1" stopColor="#6a2cff" stopOpacity="0" /></radialGradient>
        <filter id={`${id}soft`}><feGaussianBlur stdDeviation="2" /></filter>
      </defs>
      <g transform={`translate(${x},${y + bob}) scale(${s})`}>
        <circle r={220 * glow} fill={`url(#${id}halo)`} opacity={0.7} style={{ mixBlendMode: 'screen' }} />
        <g transform={`rotate(${ringRot * 0.4})`}><rect x="-44" y="-44" width="88" height="88" rx="8" fill="#2a1450" fillOpacity={0.55} stroke="#d6b06a" strokeWidth="4" /></g>
        <circle r={24 + 6 * glow} fill="#ffffff" opacity={0.95} filter={`url(#${id}soft)`} />
        <ellipse rx="84" ry="22" fill="none" stroke="#e6ccff" strokeOpacity={0.6} strokeWidth="2.5" strokeDasharray="10 14" transform={`rotate(${-18 + Math.sin(f / 30) * 6})`} strokeDashoffset={-ringRot} />
        <ellipse rx="96" ry="30" fill="none" stroke="#b07cff" strokeOpacity={0.4} strokeWidth="2" strokeDasharray="4 18" transform="rotate(24)" strokeDashoffset={ringRot * 1.3} />
        {Array.from({ length: 12 }).map((_, i) => {
          const a = rnd(i) * Math.PI * 2 + f / (40 + rnd(i + 3) * 40), r = 70 + rnd(i + 7) * 90 * glow, t = (f * (0.6 + rnd(i))) % 120;
          return <circle key={i} cx={Math.cos(a) * r} cy={Math.sin(a) * r * 0.5 - t} r={2 + rnd(i + 1) * 2.5} fill="#f0e0ff" opacity={0.7 * (1 - t / 120)} />;
        })}
      </g>
    </svg>
  );
};

/** foreground (sharp): the desk in front of Mira with the banker's lamp, the case files and the mug. */
export const Desk: React.FC<{ f: number; glow: number; id: string; lamp: number }> = ({ f, glow, id, lamp }) => (
  <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0, overflow: 'visible' }}>
    <defs>
      <linearGradient id={`${id}top`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#5a3420" /><stop offset="1" stopColor="#3a2014" /></linearGradient>
      <linearGradient id={`${id}front`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#3b2216" /><stop offset="1" stopColor="#1b0f0a" /></linearGradient>
      <radialGradient id={`${id}pool`} cx="0.5" cy="0.5" r="0.5"><stop offset="0" stopColor="#ffc77a" stopOpacity="0.75" /><stop offset="1" stopColor="#ff9a4a" stopOpacity="0" /></radialGradient>
      <radialGradient id={`${id}orb`} cx="0.5" cy="0.5" r="0.5"><stop offset="0" stopColor="#c08bff" stopOpacity="0.8" /><stop offset="1" stopColor="#7a3cff" stopOpacity="0" /></radialGradient>
      <linearGradient id={`${id}beam`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ffd59a" stopOpacity="0.32" /><stop offset="1" stopColor="#ffb060" stopOpacity="0" /></linearGradient>
      <filter id={`${id}s2`}><feGaussianBlur stdDeviation="2" /></filter>
      <filter id={`${id}s6`}><feGaussianBlur stdDeviation="6" /></filter>
    </defs>
    <path d="M 120 760 L 2040 760 L 2040 820 L 40 820 Z" fill={`url(#${id}top)`} />
    <rect x="40" y="820" width="2000" height="300" fill={`url(#${id}front)`} />
    <rect x="40" y="820" width="2000" height="6" fill="#7a4a2c" opacity={0.6} />
    {[0, 1].map((i) => <rect key={i} x={200 + i * 980} y={870} width={320} height={110} rx={6} fill="#2b1810" stroke="#4a2c1c" strokeWidth={3} />)}
    {[0, 1].map((i) => <rect key={`h${i}`} x={335 + i * 980} y={915} width={50} height={10} rx={5} fill="#c9a25a" />)}
    <g transform="translate(300,540)">
      <path d="M -150 230 L 150 230 L 70 -20 L -70 -20 Z" fill={`url(#${id}beam)`} opacity={lamp} style={{ mixBlendMode: 'screen' }} />
      <rect x="-50" y="212" width="100" height="18" rx="6" fill="#1d3a2c" />
      <rect x="-5" y="20" width="10" height="196" fill="#c9a25a" />
      <path d="M -78 -10 Q 0 -70 78 -10 L 60 20 L -60 20 Z" fill="#1f5a3e" />
      <path d="M -60 20 L 60 20" stroke="#fff3c8" strokeWidth="5" filter={`url(#${id}s2)`} opacity={lamp} />
    </g>
    <ellipse cx="300" cy="790" rx="240" ry="38" fill={`url(#${id}pool)`} opacity={lamp} style={{ mixBlendMode: 'screen' }} />
    <g transform="translate(460,720) rotate(-4)">
      <rect width="250" height="44" rx="3" fill="#c8b48a" />
      <rect y="-10" width="240" height="18" rx="3" fill="#b79f72" />
      <rect x="20" y="-24" width="230" height="16" rx="3" fill="#d6c49a" />
      <rect x="150" y="8" width="80" height="22" fill="#a3281e" opacity={0.85} />
      <text x="190" y="25" textAnchor="middle" fontFamily="Menlo, monospace" fontWeight="bold" fontSize="15" fill="#f2e6d0">X-0417</text>
    </g>
    <g transform="translate(1560,710)">
      <rect width="56" height="62" rx="8" fill="#d9d2c4" /><path d="M 56 14 q 22 4 0 34" stroke="#d9d2c4" strokeWidth="9" fill="none" />
      {[0, 1].map((i) => <path key={i} d={`M ${18 + i * 18} -6 q -10 -18 0 ${-34 - i * 6}`} stroke="#ffffff" strokeOpacity={0.12 + 0.05 * Math.sin(f / 10 + i)} strokeWidth="5" fill="none" filter={`url(#${id}s2)`} transform={`translate(${Math.sin(f / 20 + i) * 4},0)`} />)}
    </g>
    <ellipse cx="900" cy="772" rx={260 * (0.7 + 0.3 * glow)} ry={44} fill={`url(#${id}orb)`} opacity={Math.min(1, 0.7 * glow)} style={{ mixBlendMode: 'screen' }} />
    <ellipse cx="900" cy="772" rx={60 - Math.sin(f / 14) * 12} ry={12} fill="#000" opacity={0.45} filter={`url(#${id}s6)`} />
  </svg>
);

/** foreground (soft): the out-of-focus edge of a filing cabinet and a hanging pendant. */
export const NearEdge: React.FC = () => (
  <>
    <div style={{ position: 'absolute', left: 1760, top: 360, width: 420, height: 900, background: 'linear-gradient(90deg,#1a1d28,#0b0d14)', borderRadius: 10 }} />
    <div style={{ position: 'absolute', left: 1790, top: 450, width: 300, height: 14, background: '#3a3f52', borderRadius: 7 }} />
    <div style={{ position: 'absolute', left: -140, top: -80, width: 360, height: 260, borderRadius: '50%', background: 'radial-gradient(circle, #2a2234 0%, #0d0b12 70%)' }} />
  </>
);

/** The piece that crosses in front of the subject once (an office column the camera trucks past). */
export const Column: React.FC = () => (
  <div style={{ width: 260, height: 1500, background: 'linear-gradient(90deg,#0c0e16,#1b1f2c 45%,#0a0b12)', borderRadius: 8, boxShadow: 'inset -20px 0 40px rgba(150,170,255,0.06)' }} />
);

/** Dust in the lamp light (subject plane). */
export const Dust: React.FC<{ f: number }> = ({ f }) => (
  <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
    {Array.from({ length: 50 }).map((_, i) => {
      const x = (rnd(i) * W + Math.sin(f / 50 + i) * 40 + f * 0.4) % W, y = (rnd(i + 40) * H - f * (0.2 + rnd(i) * 0.4) + H) % H;
      return <circle key={i} cx={x} cy={y} r={1 + rnd(i + 3) * 2.2} fill="#ffe8c0" opacity={0.15 + 0.18 * rnd(i + 8)} />;
    })}
  </svg>
);

/** The floor of the close shot: dark boards with the lamp's warm pool and the object's violet one. */
export const Floor: React.FC<{ id: string; glow: number; horizon: number }> = ({ id, glow, horizon }) => {
  const y0 = horizon * H;
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <defs>
        <linearGradient id={`${id}fl`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#1c1622" /><stop offset="1" stopColor="#2c2026" /></linearGradient>
        <radialGradient id={`${id}fv`} cx="0.5" cy="0.5" r="0.5"><stop offset="0" stopColor="#a070ff" stopOpacity="0.45" /><stop offset="1" stopColor="#a070ff" stopOpacity="0" /></radialGradient>
      </defs>
      <rect x="0" y={y0} width={W} height={H - y0} fill={`url(#${id}fl)`} />
      {Array.from({ length: 14 }).map((_, i) => {
        const t = (i + 1) / 14, y = y0 + (H - y0) * t * t;
        return <line key={i} x1="0" y1={y} x2={W} y2={y} stroke="#0e0a10" strokeWidth={1 + 2 * t} opacity={0.6} />;
      })}
      {Array.from({ length: 22 }).map((_, i) => {
        const x = -400 + i * 130;
        return <line key={`v${i}`} x1={W / 2 + (x - W / 2) * 0.25} y1={y0} x2={x} y2={H} stroke="#0e0a10" strokeWidth={2} opacity={0.35} />;
      })}
      <ellipse cx={640} cy={y0 + 230} rx={420} ry={90} fill={`url(#${id}fv)`} opacity={glow} style={{ mixBlendMode: 'screen' }} />
    </svg>
  );
};
