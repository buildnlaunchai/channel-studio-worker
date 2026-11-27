import React from 'react';
import { AbsoluteFill, Easing } from 'remotion';
import { Defs2, Person2 } from '../chars2';
import { CounterShot, Confess, PlateShot, hand, CastItem, Char } from './kit';
import { lerp, Svg, Note, Txt, Stamp, Vignette, TimeTag, Cam, Layer, Plate, talkAt } from './lib';
import { Phone, Sandwich, Mug, Clock, Laptop, Sticky, FlapperWall, WaterHeater, Bucket, Envelope, Burrito, Truck, BigLabel } from './props';
import { PaperCan } from '../Style2';
import { Shot, SHOTS1 } from './shots1';

const RX = 980, DX = 1440, KX = 500;
const CU = (x: number, z = 1.85, y = 560) => ({ x, y, z });
const WIDE = { x: 960, y: 540, z: 1.0 };
const sec = (s: number) => Math.round(s * 30);
const pop = (f: number, at: number) => lerp(f, at, at + 8, 0, 1, Easing.out(Easing.back(1.8)));

const Bubble: React.FC<{ x: number; y: number; w: number; h: number; k: number; children: React.ReactNode; tail?: number }> = ({ x, y, w, h, k, children, tail = -1 }) => (
  <g transform={`translate(${x} ${y}) scale(${0.4 + 0.6 * k})`} opacity={k}>
    <g filter="url(#pp)">
      <rect x={-w / 2} y={-h / 2} width={w} height={h} rx={h / 2.4} fill="#FFFBF2" />
      <path d={`M ${tail * 30} ${h / 2 - 4} L ${tail * 70} ${h / 2 + 40} L ${tail * 70 + 40} ${h / 2 - 4} Z`} fill="#FFFBF2" />
    </g>
    {children}
  </g>
);

const kowCan = () => <g><PaperCan x={0} y={-150} s={1.15} />{hand('kowalski', -56, -185, -20)}{hand('kowalski', 56, -185, 20, -1)}</g>;
const TapeMeasure = <g transform="translate(130 -200)" filter="url(#pps)"><rect x={-40} y={-40} width={80} height={80} rx={18} fill="#F0BE45" /><circle r={18} fill="#3A3A3A" /><rect x={36} y={10} width={120} height={14} fill="#F6E27A" /></g>;

/** Sepia "imagined" overlay */
const Dream: React.FC<{ f: number; label: string }> = ({ f, label }) => (
  <Svg><Defs2 />
    <rect width={1920} height={1080} fill="#C9A06A" opacity={0.22} style={{ mixBlendMode: 'multiply' }} />
    <rect x={30} y={30} width={1860} height={1020} rx={40} fill="none" stroke="#F4E7CB" strokeWidth={16} strokeDasharray="40 24" opacity={0.9} />
    <TimeTag text={label} f={f} />
  </Svg>
);

/** Split screen phone call */
const Split: React.FC<{ f: number; d: number; g: number }> = ({ f, d, g }) => {
  const k = lerp(f, 0, 12);
  return (
    <AbsoluteFill style={{ background: '#1a120c' }}>
      <AbsoluteFill style={{ clipPath: `polygon(0 0, ${50 * k + 2}% 0, ${46 * k + 2}% 100%, 0 100%)` }}>
        <Cam f={f} d={d} a={{ x: 960, y: 560, z: 1.25 }} b={{ x: 940, y: 560, z: 1.32 }}>
          <Layer depth={0.75}><Plate name="office" /></Layer>
          <Layer><Svg><Defs2 /><Char g={g} c={{ who: 'dale', x: 700, y: 1170, s: 1.3, lookX: 0.6, lip: true, expr: { mouth: 'tight', brow: 'neutral' }, hands: <g><Phone x={-130} y={-470} s={0.48} r={-10} />{hand('dale', -120, -430, 0)}</g> }} /></Svg></Layer>
        </Cam>
      </AbsoluteFill>
      <AbsoluteFill style={{ clipPath: `polygon(${100 - 50 * k + 2}% 0, 100% 0, 100% 100%, ${100 - 54 * k + 2}% 100%)` }}>
        <Cam f={f} d={d} a={{ x: 960, y: 560, z: 1.25 }} b={{ x: 980, y: 560, z: 1.32 }}>
          <Layer depth={0.75}><Plate name="trailer" /></Layer>
          <Layer><Svg><Defs2 /><Char g={g} c={{ who: 'frank', x: 1260, y: 1170, s: 1.3, flip: true, lookX: 0.6, lip: true, expr: { mouth: 'flat', brow: f > sec(7.6) ? 'raised' : 'skeptic' }, hands: <g><Phone x={-130} y={-470} s={0.48} r={-10} />{hand('frank', -120, -430, 0)}</g> }} /></Svg></Layer>
        </Cam>
      </AbsoluteFill>
      <Svg><Defs2 /><path d={`M ${960 * k + 40} 0 L ${880 * k + 40} 1080`} stroke="#F4E7CB" strokeWidth={16} opacity={k} /></Svg>
      <Vignette />
    </AbsoluteFill>
  );
};

