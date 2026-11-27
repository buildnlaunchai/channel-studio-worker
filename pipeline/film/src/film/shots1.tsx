import React from 'react';
import { AbsoluteFill, Easing } from 'remotion';
import { Defs2, Person2, LOOK2 } from '../chars2';
import { CounterShot, Confess, PlateShot, hand, CastItem } from './kit';
import { lerp, Svg, Note, Txt, Stamp, Vignette, TimeTag, Cam, Layer, Plate } from './lib';
import { Phone, Sandwich, Mug, Clock, Laptop, Sticky, Bolt, Apron, TomatoCage, SandpaperTower, FlapperWall, Confetti, PieSlice, Cupcake, Rain, WaterHeater } from './props';
import { PaperCan } from '../Style2';

export type Shot = { t: number; c: (f: number, d: number, g: number) => React.ReactNode };

const WIDE = { x: 960, y: 540, z: 1.0 };
const KX = 500, RX = 980, DX = 1440;
const CU = (x: number, z = 1.85, y = 560) => ({ x, y, z });

const Keys: React.FC<{ x: number; y: number; f: number }> = ({ x, y, f }) => (
  <g transform={`translate(${x} ${y}) rotate(${Math.sin(f / 9) * 6})`} filter="url(#pps)">
    <circle cx={0} cy={18} r={16} fill="none" stroke="#C9B06E" strokeWidth={5} />
    <g transform="translate(-4 30) rotate(12)"><rect x={-5} y={0} width={11} height={44} rx={3} fill="#D8C27E" /><circle cx={0} cy={0} r={10} fill="#D8C27E" /></g>
    <g transform="translate(8 30) rotate(-18)"><rect x={-5} y={0} width={11} height={40} rx={3} fill="#B9BEC4" /><circle cx={0} cy={0} r={10} fill="#B9BEC4" /></g>
    <rect x={-22} y={28} width={20} height={30} rx={4} fill="#C8392F" />
  </g>
);

const kowCan = (lower = 0) => (
  <g transform={`translate(0 ${lower * 90})`}>
    <PaperCan x={0} y={-150} s={1.15} />{hand('kowalski', -56, -185, -20)}{hand('kowalski', 56, -185, 20, -1)}
  </g>
);
const rosaKeys = (f: number) => <g><Keys x={96} y={-246} f={f} />{hand('rosa', 96, -262, -30)}</g>;

const firingCast = (f: number, o: { kExpr?: any; rExpr?: any; dExpr?: any; kLower?: number; rLook?: number; dLook?: number; dx?: number; rTears?: number; lips?: boolean } = {}): CastItem[] => [
  { who: 'kowalski', x: KX, s: 1.12, lookX: 1, expr: o.kExpr ?? { mouth: 'o', brow: 'worried', eyes: 'wide' }, hands: kowCan(o.kLower ?? 0) },
  { who: 'rosa', x: RX, lookX: o.rLook ?? 0.9, expr: o.rExpr ?? { mouth: 'sad', brow: 'sad' }, hands: rosaKeys(f), tears: o.rTears },
  { who: 'dale', x: o.dx ?? DX, s: 1.24, flip: true, lookX: o.dLook ?? -0.9, lookY: 0.9, expr: o.dExpr ?? { mouth: 'tight', brow: 'angry' } },
];

const Bubble: React.FC<{ x: number; y: number; w: number; h: number; k: number; children: React.ReactNode; tail?: number }> = ({ x, y, w, h, k, children, tail = -1 }) => (
  <g transform={`translate(${x} ${y}) scale(${0.4 + 0.6 * k})`} opacity={k}>
    <g filter="url(#pp)">
      <rect x={-w / 2} y={-h / 2} width={w} height={h} rx={h / 2.4} fill="#FFFBF2" />
      <path d={`M ${tail * 30} ${h / 2 - 4} L ${tail * 70} ${h / 2 + 40} L ${tail * 70 + 40} ${h / 2 - 4} Z`} fill="#FFFBF2" />
    </g>
    {children}
  </g>
);
const pop = (f: number, at: number) => lerp(f, at, at + 8, 0, 1, Easing.out(Easing.back(1.8)));
const sec = (s: number) => Math.round(s * 30);

