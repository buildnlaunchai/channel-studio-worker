// Look figures (look-figure.ts): every figure of seeds/figures.json (a made-up
// Guide cast, seeds/figures-guide.json, through tools/look_figures.py) in every
// pose, talking from made-up speech, then walking in, waving and walking off.
// Render: cd kits/libraries/preview && npx remotion render src/index.ts FiguresPreview ../../../out/figures-preview.mp4
//         npx remotion still src/index.ts FiguresSheet ../../../out/figures-sheet.png
import React from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { FIGURE_VIEW, FigureActor, FigureRig, figureHead, figurePoses, speechFromWords, type FigureSpec } from '../../LibraryRig';
import { castFigure, figureActor, type Cast } from '../../cast';
import data from '../../seeds/figures.json';

const cast: Cast = { characters: [], figures: (data as { figures: FigureSpec[] }).figures };
export const FIGURES_FRAMES = 360;

const label: React.CSSProperties = { fontFamily: 'Helvetica, Arial, sans-serif', fontSize: 26, color: '#26344F', textAlign: 'center', marginTop: 6 };

/** Every figure, every pose, still (frame 0): a contact sheet. */
export const FiguresSheet: React.FC = () => {
    const figs = cast.figures || [];
    return (
        <AbsoluteFill style={{ background: '#F4EFE4', padding: 30, display: 'flex', flexDirection: 'column', gap: 14 }}>
            {figs.map((f) => (
                <div key={f.key} style={{ display: 'flex', alignItems: 'flex-end', gap: 10 }}>
                    <div style={{ ...label, width: 170, textAlign: 'right', fontSize: 24 }}>{f.name}<br /><span style={{ fontSize: 16 }}>{f.age}, {f.gender}</span></div>
                    {figurePoses(f).map((p) => (
                        <div key={p} style={{ width: 190, display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                            <FigureRig {...castFigure(cast, f.key, p)} height={300} blink={false} sway={0} />
                            <div style={{ ...label, fontSize: 15, marginTop: 0 }}>{p}</div>
                        </div>
                    ))}
                </div>
            ))}
        </AbsoluteFill>
    );
};

/** All figures in a row: they change pose, talk in turn, then one walks in, waves and walks off. */
export const FiguresPreview: React.FC = () => {
    const frame = useCurrentFrame();
    const { fps, width } = useVideoConfig();
    const figs = cast.figures || [];
    const slot = width / (figs.length + 1);
    return (
        <AbsoluteFill style={{ background: '#F4EFE4' }}>
            {figs.map((f, i) => {
                const poses = figurePoses(f);
                const timeline = poses.map((p, k) => ({ from: k * 40 + i * 5, parts: { body: p } }));
                const words = Array.from({ length: 8 }, (_, k) => ({ start: i * 1.2 + k * 0.28, end: i * 1.2 + k * 0.28 + 0.22 }));
                return (
                    <div key={f.key} style={{ position: 'absolute', left: slot * (i + 1) - 120, top: 140, width: 240, display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                        <FigureRig {...castFigure(cast, f.key, timeline)} height={520} speech={speechFromWords(words, fps)} />
                        <div style={label}>{f.name}</div>
                    </div>
                );
            })}
            {frame >= 240 && figs[0] ? (
                <FigureActor {...figureActor(cast, figs[0].key, [
                    { at: 240, do: 'enter', from: 'left', x: 0.5 }, { at: 240, do: 'action', action: 'wave', frames: 30 }, { at: 240, do: 'exit', to: 'right' },
                ])} stageWidth={width} floorY={1040} height={300} startX={0.5} style={{ marginTop: 0 }} />
            ) : null}
        </AbsoluteFill>
    );
};

/** The faces up close: calm, blink, each talking mouth, and the expressions. */
export const FiguresFaces: React.FC = () => {
    const figs = cast.figures || [];
    const faces = ['calm', 'eyes_closed', 'say_a', 'say_e', 'say_o', 'happy', 'serious', 'worried', 'surprised'];
    return (
        <AbsoluteFill style={{ background: '#F4EFE4', padding: 20, display: 'flex', flexDirection: 'column', gap: 6 }}>
            {figs.map((f) => (
                <div key={f.key} style={{ display: 'flex', gap: 6 }}>
                    {faces.map((fc) => {
                        const p = castFigure(cast, f.key);
                        const head = figureHead(f);
                        const H = 75 / head.r / 1.7;            // the head fills most of the box
                        const W = (H * FIGURE_VIEW[2]) / FIGURE_VIEW[3];
                        return (
                            <div key={fc} style={{ width: 150, height: 150, overflow: 'hidden', position: 'relative', background: '#EDE6D6' }}>
                                <div style={{ position: 'absolute', left: 75 - head.x * W, top: 75 - head.y * H }}>
                                    <FigureRig {...p} parts={{ ...p.parts, face: fc }} height={H} blink={false} sway={0} />
                                </div>
                            </div>
                        );
                    })}
                </div>
            ))}
        </AbsoluteFill>
    );
};
