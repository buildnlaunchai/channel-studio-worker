import React from 'react';
import { lerp } from './lib';

const SH = 'url(#pp)', SHS = 'url(#pps)';

export const Phone: React.FC<{ x: number; y: number; s?: number; label?: string; f?: number; buzz?: boolean; r?: number }> = ({ x, y, s = 1, label = '', f = 0, buzz, r = 0 }) => {
  const b = buzz ? Math.sin(f * 2.2) * 4 * (Math.floor(f / 12) % 2) : 0;
  return (
    <g transform={`translate(${x + b} ${y}) rotate(${r + b * 0.6}) scale(${s})`}>
      <g filter={SH}><rect x={-70} y={-130} width={140} height={260} rx={22} fill="#1E2126" /></g>
      <rect x={-60} y={-116} width={120} height={232} rx={14} fill={buzz ? '#2F6E5A' : '#2A3340'} />
      <text x={0} y={-40} textAnchor="middle" fontFamily="Inter" fontWeight={800} fontSize={label.length > 8 ? 17 : 26} fill="#FFFFFF">{label}</text>
      {buzz ? <text x={0} y={-10} textAnchor="middle" fontFamily="Inter" fontWeight={600} fontSize={14} fill="#CFE9DD">incoming call</text> : null}
      {buzz ? <g><circle cx={-30} cy={70} r={18} fill="#E0473A" /><circle cx={30} cy={70} r={18} fill="#3BBE6A" /></g> : null}
      {buzz && Math.floor(f / 12) % 2 ? <g stroke="#F4E7CB" strokeWidth={5} strokeLinecap="round" fill="none"><path d="M -92 -60 q -14 30 0 60" /><path d="M 92 -60 q 14 30 0 60" /><path d="M -110 -76 q -22 46 0 92" /><path d="M 110 -76 q 22 46 0 92" /></g> : null}
    </g>
  );
};

export const Sandwich: React.FC<{ x: number; y: number; s?: number; open?: boolean; folded?: boolean; r?: number }> = ({ x, y, s = 1, folded, r = 0 }) => (
  <g transform={`translate(${x} ${y}) rotate(${r}) scale(${s})`} filter={SH}>
    {folded ? (
      <g><rect x={-60} y={-10} width={120} height={14} rx={2} fill="#F3ECD8" /><rect x={-60} y={-24} width={120} height={14} rx={2} fill="#EDE4CC" /></g>
    ) : (
      <g>
        <path d="M -90 0 L 90 0 L 0 -110 Z" fill="#E7C891" />
        <path d="M -80 -8 L 80 -8 L 70 -22 L -70 -22 Z" fill="#7FB060" />
        <path d="M -70 -24 L 70 -24 L 58 -38 L -58 -38 Z" fill="#D9604A" />
        <path d="M -100 4 L 100 4 L 30 -120 L -30 -120 Z" fill="#F5EEDA" opacity={0.55} />
      </g>
    )}
  </g>
);