/** VHS rewind through Part 1 */
const ALL1 = SHOTS1;
const Rewind: React.FC<{ f: number; d: number }> = ({ f, d }) => {
  const n = ALL1.length;
  const idx = Math.max(0, n - 1 - Math.floor(f / 2) * 1);
  const s = ALL1[Math.max(0, Math.min(n - 1, idx))];
  const next = idx + 1 < n ? ALL1[idx + 1].t : 328.3;
  const dur = Math.round((next - s.t) * 30);
  const lf = Math.max(0, Math.round(dur * 0.5));
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ filter: 'saturate(0.6) contrast(1.2) hue-rotate(-12deg)' }}>{s.c(lf, dur, Math.round(s.t * 30) + lf)}</AbsoluteFill>
      <Svg>
        {Array.from({ length: 6 }).map((_, i) => <rect key={i} x={0} y={((f * 47 + i * 197) % 1080)} width={1920} height={6 + (i % 3) * 8} fill="#FFFFFF" opacity={0.25} />)}
        <rect width={1920} height={1080} fill="#2A1A40" opacity={0.18} />
        <g transform="translate(120 140)"><path d="M 60 0 L 0 40 L 60 80 Z M 130 0 L 70 40 L 130 80 Z" fill="#FFFFFF" /><text x={160} y={64} fontFamily="Inter" fontWeight={900} fontSize={64} fill="#FFFFFF">REWIND</text></g>
      </Svg>
    </AbsoluteFill>
  );
};

const confrontCast = (f: number, o: { rExpr?: any; dExpr?: any; rLook?: number; dLook?: number } = {}): CastItem[] => [
  { who: 'rosa', x: RX, apron: false, lip: true, lookX: o.rLook ?? 0.9, expr: o.rExpr ?? { mouth: 'tight', brow: 'angry' } },
  { who: 'dale', x: DX, s: 1.24, flip: true, lip: true, lookX: o.dLook ?? 0.9, expr: o.dExpr ?? { mouth: 'flat', brow: 'neutral' } },
];

