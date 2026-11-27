import React from 'react';
import { Composition } from 'remotion';
import { Label } from './Label';
import { Strip } from './Strip';
import { DURATION, FPS, Walk, type WalkProps } from './Walk';

const W = (p: WalkProps) => p;
export const CLIPS: Record<string, WalkProps> = {
  RicoWalk: W({ who: 'rico', gait: 'walk', depth: false }),
  MiraWalk: W({ who: 'mira', gait: 'walk', depth: false }),
  GusWalk: W({ who: 'gus', gait: 'walk', depth: false }),
  RicoWalkDepth: W({ who: 'rico', gait: 'walk', depth: true, label: 'Walk · Look: 2.5D Depth ON' }),
  RicoRun: W({ who: 'rico', gait: 'run', depth: false }),
  MiraRun: W({ who: 'mira', gait: 'run', depth: false }),
  // the same character, three weights and energies (rig.motion / a cast member's motion)
  MiraHeavy: W({ who: 'mira', gait: 'walk', depth: false, style: { weight: 0.85, energy: 0.2 }, label: 'Walk · weight 0.85, energy 0.2 (heavy, slow)' }),
  MiraBouncy: W({ who: 'mira', gait: 'walk', depth: false, style: { weight: 0.3, energy: 0.85 }, label: 'Walk · weight 0.3, energy 0.85 (bouncy)' }),
};
export const Root: React.FC = () => (
  <>
    {Object.entries(CLIPS).map(([id, p]) => (
      <Composition key={id} id={id} component={Walk} durationInFrames={DURATION} fps={FPS} width={1920} height={1080} defaultProps={p} />
    ))}
    {Object.entries(CLIPS).map(([id, p]) => (
      <Composition key={`s${id}`} id={`Strip${id}`} component={Strip} durationInFrames={DURATION} fps={FPS} width={1920} height={1080} defaultProps={p} />
    ))}
    <Composition id="Label" component={Label} durationInFrames={1} fps={FPS} width={1920} height={1080} defaultProps={{ text: '' }} />
  </>
);
