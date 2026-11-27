import React from 'react';
import { AbsoluteFill, useCurrentFrame } from 'remotion';
import '@fontsource/fraunces/700.css';
import '@fontsource/fraunces/900.css';
import '@fontsource/fraunces/700-italic.css';
import '@fontsource/caveat/700.css';
import { Person2, Defs2, Mitten, LOOK2 } from './chars2';
import { BackWall2, Lamps, Counter2, Foreground, Dust, Grade } from './sets2';

export const PaperCan: React.FC<{ x: number; y: number; s?: number }> = ({ x, y, s = 1 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`} filter="url(#pp)">
    <path d="M -50 -104 Q 0 -168 50 -104" stroke="#80868D" strokeWidth={6} fill="none" />
    <rect x={-54} y={-108} width={108} height={118} rx={7} fill="#C9CED3" />
    <rect x={-54} y={-80} width={108} height={60} fill="#FBF6EA" />
    <text x={0} y={-54} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={17} fill="#8A7458">Eggshell</text>
    <text x={0} y={-33} textAnchor="middle" fontFamily="Fraunces" fontStyle="italic" fontWeight={700} fontSize={15} fill="#8A7458">white</text>
    <rect x={-54} y={-114} width={108} height={13} rx={5} fill="#A6ACB2" />
    <rect x={-54} y={-108} width={14} height={118} fill="#fff" opacity={0.2} />
  </g>
);

export const TimeTag: React.FC<{ x: number; y: number; text: string; r?: number }> = ({ x, y, text, r = -3 }) => (
  <g transform={`translate(${x} ${y}) rotate(${r})`}>
    <g filter="url(#pp)">
      <path d="M 0 0 L 360 0 L 380 36 L 360 72 L 0 72 Z" fill="#F4E7CB" />
    </g>
    <circle cx={350} cy={36} r={8} fill="#6E4C2C" />
    <text x={26} y={48} fontFamily="Fraunces" fontWeight={900} fontSize={32} fill="#3A2418">{text}</text>
  </g>
);

const Keys: React.FC<{ x: number; y: number; swing: number }> = ({ x, y, swing }) => (
  <g transform={`translate(${x} ${y}) rotate(${swing})`} filter="url(#pps)">
    <circle cx={0} cy={18} r={16} fill="none" stroke="#C9B06E" strokeWidth={5} />
    <g transform="translate(-4 30) rotate(12)"><rect x={-5} y={0} width={11} height={44} rx={3} fill="#D8C27E" /><circle cx={0} cy={0} r={10} fill="#D8C27E" /><rect x={5} y={30} width={8} height={5} fill="#D8C27E" /></g>
    <g transform="translate(8 30) rotate(-18)"><rect x={-5} y={0} width={11} height={40} rx={3} fill="#B9BEC4" /><circle cx={0} cy={0} r={10} fill="#B9BEC4" /></g>
    <rect x={-22} y={28} width={20} height={30} rx={4} fill="#C8392F" />
  </g>
);

export const Firing2: React.FC<{ still?: boolean }> = () => {
  const f = useCurrentFrame();
  const clean = { filter: 'saturate(1.12) contrast(1.05) brightness(1.04)' };
  const cam = -f * 0.25;
  const talk = Math.abs(Math.sin(f / 3.1)) * (Math.sin(f / 11) > 0 ? 1 : 0);
  const blink = ((f + 50) % 97) < 4 ? 1 : 0;
  const blinkR = ((f + 40) % 113) < 4 ? 1 : 0;
  return (
    <AbsoluteFill style={{ background: '#1a120c', ...clean }}>
      <svg width={1920} height={1080} style={{ position: 'absolute' }}>
        <Defs2 />
        <g transform={`translate(960 540) scale(${1 + f * 0.0004}) translate(-960 -540)`}>
          <BackWall2 t={f} cam={cam} />
          <Lamps t={f} cam={cam} />
          <Dust t={f} />
          <g transform={`translate(${cam * 0.85} 0)`}>
            <Person2 who="kowalski" x={470} y={1000} s={1.12} lookX={1} expr={{ mouth: 'o', brow: 'worried', eyes: 'wide' }} blink={blinkR} breathe={Math.sin(f / 25)}
              hands={<g><PaperCan x={0} y={-150} s={1.15} /><Mitten x={-56} y={-185} skin={LOOK2.kowalski.skin} r={-20} /><Mitten x={56} y={-185} skin={LOOK2.kowalski.skin} r={20} s={-1} /></g>} />
            <Person2 who="rosa" x={980} y={1004} s={1.2} lookX={0.9} lookY={-0.2} tilt={-2} expr={{ mouth: 'sad', brow: 'sad' }} blink={blinkR} breathe={Math.sin(f / 22)}
              hands={<g><Keys x={96} y={-246} swing={Math.sin(f / 9) * 6} /><Mitten x={96} y={-262} skin={LOOK2.rosa.skin} r={-30} /></g>} />
            <Person2 who="dale" x={1490} y={1006} s={1.24} flip lookX={-0.9} lookY={0.9} tilt={4} expr={{ mouth: 'tight', brow: 'angry', eyes: 'open' }} talk={talk} blink={blink} breathe={Math.sin(f / 28)} />
          </g>
          <Counter2 t={f} cam={cam} />
          <Foreground cam={cam} />
        </g>
        <TimeTag x={70} y={70} text="Tuesday, 10:40 AM" />
      </svg>
      <Grade t={f} />
    </AbsoluteFill>
  );
};

export const Lineup2: React.FC = () => {
  const people = [
    ['dale', 'Dale', 'owner · 58'], ['rosa', 'Rosa', 'assistant manager · 34'], ['kyle', 'Kyle', 'part-timer · 17'],
    ['frank', 'Frank', 'Calder Construction · 60'], ['kowalski', 'Mrs. Kowalski', 'regular customer'],
  ] as const;
  return (
    <AbsoluteFill style={{ background: '#1a120c' }}>
      <svg width={1920} height={1080} style={{ position: 'absolute' }}>
        <Defs2 />
        <rect width={1920} height={1080} fill="#3C6461" />
        {Array.from({ length: 26 }).map((_, i) => <rect key={i} x={i * 80} y={0} width={3} height={1080} fill="#2F5250" opacity={0.6} />)}
        <polygon points="0,0 520,0 1300,1080 300,1080" fill="url(#shaft)" />
        <g filter="url(#ppl)"><rect x={0} y={860} width={1920} height={220} fill="#6E4A2E" /><rect x={0} y={840} width={1920} height={30} fill="#B07C4D" /></g>
        {people.map(([who, name, role], i) => (
          <g key={who}>
            <Person2 who={who as any} x={210 + i * 375} y={880} s={0.98} expr={{ mouth: who === 'rosa' ? 'smirk' : who === 'kyle' ? 'grin' : who === 'dale' ? 'flat' : 'smile', brow: who === 'dale' ? 'skeptic' : 'neutral' }} lookX={who === 'dale' ? -0.6 : 0} />
            <g transform={`translate(${210 + i * 375} 905) rotate(${i % 2 ? 2 : -2})`}>
              <g filter="url(#pp)"><rect x={-150} y={0} width={300} height={104} rx={4} fill="#F4E7CB" /></g>
              <text x={0} y={50} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={38} fill="#3A2418">{name}</text>
              <text x={0} y={86} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={28} fill="#8C5A3A">{role}</text>
            </g>
          </g>
        ))}
      </svg>
      <Grade t={0} />
    </AbsoluteFill>
  );
};