export const Mug: React.FC<{ x: number; y: number; s?: number; steam?: number; f?: number }> = ({ x, y, s = 1, steam = 0, f = 0 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`}>
    <g filter={SHS}><path d="M -36 -80 L 36 -80 L 30 0 L -30 0 Z" fill="#F1E7D6" /><path d="M 34 -62 C 64 -62 64 -20 30 -20" stroke="#F1E7D6" strokeWidth={10} fill="none" /></g>
    <text x={0} y={-34} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={14} fill="#B0322A">HUTCH'S</text>
    {steam > 0 ? <g opacity={steam} stroke="#fff" strokeWidth={5} fill="none" strokeLinecap="round">{[-12, 10].map((dx, i) => <path key={i} d={`M ${dx} -92 q ${10 * Math.sin(f / 8 + i)} -20 0 -40 q ${-10 * Math.sin(f / 8 + i)} -20 0 -40`} />)}</g> : null}
  </g>
);

export const Clock: React.FC<{ x: number; y: number; r?: number; f: number; speed?: number; start?: number }> = ({ x, y, r = 60, f, speed = 0.02, start = 0.3 }) => {
  const h = start + f * speed / 12, m = start * 12 + f * speed;
  return (
    <g transform={`translate(${x} ${y})`}>
      <g filter={SH}><circle r={r} fill="#F7F1E3" /></g>
      <circle r={r} fill="none" stroke="#3A2418" strokeWidth={r * 0.1} />
      {Array.from({ length: 12 }).map((_, i) => <rect key={i} x={-2} y={-r * 0.85} width={4} height={r * 0.14} fill="#3A2418" transform={`rotate(${i * 30})`} />)}
      <line x1={0} y1={0} x2={Math.sin(h * Math.PI * 2) * r * 0.45} y2={-Math.cos(h * Math.PI * 2) * r * 0.45} stroke="#3A2418" strokeWidth={r * 0.09} strokeLinecap="round" />
      <line x1={0} y1={0} x2={Math.sin(m * Math.PI * 2) * r * 0.7} y2={-Math.cos(m * Math.PI * 2) * r * 0.7} stroke="#C8392F" strokeWidth={r * 0.06} strokeLinecap="round" />
      <circle r={r * 0.07} fill="#3A2418" />
    </g>
  );
};

export const Laptop: React.FC<{ x: number; y: number; s?: number; f: number; mode?: 'sheet' | 'game' | 'night'; fill?: number }> = ({ x, y, s = 1, f, mode = 'sheet', fill = 1 }) => {
  const cols = ['#86B07A', '#F0BE45', '#E17B5B', '#3F78A8', '#E9A6B0', '#6FAE96', '#C8392F'];
  const n = Math.floor(fill * 48);
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <g filter={SH}><rect x={-230} y={-300} width={460} height={290} rx={14} fill="#2B2F35" /></g>
      <rect x={-214} y={-284} width={428} height={258} rx={6} fill={mode === 'game' ? '#1C2333' : '#F7F7F2'} />
      {mode !== 'game' ? Array.from({ length: 48 }).map((_, i) => (
        <rect key={i} x={-206 + (i % 6) * 70} y={-272 + Math.floor(i / 6) * 30} width={64} height={24} fill={i < n ? cols[(i * 5 + Math.floor(i / 6)) % cols.length] : '#E8E8E2'} opacity={i < n ? 0.85 : 1} />
      )) : (
        <g>
          {Array.from({ length: 12 }).map((_, i) => <rect key={i} x={-196 + (i % 4) * 100} y={-262 + Math.floor(i / 4) * 76} width={84} height={64} rx={6} fill="#2F3A52" stroke="#6E86B8" strokeWidth={3} />)}
          <g fill="#C9D6F2"><rect x={-160} y={-250} width={10} height={44} /><rect x={-172} y={-214} width={34} height={8} /><circle cx={-54} cy={-226} r={18} fill="#86B07A" /><rect x={-60} y={-254} width={12} height={14} /><path d="M 30 -250 L 62 -250 L 62 -222 Q 46 -200 30 -222 Z" fill="#E9A6B0" /><rect x={138} y={-176} width={10} height={44} fill="#F0BE45" /></g>
        </g>
      )}
      <g filter={SHS}><path d="M -270 0 L 270 0 L 240 -14 L -240 -14 Z" fill="#9EA4AB" /></g>
      {mode === 'night' ? <ellipse cx={0} cy={-150} rx={420} ry={300} fill="#CFE3FF" opacity={0.14} /> : null}
    </g>
  );
};

export const Sticky: React.FC<{ x: number; y: number; text: string; r?: number; k?: number; c?: string; w?: number }> = ({ x, y, text, r = 0, k = 1, c = '#F6E27A', w = 300 }) => (
  <g transform={`translate(${x} ${y}) rotate(${r}) scale(${0.5 + 0.5 * k})`} opacity={k}>
    <g filter={SH}><rect x={-w / 2} y={-70} width={w} height={140} fill={c} /></g>
    <rect x={-w / 2} y={-70} width={w} height={24} fill="#000" opacity={0.05} />
    <text x={0} y={14} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={40} fill="#3A2418">{text}</text>
  </g>
);

export const Bolt: React.FC<{ x: number; y: number; kind: 'lag' | 'carriage'; s?: number; r?: number; glow?: string }> = ({ x, y, kind, s = 1, r = 0, glow }) => (
  <g transform={`translate(${x} ${y}) rotate(${r}) scale(${s})`} filter={SHS}>
    {glow ? <circle r={110} fill={glow} opacity={0.25} /> : null}
    {kind === 'lag' ? <polygon points="-40,-90 40,-90 48,-70 -48,-70" fill="#9AA3AB" /> : <path d="M -50 -70 Q 0 -120 50 -70 Z" fill="#9AA3AB" />}
    <rect x={-14} y={-72} width={28} height={150} fill="#B8C0C7" />
    {Array.from({ length: 9 }).map((_, i) => <rect key={i} x={-18} y={-50 + i * 14} width={36} height={4} fill="#8B949C" transform={`skewY(-12)`} />)}
    {kind === 'lag' ? <polygon points="-14,78 14,78 0,108" fill="#B8C0C7" /> : <rect x={-14} y={74} width={28} height={10} fill="#B8C0C7" />}
  </g>
);

export const Apron: React.FC<{ x: number; y: number; s?: number; r?: number }> = ({ x, y, s = 1, r = 0 }) => (
  <g transform={`translate(${x} ${y}) rotate(${r}) scale(${s})`} filter={SH}>
    <path d="M -110 -160 L 110 -160 L 130 160 L -130 160 Z" fill="#C8392F" />
    <path d="M -60 -160 L -50 -260 M 60 -160 L 50 -260" stroke="#9E2C27" strokeWidth={14} />
    <rect x={-60} y={-80} width={120} height={56} rx={6} fill="#B0322A" />
    <text x={0} y={-42} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={24} fill="#F6E4C6">HUTCH'S</text>
  </g>
);

export const TomatoCage: React.FC<{ x: number; y: number; s?: number }> = ({ x, y, s = 1 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`} filter={SHS} stroke="#7A8A92" strokeWidth={6} fill="none">
    <path d="M -70 -260 L -40 0 M 70 -260 L 40 0 M 0 -270 L 0 0" />
    <ellipse cx={0} cy={-250} rx={74} ry={16} /><ellipse cx={0} cy={-160} rx={62} ry={13} /><ellipse cx={0} cy={-70} rx={50} ry={11} />
  </g>
);