export const SHOTS1: Shot[] = [
  // ===================== COLD OPEN =====================
  { t: 0, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} freeze cast={firingCast(f)} a={WIDE} b={{ x: 1100, y: 540, z: 1.12 }} tag="Tuesday, 10:40 AM" fg
      top={<g opacity={lerp(f, 0, 8, 1, 0)}><rect width={1920} height={1080} fill="#1a120c" /></g>} />
  ) },
  { t: 6.75, c: (f, d, g) => {
    const stamps = Math.min(18, Math.floor(f / 7));
    const nephew = pop(f, sec(5.6));
    const bar = lerp(f, sec(8.6), sec(9.4), 0, 1, Easing.out(Easing.bounce));
    return (
      <PlateShot f={f} d={d} g={g} plate="cream" a={{ x: 960, y: 540, z: 1.0 }} b={{ x: 960, y: 540, z: 1.06 }}
        over={<g>
          <Note x={700} y={540} w={760} h={860} r={-2} fill="#FBF6EA">
            <Txt x={0} y={-350} s={44}>TIMECARD</Txt>
            <Txt x={0} y={-300} s={32} font="hand" c="#8C5A3A">Rosa Delgado · 9 years</Txt>
            {Array.from({ length: 18 }).map((_, i) => (
              <g key={i} transform={`translate(${-230 + (i % 3) * 230} ${-220 + Math.floor(i / 3) * 95})`}>
                <rect x={-95} y={-34} width={190} height={68} fill="none" stroke="#D8CDB4" strokeWidth={2} />
                {i < stamps ? <g transform={`rotate(${(i * 37) % 11 - 5})`}><rect x={-80} y={-24} width={160} height={48} rx={6} fill="none" stroke="#2F7A4A" strokeWidth={4} /><Txt x={0} y={11} s={28} c="#2F7A4A">ON TIME</Txt></g> : null}
              </g>
            ))}
          </Note>
          <g transform={`translate(${1460 + (1 - nephew) * 600} 470) rotate(6)`} opacity={nephew}>
            <g filter="url(#pp)"><rect x={-200} y={-250} width={400} height={470} fill="#FFFFFF" /></g>
            <rect x={-176} y={-226} width={352} height={340} fill="#C9DDE2" />
            <g transform="translate(0 110) scale(0.62)"><Person2 who="kyle" x={0} y={0} expr={{ mouth: 'grin', eyes: 'closed', brow: 'raised' }} apron={false} idp="nephew" /></g>
            <Txt x={0} y={180} s={44} font="hand">Gary (nephew)</Txt>
          </g>
          {bar > 0 ? <g transform={`translate(1460 ${780 + bar * 180})`}>
            <rect x={-260} y={-8} width={520} height={16} rx={8} fill="#C8392F" filter="url(#pps)" />
            <Txt x={0} y={-24} s={34} font="hand" c="#C8392F">the bar</Txt>
          </g> : null}
        </g>} />
    );
  } },
  { t: 17.5, c: (f, d, g) => {
    const turned = f > 18;
    return (
      <PlateShot f={f} d={d} g={g} plate="street" a={{ x: 960, y: 560, z: 1.0 }} b={{ x: 960, y: 580, z: 1.1 }}
        cast={[
          { who: 'pham', x: 260, y: 1120, s: 1.0, flip: !turned, lookX: turned ? -1 : 1, expr: { mouth: turned ? 'flat' : 'neutral', brow: turned ? 'skeptic' : 'neutral' } },
          { who: 'linda', x: 560, y: 1120, s: 1.0, flip: !turned, lookX: turned ? -1 : 1, expr: { mouth: 'flat', brow: turned ? 'angry' : 'neutral' } },
          { who: 'dale', x: 960, y: 1140, s: 1.15, lookX: turned ? 0.3 : 0, expr: { mouth: 'flat', brow: turned ? 'sad' : 'neutral' } },
          { who: 'marlene', x: 1360, y: 1120, s: 1.0, flip: turned, lookX: turned ? -1 : 1, expr: { mouth: 'flat', brow: turned ? 'angry' : 'neutral' }, apron: false },
          { who: 'briggs', x: 1680, y: 1120, s: 1.0, flip: turned, lookX: turned ? -1 : -1, expr: { mouth: 'flat' } },
        ]}
        top={turned ? <g>{[260, 560, 1360, 1680].map((x, i) => <g key={x} opacity={pop(f, 20 + i * 3)}><Txt x={x} y={420} s={46} font="hand" c="#3A2418">hmph.</Txt></g>)}</g> : null} />
    );
  } },
  { t: 22.4, c: (f, d, g) => {
    const slide = lerp(f, 6, 26);
    return (
      <PlateShot f={f} d={d} g={g} plate="diner" a={{ x: 960, y: 600, z: 1.05 }} b={{ x: 1080, y: 640, z: 1.25 }}
        cast={[
          { who: 'marlene', x: 560, y: 1140, s: 1.2, lookX: 1, expr: { mouth: 'smirk', brow: 'skeptic' }, apron: false, hands: hand('marlene', 150, -150, -20) },
          { who: 'dale', x: 1400, y: 1150, s: 1.25, flip: true, lookX: 0.5, lookY: 1, expr: { mouth: 'flat', brow: lerp(f, 30, 40) > 0.5 ? 'sad' : 'neutral' } },
        ]}
        over={<PieSlice x={700 + slide * 380} y={930} s={1} tiny />} />
    );
  } },
  { t: 25.5, c: (f, d, g) => {
    const call2 = f > sec(2.3);
    return (
      <CounterShot f={f} d={d} g={g} cast={[]} a={{ x: 960, y: 700, z: 1.45 }} b={{ x: 960, y: 720, z: 1.6 }}
        over={<g>
          <Phone x={860} y={720} s={0.95} label="SIS" f={f} buzz r={-8} />
          <Cupcake x={1160} y={852} f={f} s={1.3} />
          <Bubble x={1200} y={500} w={520} h={130} k={pop(f, 14)} tail={-1}><Txt x={0} y={14} s={40} font="hand">"heartless old goat!"</Txt></Bubble>
          {call2 ? <g opacity={pop(f, sec(2.3))}><Note x={700} y={420} w={260} h={90} r={-6} fill="#F6E27A"><Txt x={0} y={16} s={44} font="hand">×2</Txt></Note></g> : null}
          {f > sec(3.0) ? <Bubble x={1160} y={650} w={360} h={100} k={pop(f, sec(3.0))} tail={1}><Txt x={0} y={12} s={34} font="hand" c="#C8392F">on my birthday.</Txt></Bubble> : null}
        </g>} />
    );
  } },
  { t: 30.2, c: (f, d, g) => (
    <Confess f={f} d={d} g={g} who="dale" label={false} expr={{ mouth: f > sec(2.5) ? 'tight' : 'flat', brow: f > sec(2.5) ? 'angry' : 'skeptic' }} b={{ x: 960, y: 520, z: 1.12 }} />
  ) },
  { t: 36.55, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} freeze cast={firingCast(f, { kExpr: { mouth: 'o', brow: 'raised', eyes: 'wide' } }).map((c) => c.who === 'kowalski' ? { ...c, lookX: -0.2, lookY: 0 } : c)}
      a={CU(KX, 1.7, 560)} b={CU(KX, 1.95, 560)} />
  ) },
  { t: 40.6, c: (f, d, g) => {
    const k1 = lerp(f, 0, 14, 0, 1, Easing.out(Easing.back(1.4)));
    const k2 = lerp(f, 18, 30);
    return (
      <PlateShot f={f} d={d} g={g} plate="cream" a={{ x: 960, y: 540, z: 1.0 }} b={{ x: 960, y: 540, z: 1.05 }}
        over={<g>
          <g transform={`translate(960 470) rotate(-2) scale(${0.7 + 0.3 * k1})`} opacity={k1}>
            <g filter="url(#ppl)"><rect x={-760} y={-130} width={1520} height={260} rx={6} fill="#C8392F" /></g>
            <Txt x={0} y={42} s={118} c="#FBF3E2">I Fired My Best Employee.</Txt>
          </g>
          <g transform="translate(960 690) rotate(1.5)" opacity={k2}>
            <g filter="url(#pp)"><rect x={-520} y={-55} width={1040} height={110} rx={4} fill="#F4E7CB" /></g>
            <Txt x={0} y={20} s={52} italic w={700} c="#3A2418">It was the kindest thing I've done.</Txt>
          </g>
          <Txt x={960} y={900} s={40} font="hand" c="#8C5A3A" op={k2}>a Maple Hollow story</Txt>
        </g>} />
    );
  } },
  { t: 44.0, c: (f, d, g) => <Confess f={f} d={d} g={g} who="rosa" expr={{ mouth: 'smirk', brow: 'skeptic' }} lookX={0.1} /> },

  // ===================== PART 1 =====================
  { t: 53.4, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="store_ext" tag="9 years ago" a={{ x: 960, y: 540, z: 1.0 }} b={{ x: 820, y: 560, z: 1.25 }}
      cast={[{ who: 'rosa', x: 1450, y: 1180, s: 1.25, lookX: -1, expr: { mouth: 'neutral', brow: 'raised' }, apron: false }]}
      under={<Note x={740} y={560} w={600} h={380} r={-3} fill="#FFFDF4">
        <Txt x={0} y={-100} s={78} c="#C8392F">HELP WANTED</Txt>
        <Txt x={0} y={-20} s={38} font="hand">Must know the difference</Txt>
        <Txt x={0} y={30} s={38} font="hand">between a lag bolt</Txt>
        <Txt x={0} y={80} s={38} font="hand">and a carriage bolt.</Txt>
        <Txt x={160} y={150} s={30} font="hand" c="#8C5A3A">— D.H.</Txt>
      </Note>} />
  ) },
  { t: 63.0, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} a={{ x: 1210, y: 560, z: 1.35 }} b={{ x: 1210, y: 560, z: 1.45 }}
      cast={[
        { who: 'rosa', x: RX, apron: false, lookX: 0.6, expr: { mouth: f > sec(4.3) ? 'grin' : 'neutral', brow: f > sec(4.3) ? 'raised' : 'worried' }, hands: f > sec(4.3) ? hand('rosa', 110, -230, -10) : undefined },
        { who: 'dale', x: DX, s: 1.24, flip: true, lookX: 0.8, expr: { mouth: 'flat', brow: 'skeptic' } },
      ]}
      top={<g>
        <Bubble x={760} y={250} w={360} h={130} k={pop(f, 10)}><Txt x={0} y={16} s={48} font="hand">lag? carriage??</Txt></Bubble>
        {f > sec(4.3) ? <Bubble x={760} y={250} w={360} h={130} k={pop(f, sec(4.3))}><Txt x={0} y={16} s={52} font="hand" c="#2F7A4A">totally.</Txt></Bubble> : null}
      </g>} />
  ) },
  { t: 70.05, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} cast={[
      { who: 'rosa', x: RX - 120, apron: false, lookX: 0.2, lookY: 1, expr: { mouth: f > sec(3.6) ? 'o' : 'neutral', brow: 'worried' } },
      { who: 'dale', x: DX - 200, s: 1.24, flip: true, lookX: 0.9, lookY: 1, expr: { mouth: f > sec(5.4) ? 'smirk' : 'flat', brow: 'skeptic' } },
    ]} a={{ x: 1060, y: 700, z: 1.5 }} b={{ x: 1060, y: 720, z: 1.6 }}
      over={<g>
        <Bolt x={960} y={800} kind="lag" r={-70} glow={f > sec(2.6) && f < sec(3.6) ? '#F0BE45' : undefined} />
        <Bolt x={1200} y={800} kind="carriage" r={-75} />
        <Txt x={960} y={640} s={50} font="hand" op={lerp(f, 6, 14)}>?</Txt><Txt x={1200} y={640} s={50} font="hand" op={lerp(f, 10, 18)}>?</Txt>
        <Stamp x={960} y={760} f={f} at={sec(3.6)} text="WRONG" s={0.8} />
        <Stamp x={1120} y={600} f={f} at={sec(5.6)} text="HIRED" color="#2F7A4A" r={8} />
      </g>} />
  ) },
  { t: 77.4, c: (f, d, g) => {
    const t = lerp(f, 4, 26, 0, 1, Easing.inOut(Easing.quad));
    const ax = DX - (DX - RX) * t, ay = 520 - Math.sin(t * Math.PI) * 260 + t * 330;
    return (
      <CounterShot f={f} d={d} g={g} a={{ x: 1210, y: 560, z: 1.3 }} b={{ x: 1150, y: 580, z: 1.4 }}
        cast={[
          { who: 'rosa', x: RX, apron: false, lookX: t < 1 ? 0.7 : 0, lookY: t < 1 ? -0.6 : 0, expr: { mouth: t >= 1 ? 'grin' : 'o', brow: 'raised' } },
          { who: 'dale', x: DX, s: 1.24, flip: true, lookX: 0.8, expr: { mouth: 'smirk', brow: 'neutral' } },
        ]}
        behind={null}
        over={t < 1 ? <Apron x={ax} y={ay} s={1.1} r={t * 380} /> : <Apron x={RX} y={890} s={1.35} r={-3} />} />
    );
  } },
  { t: 82.15, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} tag="Every March" a={{ x: 820, y: 560, z: 1.25 }} b={{ x: 760, y: 560, z: 1.35 }}
      cast={[
        { who: 'pham', x: 520, lookX: 1, expr: { mouth: Math.floor(f / 40) % 2 ? 'smile' : 'neutral', brow: 'raised' }, apron: false, hands: <TomatoCage x={120} y={-120} s={0.9} /> },
        { who: 'rosa', x: 1080, flip: true, lookX: 1, expr: { mouth: 'smile', brow: 'neutral' } },
      ]}
      top={f > sec(4.2) ? <Bubble x={250} y={230} w={300} h={210} k={pop(f, sec(4.2))} tail={-1}>
        <g transform="translate(0 0)"><path d="M -50 -60 C -40 0 -40 30 -30 70 M 30 -60 C 20 0 20 30 30 70" stroke="#E1B28A" strokeWidth={34} strokeLinecap="round" fill="none" /><rect x={-56} y={-14} width={100} height={30} rx={8} fill="#F4F1EA" transform="rotate(-6)" /><Txt x={60} y={-50} s={36} font="hand" c="#C8392F">ow</Txt></g>
      </Bubble> : null} />
  ) },
  { t: 93.45, c: (f, d, g) => {
    const n = Math.min(11, Math.floor(lerp(f, 6, d - 30) * 11));
    return (
      <CounterShot f={f} d={d} g={g} a={{ x: 1250, y: 520, z: 1.25 }} b={{ x: 1250, y: 480, z: 1.32 }}
        cast={[{ who: 'briggs', x: 1100, lookX: 0.5, expr: { mouth: 'sad', brow: 'worried' }, apron: false }]}
        over={<SandpaperTower x={1500} y={852} n={n} s={1} />}
        top={<g>
          <Note x={1620} y={170} w={340} h={120} r={3} fill="#2F3555"><Txt x={0} y={18} s={44} c="#F0BE45" font="sans">HOME 2 · AWAY 11</Txt></Note>
          <Txt x={1500} y={460 - n * 30} s={54} font="hand" c="#C8392F" op={n > 0 ? 1 : 0}>{n}</Txt>
        </g>} />
    );
  } },
  { t: 100.1, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="store_wall" a={{ x: 760, y: 520, z: 1.15 }} b={{ x: 960, y: 480, z: 1.0 }}
      cast={[{ who: 'dale', x: 1540, y: 1180, s: 1.25, flip: true, lookX: 0.6, lookY: -1, expr: { mouth: 'o', brow: 'raised' } }]}
      under={<FlapperWall x={60} y={1000} rows={9} cols={11} s={1} />}
      top={<g>
        <Stamp x={700} y={420} f={f} at={sec(2.4)} text="400" s={1.6} r={-8} />
        {f > sec(6.5) ? <Note x={1560} y={220} w={400} h={120} r={3} k={pop(f, sec(6.5))} fill="#FFFFFF"><Txt x={0} y={-6} s={28} font="sans" c="#2F6E3E">MAPLE HOLLOW</Txt><Txt x={0} y={36} s={36} font="sans" c="#2F6E3E">pop. 6,000</Txt></Note> : null}
      </g>} />
  ) },
  { t: 110.3, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="office" a={{ x: 960, y: 560, z: 1.05 }} b={{ x: 900, y: 600, z: 1.18 }}
      cast={[{ who: 'rosa', x: 1440, y: 1160, s: 1.2, flip: true, lookX: 1, lookY: 0.6, expr: { mouth: f > sec(4) ? 'smirk' : 'neutral', brow: 'neutral' } }]}
      over={<g><rect x={300} y={900} width={1300} height={40} fill="#5E3E25" filter="url(#pp)" /><Laptop x={800} y={905} s={1.3} f={f} fill={lerp(f, 0, d - 40)} /></g>}
      top={f > sec(3.6) ? <Note x={420} y={230} w={380} h={130} r={-4} k={pop(f, sec(3.6))} fill="#F6E27A"><Txt x={0} y={-4} s={40} font="hand">flappers ordered:</Txt><Txt x={0} y={44} s={46} font="hand" c="#C8392F">400 → 12</Txt></Note> : null} />
  ) },
  { t: 116.1, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="buildmart" a={{ x: 960, y: 540, z: 1.0 }} b={{ x: 1100, y: 500, z: 1.15 }}
      top={<g>
        <Bubble x={420} y={640} w={420} h={120} k={pop(f, 30)} tail={1}><Txt x={0} y={14} s={44} font="hand">gone in a year.</Txt></Bubble>
        <Bubble x={1480} y={700} w={420} h={120} k={pop(f, 52)} tail={-1}><Txt x={0} y={14} s={44} font="hand">six months, tops.</Txt></Bubble>
      </g>} />
  ) },
  { t: 121.3, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} a={{ x: 960, y: 520, z: 1.05 }} b={{ x: 960, y: 540, z: 1.15 }} tag="Saturdays"
      wallOverlay={<g><g filter="url(#pp)"><rect x={560} y={250} width={800} height={130} rx={6} fill="#F4E7CB" /></g><text x={960} y={318} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={54} fill="#C8392F">FIX-IT CLINIC</text><text x={960} y={362} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={36} fill="#3A2418">bring your broken thing · FREE</text></g>}
      cast={[
        { who: 'pham', x: 470, s: 1.1, lookX: 1, expr: { mouth: 'smile' }, apron: false },
        { who: 'rosa', x: 960, expr: { mouth: 'grin', brow: 'raised' }, lookX: Math.sin(f / 30) },
        { who: 'linda', x: 1450, s: 1.1, flip: true, lookX: 1, expr: { mouth: 'smile' }, apron: false },
      ]}
      over={<g>
        <g transform="translate(470 780)" filter="url(#pp)"><path d="M -40 70 L 40 70 L 20 -10 L -20 -10 Z" fill="#E6B33A" /><path d="M -70 -10 L 70 -10 L 40 -90 L -40 -90 Z" fill="#F4E7CB" transform={`rotate(${Math.sin(f / 10) * 4})`} /></g>
        <g transform={`translate(1450 760) rotate(${f * 3})`} filter="url(#pp)"><circle r={80} fill="none" stroke="#3A3F45" strokeWidth={10} />{Array.from({ length: 8 }).map((_, i) => <line key={i} x1={0} y1={0} x2={Math.cos(i) * 80} y2={Math.sin(i) * 80} stroke="#9AA3AB" strokeWidth={3} />)}</g>
      </g>} />
  ) },
  { t: 128.2, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="cream" a={{ x: 960, y: 560, z: 1.0 }} b={{ x: 960, y: 540, z: 1.06 }}
      over={<g>
        <Txt x={960} y={170} s={60}>Hutch's · sales</Txt>
        {[0.35, 0.42, 0.3, 0.5, 1].map((h, i) => {
          const k = lerp(f, 8 + i * 10, 26 + i * 10, 0, 1, Easing.out(Easing.back(1.3)));
          return <g key={i}><g filter="url(#pp)"><rect x={460 + i * 210} y={900 - 560 * h * k} width={150} height={560 * h * k} fill={i === 4 ? '#C8392F' : '#86B07A'} /></g><Txt x={535 + i * 210} y={960} s={38} font="hand">{['yr 4', 'yr 5', 'yr 6', 'yr 7', 'yr 8'][i]}</Txt></g>;
        })}
        <rect x={420} y={898} width={1100} height={6} fill="#3A2418" />
        <Stamp x={1300} y={300} f={f} at={sec(3.8)} text="BEST YEAR EVER" color="#C8392F" r={-6} s={0.7} />
        <Note x={360} y={340} w={260} h={110} r={-5} k={pop(f, sec(1.2))} fill="#FBF6EA"><Txt x={0} y={18} s={52} font="sans" c="#2F7A4A">$12.00</Txt></Note>
      </g>} />
  ) },
  { t: 135.4, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} a={CU(DX, 1.8)} b={CU(DX, 1.95)}
      cast={[{ who: 'dale', x: DX, s: 1.24, flip: true, lookX: 0, expr: { mouth: 'flat', brow: f > 20 ? 'raised' : 'neutral' } }]}
      top={<g>
        <Txt x={760} y={300} s={110} font="hand" op={pop(f, 18)}>"Huh."</Txt>
        <Confetti f={f} at={sec(2.3)} x={960} y={380} />
        {f > sec(2.6) ? <g transform={`translate(${-400 + (f - sec(2.6)) * 18} 920)`}><g filter="url(#pp)"><rect x={-180} y={-60} width={360} height={90} rx={10} fill="#C8392F" /></g><Txt x={0} y={4} s={48} c="#FBF3E2">PARADE!</Txt>{[-120, 0, 120].map((x) => <circle key={x} cx={x} cy={46} r={22} fill="#3A2418" />)}</g> : null}
      </g>} />
  ) },
  { t: 140.95, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="confess_dale" a={{ x: 960, y: 540, z: 1.0 }} b={{ x: 960, y: 520, z: 1.1 }}
      over={<g>
        <g transform="translate(960 520) rotate(-2)">
          <g filter="url(#ppl)"><rect x={-300} y={-360} width={600} height={720} rx={8} fill="#5A3B22" /></g>
          <rect x={-260} y={-320} width={520} height={600} fill="#E9DCC0" />
          <g transform="translate(-60 300) scale(0.85)"><Person2 who="dale" x={-80} y={0} expr={{ mouth: 'smile' }} apron={false} idp="photoDale" /><Person2 who="june" x={170} y={0} expr={{ mouth: 'smile', eyes: 'half' }} idp="photoJune" /></g>
          <rect x={-260} y={-320} width={520} height={600} fill="#C9A06A" opacity={0.18} />
          <Txt x={0} y={330} s={44} font="hand" c="#F4E7CB">Dale & June · 1989</Txt>
        </g>
        <g transform="translate(1440 900)" filter="url(#pp)"><rect x={-50} y={-120} width={100} height={120} fill="#7FA36E" /><circle cx={-30} cy={-150} r={30} fill="#F4E7CB" /><circle cx={20} cy={-170} r={34} fill="#F6D27A" /><circle cx={30} cy={-130} r={26} fill="#E9A6B0" /></g>
      </g>} />
  ) },
  { t: 145.9, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} a={{ x: 1250, y: 560, z: 1.35 }} b={CU(DX, 1.7)}
      cast={[{ who: 'dale', x: DX, s: 1.24, flip: true, lookX: 0.3, lookY: 0.6, expr: { mouth: 'sad', brow: 'sad', eyes: 'half' } }]}
      wallOverlay={<Clock x={1000} y={300} r={70} f={f} speed={0.12} />}
      over={<Mug x={1200} y={852} s={1.2} />}
      top={<rect width={1920} height={1080} fill="#10141C" opacity={0.28} />} />
  ) },
  { t: 152.9, c: (f, d, g) => {
    const per = 44, i = Math.floor(f / per), p = (f % per) / per;
    const days = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'MON', 'TUE'];
    const inX = lerp(p, 0, 0.3, -300, 1180), outX = lerp(p, 0.62, 0.9, 0, 700);
    return (
      <CounterShot f={f} d={d} g={g} a={{ x: 1250, y: 680, z: 1.55 }} b={{ x: 1250, y: 680, z: 1.6 }} cast={[]}
        over={<g>
          <Sandwich x={inX + outX} y={852} s={1.1} />
          {p > 0.55 && p < 0.92 ? <g transform={`translate(${1500 + outX * 0.2} 820)`}>{hand('dale', 0, 0, 80, 1.2)}</g> : null}
        </g>}
        top={<g>
          <Note x={420} y={220} w={240} h={110} r={-4} fill="#FBF6EA"><Txt x={0} y={18} s={56} font="sans" c="#C8392F">{days[i % days.length]}</Txt></Note>
          {f > d - 70 ? <Stamp x={1500} y={300} f={f} at={d - 70} text="2 YEARS" s={0.9} r={6} /> : null}
        </g>} />
    );
  } },
  { t: 162.25, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} a={{ x: 1150, y: 760, z: 1.9 }} b={{ x: 1150, y: 760, z: 2.05 }} cast={[]}
      over={<g><Sandwich x={1150} y={850} s={1.4} folded />
        {f > sec(2.4) ? <g transform="translate(1320 720)" opacity={pop(f, sec(2.4))}><circle r={70} fill="#CFE6EE" opacity={0.4} stroke="#3A3F45" strokeWidth={14} /><rect x={48} y={44} width={22} height={90} rx={8} fill="#5A3B22" transform="rotate(-40 48 44)" /></g> : null}
      </g>}
      top={f > sec(3.0) ? <Note x={1300} y={300} w={360} h={110} r={4} k={pop(f, sec(3.0))} fill="#F6E27A"><Txt x={0} y={18} s={52} font="hand">crumbs: 0</Txt></Note> : null} />
  ) },
  { t: 168.15, c: (f, d, g) => <Confess f={f} d={d} g={g} who="rosa" label={false} expr={{ mouth: 'smirk', brow: 'raised' }} a={{ x: 960, y: 560, z: 1.05 }} b={{ x: 960, y: 520, z: 1.3 }} /> },
  { t: 171.7, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="stockroom" tag="One month ago" a={{ x: 960, y: 560, z: 1.05 }} b={{ x: 820, y: 560, z: 1.2 }}
      cast={[{ who: 'rosa', x: 760, y: 1160, s: 1.3, lookX: 0.9, expr: { mouth: 'o', brow: 'raised' }, hands: <g><Phone x={-120} y={-470} s={0.45} r={-10} />{hand('rosa', -110, -430, 0, 1)}</g> }]}
      top={<g>
        <Note x={1430} y={520} w={620} h={600} r={3} k={pop(f, 12)} fill="#FBF6EA">
          <Txt x={0} y={-220} s={46} c="#C8392F" font="sans">CALDER</Txt>
          <Txt x={0} y={-180} s={26} font="sans" c="#3A3A3A">CONSTRUCTION</Txt>
          {['Operations Manager', 'Real benefits', 'Almost double the pay'].map((t2, i) => (
            <g key={i} opacity={lerp(f, sec(1.6 + i * 1.6), sec(1.9 + i * 1.6))}><Txt x={-240} y={-80 + i * 90} s={44} font="hand" anchor="start">✓ {t2}</Txt></g>
          ))}
          <g opacity={lerp(f, sec(6.0), sec(6.4))}><rect x={-230} y={190} width={460} height={20} rx={10} fill="#E8E1D2" /><rect x={-230} y={190} width={230} height={20} rx={10} fill="#86B07A" /><rect x={-230} y={226} width={460} height={20} rx={10} fill="#C8392F" /><Txt x={0} y={176} s={28} font="sans" c="#3A3A3A">now  vs  Calder</Txt></g>
        </Note>
      </g>} />
  ) },
  { t: 181.2, c: (f, d, g) => <Confess f={f} d={d} g={g} who="rosa" label={false} expr={{ mouth: 'smile', brow: 'raised' }} lookX={-0.3} /> },
  { t: 185.6, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="bedroom" a={{ x: 960, y: 640, z: 1.05 }} b={{ x: 700, y: 640, z: 1.25 }}
      under={<g>
        <g transform="translate(725 500) rotate(-90)"><Person2 who="rosa" x={0} y={0} s={1.05} apron={false} lookX={0} lookY={-1} expr={{ mouth: 'flat', brow: 'worried', eyes: 'open' }} blink={f % 140 < 4 ? 1 : 0} idp="bedRosa" /></g>
        <g filter="url(#ppl)"><path d="M 520 560 C 800 500 1300 520 1720 600 L 1720 1080 L 500 1080 Z" fill="#6F82B8" /></g>
        <path d="M 530 580 C 820 525 1300 545 1710 620" stroke="#8C9CC8" strokeWidth={10} fill="none" />
      </g>}
      top={<g><Txt x={1300} y={360} s={70} font="hand" c="#F4EBC8" op={lerp(f, 20, 40)}>3 a.m.</Txt>{f > sec(3.6) ? <Txt x={1300} y={440} s={50} font="hand" c="#F4EBC8" op={lerp(f, sec(3.6), sec(4.0))}>(night two)</Txt> : null}</g>} />
  ) },
  { t: 191.3, c: (f, d, g) => (
    <Confess f={f} d={d} g={g} who="rosa" label={false} expr={{ mouth: 'smile', brow: 'worried' }} lookX={0.2}
      hands={<g><Sandwich x={150} y={-150} s={0.9} r={-8} />{hand('rosa', 150, -150, -20)}</g>} />
  ) },
  { t: 196.2, c: (f, d, g) => {
    const close = lerp(f, 14, 26, 0, 1, Easing.in(Easing.quad));
    return (
      <PlateShot f={f} d={d} g={g} plate="office_door" a={{ x: 960, y: 560, z: 1.0 }} b={{ x: 1100, y: 560, z: 1.12 }}
        under={<g>
          <rect x={660} y={150} width={600} height={930} fill="#1F140D" />
          <g transform={`translate(660 150) scale(${1 - 0.85 * (1 - close)} 1)`}><g filter="url(#pp)"><rect x={0} y={0} width={600} height={930} fill="#7A5434" /></g><rect x={40} y={40} width={520} height={360} fill="#6E4C2C" /><rect x={40} y={460} width={520} height={420} fill="#6E4C2C" /><circle cx={540} cy={470} r={18} fill="#E2B44C" /><g filter="url(#pps)"><rect x={180} y={120} width={240} height={80} fill="#F4E7CB" /></g><text x={300} y={174} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={40} fill="#3A2418">OFFICE</text></g>
        </g>}
        cast={[{ who: 'rosa', x: 1560, y: 1150, s: 1.25, flip: true, lookX: 1, expr: { mouth: f > 40 ? 'flat' : 'o', brow: 'skeptic' } }]}
        top={<g>
          {close >= 1 ? <Txt x={960} y={420} s={80} font="hand" c="#F4E7CB" op={lerp(f, 26, 30) * lerp(f, 50, 60, 1, 0)}>*click*</Txt> : null}
          {f > sec(5.2) ? <g opacity={pop(f, sec(5.2))}><Sticky x={960} y={560} text="Doors?? Since when." r={-4} w={420} /></g> : null}
        </g>} />
    );
  } },
  { t: 205.3, c: (f, d, g) => {
    const hung = f > sec(2.9);
    return (
      <PlateShot f={f} d={d} g={g} plate="office" a={{ x: 960, y: 560, z: 1.08 }} b={{ x: 960, y: 560, z: 1.18 }}
        cast={[{ who: 'dale', x: 960, y: 1180, s: 1.3, lookX: hung ? -0.9 : 0.3, expr: { mouth: hung ? 'tight' : 'smile', brow: hung ? 'raised' : 'neutral', eyes: hung ? 'wide' : 'open' }, hands: hung ? <g><Phone x={160} y={-90} s={0.5} r={80} />{hand('dale', 160, -80, 0)}</g> : <g><Phone x={-130} y={-470} s={0.48} r={-10} />{hand('dale', -120, -430, 0)}</g> }]}
        top={hung ? <Txt x={1500} y={300} s={70} font="hand" op={pop(f, sec(2.9))} c="#C8392F">...nobody.</Txt> : null} />
    );
  } },
  { t: 210.0, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="office_door" a={{ x: 900, y: 540, z: 1.0 }} b={{ x: 900, y: 540, z: 1.08 }}
      cast={[{ who: 'rosa', x: 1580, y: 1150, s: 1.25, flip: true, lookX: 1, expr: { mouth: 'flat', brow: f > sec(5.8) ? 'angry' : 'skeptic', eyes: f > sec(5.8) ? 'half' : 'open' } }]}
      over={<g>
        {['Show Kyle: ordering', 'Show Kyle: spreadsheet', 'Show Kyle: payroll'].map((t2, i) => {
          const at = [sec(0.9), sec(3.4), sec(5.8)][i];
          return f > at ? <g key={i} opacity={pop(f, at)}><Sticky x={960 + [-10, 30, -20][i]} y={330 + i * 210} text={t2} r={[-4, 3, -2][i]} w={480} c={['#F6E27A', '#F2A9B8', '#9FD4C2'][i]} /></g> : null;
        })}
      </g>} />
  ) },
  { t: 218.7, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="store_wall" a={{ x: 960, y: 560, z: 1.12 }} b={{ x: 960, y: 520, z: 1.22 }}
      cast={[{ who: 'kyle', x: 960, y: 1160, s: 1.3, lookX: 0.8, lookY: -0.9, expr: { mouth: 'o', brow: 'worried' }, hands: <g transform="translate(140 -470) rotate(-20)"><rect x={-10} y={0} width={20} height={130} rx={4} fill="#B8C0C7" /><rect x={-22} y={110} width={44} height={110} rx={12} fill="#F0BE45" filter="url(#pps)" />{hand('kyle', 0, 150, 0)}</g> }]}
      top={f > sec(1.6) ? <Bubble x={1450} y={300} w={460} h={260} k={pop(f, sec(1.6))} tail={-1}>
        <circle cx={-110} cy={-20} r={44} fill="#F2C7A6" stroke="#3A2418" strokeWidth={4} /><rect x={-150} y={20} width={80} height={60} fill="#3F78A8" />
        <path d="M -126 -60 l 32 0 m -16 -16 l 0 32" stroke="#3A2418" strokeWidth={6} />
        <Txt x={70} y={-6} s={40} font="hand">"Mr. Phillips?"</Txt><Txt x={70} y={44} s={32} font="hand" c="#8C5A3A">(a kind of guy)</Txt>
      </Bubble> : null} />
  ) },
  { t: 224.6, c: (f, d, g) => (
    <Confess f={f} d={d} g={g} who="rosa" label={false} expr={{ mouth: f > sec(3.6) ? 'smirk' : 'flat', brow: 'skeptic' }}
      top={f > sec(4.4) ? <g transform={`translate(1130 ${830}) scale(${pop(f, sec(4.4))}) rotate(12)`} filter="url(#pp)"><path d="M 0 -70 L 20 -22 L 70 -20 L 30 12 L 44 62 L 0 34 L -44 62 L -30 12 L -70 -20 L -20 -22 Z" fill="#F0BE45" /><text x={0} y={100} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={36} fill="#FBF3E2">great trainer!</text></g> : null} />
  ) },
  // ---------- the firing ----------
  { t: 232.3, c: (f, d, g) => {
    const enter = lerp(f, sec(5.8), sec(7.0));
    return (
      <CounterShot f={f} d={d} g={g} tag="Tuesday, 10:40 AM" fg cast={firingCast(f, { rExpr: { mouth: 'smile' }, rLook: 0, dx: 1940 - 500 * enter })}
        a={WIDE} b={f > sec(8) ? CU(DX, 1.35) : WIDE}
        shake={0} />
    );
  } },
  { t: 242.8, c: (f, d, g) => <CounterShot f={f} d={d} g={g} cast={firingCast(f, { rExpr: { mouth: 'grin', brow: 'raised' }, rLook: 0.8 })} a={CU(RX, 1.8)} b={CU(RX, 1.95)} /> },
  { t: 246.4, c: (f, d, g) => <CounterShot f={f} d={d} g={g} cast={firingCast(f, { rExpr: { mouth: 'o', brow: 'raised' }, dLook: -1 })} a={CU(DX, 1.8)} b={CU(DX, 1.95)} /> },
  { t: 252.1, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="cream" a={{ x: 960, y: 540, z: 1.0 }} b={{ x: 960, y: 540, z: 1.05 }}
      over={<g>
        <g transform="translate(560 520) rotate(-4)">
          <g filter="url(#ppl)"><rect x={-260} y={-330} width={520} height={640} fill="#FFFFFF" /></g>
          <rect x={-230} y={-300} width={460} height={470} fill="#BFD7D2" />
          <g transform="translate(0 170) scale(0.85)"><Person2 who="linda" x={0} y={0} expr={{ mouth: 'smile', brow: 'sad' }} idp="lindaPhoto" /></g>
          <Txt x={0} y={250} s={50} font="hand">Linda Alvarez</Txt>
        </g>
        {[['JANUARY', sec(2.0)], ['FEBRUARY', sec(4.1)]].map(([m, at], i) => (
          <g key={i} opacity={pop(f, at as number)} transform={`translate(${1150 + i * 380} 470) rotate(${i ? 4 : -2})`}>
            <g filter="url(#pp)"><rect x={-160} y={-200} width={320} height={380} fill="#FBF6EA" /></g>
            <rect x={-160} y={-200} width={320} height={80} fill="#C8392F" /><Txt x={0} y={-146} s={40} c="#FBF3E2" font="sans">{m as string}</Txt>
            {i === 0 ? <g transform="translate(0 40)"><path d="M -10 -60 C -40 -100 -80 -60 -10 0 C 60 -60 20 -100 -10 -60 Z" fill="#8C8C9C" /><Txt x={0} y={100} s={40} font="hand">miss you</Txt></g>
              : <g transform="translate(0 120) scale(0.32)"><WaterHeater x={0} y={0} f={f} /><path d="M -60 -300 L -20 -250 L -50 -200 L -10 -140" stroke="#3A2418" strokeWidth={12} fill="none" /></g>}
          </g>
        ))}
        <Stamp x={1340} y={880} f={f} at={sec(6.0)} text="10% OFF" color="#C8392F" r={-6} s={0.8} />
      </g>} />
  ) },
  { t: 260.45, c: (f, d, g) => <CounterShot f={f} d={d} g={g} cast={firingCast(f, { rExpr: { mouth: 'sad', brow: 'sad' }, rLook: 0.9 })} a={{ x: 1210, y: 560, z: 1.35 }} b={{ x: 1210, y: 560, z: 1.5 }} /> },
  { t: 267.7, c: (f, d, g) => {
    const froze = f > sec(3.0);
    return (
      <CounterShot f={f} d={d} g={g} fg cast={firingCast(f, { kLower: lerp(f, sec(3.2), sec(4.4)), kExpr: { mouth: 'o', brow: 'sad', eyes: 'wide' }, dLook: 1, dExpr: { mouth: 'tight', brow: 'angry', eyes: 'down' }, rExpr: { mouth: froze ? 'o' : 'sad', brow: 'sad', eyes: froze ? 'wide' : 'open' } })}
        a={{ x: 1100, y: 560, z: 1.12 }} b={froze ? WIDE : { x: 1100, y: 560, z: 1.12 }} />
    );
  } },
  { t: 273.4, c: (f, d, g) => <CounterShot f={f} d={d} g={g} cast={firingCast(f, { rExpr: { mouth: 'sad', brow: 'sad', eyes: 'half' }, rLook: 0.2, rTears: lerp(f, 20, 80, 0, 0.7) })} a={CU(RX, 1.7)} b={CU(RX, 2.2, 540)} /> },
  // ---------- parking lot ----------
  { t: 280.6, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="car" a={{ x: 960, y: 540, z: 1.0 }} b={{ x: 760, y: 560, z: 1.12 }}
      cast={[{ who: 'rosa', x: 800, y: 1130, s: 1.25, lookX: 0, lookY: 0.3, expr: { mouth: 'sad', brow: 'sad', eyes: 'half' }, tears: 0.4 }]}
      under={<Rain f={f} />}
      over={<g filter="url(#pps)"><circle cx={560} cy={860} r={150} fill="none" stroke="#1E2125" strokeWidth={30} /><rect x={540} y={720} width={40} height={140} fill="#1E2125" /></g>} />
  ) },
  { t: 289.0, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="car" a={{ x: 800, y: 520, z: 1.45 }} b={{ x: 800, y: 520, z: 1.55 }}
      cast={[{ who: 'rosa', x: 800, y: 1130, s: 1.25, lookX: 0, lookY: 0.8, expr: { mouth: f < sec(1.0) ? 'flat' : 'sad', brow: 'sad', eyes: f < sec(1.0) ? 'open' : 'closed' }, tears: f < sec(1.0) ? 0.2 : 0.9, hands: <g><Sandwich x={0} y={-260} s={0.9} />{hand('rosa', -90, -250, -30)}{hand('rosa', 90, -250, 30, -1)}</g> }]}
      under={<Rain f={f} />}
      top={f < sec(1.0) ? <Txt x={1200} y={340} s={56} font="hand" c="#F4EBC8">I didn't cry.</Txt> : <Txt x={1200} y={340} s={56} font="hand" c="#F4EBC8" op={lerp(f, sec(1.0), sec(1.4))}>(a little.)</Txt>} />
  ) },
  { t: 295.4, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="car" a={{ x: 800, y: 520, z: 1.5 }} b={{ x: 800, y: 520, z: 1.6 }}
      cast={[{ who: 'rosa', x: 800, y: 1130, s: 1.25, lookX: 0.2, expr: { mouth: 'tight', brow: 'angry' }, hands: <g><Sandwich x={0} y={-230} s={0.85} r={10} />{hand('rosa', -80, -220, -30)}</g>, bob: Math.abs(Math.sin(f / 4)) * 4 }]}
      under={<Rain f={f} op={0.3} />}
      top={<g>{f > 30 ? <Txt x={1220} y={360} s={64} font="hand" c="#F4EBC8" op={pop(f, 30)}>*chomp*</Txt> : null}</g>} />
  ) },
  { t: 299.6, c: (f, d, g) => {
    const callIn = f > sec(4.9);
    return (
      <PlateShot f={f} d={d} g={g} plate="diner" a={{ x: 960, y: 600, z: 1.05 }} b={{ x: 960, y: 620, z: 1.15 }}
        cast={[
          { who: 'marlene', x: 560, y: 1140, s: 1.2, lookX: 1, expr: { mouth: 'smile', brow: 'sad' }, apron: false },
          { who: 'rosa', x: 1360, y: 1150, s: 1.25, flip: true, lookX: callIn ? -0.6 : 1, expr: { mouth: callIn ? 'o' : 'smile', brow: callIn ? 'raised' : 'sad' }, tears: 0.15 },
        ]}
        over={<g><PieSlice x={960} y={930} s={1.1} />{callIn ? <Phone x={1650} y={720} s={0.7} label="Dale's sister" f={f} buzz /> : null}</g>}
        top={<Note x={900} y={300} w={320} h={100} r={-4} k={pop(f, sec(1.5))} fill="#F6E27A"><Txt x={0} y={16} s={48} font="hand">on the house</Txt></Note>} />
    );
  } },
  { t: 308.6, c: (f, d, g) => <Confess f={f} d={d} g={g} who="rosa" expr={{ mouth: f > sec(6) ? 'flat' : 'smirk', brow: 'skeptic' }} lookX={0.1} /> },
  { t: 320.7, c: (f, d, g) => <Confess f={f} d={d} g={g} who="rosa" label={false} expr={{ mouth: f > sec(3) ? 'smirk' : 'flat', brow: f > sec(3) ? 'angry' : 'neutral' }} a={{ x: 960, y: 520, z: 1.15 }} b={{ x: 960, y: 480, z: 1.35 }} /> },
];
