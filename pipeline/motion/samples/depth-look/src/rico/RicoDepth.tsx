// Rico with Look: 2.5D Depth ON, on the channel's own background: the four plates on their planes (sky far, middle
// distant, ground as the sheared floor, the hydrant foreground) — and the same street from ONE flat picture, split
// into planes by tools/depth_planes.py (the fallback for a channel with only flat backgrounds).
import React from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { DepthFinish, DepthLook, LitFigure, LowerThird, MotionTheme, DepthStage, lightsFromLocation, type SceneDepth } from '@motion';
import { DepthLocation, locationStage } from '../../../../../../kits/libraries/DepthLocation';
import { groundAt, type Location } from '../../../../../../kits/libraries/LocationScene';
import { LibraryActor, actorAt, getLibrary, planMoves, type Move } from '../../../../../../kits/libraries/LibraryRig';
import { RICO_ID, RICO_LOC, RICO_MOVES, ricoLips, ricoTheme } from './RicoSample';
import manifest from '../../public/built/built-rico-f4b5e7/parts.json';
import flat from '../../public/locations/pizzeria_flat/location.json';

const DEPTH: SceneDepth = { planes: ['far', 'distant', 'middle', 'subject', 'foreground'], camera: { push: 0.03, truck: 100 }, focus: { x: 0.55, y: 0.6 } };

const Street: React.FC<{ loc: Location; base: string }> = ({ loc, base }) => {
  const { width, height } = useVideoConfig();
  const st = locationStage(loc);
  const d = (st.floor.feet - loc.floor.back) / (loc.floor.front - loc.floor.back);
  const g = groundAt(loc, d, height);
  const frame = useCurrentFrame();
  const parts = (manifest as { defaults: Record<string, string> }).defaults;
  // where Rico is this frame (rig-core's own move plan): the light and his contact shadow follow him
  const plan = planMoves(RICO_MOVES as Move[], { manifest: getLibrary(RICO_ID), parts, fps: 30, stageWidth: width, height: g.person });
  const x = Math.min(width * 1.2, actorAt(plan, frame, g.person).x);
  const lights = lightsFromLocation(loc, width, height, x / width);
  const w = g.person * 0.42;
  return (
    <DepthStage depth={DEPTH} floor={st.floor} haze={st.haze}>
      <DepthLocation location={loc} base={base}>
        <LitFigure box={{ x: 0, y: 0, w: width, h: height }} figure={{ x: x - w / 2, y: g.y - g.person, w, h: g.person }} lights={lights}
          feet={{ x, y: g.y }}>
          <LibraryActor library={RICO_ID} parts={parts} moves={RICO_MOVES as never}
            stageWidth={width} floorY={g.y} height={g.person} seed={11} lipSync={ricoLips()} />
        </LitFigure>
      </DepthLocation>
    </DepthStage>
  );
};

const Frame: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <MotionTheme theme={ricoTheme}>
    <DepthLook on>
      <AbsoluteFill style={{ background: '#000' }}>
        {children}
        <LowerThird name="Rico" role="Extra Cheese · night shift" at={40} out={250} />
        <DepthFinish />
      </AbsoluteFill>
    </DepthLook>
  </MotionTheme>
);

export const RicoOn: React.FC = () => <Frame><Street loc={RICO_LOC} base="locations/pizzeria_street" /></Frame>;
export const RicoFlatOn: React.FC = () => <Frame><Street loc={flat as unknown as Location} base="locations/pizzeria_flat" /></Frame>;
