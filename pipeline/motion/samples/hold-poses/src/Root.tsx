// The hold proof (hub batch 3, phase 3): Gus carries a box across (both hands on the box, no arm swing, the box in
// front of the arms and moving with the hands, the natural walk and its planted feet untouched), Mira takes the
// pocket watch out of the envelope and sets it on the table herself, Mira on the phone (dialling, then at her ear).
// render.sh renders stills (no video) into out/hold-poses/.
import React from 'react';
import { AbsoluteFill, Composition, useVideoConfig } from 'remotion';
import { LibraryActor, registerBuilt, type HeldProp, type Move, type RigManifest } from '../../../../../kits/libraries/LibraryRig';
import gus from '../public/built/built-gus-69abeb/parts.json';
import { Box, Envelope, Phone, PocketWatch, Table } from './Props';
import { LayoutProof } from './LayoutProof';

registerBuilt('built-gus-69abeb', gus as unknown as RigManifest, 'built/built-gus-69abeb');
export const FPS = 30;
const PROPS: Record<string, HeldProp> = {
  box: { node: <Box />, size: [0.3, 0.2] },
  pocket_watch: { node: <PocketWatch />, size: [0.05, 0.065] },
  envelope: { node: <Envelope />, size: [0.13, 0.085] },
  phone: { node: <Phone />, size: [0.035, 0.07] },
};
const FLOOR = 940;
const H = 720;
const MIRA = { library: 'caparison-rigs', parts: { character: 'mira-hale', view: 'three-quarter' } };
const GUS = { library: 'built-gus-69abeb', parts: (gus as { defaults: Record<string, string> }).defaults };

type Scene = 'carry' | 'watch' | 'phone' | 'carryFront';
const MOVES: Record<Scene, Move[]> = {
  carry: [{ at: 0, do: 'place', x: 0.15, face: 'right' }, { at: 0, do: 'hold', hold: 'carry', prop: 'box' }, { at: 10, do: 'walk_to', x: 0.85 }],
  carryFront: [{ at: 0, do: 'place', x: 0.5 }, { at: 0, do: 'face', dir: 'front' }, { at: 6, do: 'hold', hold: 'carry', prop: 'box' }],
  watch: [{ at: 0, do: 'place', x: 0.3, face: 'right' }, { at: 6, do: 'hold', hold: 'hold', prop: 'envelope', hand: 'left' },
    { at: 24, do: 'hold', hold: 'take_out', prop: 'pocket_watch', hand: 'right', from: 'other_hand', other: 'envelope' },
    { at: 80, do: 'walk_to', x: 0.425 }, { at: 80, do: 'hold', hold: 'put_down', prop: 'pocket_watch', hand: 'right', surface: 0.5, x: 0.455 }],
  phone: [{ at: 0, do: 'place', x: 0.5 }, { at: 0, do: 'face', dir: 'front' }, { at: 6, do: 'hold', hold: 'phone_dial', prop: 'phone', hand: 'right' },
    { at: 60, do: 'hold', hold: 'phone_ear', prop: 'phone', hand: 'right' }],
};
const Hold: React.FC<{ scene: Scene }> = ({ scene }) => {
  const { width } = useVideoConfig();
  const who = scene.startsWith('carry') ? GUS : MIRA;
  return (
    <AbsoluteFill style={{ background: 'linear-gradient(#26343a, #172126)' }}>
      <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR, bottom: 0, background: '#3e3929' }} />
      {scene === 'watch' && <div style={{ position: 'absolute', left: width * 0.44, top: FLOOR - H * 0.5 }}><Table w={360} h={Math.round(H * 0.5)} /></div>}
      <LibraryActor {...who} moves={MOVES[scene]} stageWidth={width} floorY={FLOOR} height={H} seed={5} heldProps={PROPS} />
    </AbsoluteFill>
  );
};
export const Root: React.FC = () => (
  <>
    {(['carry', 'carryFront', 'watch', 'phone'] as Scene[]).map((s) => (
      <Composition key={s} id={`Hold-${s}`} component={Hold} durationInFrames={220} fps={FPS} width={1920} height={1080} defaultProps={{ scene: s }} />
    ))}
    <Composition id="LayoutProof" component={LayoutProof} durationInFrames={150} fps={FPS} width={1920} height={1080} />
  </>
);
