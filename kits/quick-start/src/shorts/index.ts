// The Short's own entry point: the kit's long-video Root.tsx is not touched.
// npx remotion render src/shorts/index.ts Short out/short.mp4
import { registerRoot } from 'remotion';
import { ShortsRoot } from './ShortsRoot';
registerRoot(ShortsRoot);
