import React from 'react';

const CAN_COLORS = ['#E9E4D8', '#C8553D', '#4F7CAC', '#8DB580', '#F2C14E', '#5C4B51', '#E07A5F', '#81B29A', '#3D405B'];

const PaintCan: React.FC<{ x: number; y: number; c: string; s?: number }> = ({ x, y, c, s = 1 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`}>
    <rect x={-26} y={-62} width={52} height={62} rx={4} fill="#B9BEC4" />
    <rect x={-26} y={-46} width={52} height={32} fill={c} />
    <rect x={-26} y={-66} width={52} height={8} rx={3} fill="#9EA4AB" />
    <rect x={-26} y={-62} width={10} height={62} fill="#fff" opacity={0.18} />
  </g>
);

export const StoreWall: React.FC<{ t?: number; dusk?: number }> = ({ t = 0 }) => {
  const sway = Math.sin(t / 40) * 4;
  return (
    <g>
      <rect width={1920} height={1080} fill="#E8D2AE" />
      {/* wainscot */}
      <rect y={640} width={1920} height={440} fill="#C9A77A" />
      {Array.from({ length: 25 }).map((_, i) => <rect key={i} x={i * 80} y={640} width={4} height={440} fill="#B48F63" />)}
      <rect y={632} width={1920} height={14} fill="#8E6A43" />
      {/* window + light */}
      <g>
        <rect x={110} y={140} width={360} height={380} rx={6} fill="#8E6A43" />
        <rect x={126} y={156} width={328} height={348} fill="#CFE6EE" />
        <rect x={126} y={156} width={328} height={348} fill="#FFF6DD" opacity={0.45} />
        <rect x={284} y={156} width={12} height={348} fill="#8E6A43" />
        <rect x={126} y={322} width={328} height={12} fill="#8E6A43" />
        <path d={`M 140 ${470 + sway} q 40 -60 90 -40 q -30 30 -90 40 Z`} fill="#7DA36A" opacity={0.6} />
        <polygon points="126,156 454,156 900,1080 300,1080" fill="url(#lightShaft)" opacity={0.6} />
      </g>
      {/* sign */}
      <g>
        <rect x={720} y={90} width={480} height={96} rx={10} fill="#7A2E28" />
        <rect x={732} y={102} width={456} height={72} rx={6} fill="none" stroke="#E9C98F" strokeWidth={3} />
        <text x={960} y={150} textAnchor="middle" fontFamily="Inter" fontWeight={900} fontSize={34} fill="#F3DFB8" letterSpacing={3}>HUTCH'S HARDWARE</text>
        <text x={960} y={206} textAnchor="middle" fontFamily="Inter" fontWeight={600} fontSize={18} fill="#7A5A3A" letterSpacing={6}>EST. 1961 · MAPLE HOLLOW</text>
      </g>
      {/* shelves with paint */}
      <g>
        {[300, 430, 560].map((sy, r) => (
          <g key={sy}>
            <rect x={1300} y={sy} width={560} height={16} fill="#8E6A43" />
            <rect x={1300} y={sy + 16} width={560} height={8} fill="#6E4F30" opacity={0.6} />
            {Array.from({ length: 8 }).map((_, i) => (
              <PaintCan key={i} x={1340 + i * 66} y={sy} c={CAN_COLORS[(i + r * 3) % CAN_COLORS.length]} s={0.95} />
            ))}
          </g>
        ))}
      </g>
      {/* pegboard */}
      <g>
        <rect x={560} y={270} width={300} height={300} rx={6} fill="#B98E5E" />
        {Array.from({ length: 10 }).map((_, i) => Array.from({ length: 10 }).map((__, j) => (
          <circle key={`${i}-${j}`} cx={578 + i * 29} cy={288 + j * 29} r={3} fill="#8E6A43" />
        )))}
        <rect x={600} y={300} width={16} height={110} rx={4} fill="#3F3F44" />
        <rect x={590} y={300} width={36} height={22} rx={4} fill="#C23B33" />
        <path d="M 680 320 l 0 120 m -16 -120 l 32 0" stroke="#5A5F66" strokeWidth={10} strokeLinecap="round" />
        <circle cx={770} cy={350} r={36} fill="none" stroke="#E2B33C" strokeWidth={14} />
        <rect x={640} y={470} width={160} height={70} rx={8} fill="#4F7CAC" />
        <text x={720} y={515} textAnchor="middle" fontFamily="Inter" fontWeight={800} fontSize={20} fill="#fff">TOOLS</text>
      </g>
      {/* ceiling lamp glow */}
      <ellipse cx={960} cy={20} rx={500} ry={120} fill="#FFF3D1" opacity={0.35} />
    </g>
  );
};

export const Counter: React.FC<{ y?: number; withShaker?: boolean; shake?: number }> = ({ y = 800, withShaker = true, shake = 0 }) => (
  <g>
    <rect x={0} y={y} width={1920} height={1080 - y} fill="#7A5233" />
    <rect x={0} y={y - 22} width={1920} height={30} rx={4} fill="#B98656" />
    <rect x={0} y={y - 22} width={1920} height={8} fill="#D4A673" />
    {Array.from({ length: 12 }).map((_, i) => <rect key={i} x={i * 170 + 40} y={y + 40} width={130} height={1080 - y - 70} rx={6} fill="#6C472B" />)}
    {withShaker ? (
      <g transform={`translate(${260 + Math.sin(shake * 2.7) * 3 * (shake ? 1 : 0)} ${y - 22})`}>
        <rect x={-90} y={-210} width={180} height={210} rx={10} fill="#5D6B78" />
        <rect x={-74} y={-190} width={148} height={120} rx={6} fill="#2F3740" />
        <rect x={-50} y={-160} width={100} height={70} rx={4} fill="#9AA5AF" />
        <circle cx={58} cy={-40} r={10} fill={shake ? '#7CD17C' : '#C23B33'} />
        <text x={-20} y={-30} fontFamily="Inter" fontWeight={700} fontSize={16} fill="#D9DEE3">MIX-PRO</text>
      </g>
    ) : null}
  </g>
);

export const PaintCanHeld: React.FC<{ x: number; y: number; s?: number; label?: string }> = ({ x, y, s = 1, label = 'Eggshell White' }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`}>
    <path d="M -44 -96 Q 0 -150 44 -96" stroke="#8A9096" strokeWidth={5} fill="none" />
    <rect x={-48} y={-100} width={96} height={110} rx={6} fill="#C7CCD1" />
    <rect x={-48} y={-74} width={96} height={56} fill="#F4F0E6" />
    <text x={0} y={-50} textAnchor="middle" fontFamily="Inter" fontWeight={800} fontSize={13} fill="#7A6A55">{label.split(' ')[0].toUpperCase()}</text>
    <text x={0} y={-33} textAnchor="middle" fontFamily="Inter" fontWeight={600} fontSize={11} fill="#7A6A55">{(label.split(' ')[1] || '').toUpperCase()}</text>
    <rect x={-48} y={-106} width={96} height={12} rx={4} fill="#A9AFB5" />
  </g>
);
