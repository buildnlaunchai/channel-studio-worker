import React from 'react';
import { AbsoluteFill } from 'remotion';
import { Person2, Defs2, Expr2, Who, Mitten, LOOK2 } from '../chars2';
import { Cam, Layer, Svg, Plate, Vignette, TimeTag, SideLabel, talkAt, blinkAt } from './lib';

export type CamV = { x: number; y: number; z: number };
export type CastItem = {
  who: Who; x: number; y?: number; s?: number; flip?: boolean; expr?: Expr2; lookX?: number; lookY?: number;
  tilt?: number; hands?: React.ReactNode; lip?: boolean; tears?: number; apron?: boolean; bob?: number; noBlink?: boolean;
};
const SEED: Record<string, number> = { dale: 1, rosa: 2, kyle: 3, frank: 4, kowalski: 5, linda: 6, marlene: 7, briggs: 8, pham: 9, june: 10 };

export const Char: React.FC<{ c: CastItem; g: number; freeze?: boolean }> = ({ c, g, freeze }) => (
  <Person2
    who={c.who} x={c.x} y={c.y ?? 1010} s={c.s ?? 1.2} flip={c.flip} expr={c.expr} lookX={c.lookX} lookY={c.lookY}
    tilt={(c.tilt ?? 0) + (freeze ? 0 : Math.sin(g / 47 + SEED[c.who]) * 1.2)}
    talk={c.lip && !freeze ? talkAt(c.who, g) : 0}
    blink={freeze || c.noBlink ? 0 : blinkAt(g, SEED[c.who])}
    breathe={freeze ? 0 : Math.sin(g / 24 + SEED[c.who])}
    bob={c.bob} tears={c.tears} apron={c.apron} hands={c.hands} idp={`${c.who}${c.x}`}
  />
);

export const hand = (who: Who, x: number, y: number, r = 0, s = 1) => <Mitten x={x} y={y} skin={LOOK2[who].skin} r={r} s={s} />;

/** Store counter scene */
export const CounterShot: React.FC<{
  f: number; d: number; g: number; cast: CastItem[]; a: CamV; b?: CamV; tag?: string; reg?: boolean; fg?: boolean;
  over?: React.ReactNode; behind?: React.ReactNode; top?: React.ReactNode; freeze?: boolean; shake?: number; wallOverlay?: React.ReactNode;
}> = ({ f, d, g, cast, a, b, tag, reg = true, fg = false, over, behind, top, freeze, shake, wallOverlay }) => (
  <AbsoluteFill style={{ background: '#1a120c' }}>
    <Cam f={f} d={d} a={a} b={b} shake={shake}>
      <Layer depth={0.7}><Plate name="store_wall" />{wallOverlay ? <Svg><Defs2 />{wallOverlay}</Svg> : null}</Layer>
      <Layer depth={1}>
        <Svg><Defs2 />{behind}{cast.map((c) => <Char key={c.who + c.x} c={c} g={g} freeze={freeze} />)}</Svg>
        <Plate name={reg ? 'counter' : 'counter_noreg'} />
        {over ? <Svg><Defs2 />{over}</Svg> : null}
      </Layer>
      {fg ? <Layer depth={1.35}><Plate name="fg_cans" /></Layer> : null}
    </Cam>
    <Vignette />
    {tag || top ? <Svg><Defs2 />{tag ? <TimeTag text={tag} f={f} /> : null}{top}</Svg> : null}
  </AbsoluteFill>
);

/** Talking-to-camera confessional */
export const Confess: React.FC<{
  f: number; d: number; g: number; who: 'rosa' | 'dale'; expr?: Expr2; a?: CamV; b?: CamV; label?: boolean;
  lookX?: number; tilt?: number; top?: React.ReactNode; hands?: React.ReactNode; tears?: number; lip?: boolean; plate?: string;
}> = ({ f, d, g, who, expr, a, b, label = true, lookX = 0, tilt = 0, top, hands, tears, lip = true, plate }) => {
  const A = a ?? { x: 960, y: 560, z: 1.0 };
  const B = b ?? { x: 960, y: 540, z: 1.07 };
  return (
    <AbsoluteFill style={{ background: '#1a120c' }}>
      <Cam f={f} d={d} a={A} b={B}>
        <Layer depth={0.6}><Plate name={plate ?? (who === 'rosa' ? 'confess_rosa' : 'confess_dale')} /></Layer>
        <Layer depth={1}>
          <Svg><Defs2 /><Char g={g} c={{ who, x: 960, y: 1180, s: 1.55, expr, lip, lookX, tilt, hands, tears }} /></Svg>
        </Layer>
      </Cam>
      <Vignette />
      <Svg><Defs2 />{label ? <SideLabel f={f} text={who === 'rosa' ? "ROSA'S SIDE" : "DALE'S SIDE"} color={who === 'rosa' ? '#3E6B71' : '#8C4A1E'} /> : null}{top}</Svg>
    </AbsoluteFill>
  );
};

/** Generic plate scene with cast and props */
export const PlateShot: React.FC<{
  f: number; d: number; g: number; plate: string; cast?: CastItem[]; a?: CamV; b?: CamV; tag?: string;
  under?: React.ReactNode; over?: React.ReactNode; top?: React.ReactNode; freeze?: boolean; shake?: number; tagDark?: boolean; noVig?: boolean;
}> = ({ f, d, g, plate, cast = [], a, b, tag, under, over, top, freeze, shake, tagDark, noVig }) => (
  <AbsoluteFill style={{ background: '#1a120c' }}>
    <Cam f={f} d={d} a={a ?? { x: 960, y: 540, z: 1.02 }} b={b ?? { x: 960, y: 540, z: 1.08 }} shake={shake}>
      <Layer depth={0.75}><Plate name={plate} /></Layer>
      <Layer depth={1}>
        <Svg><Defs2 />{under}{cast.map((c) => <Char key={c.who + c.x} c={c} g={g} freeze={freeze} />)}{over}</Svg>
      </Layer>
    </Cam>
    {noVig ? null : <Vignette />}
    {tag || top ? <Svg><Defs2 />{tag ? <TimeTag text={tag} f={f} dark={tagDark} /> : null}{top}</Svg> : null}
  </AbsoluteFill>
);