export const SandpaperTower: React.FC<{ x: number; y: number; n: number; s?: number }> = ({ x, y, n, s = 1 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`}>
    {Array.from({ length: n }).map((_, i) => (
      <g key={i} filter={SHS} transform={`translate(${Math.sin(i * 1.7) * 8} ${-i * 30}) rotate(${Math.sin(i * 2.3) * 4})`}>
        <rect x={-80} y={-28} width={160} height={28} rx={3} fill={i % 2 ? '#D9A55A' : '#C98F44'} />
        <text x={0} y={-8} textAnchor="middle" fontFamily="Inter" fontWeight={800} fontSize={13} fill="#5A3B22">GRIT 120</text>
      </g>
    ))}
  </g>
);

export const FlapperWall: React.FC<{ x: number; y: number; rows?: number; cols?: number; s?: number; missing?: number }> = ({ x, y, rows = 7, cols = 9, s = 1, missing = 0 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`}>
    {Array.from({ length: rows * cols }).map((_, i) => {
      const r = Math.floor(i / cols), c = i % cols;
      if (i >= rows * cols - missing) return null;
      return (
        <g key={i} transform={`translate(${c * 104} ${-r * 76})`} filter={SHS}>
          <rect x={0} y={-72} width={98} height={72} rx={3} fill={(r + c) % 2 ? '#3F78A8' : '#4D88B8'} />
          <circle cx={30} cy={-36} r={18} fill="#E46F66" />
          <text x={66} y={-30} textAnchor="middle" fontFamily="Inter" fontWeight={900} fontSize={13} fill="#FFFFFF">FLAP</text>
        </g>
      );
    })}
  </g>
);

