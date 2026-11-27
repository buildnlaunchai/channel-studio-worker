// The shared film pattern's theme for pipeline/motion. An episode built in a
// copy of a kit uses that kit's src/motion-theme.ts instead.
import '@fontsource/fraunces/900.css';
import '@fontsource/inter/800.css';
import { defineTheme } from '@motion';

export const theme = defineTheme({
    name: 'film',
    fonts: { title: "'Fraunces', serif", label: "'Inter', sans-serif", body: "'Inter', sans-serif", caption: "'Inter', sans-serif", titleWeight: 900, labelWeight: 800, captionWeight: 800 },
});
