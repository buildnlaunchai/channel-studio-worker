import React from 'react';
import { AbsoluteFill, Composition, interpolate, useCurrentFrame } from 'remotion';
import { C, FONT } from './theme';

// A neutral check that the kit builds; each Quick Start video adds its own compositions in its work copy.
const Check: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: C.bg, alignItems: 'center', justifyContent: 'center' }}>
      <div style={{ fontFamily: FONT.title, fontSize: 96, color: C.ink, opacity: interpolate(f, [0, 20], [0, 1], { extrapolateRight: 'clamp' }) }}>Quick Start</div>
    </AbsoluteFill>
  );
};
export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="Sample" component={Check} durationInFrames={90} fps={30} width={1920} height={1080} />
  </>
);
