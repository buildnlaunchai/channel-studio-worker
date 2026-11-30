// Quick Start: written for each video from the Guide's Style; neutral until then.
import { defineTheme } from '@motion';

export const theme = defineTheme({
    name: 'quick-start',
    fonts: { title: 'Inter, sans-serif', label: 'Inter, sans-serif', body: 'Inter, sans-serif', caption: 'Inter, sans-serif', mono: "'Courier New', monospace",
        titleWeight: 800, labelWeight: 600, captionWeight: 800 },
    colors: { bg: '#F3F3F8', ink: '#1C2230', paper: '#FFFFFF', text: '#1C2230', accent: '#5652D9', highlight: '#F4A07A', muted: '#667085', glow: '#F4A07A', shadow: '#1C2230' },
    text: { upper: false, titleShadow: '', tracking: 0, radius: 12 },
    texture: { grain: 0, paper: 'none', paperOpacity: 0, vignette: 0 },
});
