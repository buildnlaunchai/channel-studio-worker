// Entry for the "other channels are untouched" comparison: only the Rico sample, which main can bundle too.
import React from 'react';
import { Composition, registerRoot } from 'remotion';
import { RicoSample } from './rico/RicoSample';
const RicoRoot: React.FC = () => <Composition id="RicoSample" component={RicoSample} durationInFrames={300} fps={30} width={1920} height={1080} />;
registerRoot(RicoRoot);
