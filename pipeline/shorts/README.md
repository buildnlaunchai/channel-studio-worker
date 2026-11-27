# Shorts (9:16)

Vertical Shorts for a main video: 1080 × 1920, 30 fps, under 60 s. The long
video pipeline does not change; a Short is its own Remotion composition with
its own entry point.

| File | What |
|---|---|
| `Vertical.tsx` | `SHORT`, `SAFE`, `VerticalReframe` (moving crop over a 16:9 scene, always filled, no bars), `WordCaptions` (big word-by-word captions), `SafeBox` (re-laid titles and numbers), `SafeGuides` (stills only) |
| `template/` | `index.ts` + `ShortsRoot.tsx` (the `Short` composition: the reframed scene, `ShortsCaptions` and `Finish` from `pipeline/motion` with the kit's `src/motion-theme.ts`) and a placeholder `ShortScene.tsx` |
| `install.sh` | copies them into `kits/<kit>/src/shorts/` (new files only) |

Every kit already has `src/shorts/`. For a new kit: `pipeline/shorts/install.sh kits/<kit>` (the kit needs the `@motion` alias in `remotion.config.ts` and a `src/motion-theme.ts`, see `pipeline/motion/README.md`).

Build the Short's own motion (entrances, kinetic text, transitions, living
frames) from `pipeline/motion` too, laid out for 9:16: a subject on screen
through every transition, no other text behind a caption, and an ending that
loops into the first frame when the story allows (the demo `MotionShort` in
`kits/lost-jobs/src/motion-demo/Short.tsx` shows all three).

A run writes `kits/<kit>/src/shorts/ShortScene.tsx` for its Short (never
committed) with five exports — `Scene` (the 16:9 scene timeline from the main
video's sets, characters and look), `TRACK` (crop keys on the speaker and
the action), `WORDS` (every spoken word with start/end seconds from the cue
sheet), `Overlay` (titles, numbers and text re-laid for 9:16 inside
`SafeBox`) and `DURATION` (frames) — then:

```bash
cd kits/<kit>
npx remotion still src/shorts/index.ts Short work/short-check.png --frame=45   # look before rendering
npx remotion render src/shorts/index.ts Short ../../work/short.mp4
```

Safe area: keep the bottom 20 % and the right 12 % clear (YouTube's title,
channel and buttons sit there). Captions sit just above the bottom 20 %, at
least 8 % from the left and 14 % from the right, on a plate that blurs and
dims what is behind it.
