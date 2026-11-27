// The batch 5 proof (stills and short clips only, rendered by render.sh into ~/Downloads/batch5-check/):
//   Phone-<who>-<view>   phone_ear (mobile), phone_look, phone_dial, phone_handset side by side, facing us or 3/4
//   Walk-3q / Walk-front  4 s: Mira, Gus and Rico walking across in 3/4, and stepping toward the camera (front)
//   Expr-<who>-<view>     neutral, angry, worried, tired side by side (the stand-in Maya and Rico)
//   Crowd-<style>         the shared Extras as a crowd: the neutral library, and drawn in a channel's style
import React from 'react';
import { AbsoluteFill, Composition, useCurrentFrame, useVideoConfig } from 'remotion';
import { LibraryActor, registerBuilt, type HeldProp, type Move, type RigManifest } from '../../../../../kits/libraries/LibraryRig';
import { extrasActor, extrasCrowd } from '../../../../../kits/libraries/cast';
import gus from '../public/built/gus/parts.json';
import maya from '../public/built/maya/parts.json';
import extrasDebt from '../public/built/extras-debtland/parts.json';
import rico from '../public/built/rico/parts.json';
import { Handset, Lantern, Phone } from './Props';

const reg = (m: unknown, dir: string) => { const x = m as RigManifest; registerBuilt(x.library, x, `built/${dir}`); return x; };
const GUS_M = reg(gus, 'gus'), RICO_M = reg(rico, 'rico'), MAYA_M = reg(maya, 'maya'), XD_M = reg(extrasDebt, 'extras-debtland');
export const FPS = 30;
const PROPS: Record<string, HeldProp> = {
  phone: { node: <Phone />, size: [0.035, 0.07] },
  handset: { node: <Handset />, size: [0.035, 0.11], kind: 'handset' },
  lantern: { node: <Lantern />, size: [0.06, 0.1] },
};
const WHO: Record<string, { library: string; parts: Record<string, string> }> = {
  mira: { library: 'caparison-rigs', parts: { character: 'mira-hale', view: 'three-quarter' } },
  gus: { library: GUS_M.library, parts: GUS_M.defaults },
  rico: { library: RICO_M.library, parts: RICO_M.defaults },
  maya: { library: MAYA_M.library, parts: MAYA_M.defaults },
};
const FLOOR = 1010;
const H = 860;
const KINDS = ['phone_ear', 'phone_look', 'phone_dial', 'phone_handset'] as const;
const phoneMoves = (kind: string, x: number, front: boolean): Move[] => [
  { at: 0, do: 'place', x, face: 'right' }, ...(front ? [{ at: 0, do: 'face', dir: 'front' } as Move] : []),
  { at: 2, do: 'hold', hold: kind as 'phone_ear', prop: kind === 'phone_handset' ? 'handset' : 'phone', hand: 'right' },
];
const PhoneRow: React.FC<{ who: string; front: boolean }> = ({ who, front }) => {
  const { width } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: 'linear-gradient(#26343a, #172126)' }}>
      <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR, bottom: 0, background: '#3e3929' }} />
      {KINDS.map((k, i) => (
        <React.Fragment key={k}>
          <LibraryActor {...WHO[who]} moves={phoneMoves(k, 0.13 + i * 0.25, front)} stageWidth={width} floorY={FLOOR} height={H} seed={5}
            heldProps={PROPS} sway={0} blink={false} />
          <div style={{ position: 'absolute', left: width * (0.13 + i * 0.25) - 150, width: 300, top: 24, textAlign: 'center', color: '#e8dcc0',
            font: '600 30px system-ui' }}>{k}</div>
        </React.Fragment>
      ))}
    </AbsoluteFill>
  );
};
const WALKERS = ['mira', 'gus', 'rico'];
const Walk: React.FC<{ front: boolean }> = ({ front }) => {
  const { width } = useVideoConfig();
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: 'linear-gradient(#26343a, #172126)' }}>
      {WALKERS.map((w, i) => {
        const floor = front ? 1010 : 340 + i * 340;
        const h = front ? 760 : 300;
        // stepping toward the camera: the walk in place while the figure grows a little (it comes closer)
        const grow = front ? 1 + 0.12 * Math.min(1, frame / 120) : 1;
        const moves: Move[] = front
          ? [{ at: 0, do: 'place', x: 0.2 + i * 0.3 }, { at: 0, do: 'face', dir: 'front' }, { at: 4, do: 'action', action: 'walk', frames: 112 }]
          : [{ at: 0, do: 'place', x: 0.06, face: 'right' }, { at: 2 + i * 3, do: 'walk_to', x: 0.62 }];
        return (
          <React.Fragment key={w}>
            <div style={{ position: 'absolute', left: 0, right: 0, top: floor, height: 6, background: '#3e3929' }} />
            <div style={{ position: 'absolute', inset: 0, transform: `scale(${grow})`, transformOrigin: `${(0.2 + i * 0.3) * 100}% ${floor}px` }}>
              <LibraryActor {...WHO[w]} moves={moves} stageWidth={width} floorY={floor} height={h} seed={3 + i} sway={0} />
            </div>
          </React.Fragment>
        );
      })}
    </AbsoluteFill>
  );
};
const EXPRS = ['neutral', 'angry', 'worried', 'tired'];
const ExprRow: React.FC<{ who: string; front: boolean }> = ({ who, front }) => {
  const { width } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: '#e9e2d3' }}>
      {EXPRS.map((e, i) => (
        <React.Fragment key={e}>
          <LibraryActor {...WHO[who]} stageWidth={width} floorY={2300} height={2100} seed={5} sway={0} blink={false}
            moves={[{ at: 0, do: 'place', x: 0.125 + i * 0.25, face: 'right' }, ...(front ? [{ at: 0, do: 'face', dir: 'front' } as Move] : []),
              ...(e === 'neutral' ? [] : [{ at: 1, do: 'expression', expression: e } as Move])]} />
          <div style={{ position: 'absolute', left: width * (0.125 + i * 0.25) - 200, width: 400, top: 1020, textAlign: 'center', color: '#2a2420',
            font: '700 44px system-ui' }}>{e}</div>
        </React.Fragment>
      ))}
    </AbsoluteFill>
  );
};
const XKEYS = ['x01-commuter', 'x02-shopper', 'x03-retiree', 'x04-student', 'x05-courier', 'x06-office', 'x07-grandma', 'x08-kid', 'x09-runner', 'x10-worker'];
const Crowd: React.FC<{ channel: boolean }> = ({ channel }) => {
  const { width } = useVideoConfig();
  // the neutral shared library (the flag finds it; extrasLibrary() would prefer the registered channel-style one)
  const lib = channel ? XD_M.library : 'background-people';
  // a crowd of all ten (extrasCrowd: all different), two depths: a back row smaller and higher, a front row
  const spots = extrasCrowd(lib, XKEYS.length, 1).map((k, i) => ({ k, back: i % 2 === 1, x: 0.06 + i * 0.094, face: (i % 3 === 0 ? 'front' : i % 2 ? 'left' : 'right') as 'front' | 'left' | 'right' }));
  return (
    <AbsoluteFill style={{ background: channel ? 'linear-gradient(#E9E2D3, #d8cdb8)' : 'linear-gradient(#cfd8de, #aab6bd)' }}>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 760, bottom: 0, background: channel ? '#b9a98c' : '#8d979c' }} />
      {[...spots.filter((s) => s.back), ...spots.filter((s) => !s.back)].map((s) => {
        const floor = s.back ? 860 : 1020;
        const h = s.back ? 470 : 600;
        const moves: Move[] = [{ at: 0, do: 'place', x: s.x, face: s.face === 'left' ? 'left' : 'right' }, ...(s.face === 'front' ? [{ at: 0, do: 'face', dir: 'front' } as Move] : [])];
        return <LibraryActor key={s.k} {...extrasActor(lib, s.k, moves)} stageWidth={width} floorY={floor} height={h} />;
      })}
      <div style={{ position: 'absolute', left: 40, top: 30, color: '#1b2430', font: '700 34px system-ui' }}>{channel ? 'Extras in a channel style (Debtland: line 7, ink #1B2430, its palette)' : 'Extras (shared library, neutral style)'}</div>
    </AbsoluteFill>
  );
};
export const Root: React.FC = () => (
  <>
    <Composition id="Crowd-neutral" component={Crowd} durationInFrames={30} fps={FPS} width={1920} height={1080} defaultProps={{ channel: false }} />
    <Composition id="Crowd-channel" component={Crowd} durationInFrames={30} fps={FPS} width={1920} height={1080} defaultProps={{ channel: true }} />
    {['maya', 'rico'].flatMap((w) => [false, true].map((front) => (
      <Composition key={`e-${w}-${front}`} id={`Expr-${w}-${front ? 'front' : '3q'}`} component={ExprRow} durationInFrames={30} fps={FPS}
        width={1920} height={1080} defaultProps={{ who: w, front }} />
    )))}
    <Composition id="Walk-3q" component={Walk} durationInFrames={120} fps={FPS} width={1920} height={1080} defaultProps={{ front: false }} />
    <Composition id="Walk-front" component={Walk} durationInFrames={120} fps={FPS} width={1920} height={1080} defaultProps={{ front: true }} />
    {Object.keys(WHO).flatMap((w) => [false, true].map((front) => (
      <Composition key={`${w}-${front}`} id={`Phone-${w}-${front ? 'front' : '3q'}`} component={PhoneRow} durationInFrames={60} fps={FPS}
        width={1920} height={1080} defaultProps={{ who: w, front }} />
    )))}
  </>
);