export const Confetti: React.FC<{ f: number; at: number; x?: number; y?: number }> = ({ f, at, x = 960, y = 300 }) => {
  if (f < at) return null;
  const t = f - at;
  const cols = ['#C8392F', '#F0BE45', '#3F78A8', '#86B07A', '#E9A6B0', '#FFFFFF'];
  return (
    <g>
      {Array.from({ length: 70 }).map((_, i) => {
        const a = (i * 137.5) * Math.PI / 180, sp = 10 + (i * 7) % 14;
        const px = x + Math.cos(a) * sp * t * 1.1, py = y + Math.sin(a) * sp * t * 0.7 + 0.45 * t * t;
        return <rect key={i} x={px} y={py} width={16} height={9} fill={cols[i % 6]} transform={`rotate(${t * 12 + i * 30} ${px} ${py})`} opacity={Math.max(0, 1 - t / 70)} />;
      })}
    </g>
  );
};

export const PieSlice: React.FC<{ x: number; y: number; s?: number; tiny?: boolean }> = ({ x, y, s = 1, tiny }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`}>
    <g filter={SH}><ellipse cx={0} cy={0} rx={tiny ? 70 : 170} ry={tiny ? 22 : 52} fill="#FBF7EE" /></g>
    <ellipse cx={0} cy={-3} rx={tiny ? 54 : 130} ry={tiny ? 15 : 38} fill="none" stroke="#E2DCCB" strokeWidth={3} />
    <g transform={`scale(${tiny ? 0.35 : 1})`} filter={SHS}>
      <path d="M -80 -10 L 80 -10 L 0 -60 Z" fill="#E6A35A" /><path d="M -80 -10 L 80 -10 L 80 10 L -80 10 Z" fill="#D18A44" /><path d="M -80 -10 L 0 -60" stroke="#C97A3A" strokeWidth={8} />
    </g>
  </g>
);

export const Cupcake: React.FC<{ x: number; y: number; f: number; s?: number }> = ({ x, y, f, s = 1 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`} filter={SHS}>
    <path d="M -40 0 L 40 0 L 50 -50 L -50 -50 Z" fill="#E9A6B0" />
    <ellipse cx={0} cy={-62} rx={56} ry={26} fill="#FBF3E4" />
    <rect x={-4} y={-120} width={8} height={50} fill="#3F78A8" />
    <path d={`M 0 -122 q ${-8 + Math.sin(f / 3) * 3} -16 0 -30 q ${8 + Math.sin(f / 3) * 3} 14 0 30 Z`} fill="#F0BE45" />
  </g>
);

export const WaterHeater: React.FC<{ x: number; y: number; s?: number; f: number; at?: number }> = ({ x, y, s = 1, f, at = 9999 }) => {
  const k = lerp(f, at, at + 20);
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <g filter={SH}><rect x={-120} y={-460} width={240} height={460} rx={40} fill="#D6DCE0" /></g>
      <rect x={-120} y={-460} width={40} height={460} rx={20} fill="#fff" opacity={0.3} />
      <rect x={-50} y={-120} width={100} height={60} rx={6} fill="#9AA3AB" />
      <g transform="translate(110 -300) rotate(12)" filter={SH}>
        <path d="M 0 0 L 170 0 L 200 50 L 170 100 L 0 100 Z" fill="#F4E7CB" />
        <circle cx={180} cy={50} r={8} fill="#6E4C2C" />
        <text x={84} y={70} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={54} fill="#C8392F">10%</text>
        {k > 0 ? <g><path d={`M 20 50 L ${20 + 130 * k} 50`} stroke="#3A2418" strokeWidth={7} strokeLinecap="round" />{k >= 1 ? <text x={90} y={-14} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={64} fill="#3A2418">20%</text> : null}</g> : null}
        <text x={84} y={92} textAnchor="middle" fontFamily="Inter" fontWeight={800} fontSize={14} fill="#3A2418">OFF</text>
      </g>
    </g>
  );
};

