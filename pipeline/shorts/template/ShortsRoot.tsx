// The Short composition: 1080 × 1920, 30 fps. The scene, the crop track, the
// words and the length come from ShortScene.tsx, which a production run writes
// for its Short (from the main video's sets, characters and look). The file in
// git is only a placeholder so the project always builds; runs never commit
// their ShortScene.tsx.
//
// Captions and the finish come from pipeline/motion ('@motion') with the kit's
// own theme (src/motion-theme.ts): word-by-word captions on a soft plate, the
// spoken word highlighted, inside YouTube's safe area; the kit's texture,
// grain and vignette on top.
import React from 'react';
import { AbsoluteFill, Composition } from 'remotion';
import { Finish, MotionTheme, ShortsCaptions } from '@motion';
import { theme } from '../motion-theme';
import { SHORT, VerticalReframe } from './Vertical';
import { DURATION, Overlay, Scene, TRACK, WORDS } from './ShortScene';

const Short: React.FC = () => (
    <MotionTheme theme={theme}>
        <AbsoluteFill style={{ backgroundColor: '#000' }}>
            <VerticalReframe track={TRACK}><Scene /></VerticalReframe>
            <Overlay />
            <ShortsCaptions words={WORDS} />
            <Finish />
        </AbsoluteFill>
    </MotionTheme>
);

export const ShortsRoot: React.FC = () => (
    <Composition id="Short" component={Short} width={SHORT.width} height={SHORT.height} fps={SHORT.fps}
        durationInFrames={Math.min(DURATION, SHORT.maxSeconds * SHORT.fps)} />
);
