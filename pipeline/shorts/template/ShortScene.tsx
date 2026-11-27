// Placeholder — a production run replaces this file for its Short and never
// commits it. Export the same five names:
//   Scene     the 16:9 (1920 × 1080) scene timeline, built from the main
//             video's sets, characters and look
//   TRACK     crop keys following the speaker and the action (VerticalReframe)
//   WORDS     every spoken word with start/end seconds (from the VO cue sheet)
//   Overlay   titles, numbers and on-screen text re-laid for 9:16 (SafeBox)
//   DURATION  frames at 30 fps, under 60 s
import React from 'react';
import { AbsoluteFill } from 'remotion';
import { CropKey, SafeBox, Word } from './Vertical';

export const DURATION = 90;

export const Scene: React.FC = () => (
    <AbsoluteFill style={{ background: 'linear-gradient(90deg, #1F2937, #F59E0B)' }}>
        <div style={{ position: 'absolute', left: 860, top: 420, width: 200, height: 240, borderRadius: 100, background: '#FDE68A' }} />
    </AbsoluteFill>
);

export const TRACK: CropKey[] = [{ frame: 0, x: 600 }, { frame: 89, x: 1300, zoom: 1.1 }];

export const WORDS: Word[] = [
    { text: 'Placeholder', start: 0.2, end: 0.9 },
    { text: 'Short', start: 0.9, end: 1.5 },
];

export const Overlay: React.FC = () => (
    <SafeBox at="top"><div style={{ fontFamily: 'Inter', fontWeight: 900, fontSize: 72, color: '#fff' }}>TITLE</div></SafeBox>
);
