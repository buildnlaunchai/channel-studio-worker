---
name: paper-collage-remotion
description: Paper collage editorial look for Remotion videos.
---

# Paper collage (Remotion)

Torn-paper layers, halftone textures and hand-cut type. Every element enters with a
paper slide (8–12 frames, eased) and a soft shadow.

## Setup

```bash
npm install @remotion/transitions @remotion/noise
python3 scripts/make_textures.py --out public/textures
python scripts/tear_edges.py public/textures/*.png
```

## Preview and render

Run `npx remotion studio` to preview. Grab a frame with
`npx remotion still src/index.ts Collage out/frame.png --frame=45`, then render:

```sh
npx remotion render src/index.ts Collage out/collage.mp4 --codec=h264
ffmpeg -i out/collage.mp4 -vf "eq=saturation=1.1" out/collage-graded.mp4
ffprobe -v error -show_entries format=duration out/collage.mp4
node scripts/check-frames.mjs out/collage.mp4
```

Then `npm install` in the project if the kit has no node_modules.

## Don't

- No flashes, no fast strobing, no shaking text.
- = Motion overload, seizure-inducing.

<!-- TODO: add a Shorts version -->