export const Bucket: React.FC<{ x: number; y: number; s?: number }> = ({ x, y, s = 1 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`} filter={SH}>
    <path d="M -110 -220 L 110 -220 L 92 0 L -92 0 Z" fill="#E9E7E1" />
    <rect x={-116} y={-232} width={232} height={22} rx={6} fill="#D2CFC6" />
    <text x={0} y={-120} textAnchor="middle" fontFamily="Inter" fontWeight={900} fontSize={30} fill="#3F78A8">DRYWALL</text>
    <text x={0} y={-86} textAnchor="middle" fontFamily="Inter" fontWeight={800} fontSize={20} fill="#3F78A8">COMPOUND</text>
  </g>
);

export const Envelope: React.FC<{ x: number; y: number; s?: number; r?: number }> = ({ x, y, s = 1, r = 0 }) => (
  <g transform={`translate(${x} ${y}) rotate(${r}) scale(${s})`} filter={SH}>
    <rect x={-90} y={-55} width={180} height={110} rx={4} fill="#F4E7CB" /><path d="M -90 -55 L 0 10 L 90 -55" stroke="#C9B48E" strokeWidth={4} fill="none" />
    <rect x={-60} y={-80} width={120} height={40} fill="#86B07A" /><text x={0} y={-52} textAnchor="middle" fontFamily="Inter" fontWeight={900} fontSize={22} fill="#2F5A2A">$</text>
  </g>
);

export const Burrito: React.FC<{ x: number; y: number; s?: number }> = ({ x, y, s = 1 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`} filter={SH}>
    <rect x={-90} y={-36} width={180} height={72} rx={36} fill="#E8D1A0" />
    <rect x={-90} y={-36} width={90} height={72} rx={10} fill="#C8CDD2" />
    <text x={-45} y={8} textAnchor="middle" fontFamily="Inter" fontWeight={900} fontSize={14} fill="#C8392F">GAS-N-GO</text>
  </g>
);

export const Rain: React.FC<{ f: number; n?: number; op?: number }> = ({ f, n = 90, op = 0.5 }) => (
  <g opacity={op}>
    {Array.from({ length: n }).map((_, i) => {
      const x = (i * 211) % 1920, sp = 18 + (i % 7) * 4;
      const y = ((i * 97) % 1080 + f * sp) % 1180 - 100;
      return <line key={i} x1={x} y1={y} x2={x - 6} y2={y + 46} stroke="#DCE8F2" strokeWidth={2.5} strokeLinecap="round" />;
    })}
    {Array.from({ length: 40 }).map((_, i) => {
      const x = 180 + (i * 389) % 1560, y = 140 + (i * 173) % 560;
      const ph = ((f + i * 13) % 90) / 90;
      return <ellipse key={`d${i}`} cx={x} cy={y + ph * 40} rx={6} ry={8} fill="#E9F2F8" opacity={0.5 * (1 - ph)} />;
    })}
  </g>
);

export const Truck: React.FC<{ x: number; y: number; s?: number; f: number }> = ({ x, y, s = 1, f }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`}>
    <g filter={SH}>
      <rect x={-420} y={-360} width={560} height={300} rx={10} fill="#F2F0EA" />
      <path d="M 140 -280 L 300 -280 L 360 -180 L 360 -60 L 140 -60 Z" fill="#3F78A8" />
      <rect x={180} y={-260} width={110} height={70} fill="#BFDDE2" />
    </g>
    <text x={-140} y={-230} textAnchor="middle" fontFamily="Inter" fontWeight={900} fontSize={54} fill="#3F78A8">FLAPPERS</text>
    <text x={-140} y={-160} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={70} fill="#C8392F">× 400</text>
    {[-300, -40, 260].map((wx) => <g key={wx} transform={`translate(${wx} -60) rotate(${-f * 4})`}><circle r={52} fill="#22262B" /><circle r={22} fill="#9AA3AB" /><rect x={-4} y={-22} width={8} height={44} fill="#6B7177" /></g>)}
  </g>
);

export const BigLabel: React.FC<{ f: number; lines: string[]; at: number[] }> = ({ f, lines, at }) => (
  <g>
    <g filter={SH}><rect x={410} y={150} width={1100} height={780} rx={10} fill="#FBF6EA" /></g>
    <rect x={410} y={150} width={1100} height={140} fill="#EDE4D0" />
    <text x={960} y={250} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={70} fill="#8A7458">HUTCH'S PAINT</text>
    {lines.map((l, i) => {
      const hi = lerp(f, at[i], at[i] + 12);
      return (
        <g key={i}>
          <rect x={520} y={360 + i * 160} width={880 * hi} height={110} fill="#F6E27A" opacity={0.8} />
          <text x={960} y={445 + i * 160} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={i === 0 ? 92 : 80} fill="#3A2418">{l}</text>
        </g>
      );
    })}
  </g>
);
