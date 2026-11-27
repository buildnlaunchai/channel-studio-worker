// The natural walk proof (batch 2): a rig character walks (or runs) across the Extra Cheese pizzeria street, stops
// and turns to the camera. The SAME code renders on main (the stored walk cycle: before) and on feat/batch-2
// (rig-core's natural walk: after), so render.sh puts the two side by side. `depth` puts the street on the Look:
// 2.5D Depth stage (camera push and truck, planes, light on the figure): the feet must stay planted there too.
import React from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { DepthFinish, DepthLook, DepthStage, Finish, LitFigure, LowerThird, MotionTheme, defineTheme, lightsFromLocation, type SceneDepth } from '@motion';
import { DepthLocation, locationStage } from '../../../../../kits/libraries/DepthLocation';
import { LocationScene, driftCamera, groundAt, type Location } from '../../../../../kits/libraries/LocationScene';
import { LibraryActor, actorAt, getLibrary, planMoves, registerBuilt, type Move, type RigManifest } from '../../../../../kits/libraries/LibraryRig';
import rico from '../public/built/built-rico-f4b5e7/parts.json';
import gus from '../public/built/built-gus-69abeb/parts.json';
import location from '../public/locations/pizzeria_street/location.json';

registerBuilt('built-rico-f4b5e7', rico as unknown as RigManifest, 'built/built-rico-f4b5e7');
registerBuilt('built-gus-69abeb', gus as unknown as RigManifest, 'built/built-gus-69abeb');
const LOC = location as unknown as Location;

export type Who = 'rico' | 'mira' | 'gus';
/** Each character's weight and energy (a person sets these per character; Rico is a bouncy delivery kid). */
export const CAST: Record<Who, { library: string; parts: Record<string, string>; name: string; role: string; style: { weight?: number; energy?: number } }> = {
  rico: { library: 'built-rico-f4b5e7', parts: (rico as { defaults: Record<string, string> }).defaults, name: 'Rico', role: 'delivery kid, bouncy', style: { weight: 0.3, energy: 0.85 } },
  mira: { library: 'caparison-rigs', parts: { character: 'mira-hale', view: 'three-quarter' }, name: 'Mira Hale', role: 'DIT lead', style: {} },
  gus: { library: 'built-gus-69abeb', parts: (gus as { defaults: Record<string, string> }).defaults, name: 'Gus', role: 'a built Freestyle character', style: { weight: 0.6, energy: 0.45 } },
};
export const FPS = 30;
export const DURATION = 240;
const theme = defineTheme({ name: 'extra-cheese', colors: { bg: '#1b1a44', accent: '#ff5fb0', highlight: '#ffcf73', glow: '#ffcf73', shadow: '#07061a' },
  fonts: { title: 'Helvetica, Arial, sans-serif', label: 'Helvetica, Arial, sans-serif' } });

export type WalkProps = { who: Who; gait: 'walk' | 'run'; depth: boolean; style?: { weight?: number; energy?: number } | null; label?: string };
const movesOf = (gait: 'walk' | 'run'): Move[] => [
  { at: 0, do: 'place', x: 0.1, face: 'right' },
  { at: 12, do: gait === 'run' ? 'run_to' : 'walk_to', x: gait === 'run' ? 0.9 : 0.84 },
  { at: 12, do: 'face', dir: 'front' },
];

const Actor: React.FC<WalkProps & { floorY: number; height: number }> = ({ who, gait, style, floorY, height }) => {
  const { width } = useVideoConfig();
  const c = CAST[who];
  return <LibraryActor library={c.library} parts={c.parts} moves={movesOf(gait)} stageWidth={width} floorY={floorY} height={height} seed={5}
    gaitStyle={style === null ? undefined : style ?? c.style} />;
};

const DEPTH: SceneDepth = { planes: ['far', 'distant', 'middle', 'subject', 'foreground'], camera: { push: 0.035, truck: 120 }, focus: { x: 0.5, y: 0.62 } };

export const Walk: React.FC<WalkProps> = (props) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const c = CAST[props.who];
  const lower = <LowerThird name={c.name} role={props.label || `${props.gait === 'run' ? 'Run' : 'Walk'} · ${c.role}`} at={10} out={DURATION - 10} />;
  if (!props.depth) {
    const g = groundAt(LOC, 0.45, height);
    return (
      <MotionTheme theme={theme}>
        <AbsoluteFill style={{ background: '#000' }}>
          <LocationScene location={LOC} base="locations/pizzeria_street" camera={driftCamera(frame, FPS, DURATION / FPS, -0.3, 0.3, 0.1)}>
            <Actor {...props} floorY={g.y} height={g.person * 1.25} />
          </LocationScene>
          {lower}
          <Finish />
        </AbsoluteFill>
      </MotionTheme>
    );
  }
  const st = locationStage(LOC);
  const d = (st.floor.feet - LOC.floor.back) / (LOC.floor.front - LOC.floor.back);
  const g = groundAt(LOC, d, height);
  const h = g.person * 1.25;
  // where the character is this frame (rig-core's own move plan): the light and the contact shadow follow
  const plan = planMoves(movesOf(props.gait), { manifest: getLibrary(c.library), parts: c.parts, fps: FPS, stageWidth: width, height: h,
    gaitStyle: props.style === null ? undefined : props.style ?? c.style } as never);
  const x = actorAt(plan, frame, h).x;
  const w = h * 0.42;
  return (
    <MotionTheme theme={theme}>
      <DepthLook on>
        <AbsoluteFill style={{ background: '#000' }}>
          <DepthStage depth={DEPTH} floor={st.floor} haze={st.haze}>
            <DepthLocation location={LOC} base="locations/pizzeria_street">
              <LitFigure box={{ x: 0, y: 0, w: width, h: height }} figure={{ x: x - w / 2, y: g.y - h, w, h }} lights={lightsFromLocation(LOC, width, height, x / width)}
                feet={{ x, y: g.y }}>
                <Actor {...props} floorY={g.y} height={h} />
              </LitFigure>
            </DepthLocation>
          </DepthStage>
          {lower}
          <DepthFinish />
        </AbsoluteFill>
      </DepthLook>
    </MotionTheme>
  );
};
