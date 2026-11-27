// The batch 6 proof (rendered by render.sh into ~/Downloads/batch6-check/; stills and 6 s clips only):
//   Talk-<who>-<view>   6 s talking (a Rhubarb lip sync, no audio): the head moves with the phrase, still in the pause
//   Poses-<who>          Rest, Walk, Run and Point side by side in 3/4 (the hips and the tops of the thighs)
//   Compare / CompareZoom  (v2) two stills of the same scene, labelled: BEFORE (main) on top, AFTER (fixed) under it;
//                          the zoom crops Walk, Run and Point at the hips, 2x (public/compare/<name>-before|after.png)
import React from 'react';
import { AbsoluteFill, Composition, Img, staticFile, useVideoConfig } from 'remotion';
import { LibraryActor, registerBuilt, type Move, type RigManifest } from '../../../../../kits/libraries/LibraryRig';
import { visemesFromRhubarb } from '../../../../../kits/libraries/rig-core';
import gus from '../public/built/gus/parts.json';
import rico from '../public/built/rico/parts.json';
import desmond from '../public/built/desmond/parts.json';
import openai from '../public/built/openai/parts.json';

const reg = (m: unknown, dir: string) => { const x = m as RigManifest; registerBuilt(x.library, x, `built/${dir}`); return x; };
const GUS = reg(gus, 'gus'), RICO = reg(rico, 'rico'), DES = reg(desmond, 'desmond'), OAI = reg(openai, 'openai');
export const FPS = 30;
type Who = { label: string; library: string; parts: Record<string, string> };
const WHO: Record<string, Who> = {
  mira: { label: 'Mira Hale (hand-made rig)', library: 'caparison-rigs', parts: { character: 'mira-hale', view: 'three-quarter' } },
  gus: { label: 'Gus (Freestyle)', library: GUS.library, parts: GUS.defaults },
  rico: { label: 'Rico (upload sheet)', library: RICO.library, parts: RICO.defaults },
  desmond: { label: 'Desmond (upload sheet)', library: DES.library, parts: DES.defaults },
  openai: { label: `Hub-built, OpenAI (${OAI.library})`, library: OAI.library, parts: OAI.defaults },
  extra: { label: 'Extra x06-office (shared Extras)', library: 'background-people', parts: { character: 'x06-office', view: 'three-quarter' } },
};

// 6 s: talking 0.3-2.4 s, a 1 s pause, talking 3.4-5.2 s, silence to the end
const SHAPES = ['B', 'C', 'D', 'A', 'E', 'F', 'C', 'B', 'D', 'G', 'H', 'A'];
const cues = (() => {
  const out: Array<{ start: number; end: number; value: string }> = [{ start: 0, end: 0.3, value: 'X' }];
  let t = 0.3, k = 0;
  const speak = (until: number) => { while (t < until) { const d = 0.06 + ((k * 37) % 9) / 100; out.push({ start: t, end: Math.min(until, t + d), value: SHAPES[k++ % SHAPES.length] }); t += d; } };
  speak(2.4); out.push({ start: 2.4, end: 3.4, value: 'X' }); t = 3.4; speak(5.2); out.push({ start: 5.2, end: 6, value: 'X' });
  return out;
})();
const LIP = visemesFromRhubarb(cues, FPS);

const Label: React.FC<{ text: string; x?: number; top?: number; dark?: boolean }> = ({ text, x, top = 24, dark }) => {
  const { width } = useVideoConfig();
  return <div style={{ position: 'absolute', left: x === undefined ? 0 : width * x - 260, width: x === undefined ? width : 520, top, textAlign: 'center',
    color: dark ? '#2a2420' : '#e8dcc0', font: '600 30px system-ui' }}>{text}</div>;
};

const Talk: React.FC<{ who: string; front: boolean }> = ({ who, front }) => {
  const { width } = useVideoConfig();
  const moves: Move[] = [{ at: 0, do: 'place', x: 0.5, face: 'right' }, ...(front ? [{ at: 0, do: 'face', dir: 'front' } as Move] : [])];
  return (
    <AbsoluteFill style={{ background: 'linear-gradient(#26343a, #172126)' }}>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 1040, bottom: 0, background: '#3e3929' }} />
      <LibraryActor library={WHO[who].library} parts={WHO[who].parts} moves={moves} stageWidth={width} floorY={1040} height={960} seed={5} lipSync={LIP} />
      <Label text={`${WHO[who].label} · talking 0.3-2.4 s, pause, 3.4-5.2 s · ${front ? 'front' : '3/4'}`} />
    </AbsoluteFill>
  );
};

