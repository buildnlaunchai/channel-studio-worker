# Quick Start kit (Snowy Studio)

The one kit every Quick Start channel ("Quick · <style>") uses. It has no look of its own: the look is the style
channel's Studio Guide › Style section (Look, Characters, Motion, On-screen text, Sound, Avoid, Palette, Fonts).

Per video (never in this folder, never committed or pushed):
1. `rm -rf $W/kit && rsync -a --exclude node_modules kits/quick-start/ $W/kit/ && (cd $W/kit && npm install)`
2. Write `$W/kit/src/theme.ts` and `$W/kit/src/motion-theme.ts` from the Style: the Palette's colours, the two Fonts
   loaded with `@remotion/google-fonts` (`loadFont()` from `@remotion/google-fonts/<Family>`), line, texture, grade.
3. Build the video's scenes in `$W/kit/src/` (people from the Guide cast as Look figures,
   `kits/libraries/look-figure.ts`), render, upload.

Vertical videos: `src/shorts/` (the Short composition, 1080 × 1920) and `pipeline/shorts/README.md`.
