import React from 'react';
import { Composition, Still, AbsoluteFill, useCurrentFrame } from 'remotion';
import { Person, SharedDefs } from './chars';
import { StoreWall, Counter, PaintCanHeld } from './sets';
import { Firing2, Lineup2 } from './Style2';
import { Bench } from './Bench';
import { PLATES } from './film/plates';
import { Main } from './film/Main';
import { TOTAL } from './film/data';
import '@fontsource/fraunces/700.css';
import '@fontsource/fraunces/900.css';
import '@fontsource/fraunces/700-italic.css';
import '@fontsource/fraunces/900-italic.css';
import '@fontsource/caveat/700.css';
import '@fontsource/inter/700.css';
import '@fontsource/inter/800.css';
import '@fontsource/inter/900.css';

const Lineup: React.FC = () => {
  const people = [
    { who: 'dale', label: 'Dale Hutchins, 58' },
    { who: 'rosa', label: 'Rosa Delgado, 34' },
    { who: 'kyle', label: 'Kyle, 17' },
    { who: 'frank', label: 'Frank Calder, ~60' },
    { who: 'kowalski', label: 'Mrs. Kowalski' },
  ] as const;
  return (
    <AbsoluteFill>
      <svg width={1920} height={1080}>
        <SharedDefs />
        <rect width={1920} height={1080} fill="#EAD7B7" />
        <polygon points="300,0 700,0 1300,1080 600,1080" fill="#FFF6DF" opacity={0.35} />
        {people.map((p, i) => (
          <g key={p.who}>
            <Person who={p.who} x={240 + i * 360} y={860} s={1.15} expr={{ mouth: i === 1 ? 'smirk' : i === 2 ? 'grin' : i === 0 ? 'flat' : 'smile' }} />
            <rect x={240 + i * 360 - 150} y={880} width={300} height={56} rx={28} fill="#3B2A20" />
            <text x={240 + i * 360} y={917} textAnchor="middle" fontFamily="Inter" fontWeight={700} fontSize={26} fill="#F3E3C8">{p.label}</text>
          </g>
        ))}
        <rect width={1920} height={1080} fill="url(#vignette)" />
      </svg>
    </AbsoluteFill>
  );
};

const Hand: React.FC<{ x: number; y: number; skin: string }> = ({ x, y, skin }) => (
  <g><ellipse cx={x} cy={y} rx={22} ry={17} fill={skin} /><ellipse cx={x - 6} cy={y - 4} rx={8} ry={5} fill="#fff" opacity={0.12} /></g>
);

const PaintCounterFrame: React.FC = () => { const f = useCurrentFrame(); const talk = Math.abs(Math.sin(f/3.1))*(Math.sin(f/11)>0?1:0); const blink = (f%95)<4?1:0; return (
  <AbsoluteFill>
    <svg width={1920} height={1080}>
      <SharedDefs />
      <StoreWall />
      <Person who="kowalski" x={560} y={1010} s={1.18} lookX={1} expr={{ mouth: 'sad', brow: 'worried', eyes: 'wide' }}>
        <PaintCanHeld x={0} y={-95} s={1.2} />
        <Hand x={-50} y={-105} skin="#F0CBB2" />
        <Hand x={50} y={-105} skin="#F0CBB2" />
      </Person>
      <Person who="rosa" x={1000} y={1010} s={1.25} lookX={0.8} expr={{ mouth: 'sad', brow: 'sad' }} tilt={-3}>
        <Hand x={60} y={-150} skin="#C98F67" />
        <g transform="translate(78 -150)"><circle r={14} fill="none" stroke="#B9A06A" strokeWidth={5} /><rect x={6} y={6} width={10} height={30} rx={3} fill="#C9B27A" /></g>
      </Person>
      <Person who="dale" x={1480} y={1010} s={1.3} lookX={-0.2} lookY={1} expr={{ mouth: 'flat', brow: 'angry' }} flip talk={talk} blink={blink} bob={Math.sin(f/20)*2} />
      <Counter y={880} />
      <rect width={1920} height={1080} fill="url(#vignette)" />
      <g>
        <rect x={80} y={80} width={330} height={60} rx={30} fill="rgba(30,20,15,0.75)" />
        <text x={245} y={120} textAnchor="middle" fontFamily="Inter" fontWeight={700} fontSize={26} fill="#F3E3C8">Tuesday, 10:40 AM</text>
      </g>
    </svg>
  </AbsoluteFill>
);};

export const RemotionRoot: React.FC = () => (
  <>
    {Object.entries(PLATES).map(([k, C]) => <Still key={k} id={`plate-${k.replace(/_/g, '-')}`} component={C} width={1920} height={1080} />)}
    <Still id="Lineup" component={Lineup} width={1920} height={1080} />
    <Still id="PaintCounter" component={PaintCounterFrame} width={1920} height={1080} />
    <Still id="Firing2" component={Firing2} width={1920} height={1080} />
    <Still id="Lineup2" component={Lineup2} width={1920} height={1080} />
    <Composition id="Firing2Anim" component={Firing2} width={1920} height={1080} fps={30} durationInFrames={150} />
    <Composition id="Bench" component={Bench} width={1920} height={1080} fps={30} durationInFrames={90} />
    <Composition id="Main" component={Main} width={1920} height={1080} fps={30} durationInFrames={TOTAL} />
    <Composition id="Test" component={PaintCounterFrame} width={1920} height={1080} fps={30} durationInFrames={150} />
  </>
);
