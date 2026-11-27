// A plain check composition: a big figure on a floor with tick marks (planted feet must not move against them).
import React from 'react';
import { AbsoluteFill, useVideoConfig } from 'remotion';
import { LibraryActor, type Move } from '../../../../../kits/libraries/LibraryRig';
import { CAST, type WalkProps } from './Walk';

export const Strip: React.FC<WalkProps> = ({ who, gait, style }) => {
  const { width } = useVideoConfig();
  const c = CAST[who];
  const floor = 980;
  const moves: Move[] = [{ at: 0, do: 'place', x: 0.12, face: 'right' }, { at: 10, do: gait === 'run' ? 'run_to' : 'walk_to', x: 0.88 }];
  return (
    <AbsoluteFill style={{ background: '#f3efe6' }}>
      <div style={{ position: 'absolute', left: 0, right: 0, top: floor, height: 3, background: '#333' }} />
      {Array.from({ length: 40 }, (_, i) => <div key={i} style={{ position: 'absolute', left: i * 50, top: floor, width: 2, height: 30, background: '#999' }} />)}
      <LibraryActor library={c.library} parts={c.parts} moves={moves} stageWidth={width} floorY={floor} height={820} seed={5}
        gaitStyle={style === null ? undefined : style ?? c.style} />
    </AbsoluteFill>
  );
};
