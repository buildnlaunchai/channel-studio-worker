import React from 'react';
import { Img, staticFile } from 'remotion';

const SH = 'url(#pp)';
const SHS = 'url(#pps)';
const CANS = ['#F1EBDD', '#D2553F', '#3F78A8', '#86B07A', '#F0BE45', '#6B4E57', '#E17B5B', '#6FAE96', '#2F3555', '#E9A6B0'];

export const Can: React.FC<{ x: number; y: number; c: string; s?: number; w?: number }> = ({ x, y, c, s = 1, w = 56 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`} filter={SHS}>
    <rect x={-w / 2} y={-68} width={w} height={68} rx={5} fill="#B7BCC2" />
    <rect x={-w / 2} y={-52} width={w} height={36} fill={c} />
    <rect x={-w / 2 + 6} y={-44} width={w - 12} height={6} fill="#fff" opacity={0.35} />
    <rect x={-w / 2} y={-73} width={w} height={9} rx={4} fill="#9CA2A9" />
    <rect x={-w / 2} y={-68} width={10} height={68} fill="#fff" opacity={0.18} />
  </g>
);

/** Back wall layer — teal painted wall, wood shelving, hand-painted sign, window. cam = parallax offset px */
export const BackWall2: React.FC<{ t: number; cam?: number; blur?: boolean }> = ({ t, cam = 0, blur = true }) => (
  <g transform={`translate(${cam * 0.35} 0)`}>
    <g filter={blur ? 'url(#blur2)' : undefined}>
      <rect x={-200} width={2320} height={1080} fill="#4B7F78" />
      {/* plank texture */}
      {Array.from({ length: 30 }).map((_, i) => <rect key={i} x={-200 + i * 80} y={0} width={3} height={700} fill="#3E6C66" opacity={0.45} />)}
      {/* sign */}
      <g filter={SH}>
        <rect x={700} y={70} width={520} height={120} rx={8} fill="#F1E2C3" />
        <rect x={714} y={84} width={492} height={92} rx={4} fill="none" stroke="#B0322A" strokeWidth={4} />
        <text x={960} y={146} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={44} fill="#B0322A" letterSpacing={1}>Hutch's Hardware</text>
      </g>
      <text x={960} y={226} textAnchor="middle" fontFamily="Fraunces" fontStyle="italic" fontWeight={700} fontSize={24} fill="#D9C7A0" opacity={0.85}>est. 1961 · Maple Hollow</text>
      {/* window */}
      <g filter={SH}>
        <rect x={60} y={150} width={420} height={420} rx={8} fill="#7A5434" />
        <rect x={80} y={170} width={380} height={380} fill="#FFE9B8" />
        <rect x={80} y={170} width={380} height={380} fill="#FFF6DE" opacity={0.6} />
        <rect x={262} y={170} width={16} height={380} fill="#7A5434" />
        <rect x={80} y={352} width={380} height={16} fill="#7A5434" />
      </g>
      <g opacity={0.5}>
        <circle cx={150} cy={250} r={60} fill="#B9D59A" />
        <circle cx={210} cy={230} r={46} fill="#9FC283" />
      </g>
      {/* right shelving */}
      <g>
        <rect x={1280} y={260} width={640} height={440} fill="#3A6560" opacity={0.5} />
        {[360, 500, 640].map((sy, r) => (
          <g key={sy}>
            {Array.from({ length: 9 }).map((_, i) => <Can key={i} x={1320 + i * 66} y={sy} c={CANS[(i * 3 + r * 5) % CANS.length]} s={0.95} />)}
            <rect x={1280} y={sy} width={660} height={18} fill="#8C6239" filter={SHS} />
          </g>
        ))}
      </g>
      {/* pegboard left-center */}
      <g filter={SH}>
        <rect x={560} y={300} width={330} height={300} rx={6} fill="#C59A66" />
        {Array.from({ length: 11 }).map((_, i) => Array.from({ length: 10 }).map((__, j) => (
          <circle key={`${i}-${j}`} cx={578 + i * 30} cy={318 + j * 29} r={3.2} fill="#8F6A40" />
        )))}
      </g>
      <g filter={SHS}>
        <rect x={604} y={330} width={18} height={120} rx={4} fill="#3B3B40" /><rect x={592} y={330} width={42} height={26} rx={5} fill="#C8392F" />
        <path d="M 690 344 l 0 130 m -20 -130 l 40 0" stroke="#59606A" strokeWidth={12} strokeLinecap="round" />
        <circle cx={790} cy={380} r={40} fill="none" stroke="#E6B33A" strokeWidth={16} />
        <rect x={650} y={500} width={190} height={70} rx={8} fill="#F1E2C3" />
        <text x={745} y={546} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={36} fill="#3C6461">Ask Rosa!</text>
      </g>
      {/* wainscot */}
      <rect x={-200} y={690} width={2320} height={400} fill="#A57A4E" />
      {Array.from({ length: 30 }).map((_, i) => <rect key={i} x={-200 + i * 90} y={690} width={5} height={400} fill="#8B6440" />)}
      <rect x={-200} y={680} width={2320} height={18} fill="#6E4C2C" />
    </g>
    {/* light shaft over wall (not blurred twice) */}
    <polygon points="80,170 460,170 1250,1080 380,1080" fill="url(#shaft)" />
  </g>
);

/** Hanging pendant lamps — midground */
export const Lamps: React.FC<{ cam?: number; t: number }> = ({ cam = 0, t }) => (
  <g transform={`translate(${cam * 0.6} 0)`}>
    {[520, 1400].map((x, i) => {
      const sw = Math.sin(t / 45 + i) * 1.5;
      return (
        <g key={x} transform={`rotate(${sw} ${x} 0)`}>
          <line x1={x} y1={0} x2={x} y2={110} stroke="#2A1A12" strokeWidth={4} />
          <ellipse cx={x} cy={190} rx={150} ry={60} fill="#FFD98A" opacity={0.25} filter="url(#glow)" />
          <path d={`M ${x - 70} 170 L ${x - 26} 108 L ${x + 26} 108 L ${x + 70} 170 Z`} fill="#2E4E4B" filter={SH} />
          <ellipse cx={x} cy={170} rx={70} ry={10} fill="#FFE7A8" />
          <circle cx={x} cy={176} r={14} fill="#FFF4D0" />
        </g>
      );
    })}
  </g>
);

/** Front counter with props. */
export const Counter2: React.FC<{ y?: number; cam?: number; t: number; register?: boolean }> = ({ y = 860, cam = 0, register = true }) => (
  <g transform={`translate(${cam} 0)`}>
    <g filter="url(#ppl)">
      <rect x={-200} y={y} width={2320} height={1080 - y + 40} fill="#6E4A2E" />
      <rect x={-200} y={y - 28} width={2320} height={38} rx={4} fill="#B07C4D" />
    </g>
    <rect x={-200} y={y - 28} width={2320} height={9} fill="#CF9C67" />
    {Array.from({ length: 14 }).map((_, i) => <rect key={i} x={-160 + i * 170} y={y + 36} width={136} height={1080 - y - 70} rx={8} fill="#5E3E25" />)}
    {Array.from({ length: 40 }).map((_, i) => <rect key={i} x={-200 + i * 58} y={y + 14} width={2} height={1080 - y} fill="#4E3320" opacity={0.25} />)}
    {/* cup of stir sticks */}
    <g transform={`translate(330 ${y - 28})`} filter={SHS}>
      {[-14, -4, 6, 16].map((dx, i) => <rect key={i} x={dx - 4} y={-118 + i * 4} width={9} height={100} rx={3} fill="#E9CFA1" transform={`rotate(${dx / 2} ${dx} -20)`} />)}
      <path d="M -34 -60 L 34 -60 L 28 0 L -28 0 Z" fill="#3F78A8" />
      <text x={0} y={-24} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={16} fill="#F1E2C3">FREE</text>
    </g>
    {/* bell */}
    <g transform={`translate(760 ${y - 28})`} filter={SHS}>
      <ellipse cx={0} cy={-4} rx={34} ry={8} fill="#6B6B6B" />
      <path d="M -26 -6 C -26 -40 26 -40 26 -6 Z" fill="#D8B24A" />
      <circle cx={0} cy={-38} r={5} fill="#D8B24A" />
    </g>
    {register ? (
      <g transform={`translate(1750 ${y - 28})`} filter={SH}>
        <path d="M -130 0 L -110 -150 L 110 -150 L 130 0 Z" fill="#3A3F45" />
        <rect x={-96} y={-230} width={192} height={86} rx={8} fill="#2B3035" />
        <rect x={-80} y={-216} width={160} height={50} rx={4} fill="#1C2A22" />
        <text x={0} y={-180} textAnchor="middle" fontFamily="Inter" fontWeight={700} fontSize={30} fill="#7CE39A">$12.00</text>
        {Array.from({ length: 4 }).map((_, i) => Array.from({ length: 5 }).map((__, j) => (
          <rect key={`${i}${j}`} x={-90 + j * 36} y={-132 + i * 28} width={28} height={20} rx={4} fill={i === 3 && j === 4 ? '#C8392F' : '#D9D4C8'} />
        )))}
      </g>
    ) : null}
  </g>
);

/** Out-of-focus foreground framing objects */
export const Foreground: React.FC<{ cam?: number }> = ({ cam = 0 }) => (
  <g transform={`translate(${cam * 1.6} 0)`} filter="url(#blur14)">
    <g opacity={0.95}>
      <Can x={60} y={1120} c="#C8392F" s={3.2} />
      <Can x={250} y={1150} c="#F0BE45" s={2.6} />
    </g>
    <g>
      
    </g>
  </g>
);

export const Dust: React.FC<{ t: number }> = ({ t }) => (
  <g>
    {Array.from({ length: 46 }).map((_, i) => {
      const r = (i * 9301 + 49297) % 233280 / 233280;
      const r2 = (i * 4253 + 1777) % 1000 / 1000;
      const x = 120 + ((r * 900 + t * (0.25 + r2 * 0.35)) % 900) + r2 * 220;
      const y = 200 + ((r2 * 760 + Math.sin(t / 30 + i) * 24 + t * 0.12 * (r - 0.5)) % 800);
      const inShaft = (x - 80) < (y - 170) * 0.9 + 380 && x > 80 + (y - 170) * 0.33;
      return <circle key={i} cx={x} cy={y} r={1.2 + r2 * 2.4} fill="#FFF3D2" opacity={inShaft ? 0.35 + 0.4 * Math.abs(Math.sin(t / 20 + i)) : 0.05} />;
    })}
  </g>
);

/** Final grade: warm/cool overlay, paper texture, grain, vignette */
export const Grade: React.FC<{ t: number; warm?: number }> = ({ t, warm = 1 }) => (
  <>
    <svg width={1920} height={1080} style={{ position: 'absolute', inset: 0 }}>
      <rect width={1920} height={1080} fill="url(#gradeWarm)" opacity={warm} />
      <rect width={1920} height={1080} fill="url(#vig2)" />
    </svg>
    <Img src={staticFile('paper.png')} style={{ position: 'absolute', inset: 0, width: 1920, height: 1080, mixBlendMode: 'soft-light', opacity: 0.22 }} />
    <Img src={staticFile(`grain${Math.floor(t / 2) % 4}.png`)} style={{ position: 'absolute', inset: 0, width: 1920, height: 1080, mixBlendMode: 'soft-light', opacity: 0.07 }} />
  </>
);
