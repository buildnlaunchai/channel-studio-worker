// A 10 s DIT sample with Mira Hale, built on the Look: 2.5D Depth components (pipeline/motion depth.tsx). The SAME
// code renders OFF (today's flat look: every plane moves as one block, no light passes, the theme's finish) and ON
// (five planes at their parallax speeds, haze and blur on the far planes, key + rim light on Mira masked to her
// alpha, contact shadow, the one tilt, a rack focus, a foreground crossing per scene, grain, vignette, flicker).
import React from 'react';
import { AbsoluteFill, Sequence, useCurrentFrame, useVideoConfig } from 'remotion';
import {
  DepthFinish, DepthFloor, DepthLook, DepthPlane, DepthStage, ForegroundCross, LitFigure, MotionTheme, defineTheme,
  useLightFlicker, type SceneDepth, type SceneLights,
} from '@motion';
import { LibraryRig, getLibrary, lipSyncFor } from '../../../../../../kits/libraries/LibraryRig';
import { BackWall, City, Column, Cube, Desk, Dust, Floor, H, MidRoom, NearEdge, W, glowAt } from './sets';
import recipe from './recipe.json';
import timeline from './timeline.json';

export const FPS = 30;
export const DURATION = 300;
const theme = defineTheme({ name: 'dit', colors: { bg: '#0b1024', shadow: '#03040c', glow: '#ffcf8a', accent: '#b07cff' },
  texture: { grain: 0.2, paper: 'noise', paperOpacity: 0.06, vignette: 0.4 } });

type Clip = { id: string; start_s: number; mouth: Array<{ start: number; end: number; value: string }> };
const clips = (timeline as { clips: Clip[] }).clips;
const lips = (from: number) => clips.flatMap((c) => lipSyncFor({ mouth: c.mouth }, FPS, Math.round(c.start_s * FPS) - from));
const MIRA = { library: 'caparison-rigs', parts: { character: 'mira-hale', view: 'three-quarter' } };
const view = (() => { const fam = Object.values(getLibrary('caparison-rigs').families as Record<string, { view: number[]; ground?: number }>)[0]; return fam; })();
const miraBox = (height: number) => ({ w: (height * view.view[2]) / view.view[3], ground: ((view.ground ?? view.view[1] + view.view[3]) - view.view[1]) / view.view[3] * height });

const shots = (recipe as { shots: Array<{ id: string; start_s: number; end_s: number; depth: SceneDepth }> }).shots;
const frames = (s: { start_s: number; end_s: number }) => [Math.round(s.start_s * FPS), Math.round(s.end_s * FPS)] as const;

/** S1 — wide: the office at night, Mira behind the desk, the object glowing; truck right, push in, a column passes. */
const Wide: React.FC<{ from: number }> = ({ from }) => {
  const f = useCurrentFrame();
  const glow = glowAt(f + from);
  const lamp = useLightFlicker('lamp', 0.05);
  const h = 900, { w } = miraBox(h);
  const box = { x: 1060, y: 150, w, h };
  const lights: SceneLights = {
    key: { x: 300, y: 560, color: '#ffc27a', strength: lamp },
    bounce: { x: 900, y: 640, color: '#b07cff', strength: Math.min(1.3, glow) },
    rim: { x: 900, y: 600, color: '#c9a2ff', strength: Math.min(1, 0.55 + 0.45 * glow) },
    rim2: { x: 1900, y: 120, color: '#8fb4ff' },
    ambient: '#26305e',
  };
  const ex = f < 110 ? 'neutral' : 'suspicious';
  return (
    <DepthStage depth={shots[0].depth} haze="#2a3160" background="#05060c">
      <DepthPlane plane="far"><City f={f + from} id="w" /></DepthPlane>
      <DepthPlane plane="distant"><BackWall f={f + from} glow={glow} id="w" /></DepthPlane>
      <DepthPlane plane="middle"><MidRoom f={f} /></DepthPlane>
      <DepthPlane plane="subject">
        <LitFigure box={box} lights={lights} feet={null}>
          <LibraryRig {...MIRA} height={h} seed={7} lipSync={lips(from)} expression={ex} />
        </LitFigure>
        <Cube f={f + from} glow={glow} x={900} y={640} id="w" />
        <Dust f={f} />
      </DepthPlane>
      <DepthPlane plane="foreground" sharp><Desk f={f} glow={glow} id="w" lamp={lamp} /></DepthPlane>
      <DepthPlane plane="foreground"><NearEdge /></DepthPlane>
      <ForegroundCross width={260}><Column /></ForegroundCross>
      <AbsoluteFill style={{ background: `radial-gradient(circle at 47% 60%, rgba(170,110,255,${0.2 * glow}) 0%, rgba(120,70,255,0) 40%)`, mixBlendMode: 'screen' }} />
    </DepthStage>
  );
};