const POSES: Array<[string, (x: number) => Move[], number]> = [
  ['Rest', (x) => [{ at: 0, do: 'place', x, face: 'right' }], 10],
  ['Walk', (x) => [{ at: 0, do: 'place', x, face: 'right' }, { at: 0, do: 'action', action: 'walk', frames: 200 }], 24],
  ['Run', (x) => [{ at: 0, do: 'place', x, face: 'right' }, { at: 0, do: 'action', action: 'run', frames: 200 }], 24],
  ['Point', (x) => [{ at: 0, do: 'place', x, face: 'right' }, { at: 0, do: 'action', action: 'point', frames: 200 }], 24],
];
/** Each pose is its own actor at its own frame: Remotion's frame is the same for all, so the actions start earlier. */
const Poses: React.FC<{ who: string }> = ({ who }) => {
  const { width } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: '#e9e2d3' }}>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 1000, bottom: 0, background: '#cfc4ad' }} />
      {POSES.map(([name, mv, at], i) => {
        const x = 0.125 + i * 0.25;
        const moves = mv(x).map((m) => ({ ...m, at: m.at === 0 && m.do === 'action' ? 30 - at : m.at })) as Move[];
        return (
          <React.Fragment key={name}>
            <LibraryActor library={WHO[who].library} parts={WHO[who].parts} moves={moves} stageWidth={width} floorY={1000} height={880} seed={5} sway={0} blink={false} />
            <Label text={name} x={x} top={20} dark />
          </React.Fragment>
        );
      })}
      <Label text={WHO[who].label} top={1020} dark />
    </AbsoluteFill>
  );
};

const BAR = 84;
const ROWS = [['before', 'BEFORE (main)', '#7a2e2e'], ['after', 'AFTER (fixed)', '#24603a']] as const;
const Bar: React.FC<{ text: string; color: string; sub: string }> = ({ text, color, sub }) => (
  <div style={{ height: BAR, background: color, color: '#fff', display: 'flex', alignItems: 'center', gap: 24, padding: '0 28px', font: '800 46px system-ui' }}>
    {text}<span style={{ font: '500 28px system-ui', opacity: 0.9 }}>{sub}</span>
  </div>
);
/** Two stills of the same scene, labelled: BEFORE (main) on top, AFTER (fixed) under it. */
const Compare: React.FC<{ name: string; title: string }> = ({ name, title }) => (
  <AbsoluteFill style={{ background: '#111', display: 'flex', flexDirection: 'column' }}>
    {ROWS.map(([k, label, color]) => (
      <div key={k}>
        <Bar text={label} color={color} sub={title} />
        <Img src={staticFile(`compare/${name}-${k}.png`)} style={{ display: 'block', width: 1920, height: 1080 }} />
      </div>
    ))}
  </AbsoluteFill>
);
/** Rico's hips in Walk, Run and Point at 2x (each panel's hip area of the Poses still), before on top, after under it. */
const CROPS: Array<[string, number]> = [['Walk', 720], ['Run', 1200], ['Point', 1680]];
const ZW = 360, ZH = 260, ZY = 560;
const CompareZoom: React.FC<{ name: string; title: string }> = ({ name, title }) => (
  <AbsoluteFill style={{ background: '#111', display: 'flex', flexDirection: 'column' }}>
    {ROWS.map(([k, label, color]) => (
      <div key={k}>
        <Bar text={label} color={color} sub={title} />
        <div style={{ display: 'flex', gap: 8, background: '#111' }}>
          {CROPS.map(([pose, cx]) => (
            <div key={pose} style={{ position: 'relative', width: ZW * 2, height: ZH * 2, overflow: 'hidden', background: '#e9e2d3' }}>
              <Img src={staticFile(`compare/${name}-${k}.png`)} style={{ position: 'absolute', width: 1920 * 2, height: 1080 * 2, maxWidth: 'none',
                left: -(cx - ZW / 2) * 2, top: -ZY * 2 }} />
              <div style={{ position: 'absolute', left: 12, top: 8, color: '#2a2420', font: '700 34px system-ui', background: 'rgba(233,226,211,0.85)', padding: '2px 10px' }}>{pose}</div>
            </div>
          ))}
        </div>
      </div>
    ))}
  </AbsoluteFill>
);

export const Root: React.FC = () => (
  <>
    {Object.keys(WHO).flatMap((w) => [false, true].map((front) => (
      <Composition key={`t-${w}-${front}`} id={`Talk-${w}-${front ? 'front' : '3q'}`} component={Talk} durationInFrames={6 * FPS} fps={FPS}
        width={1920} height={1080} defaultProps={{ who: w, front }} />
    )))}
    <Composition id="Compare" component={Compare} durationInFrames={1} fps={FPS} width={1920} height={2 * (1080 + BAR)} defaultProps={{ name: 'poses-rico', title: '' }} />
    <Composition id="CompareZoom" component={CompareZoom} durationInFrames={1} fps={FPS} width={3 * ZW * 2 + 16} height={2 * (ZH * 2 + BAR)} defaultProps={{ name: 'poses-rico', title: '' }} />
    {Object.keys(WHO).map((w) => (
      <Composition key={`p-${w}`} id={`Poses-${w}`} component={Poses} durationInFrames={60} fps={FPS} width={1920} height={1080} defaultProps={{ who: w }} />
    ))}
  </>
);
