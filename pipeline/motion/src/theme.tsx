// The kit's look, as data the motion components read: fonts, palette,
// texture and motion defaults. Each kit exports one theme from
// `src/motion-theme.ts` (built with `defineTheme`) and wraps its compositions
// in <MotionTheme theme={...}>. Components never hard-code a font or a color.
import React, { createContext, useContext } from 'react';
import type { SpringName } from './ease';

export type Theme = {
    name: string;
    fonts: {
        /** Big titles and sound words. */
        title: string;
        /** Labels, cards, lower thirds. */
        label: string;
        /** Body text, quotes. */
        body: string;
        /** Shorts captions. */
        caption: string;
        /** Typewriter / documents. */
        mono: string;
        titleWeight: number;
        labelWeight: number;
        captionWeight: number;
    };
    colors: {
        /** Main background (night, paper, water…). */
        bg: string;
        /** Dark ink: text on light cards, outlines. */
        ink: string;
        /** Light card / paper color. */
        paper: string;
        /** Text on the background. */
        text: string;
        /** The one hero color (one element per frame). */
        accent: string;
        /** Marker sweeps, caption highlight, key words. */
        highlight: string;
        /** Secondary text. */
        muted: string;
        /** Light sources and glows. */
        glow: string;
        /** Shadows and vignette. */
        shadow: string;
    };
    text: {
        /** Titles in capitals? */
        upper: boolean;
        /** Hard drop shadow under title letters ('' = none). */
        titleShadow: string;
        /** Letter spacing for labels, in em. */
        tracking: number;
        /** Card corner radius in px. */
        radius: number;
    };
    texture: {
        /** Moving film grain strength 0–1 (0 = none). */
        grain: number;
        grainBlend: React.CSSProperties['mixBlendMode'];
        /** Still texture over the frame: 'noise' (a fine paper tooth, procedural),
         *  a URL / staticFile path to the kit's own texture image, or '' (none). */
        paper: string;
        paperOpacity: number;
        /** Vignette strength 0–1. */
        vignette: number;
    };
    motion: {
        /** Default entrance / exit length in frames (never < 6). */
        enter: number;
        exit: number;
        /** Frames between items of a group. */
        stagger: number;
        spring: SpringName;
    };
};

export const defaultTheme: Theme = {
    name: 'default',
    fonts: {
        title: "'Inter', sans-serif",
        label: "'Inter', sans-serif",
        body: "'Inter', sans-serif",
        caption: "'Inter', sans-serif",
        mono: "'Courier New', monospace",
        titleWeight: 800,
        labelWeight: 700,
        captionWeight: 900,
    },
    colors: {
        bg: '#111827', ink: '#111111', paper: '#FFFFFF', text: '#FFFFFF', accent: '#E2474B',
        highlight: '#FFD84D', muted: '#9CA3AF', glow: '#FFE3A3', shadow: '#05081A',
    },
    text: { upper: true, titleShadow: '', tracking: 0.02, radius: 16 },
    // Every look gets a little tooth and a soft vignette by default, so flat
    // vector does not read as a flat slide. A kit can turn them down, not off
    // without a reason in its GUIDE.md.
    texture: { grain: 0.25, grainBlend: 'overlay', paper: 'noise', paperOpacity: 0.1, vignette: 0.35 },
    motion: { enter: 14, exit: 10, stagger: 4, spring: 'smooth' },
};

type DeepPartial<T> = { [K in keyof T]?: T[K] extends object ? Partial<T[K]> : T[K] };

/** A kit's theme: the default with the kit's own fonts, colors and textures. */
export const defineTheme = (t: DeepPartial<Theme> & { name: string }): Theme => ({
    name: t.name,
    fonts: { ...defaultTheme.fonts, ...t.fonts },
    colors: { ...defaultTheme.colors, ...t.colors },
    text: { ...defaultTheme.text, ...t.text },
    texture: { ...defaultTheme.texture, ...t.texture },
    motion: { ...defaultTheme.motion, ...t.motion },
});

const Ctx = createContext<Theme>(defaultTheme);

export const MotionTheme: React.FC<{ theme: Theme; children: React.ReactNode }> = ({ theme, children }) => (
    <Ctx.Provider value={theme}>{children}</Ctx.Provider>
);

export const useTheme = () => useContext(Ctx);
