import React from 'react';
import { Composition } from 'remotion';
import { DURATION, DitOff, DitOn, FPS } from './dit/DitSample';
import { Label } from './Label';
import { RicoSample } from './rico/RicoSample';
import { RicoFlatOn, RicoOn } from './rico/RicoDepth';
export const Root: React.FC = () => (
  <>
    <Composition id="DitOff" component={DitOff} durationInFrames={DURATION} fps={FPS} width={1920} height={1080} />
    <Composition id="DitOn" component={DitOn} durationInFrames={DURATION} fps={FPS} width={1920} height={1080} />
    <Composition id="RicoSample" component={RicoSample} durationInFrames={DURATION} fps={FPS} width={1920} height={1080} />
    <Composition id="RicoOn" component={RicoOn} durationInFrames={DURATION} fps={FPS} width={1920} height={1080} />
    <Composition id="RicoFlatOn" component={RicoFlatOn} durationInFrames={DURATION} fps={FPS} width={1920} height={1080} />
    <Composition id="Label" component={Label} durationInFrames={1} fps={FPS} width={1920} height={1080} defaultProps={{ text: '' }} />
  </>
);