/** S2 — closer: Mira on her feet by the object; the rack focus from the papers to her, the one tilt, a lamp post of
 * the hallway passes late. */
const Close: React.FC<{ from: number }> = ({ from }) => {
  const f = useCurrentFrame();
  const glow = glowAt(f + from);
  const lamp = useLightFlicker('lamp', 0.05);
  const horizon = 0.66;
  const h = 860, { w, ground } = miraBox(h);
  const feetY = 0.93 * H;
  const box = { x: 1010, y: feetY - ground, w, h };
  const lights: SceneLights = {
    key: { x: 600, y: 520, color: '#c79bff', strength: Math.min(1.25, 0.6 + 0.5 * glow) },
    bounce: { x: 1900, y: 640, color: '#ffc27a', strength: lamp * 0.8 },
    rim: { x: 1750, y: 160, color: '#9fc0ff' },
    rim2: { x: 560, y: 560, color: '#d6b3ff' },
    ambient: '#232a56',
  };
  const ex = f < 40 ? 'shocked' : 'determined';
  return (
    <DepthStage depth={shots[1].depth} haze="#2a3160" background="#05060c" floor={{ horizon, feet: 0.93 }}>
      <DepthPlane plane="far"><City f={f + from} id="c" /></DepthPlane>
      <DepthPlane plane="distant"><BackWall f={f + from} glow={glow} id="c" win={[120, 120, 820, 520]} /></DepthPlane>
      <DepthFloor><Floor id="c" glow={glow} horizon={horizon} /></DepthFloor>
      <DepthPlane plane="subject">
        <Cube f={f + from} glow={glow} x={600} y={540} s={1.25} id="c" />
        <LitFigure box={box} lights={lights} feet={{ x: box.x + w * 0.5, y: feetY }}>
          <LibraryRig {...MIRA} height={h} seed={7} lipSync={lips(from)} expression={ex} action={f > 70 ? 'point' : undefined} actionFrame={f - 70} />
        </LitFigure>
        <Dust f={f + 40} />
      </DepthPlane>
      <DepthPlane plane="foreground">
        <div style={{ position: 'absolute', left: -60, top: 860, width: 640, height: 300, transform: 'rotate(-6deg)', background: 'linear-gradient(180deg,#d6c49a,#a89064)', borderRadius: 6, boxShadow: '0 -8px 30px rgba(0,0,0,0.5)' }}>
          <div style={{ position: 'absolute', left: 40, top: 30, width: 300, height: 14, background: '#3a2a22', opacity: 0.6 }} />
          <div style={{ position: 'absolute', left: 40, top: 60, width: 420, height: 10, background: '#3a2a22', opacity: 0.4 }} />
          <div style={{ position: 'absolute', left: 420, top: 20, width: 120, height: 40, background: '#a3281e', opacity: 0.85 }} />
        </div>
        <div style={{ position: 'absolute', left: 1660, top: -120, width: 420, height: 300, borderRadius: '50%', background: 'radial-gradient(circle, #1f5a3e 0%, #0d1a12 70%)' }} />
      </DepthPlane>
      <ForegroundCross width={200}><Column /></ForegroundCross>
      <AbsoluteFill style={{ background: `radial-gradient(circle at 32% 52%, rgba(170,110,255,${0.22 * glow}) 0%, rgba(120,70,255,0) 38%)`, mixBlendMode: 'screen' }} />
    </DepthStage>
  );
};

export const DitSample: React.FC<{ on: boolean }> = ({ on }) => {
  const [a0, a1] = frames(shots[0]);
  const [b0, b1] = frames(shots[1]);
  return (
    <MotionTheme theme={theme}>
      <DepthLook on={on}>
        <AbsoluteFill style={{ background: '#05060c' }}>
          <Sequence from={a0} durationInFrames={a1 - a0}><Wide from={a0} /></Sequence>
          <Sequence from={b0} durationInFrames={b1 - b0}><Close from={b0} /></Sequence>
          <DepthFinish />
        </AbsoluteFill>
      </DepthLook>
    </MotionTheme>
  );
};

export const DitOff: React.FC = () => <DitSample on={false} />;
export const DitOn: React.FC = () => <DitSample on />;
export const SIZE = { W, H };
