# Art direction (Quality unlock)

Read this before you draw anything for a sample or a video. It is about the
picture. The Hub, cache, voice and sound plumbing lives in the tools
(`tools/sample_run.py`, `tools/render_job.py`, …) and in
`docs/WORKER_CONTRACT.md`; you do not need to hold it in your head while you
draw.

## 1. The kit is a starting point

A channel's kit (`kits/<channel>/`) is where a video **starts**: its sets,
palette, fonts and components are a head start, not a cage.

- Restyle toward the **Guide's Look** whenever the two disagree: the Guide
  wins over the kit.
- Add sets, props, lighting and components freely when a scene needs them.
  Use `pipeline/motion` (`'@motion'`) where it fits; write your own
  component when it does not.
- A kit `GUIDE.md` "Don't" list is that kit's **default**, not a ban. When the
  Guide's Look asks for it, or the frame is clearly richer with it, use:
  - **gradients** (sky, walls, light falloff, cloth folds),
  - **glow and bloom** on real light sources (lamps, screens, neon, eyes),
  - **blur**: depth of field on far and near layers, motion blur on fast moves,
  - **soft shadows**: contact shadows under feet and props, cast shadows,
    ambient occlusion in corners,
  - **rim light**: a thin bright edge on characters against a dark set,
  - **grain**, paper tooth, halftone, vignette, light leaks,
  - **atmosphere**: fog, haze, dust in a light beam, volumetric rays.
- Keep what makes the channel recognisable (its palette family, its fonts,
  its signature devices) unless the Guide says otherwise.

## 2. What makes a frame rich

Check every frame against this list (it is what a free chat does by itself):

1. **Depth**: at least three layers (far, mid, near) with different
   blur, contrast and parallax speed.
2. **One clear light**: a key light with a direction; shadows and rim light
   agree with it; the darkest and brightest values sit near the subject.
3. **Focal point**: the eye lands on one thing (the speaker, the object
   the line is about). Contrast, light, size and motion all point there.
4. **Texture**: nothing is a perfectly flat fill at full size; add grain,
   a subtle gradient, or drawn texture.
5. **Life**: something always moves a little (dust, flicker, breathing,
   cloth, steam) — never a frozen frame without a reason.
6. **Composition**: rule of thirds or a strong centre; headroom; the
   character's look direction has space in front of it.
7. **Characters belong to the set**: contact shadow, the set's light on
   them (a colour wash or rim), the right scale for the room.

A channel with **Look: 2.5D Depth** on (contract 29) gets these as code, not
by hand: five planes at their parallax speeds, haze and blur on the far
ones, `<LitFigure>` key + rim light masked to each character, contact
shadows and `<DepthFinish>` (`pipeline/motion/README.md` › Look: 2.5D
Depth; `tasks/production-worker.md` › Look: 2.5D Depth).

## 3. The toolchain

Pinned and allowed (exact versions in `tools/toolchain.py`; add them with
`python3 tools/toolchain.py add <project> <name …>`, never `npm install` by
hand):

| Package | Use it for |
|---|---|
| `gsap` | timelines and eases you would otherwise hand-write (drive it from the frame: `tl.seek(frame / fps)`, never real time) |
| `@remotion/lottie` + `lottie-web` | a Lottie animation file the run made or that is licensed |
| `three` + `@react-three/fiber` + `@remotion/three` | real 3D: a camera move through a set, lit objects, particles in space |
| every `@remotion/*` at the kit's Remotion version | transitions, paths, shapes, noise, … |

- **A channel whose Space is 3D** always gets real 3D, GPU or not (`CLAUDE.md` › Look: 3D). For every other channel:
- **3D only when a GPU renders it.** `python3 tools/toolchain.py can-3d
  --claim $W/claim.json` says yes only when a render agent (a person's Mac
  or PC, with its GPU) is online. Otherwise — in the cloud — prefer **2D and
  2.5D**: layered SVG/canvas, parallax, CSS 3D transforms, faked depth. The
  cloud renders with a software GPU, so WebGL there is slow.
- If a 3D bundle has to move to the cloud mid-render, the cloud renders the
  **same bundle**: the same look, only slower. Never rebuild it in 2D then.
- Skill files a person uploaded never add packages (that rule stays): the
  allowlist above is the only way in.
- Everything renders from the frame number: no `Date.now()`, no
  `requestAnimationFrame`, no network at render time.

## 4. Look at your frames (Best samples, and every video)

`python3 tools/stills_review.py shoot …` renders full-size PNG stills of the
moments that matter and a contact sheet. **Open the contact sheet and every
still and look at them.** For each still, write in `review/passN.md` what is
weak against section 2 (depth, light, focal point, texture, life,
composition, characters in the set) and what you change. Fix it, then shoot
again. A Best sample does **two** passes before it renders.

`stills_review.py check` flags the obvious (a nearly flat frame, a frame
that is too dark to read, text cut by the edge) — it never replaces your
eyes.

## 5. What never changes (safety, legal, cost)

- At most 3 flashes in any second (photosensitivity) — `measure.py` checks it.
- No real person's likeness or voice; references give techniques only.
- Character libraries, sounds, music and fonts stay licensed.
- People on screen: the cast's characters (a Character always wins), a Look
  figure, a silhouette or off screen (`CLAUDE.md` › People on screen).
- The sample's cost caps (one open sample per channel, 20 a day) and the
  render length (18–32 s for a sample) stay.

## 6. Brief, reference review and Places (Snowy Studio)

Write the art direction brief first (`tools/art_brief.py`), compare your stills with the Guide's pictures and the
reference frames (`tools/ref_review.py`), and reuse the channel's Places before drawing or painting a new one
(`tools/place_plates.py`). `CLAUDE.md` › "Snowy Studio: art direction, shot variety and Places" has the details.
