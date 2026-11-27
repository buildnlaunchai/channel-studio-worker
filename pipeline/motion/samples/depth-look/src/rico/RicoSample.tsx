// A 10 s sample on another channel (Rico on the Extra Cheese pizzeria street), built the way samples are built
// today: <LocationScene> (the channel's four-plate background, drifting camera), <LibraryActor> (Rico enters, turns
// to the camera, waves, talks), a lower third and the theme's finish. It imports nothing of Look: 2.5D Depth, so
// main and feat/depth-look must render it to the same pixels (rico-index.ts is the entry for that comparison).
import React from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { Finish, LowerThird, MotionTheme, defineTheme } from '@motion';
import { LocationScene, driftCamera, groundAt, type Location } from '../../../../../../kits/libraries/LocationScene';
import { LibraryActor, lipSyncFor, registerBuilt, type RigManifest } from '../../../../../../kits/libraries/LibraryRig';
import manifest from '../../public/built/built-rico-f4b5e7/parts.json';
import location from '../../public/locations/pizzeria_street/location.json';
import timeline from '../dit/timeline.json';

export const RICO_ID = 'built-rico-f4b5e7';
registerBuilt(RICO_ID, manifest as unknown as RigManifest, `built/${RICO_ID}`);
export const RICO_LOC = location as unknown as Location;
export const ricoTheme = defineTheme({ name: 'extra-cheese', colors: { bg: '#1b1a44', accent: '#ff5fb0', highlight: '#ffcf73', glow: '#ffcf73', shadow: '#07061a' },
  fonts: { title: 'Helvetica, Arial, sans-serif', label: 'Helvetica, Arial, sans-serif' } });

type Clip = { start_s: number; mouth: Array<{ start: number; end: number; value: string }> };
export const ricoLips = () => lipSyncFor({ mouth: (timeline as { clips: Clip[] }).clips[0].mouth }, 30, 60);
export const RICO_MOVES = [{ at: 0, do: 'enter', from: 'right', x: 0.62 }, { at: 95, do: 'face', dir: 'front' }, { at: 120, do: 'action', action: 'wave', frames: 70 }];

export const RicoSample: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const cam = driftCamera(frame, fps, 10, -0.5, 0.5, 0.2);
  const g = groundAt(RICO_LOC, 0.4, height);
  return (
    <MotionTheme theme={ricoTheme}>
      <AbsoluteFill style={{ background: '#000' }}>
        <LocationScene location={RICO_LOC} base="locations/pizzeria_street" camera={cam}>
          <LibraryActor library={RICO_ID} parts={(manifest as { defaults: Record<string, string> }).defaults} moves={RICO_MOVES as never} stageWidth={width} floorY={g.y} height={g.person} seed={11} lipSync={ricoLips()} />
        </LocationScene>
        <LowerThird name="Rico" role="Extra Cheese · night shift" at={40} out={250} />
        <Finish />
      </AbsoluteFill>
    </MotionTheme>
  );
};