export const SHOTS2: Shot[] = [
  // ===================== MIDPOINT =====================
  { t: 328.3, c: (f, d) => <Rewind f={f} d={d} /> },
  { t: 330.1, c: (f, d, g) => <Confess f={f} d={d} g={g} who="dale" expr={{ mouth: 'smirk', brow: 'raised' }} a={{ x: 960, y: 520, z: 1.2 }} b={{ x: 960, y: 540, z: 1.1 }} /> },
  { t: 332.05, c: (f, d, g) => {
    const heard = f > sec(10.5);
    return (
      <PlateShot f={f} d={d} g={g} plate="stockroom" tag="One month earlier" a={{ x: 760, y: 600, z: 1.25 }} b={heard ? { x: 900, y: 560, z: 1.12 } : { x: 760, y: 600, z: 1.3 }}
        cast={[
          { who: 'rosa', x: 1480, y: 1100, s: 0.95, flip: true, lookX: 0.4, expr: { mouth: 'neutral', brow: 'worried' }, lip: true, hands: <g><Phone x={-130} y={-470} s={0.48} r={-10} />{hand('rosa', -120, -430, 0)}</g> },
          { who: 'dale', x: 560, y: 1240, s: 1.25, lookX: heard ? 1 : 0.2, lookY: heard ? 0 : 0.6, expr: { mouth: heard ? 'o' : 'flat', brow: heard ? 'raised' : 'skeptic', eyes: heard ? 'wide' : 'open' }, hands: TapeMeasure },
        ]}
        over={<g>
          <g filter="url(#ppl)"><rect x={160} y={860} width={820} height={30} fill="#8C6239" /></g>
          {[0, 1, 2, 3].map((i) => <g key={i} filter="url(#pps)"><rect x={190 + i * 190} y={890} width={160} height={190} fill={['#C79A63', '#B98A55', '#D2A872', '#C79A63'][i]} /><text x={270 + i * 190} y={990} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={24} fill="#5A3B22">{['PIPE', 'PVC', 'FITTINGS', 'VALVES'][i]}</text></g>)}
        </g>}
        top={heard ? <Bubble x={1500} y={260} w={520} h={140} k={pop(f, sec(10.5))} tail={-1}><Txt x={0} y={14} s={38} font="hand">"...can't leave Dale right now."</Txt></Bubble> : null} />
    );
  } },
  { t: 350.9, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="stockroom" a={{ x: 960, y: 600, z: 1.1 }} b={{ x: 960, y: 620, z: 1.25 }}
      under={<g><Clock x={1460} y={300} r={80} f={f} speed={0.35} /></g>}
      cast={[{ who: 'dale', x: 960, y: 980, s: 1.1, lookX: 0, lookY: 0.7, expr: { mouth: 'flat', brow: 'sad', eyes: 'half' } }]}
      over={<Bucket x={960} y={1090} s={1.25} />}
      top={f > sec(2.2) ? <Note x={1460} y={460} w={260} h={90} r={4} k={pop(f, sec(2.2))} fill="#F6E27A"><Txt x={0} y={16} s={46} font="hand">20 min.</Txt></Note> : null} />
  ) },
  { t: 357.9, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="cream" a={{ x: 960, y: 540, z: 1.0 }} b={{ x: 960, y: 540, z: 1.06 }}
      over={<g>
        {['in 2 years', 'in 2 more', 'and 2 more...'].map((t2, i) => {
          const at = [sec(0.4), sec(3.2), sec(5.0)][i];
          return f > at ? (
            <g key={i} opacity={pop(f, at)} transform={`translate(${520 + i * 440} 540) rotate(${[-5, 3, -2][i]})`}>
              <g filter="url(#pp)"><rect x={-180} y={-240} width={360} height={440} fill="#FBF6EA" /></g>
              <rect x={-180} y={-240} width={360} height={90} fill="#3F78A8" />
              <Txt x={0} y={-180} s={40} font="sans" c="#FBF3E2">{t2}</Txt>
              <g transform="translate(0 30)"><Sandwich x={0} y={40} s={0.9} /></g>
              <Txt x={0} y={170} s={40} font="hand" c="#8C5A3A">"can't leave Dale"</Txt>
            </g>
          ) : null;
        })}
      </g>} />
  ) },
  { t: 365.3, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} a={{ x: 1250, y: 600, z: 1.4 }} b={CU(DX, 1.75)}
      cast={[{ who: 'dale', x: DX, s: 1.24, flip: true, lookX: -0.5, lookY: 1, expr: { mouth: 'sad', brow: 'sad' } }]}
      over={<g><Sandwich x={1130} y={852} s={1.1} /><g transform="translate(1780 600) rotate(4)" filter="url(#pp)"><rect x={-70} y={-90} width={140} height={170} fill="#5A3B22" /><rect x={-56} y={-76} width={112} height={142} fill="#E8D3A8" /><circle cx={0} cy={-20} r={30} fill="#EFC6A8" /><circle cx={0} cy={-56} r={22} fill="#D9D3CB" /></g></g>} />
  ) },
  { t: 373.8, c: (f, d, g) => <Confess f={f} d={d} g={g} who="dale" label={false} expr={{ mouth: 'flat', brow: f > sec(4.6) ? 'raised' : 'skeptic' }} lookX={f > sec(4.6) ? -0.8 : 0} /> },
  { t: 381.4, c: (f, d, g) => {
    const laugh = f > sec(7.8);
    return (
      <CounterShot f={f} d={d} g={g} a={{ x: 1210, y: 560, z: 1.35 }} b={{ x: 1210, y: 560, z: 1.45 }}
        cast={[
          { who: 'rosa', x: RX, lookX: laugh ? 0 : -0.4, lookY: laugh ? 0 : 0.8, expr: { mouth: laugh ? 'grin' : 'neutral', brow: laugh ? 'raised' : 'neutral', eyes: laugh ? 'closed' : 'open' }, bob: laugh ? Math.sin(f / 3) * 4 : 0,
            hands: <g transform="translate(-60 -250) rotate(-8)"><g filter="url(#pp)"><rect x={-90} y={-120} width={180} height={240} rx={6} fill="#8C6239" /><rect x={-76} y={-100} width={152} height={210} fill="#FBF6EA" /></g><text x={0} y={-60} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={20} fill="#2F7A4A">SPRING</text><text x={0} y={-36} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={20} fill="#2F7A4A">SEED ORDER</text>{[0, 1, 2, 3].map((i) => <rect key={i} x={-60} y={-14 + i * 26} width={120} height={8} fill="#D8CDB4" />)}</g> },
          { who: 'dale', x: DX, s: 1.24, flip: true, lookX: 0.9, expr: { mouth: 'smile', brow: 'worried' } },
        ]}
        top={<g>
          {f > sec(1.2) && f < sec(6.4) ? <Bubble x={1500} y={230} w={560} h={130} k={pop(f, sec(1.2))} tail={-1}><Txt x={0} y={14} s={40} font="hand">"ever think about bigger things?"</Txt></Bubble> : null}
          {f > sec(6.5) ? <Bubble x={640} y={230} w={560} h={130} k={pop(f, sec(6.5))} tail={1}><Txt x={0} y={14} s={40} font="hand">"bigger than the seed order?"</Txt></Bubble> : null}
          {laugh ? <Txt x={760} y={420} s={60} font="hand" c="#C8392F" op={pop(f, sec(7.8))}>ha!</Txt> : null}
        </g>} />
    );
  } },
  { t: 394.2, c: (f, d, g) => <CounterShot f={f} d={d} g={g} a={CU(DX, 1.8)} b={CU(DX, 1.95)} cast={[{ who: 'dale', x: DX, s: 1.24, flip: true, lookX: -0.2, expr: { mouth: 'flat', brow: 'sad' } }]} /> },
  { t: 398.6, c: (f, d, g) => {
    const roll = lerp(f, sec(2.4), sec(4.6));
    return (
      <PlateShot f={f} d={d} g={g} plate="cream" tag="Thursdays · 20 years" a={{ x: 960, y: 540, z: 1.0 }} b={{ x: 960, y: 540, z: 1.05 }}
        cast={[{ who: 'frank', x: 420, y: 1140, s: 1.1, lookX: 1, expr: { mouth: roll >= 1 ? 'sad' : 'grin', brow: roll >= 1 ? 'sad' : 'raised' } }, { who: 'dale', x: 1600, y: 1150, s: 1.1, flip: true, lookX: 1, expr: { mouth: 'smirk', brow: 'skeptic' } }]}
        under={<g>
          <path d="M 560 1080 L 860 420 L 1060 420 L 1360 1080 Z" fill="#D9A55A" filter="url(#pp)" />
          <path d="M 520 1080 L 840 420 L 860 420 L 560 1080 Z M 1360 1080 L 1060 420 L 1080 420 L 1400 1080 Z" fill="#6E4A2E" />
          {[900, 940, 980, 1020, 920, 960, 1000, 940, 980, 960].map((x, i) => <g key={i} transform={`translate(${x} ${470 - [0, 0, 0, 0, 1, 1, 1, 2, 2, 3][i] * 18}) scale(0.45)`} filter="url(#pps)"><ellipse cx={0} cy={0} rx={20} ry={50} fill="#FFFFFF" /><rect x={-14} y={-30} width={28} height={8} fill="#C8392F" /></g>)}
          <circle cx={960 - 120 * roll} cy={1000 - 520 * roll} r={60 - 34 * roll} fill="#2F3555" filter="url(#pp)" />
        </g>}
        top={<Stamp x={1250} y={300} f={f} at={sec(4.8)} text="GUTTER" s={0.9} />} />
    );
  } },
  { t: 405.5, c: (f, d, g) => <Split f={f} d={d} g={g} /> },
  { t: 417.5, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} tag="One month to learn it all" a={{ x: 960, y: 540, z: 1.15 }} b={{ x: 960, y: 560, z: 1.22 }}
      cast={[
        { who: 'kyle', x: 700, lookX: 0.6, lookY: 0.6, expr: { mouth: 'o', brow: 'worried' } },
        { who: 'rosa', x: 1220, flip: true, lookX: 1, expr: { mouth: 'smile', brow: 'raised' }, hands: hand('rosa', 120, -230, 20) },
      ]}
      over={<Laptop x={950} y={852} s={0.8} f={f} fill={0.6} />} />
  ) },
  { t: 422.0, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="store_wall" a={{ x: 960, y: 560, z: 1.1 }} b={{ x: 960, y: 560, z: 1.2 }}
      cast={[{ who: 'kyle', x: 1360, y: 1160, s: 1.25, flip: true, lookX: 1, lookY: 0.6, expr: { mouth: 'grin', brow: 'raised' } }]}
      over={<Laptop x={720} y={980} s={1.3} f={f} mode="game" />}
      top={f > sec(2.0) ? <Note x={720} y={170} w={560} h={110} r={-3} k={pop(f, sec(2.0))} fill="#2F3555"><Txt x={0} y={18} s={50} font="sans" c="#F0BE45">INVENTORY ✓</Txt></Note> : null} />
  ) },
  { t: 427.7, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="office" tag="11:58 PM" tagDark a={{ x: 960, y: 600, z: 1.1 }} b={f > sec(9.0) ? { x: 1100, y: 560, z: 1.55 } : { x: 960, y: 600, z: 1.18 }}
      cast={[{ who: 'dale', x: 1180, y: 1160, s: 1.3, flip: true, lookX: 1, lookY: 0.7, expr: { mouth: f > sec(9.0) ? 'o' : 'flat', brow: f > sec(9.0) ? 'worried' : 'skeptic' } }]}
      under={<rect width={1920} height={1080} fill="#0E1426" opacity={0.55} />}
      over={<g><rect x={300} y={900} width={1300} height={40} fill="#3A2A1C" /><Laptop x={720} y={905} s={1.25} f={f} fill={1} mode="night" /><ellipse cx={900} cy={600} rx={500} ry={400} fill="#BFD7FF" opacity={0.12} /></g>}
      top={f > sec(9.0) ? <Txt x={1560} y={360} s={70} font="hand" c="#F6E27A" op={pop(f, sec(9.0))}>???</Txt> : null} />
  ) },
  { t: 441.9, c: (f, d, g) => <Confess f={f} d={d} g={g} who="dale" label={false} expr={{ mouth: 'flat', brow: 'skeptic' }} /> },
  { t: 447.4, c: (f, d, g) => (
    <AbsoluteFill>
      <CounterShot f={f} d={d} g={g} a={{ x: 1210, y: 560, z: 1.35 }} b={{ x: 1210, y: 560, z: 1.45 }}
        cast={[
          { who: 'rosa', x: RX, lookX: 0.9, expr: { mouth: 'smile', brow: 'sad' }, hands: <g><Sandwich x={140} y={-200} s={0.85} />{hand('rosa', 140, -200, -20)}</g> },
          { who: 'dale', x: DX, s: 1.24, flip: true, lookX: 0.9, expr: { mouth: 'sad', brow: 'worried' } },
        ]}
        top={f > sec(5.0) ? <Bubble x={640} y={230} w={600} h={130} k={pop(f, sec(5.0))} tail={1}><Txt x={0} y={14} s={42} font="hand">"Dale, I'm not going anywhere."</Txt></Bubble> : null} />
      <Dream f={f} label="the nice way (imagined)" />
    </AbsoluteFill>
  ) },
  { t: 458.8, c: (f, d, g) => <Confess f={f} d={d} g={g} who="dale" label={false} expr={{ mouth: 'tight', brow: 'angry' }} a={{ x: 960, y: 520, z: 1.1 }} b={{ x: 960, y: 500, z: 1.2 }} /> },
  { t: 463.6, c: (f, d, g) => (
    <Confess f={f} d={d} g={g} who="dale" label={false} plate="amber" expr={{ mouth: 'flat', brow: 'sad' }} a={{ x: 960, y: 470, z: 1.5 }} b={{ x: 960, y: 450, z: 1.62 }}
      top={<g>
        <g opacity={lerp(f, 8, 20)}><g filter="url(#pp)"><rect x={90} y={760} width={640} height={110} rx={4} fill="#F4E7CB" transform="rotate(-3 410 815)" /></g><Txt x={410} y={838} s={60}>Mad people leave.</Txt></g>
        <g opacity={lerp(f, sec(1.9), sec(2.4))}><g filter="url(#pp)"><rect x={1190} y={760} width={640} height={110} rx={4} fill="#2C1E17" transform="rotate(3 1510 815)" /></g><Txt x={1510} y={838} s={60} c="#F4E7CB">Sad people stay.</Txt></g>
      </g>} />
  ) },
  { t: 467.3, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} cast={[{ who: 'kowalski', x: KX, s: 1.12, lookX: 0.4, expr: { mouth: 'smirk', brow: 'raised' }, hands: kowCan() }]} a={CU(KX, 1.6)} b={CU(KX, 1.8)}
      top={f > sec(3.2) ? <g transform={`translate(${1500 - lerp(f, sec(3.2), sec(4.6)) * 200} 560)`} opacity={lerp(f, sec(3.2), sec(3.6))}><g filter="url(#pp)"><rect x={-200} y={-140} width={400} height={280} fill="#F1EDE4" /></g><Txt x={0} y={-80} s={44} font="serif">The Hollow Herald</Txt>{[0, 1, 2, 3].map((i) => <rect key={i} x={-170} y={-50 + i * 34} width={340} height={14} fill="#CFC8B8" />)}<Stamp x={0} y={0} f={f} at={sec(4.6)} text="TOO SLOW" s={0.7} /></g> : null} />
  ) },
  { t: 472.4, c: (f, d, g) => {
    const houses = [[300, 300], [620, 760], [1220, 280], [1500, 760], [820, 220], [1700, 420], [420, 620], [1100, 820], [1380, 520], [240, 880]];
    return (
      <PlateShot f={f} d={d} g={g} plate="town_map" a={{ x: 960, y: 540, z: 1.05 }} b={{ x: 960, y: 540, z: 1.0 }}
        under={<g>
          {[0, 1, 2].map((i) => { const r = ((f - i * 25) % 75) * 14; return f > i * 25 ? <circle key={i} cx={960} cy={540} r={r} fill="none" stroke="#C8392F" strokeWidth={6} opacity={Math.max(0, 1 - r / 1000)} /> : null; })}
          {houses.map(([x, y], i) => {
            const lit = f > 12 + i * 14;
            return <g key={i} filter="url(#pps)" transform={`translate(${x} ${y})`}><rect x={-40} y={-40} width={80} height={60} fill={lit ? '#F4E7CB' : '#B9A88A'} /><path d="M -50 -40 L 0 -80 L 50 -40 Z" fill={lit ? '#C8392F' : '#8C7A60'} /><rect x={-12} y={-24} width={24} height={24} fill={lit ? '#F6D27A' : '#6E5E48'} />{lit ? <text x={46} y={-50} fontFamily="Caveat" fontWeight={700} fontSize={36} fill="#C8392F">!</text> : null}</g>;
          })}
          <g transform="translate(960 540)"><g filter="url(#pp)"><circle r={90} fill="#7A5891" /></g><g transform="translate(0 150) scale(0.42)"><Person2 who="kowalski" x={0} y={0} expr={{ mouth: 'smile', brow: 'raised' }} idp="mapKow" talk={Math.abs(Math.sin(f / 3)) * 0.8} /></g></g>
        </g>}
        top={<g>
          <Note x={260} y={140} w={360} h={100} r={-4} fill="#F4E7CB"><Txt x={0} y={16} s={48} font="hand">by dinner...</Txt></Note>
          {['SIS', 'Marlene', "Rosa's pride"].map((t2, i) => {
            const at = sec(6.6 + i * 1.3);
            return f > at ? <g key={i} opacity={pop(f, at)}><Note x={1460} y={170 + i * 130} w={420} h={100} r={i % 2 ? 3 : -3} fill="#FBF6EA"><Txt x={-20} y={16} s={44} font="hand">{t2}</Txt><Txt x={170} y={18} s={50} font="sans" c="#C8392F">✗</Txt></Note></g> : null;
          })}
        </g>} />
    );
  } },
  { t: 483.6, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="store_wall" a={{ x: 900, y: 600, z: 1.1 }} b={{ x: 1000, y: 520, z: 1.25 }}
      over={<g><WaterHeater x={820} y={1000} s={1.4} f={f} at={sec(5.8)} />{f > sec(5.8) ? <g transform={`translate(${1180 + lerp(f, sec(5.8), sec(6.6)) * 130} ${560})`}>{hand('dale', 0, 0, 30, 1.5)}</g> : null}</g>}
      top={f > sec(3.5) && f < sec(5.6) ? <Txt x={1500} y={300} s={60} font="hand" op={pop(f, sec(3.5))}>"wrong"?</Txt> : null} />
  ) },
  { t: 493.1, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} cast={[
      { who: 'kowalski', x: KX, s: 1.12, lookX: 1, expr: { mouth: 'o', brow: 'worried', eyes: 'wide' }, hands: kowCan(), noBlink: true },
      { who: 'rosa', x: RX, lookX: 0.9, expr: { mouth: 'sad', brow: 'sad' } },
      { who: 'dale', x: DX, s: 1.24, flip: true, lookX: 1, lookY: 1, expr: { mouth: 'tight', brow: 'sad', eyes: 'down' } },
    ]} a={{ x: 1210, y: 560, z: 1.35 }} b={{ x: 1250, y: 760, z: 1.7 }}
      over={<g transform={`translate(${1370 + Math.sin(f * 1.9) * 5} 800)`}>{hand('dale', 0, 0, 10, 1.1)}</g>} />
  ) },
  { t: 499.4, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="cream" a={{ x: 960, y: 540, z: 1.0 }} b={{ x: 960, y: 560, z: 1.08 }}
      over={<g><BigLabel f={f} lines={['Eggshell White', 'Low odor.', 'Interior.']} at={[sec(0.2), sec(1.5), sec(2.8)]} />
        {[sec(4.2), sec(4.9), sec(5.6)].map((at, i) => f > at ? <Txt key={i} x={1580} y={420 + i * 120} s={70} font="hand" c="#C8392F" op={pop(f, at)}>{`${i + 1}×`}</Txt> : null)}
      </g>} />
  ) },
  { t: 507.0, c: (f, d, g) => <CounterShot f={f} d={d} g={g} cast={[{ who: 'dale', x: DX, s: 1.24, flip: true, lookX: 1, lookY: 0.8, expr: { mouth: 'sad', brow: 'sad' }, tears: lerp(f, 10, 60, 0, 0.35) }]} a={CU(DX, 1.9)} b={CU(DX, 2.25, 540)} /> },
  { t: 510.5, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="truck" a={{ x: 900, y: 560, z: 1.05 }} b={{ x: 820, y: 560, z: 1.18 }}
      cast={[{ who: 'dale', x: 800, y: 1130, s: 1.25, lookX: 0, lookY: 0.4, expr: { mouth: 'sad', brow: 'sad', eyes: 'half' } }]}
      over={<g><g filter="url(#pps)"><circle cx={560} cy={860} r={150} fill="none" stroke="#1E2125" strokeWidth={30} /><rect x={540} y={720} width={40} height={140} fill="#1E2125" /></g>
        <g transform="translate(980 900)" filter="url(#pps)"><rect x={-20} y={-12} width={60} height={24} rx={4} fill="#C9B06E" /><circle cx={-30} cy={0} r={22} fill="#C9B06E" /></g>{hand('dale', 1000, 900, 0, 1.1)}</g>}
      top={f > sec(3.1) ? <Txt x={1400} y={300} s={56} font="hand" c="#F4E7CB" op={pop(f, sec(3.1))}>(not the truck's fault)</Txt> : null} />
  ) },
  { t: 515.8, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="store_ext" a={{ x: 960, y: 560, z: 1.0 }} b={{ x: 960, y: 560, z: 1.1 }}
      cast={[{ who: 'kyle', x: 1700, y: 1160, s: 1.05, flip: true, lookX: 1, expr: { mouth: 'grin', brow: 'raised' }, hands: hand('kyle', 140, -260, -30) }]}
      over={<Truck x={1160 - lerp(f, 0, sec(4.0)) * 420} y={1060} s={1.1} f={f} />}
      top={<g>{Math.floor(f / 10) % 2 ? <Txt x={500} y={300} s={70} font="sans" c="#C8392F">BEEP</Txt> : null}{f > sec(4.0) ? <Stamp x={1400} y={300} f={f} at={sec(4.0)} text="400" s={1.4} /> : null}</g>} />
  ) },

  // ===================== ENDING =====================
  { t: 523.3, c: (f, d, g) => {
    const knows = f > sec(8.3);
    return (
      <PlateShot f={f} d={d} g={g} plate="car" tag="Three days later" a={{ x: 960, y: 540, z: 1.0 }} b={knows ? { x: 800, y: 520, z: 1.6 } : { x: 900, y: 540, z: 1.1 }}
        cast={[{ who: 'rosa', x: 800, y: 1130, s: 1.25, lookX: knows ? 0 : 0.6, expr: { mouth: knows ? 'o' : f > sec(4.8) ? 'grin' : 'neutral', brow: knows ? 'raised' : 'neutral', eyes: knows ? 'wide' : 'open' }, hands: f > sec(0.8) ? <g><Phone x={-130} y={knows ? -380 : -470} s={0.48} r={-10} label="Calder" f={f} buzz={f < sec(1.4)} />{hand('rosa', -120, knows ? -340 : -430, 0)}</g> : undefined }]}
        under={f < sec(0.9) ? <Phone x={1200} y={860} s={0.7} label="Calder Construction" f={f} buzz /> : null}
        over={<g filter="url(#pps)"><circle cx={560} cy={860} r={150} fill="none" stroke="#1E2125" strokeWidth={30} /><rect x={540} y={720} width={40} height={140} fill="#1E2125" /></g>}
        top={knows ? <Bubble x={1450} y={280} w={560} h={140} k={pop(f, sec(8.3))} tail={-1}><Txt x={0} y={16} s={46} font="hand">"Dale said you'd call."</Txt></Bubble> : null} />
    );
  } },
  { t: 535.4, c: (f, d, g) => {
    const t = lerp(f, 0, d - 10, 0, 1, Easing.linear);
    return (
      <PlateShot f={f} d={d} g={g} plate="store_wall" a={{ x: 700, y: 560, z: 1.05 }} b={{ x: 1200, y: 560, z: 1.05 }}
        under={<g><FlapperWall x={1250} y={1000} rows={7} cols={6} s={1} /></g>}
        cast={[
          { who: 'kyle', x: 1520, y: 1180 - Math.max(0, Math.sin(Math.min(1, t * 2) * Math.PI / 2)) * 0, s: 1.0, flip: true, lookX: 1, expr: { mouth: 'o', brow: 'worried', eyes: 'wide' } },
          { who: 'rosa', x: 200 + t * 1100, y: 1170, s: 1.3, apron: false, lookX: 1, expr: { mouth: 'tight', brow: 'angry' }, bob: -Math.abs(Math.sin(f / 4)) * 14 },
        ]}
        over={<g><FlapperWall x={1250} y={1080} rows={2} cols={6} s={1} /></g>} />
    );
  } },
  // confrontation: shot / reverse shot
  ...([
    [539.6, 'd'], [541.25, 'r'], [543.5, 'd'], [544.95, 'r'], [546.5, 'd'], [547.3, 'r'], [549.1, 'd'],
  ] as [number, string][]).map(([t, w]) => ({
    t, c: (f: number, d: number, g: number) => w === 'd'
      ? <CounterShot f={f} d={d} g={g} cast={confrontCast(f, { dExpr: { mouth: 'flat', brow: t > 548 ? 'raised' : 'neutral' } })} a={CU(DX, 1.85)} b={CU(DX, 1.95)} />
      : <CounterShot f={f} d={d} g={g} cast={confrontCast(f, { rExpr: { mouth: 'tight', brow: t > 547 ? 'sad' : 'angry' } })} a={CU(RX, 1.85)} b={CU(RX, 1.95)} />,
  })),
  { t: 550.3, c: (f, d, g) => <CounterShot f={f} d={d} g={g} cast={confrontCast(f, { rExpr: { mouth: f > sec(2.4) ? 'sad' : 'tight', brow: 'sad', eyes: f > sec(2.4) ? 'down' : 'open' } })} a={CU(RX, 1.85)} b={CU(RX, 2.3, 540)} /> },
  { t: 553.55, c: (f, d, g) => <CounterShot f={f} d={d} g={g} cast={confrontCast(f, { dExpr: { mouth: f > sec(1.6) ? 'smile' : 'flat', brow: 'sad' } })} a={CU(DX, 1.9)} b={CU(DX, 2.0)} /> },
  { t: 556.3, c: (f, d, g) => <CounterShot f={f} d={d} g={g} cast={confrontCast(f, { rExpr: { mouth: 'smile', brow: 'sad' }, dExpr: { mouth: 'smile', brow: 'sad' } })} a={{ x: 1210, y: 560, z: 1.3 }} b={{ x: 1210, y: 560, z: 1.2 }} /> },
  { t: 557.0, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="calder_office" tag="Eight months later" a={{ x: 960, y: 560, z: 1.05 }} b={{ x: 1000, y: 540, z: 1.15 }}
      cast={[{ who: 'rosa', x: 1050, y: 1150, s: 1.3, apron: false, lip: true, expr: { mouth: 'smile', brow: 'raised' } }]}
      over={<g><g filter="url(#ppl)"><rect x={500} y={960} width={1100} height={120} fill="#5A6A72" /></g><g transform="translate(1050 950)" filter="url(#pp)"><path d="M -300 0 L 300 0 L 270 -70 L -270 -70 Z" fill="#3A2A1C" /><text x={0} y={-24} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={30} fill="#E2C27A">Rosa Delgado · Director of Ops</text></g></g>} />
  ) },
  { t: 563.7, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} tag="Saturdays · 9 to noon" a={{ x: 960, y: 520, z: 1.05 }} b={{ x: 960, y: 540, z: 1.15 }}
      wallOverlay={<g><g filter="url(#pp)"><rect x={560} y={250} width={800} height={130} rx={6} fill="#F4E7CB" /></g><text x={960} y={318} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={54} fill="#C8392F">FIX-IT CLINIC</text><text x={960} y={362} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={36} fill="#3A2418">with Rosa · still FREE</text></g>}
      cast={[
        { who: 'briggs', x: 470, s: 1.1, lookX: 1, expr: { mouth: 'smile' }, apron: false },
        { who: 'rosa', x: 960, expr: { mouth: 'grin', brow: 'raised' }, lookX: Math.sin(f / 30) },
        { who: 'dale', x: 1450, s: 1.2, flip: true, lookX: 1, expr: { mouth: 'smile', brow: 'neutral' } },
      ]} />
  ) },
  { t: 569.0, c: (f, d, g) => {
    const push = lerp(f, sec(1.6), sec(2.6));
    return (
      <CounterShot f={f} d={d} g={g} a={{ x: 1210, y: 580, z: 1.35 }} b={{ x: 1210, y: 580, z: 1.42 }}
        cast={[
          { who: 'rosa', x: RX, lookX: 0.9, expr: { mouth: 'smirk', brow: 'skeptic' }, hands: f > sec(1.6) ? hand('rosa', 160, -150, -20) : undefined },
          { who: 'dale', x: DX, s: 1.24, flip: true, lookX: 0.9, expr: { mouth: 'smile', brow: 'raised' } },
        ]}
        over={<Envelope x={1260 - (1 - push) * 0 + push * 120} y={820} s={1} r={-6} />} />
    );
  } },
  { t: 573.5, c: (f, d, g) => <CounterShot f={f} d={d} g={g} cast={[{ who: 'dale', x: DX, s: 1.24, flip: true, lip: true, lookX: -0.2, expr: { mouth: 'flat', brow: 'raised' } }]} a={CU(DX, 1.85)} b={CU(DX, 1.95)} /> },
  { t: 575.8, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} a={{ x: 1200, y: 560, z: 1.3 }} b={{ x: 1200, y: 560, z: 1.4 }}
      cast={[
        { who: 'kyle', x: 960, lookX: 1, expr: { mouth: 'grin', brow: 'raised' }, hands: <g><Burrito x={170} y={-200} s={0.9} />{hand('kyle', 170, -190, -20)}</g> },
        { who: 'dale', x: DX, s: 1.24, flip: true, lookX: 0.9, expr: { mouth: f > sec(3) ? 'smile' : 'flat', brow: 'skeptic' } },
      ]}
      top={f > sec(3.2) ? <Note x={1560} y={220} w={300} h={100} r={4} k={pop(f, sec(3.2))} fill="#F6E27A"><Txt x={0} y={16} s={46} font="hand">lunch ✓</Txt></Note> : null} />
  ) },
  { t: 582.4, c: (f, d, g) => <CounterShot f={f} d={d} g={g} cast={[{ who: 'dale', x: DX, s: 1.24, flip: true, lip: true, lookX: 0.9, expr: { mouth: 'flat', brow: 'skeptic' } }]} a={CU(DX, 1.8)} b={CU(DX, 1.9)} /> },
  { t: 584.35, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="store_wall" a={{ x: 760, y: 560, z: 1.1 }} b={{ x: 700, y: 560, z: 1.2 }}
      under={<FlapperWall x={60} y={1000} rows={9} cols={11} s={1} missing={9} />}
      cast={[{ who: 'kyle', x: 1250, y: 1140, s: 1.3, flip: true, lip: true, lookX: 0, expr: { mouth: 'grin', brow: 'raised' }, hands: <g transform="translate(120 -330)"><g filter="url(#pp)"><rect x={-60} y={-44} width={120} height={88} rx={4} fill="#3F78A8" /></g><circle cx={-24} r={20} fill="#E46F66" /><text x={26} y={8} textAnchor="middle" fontFamily="Inter" fontWeight={900} fontSize={16} fill="#fff">FLAP</text>{hand('kyle', 0, 50, 0)}</g> }]}
      top={<Txt x={1500} y={330} s={90} font="hand" c="#C8392F" op={pop(f, sec(0.5))}>391 left!</Txt>} />
  ) },
  { t: 587.7, c: (f, d, g) => (
    <CounterShot f={f} d={d} g={g} a={{ x: 1210, y: 580, z: 1.3 }} b={{ x: 1210, y: 560, z: 1.38 }}
      cast={[
        { who: 'rosa', x: RX, lip: true, lookX: talkAt('dale', g) > 0 ? 0.9 : 0, expr: { mouth: 'smirk', brow: 'skeptic' } },
        { who: 'dale', x: DX, s: 1.24, flip: true, lip: true, lookX: talkAt('rosa', g) > 0 ? 0.9 : 0, expr: { mouth: 'smirk', brow: 'raised' } },
      ]}
      top={f > sec(3.6) ? <g opacity={pop(f, sec(3.6))}>
        <Note x={560} y={200} w={340} h={110} r={-4} fill="#3E6B71"><Txt x={0} y={18} s={50} c="#FBF3E2">Team Rosa</Txt></Note>
        <Note x={1500} y={200} w={340} h={110} r={4} fill="#8C4A1E"><Txt x={0} y={18} s={50} c="#FBF3E2">Team Dale</Txt></Note>
      </g> : null} />
  ) },
  { t: 596.0, c: (f, d, g) => (
    <PlateShot f={f} d={d} g={g} plate="endcard" a={{ x: 960, y: 520, z: 1.0 }} b={{ x: 960, y: 540, z: 1.06 }}
      top={<g>
        <Note x={960} y={150} w={1100} h={110} r={-2} k={pop(f, 10)} fill="#F4E7CB"><Txt x={0} y={20} s={56}>Whose side were you on?</Txt></Note>
        <g opacity={lerp(f, 40, 55)}><Txt x={960} y={960} s={52} italic c="#F4E7CB">Every story here has two sides.</Txt></g>
        <g opacity={lerp(f, 60, 75)} transform="translate(1600 900)"><g filter="url(#pp)"><rect x={-150} y={-45} width={300} height={90} rx={45} fill="#C8392F" /></g><Txt x={0} y={14} s={38} c="#FBF3E2" font="sans">SUBSCRIBE</Txt></g>
      </g>} />
  ) },
];
