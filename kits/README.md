# Style kits

One Remotion 4 project per channel: that channel's **default look**. Each kit
has its own `README.md` (setup, sample render, what lives where) and a
`GUIDE.md`: the channel's look guide, **visual only** (characters, sets,
textures, labels, signature devices, building blocks, do/don't). Planning and
animation runs read it. Each channel also has a `LESSONS.md`: short,
general rules learned from people's notes on its videos (Script, Plan and
Plan check read it first; the stage that handles a person's change adds to
it). A channel's **skills** (contract 18) live in `kits/<channel>/skills/<slug>/`:
the Remotion components a checked, approved skill needs, built from
`pipeline/motion` (`tasks/channel-skill.md`), with a `README.md` and a
`skill.json`; Plan and Animation use them when `get_episode.skills` lists
the skill. Sound effects are not part of a kit: they come only from ElevenLabs
and are shared by every channel through the Sound library (contract 17).
Pacing (shot length, cuts, camera moves, build-up)
never goes in a kit, a guide or a look: each video's plan sets it from its
own story.

| Hub channel | Folder | Original kit | Look |
|---|---|---|---|
| Debtland | `kits/debtland/` | `lantern_ledger_style_kit` | Painterly storybook, pencil-synced ledger, lantern light, wash and brush texture |
| Lost Jobs | `kits/lost-jobs/` | `lost_jobs_style_kit` | Flat vector night world, three-panel explainers, liquid wipe, letter-drop titles |
| Then vs Now | `kits/then-vs-now/` | `then_vs_now_style_kit` | One-point street, inked cel-shading, then/now palettes, letterbox |
| Side Hustle Math | `kits/side-hustle-math/` | `side_hustle_math_style_kit` | Storytime cartoon, thick outlines, emotion backgrounds, Penny's money meter |
| The Lost World | `kits/the-lost-world/` | built by the production worker (from the approved look Abyssal Lineup) | Dark teal water column, flat vector sea animals, all-caps labels with one red word, scale bars, dot grids, mystery lineup |
| Second Chance Stories | `kits/second-chance-stories/` | built by the production worker (from the approved look Midnight Counter) | Letterboxed after-midnight fable, round peg characters in chalk-lined night rooms, magenta neon Tempter, amber connection, SEEN/KNOWN counter |
| Survival Scenario | `kits/survival-scenario/` | built by the production worker (from the approved look Flat Field Brief) | Flat no-outline vector world, three silhouette depth layers, big-head flat people, navy stat cards, speech bubbles, frozen-lake sets, blue logo bug |
| Scam Anatomy | `kits/scam-anatomy/` | built by the production worker (from the approved look Case File Noir) | Dark teal-black evidence room, flat vector, cream paper cards, lime accent, red loss counter, faceless silhouettes with lime glasses, case folders |
| Department of Impossible Things | `kits/department-of-impossible-things/` | built by the production worker (from the channel's Studio Guide style) | Night Desk on the 2.5D Depth stage: deep teal nights, olive office, green-white tubes, brass lamp pools, aged paper with red stamps, one impossible object lit from inside |

For a channel added later in the Hub, the folder is the slug of its name
(`"The Lost World"` → `kits/the-lost-world/`). A folder is a kit only when it
has `package.json` and `src/Root.tsx`; a folder holding only `variants/` and
`LESSONS.md` is not. A channel with no kit gets one automatically: the production worker
builds the base kit before the channel's first Animation stage (setup copied
from an existing kit, look designed from the channel DNA or its approved
look, reusable components, a 20-second sample, Shorts, `GUIDE.md`), adds its
row here and pushes it to main. A kit without `GUIDE.md` gets one the first
time a run needs it (written from the kit source, its README and its looks,
committed with the kit). Later cards of the channel use that kit. Details:
`tasks/production-worker.md` › "A channel with no kit".

Notes
- `kits/libraries/` is not a kit: it holds the shared character libraries
  (Open Peeps, Humaaans, any added later) and `<LibraryRig>`, which every
  kit uses for every person on screen (see its `README.md`). A channel's
  cast is not in a kit: it comes from the Hub (Studio › Characters,
  `tools/characters.py fetch`). A kit never draws people in code; its
  `GUIDE.md` names the cast's library and how people are framed. (The one
  exception is shared, not in a kit: a Guide cast member with no Character
  is a Look figure, `kits/libraries/look-figure.ts`.)
- Every kit animates with `pipeline/motion` (`'@motion'`): `remotion.config.ts`
  holds the alias (found by walking up, so copies under `work/<episode>/`
  work), `tsconfig.json` its `paths`, and `src/motion-theme.ts` the kit's
  fonts, palette and texture for it. A new kit copies those files.
- `remotion.config.ts` in every kit points at `/usr/bin/google-chrome`;
  `setup.sh` links Remotion's headless Chrome there in the cloud.
- `reference/*.mp4` samples are kept out of git (`.gitignore`). Locally they
  sit in each kit's `reference/` folder.

## Variants

An approved alternative look for a channel, written by the Style Lab task.

```
kits/<channel>/variants/<slug>/
  README.md     what this look changes; "What stays (core DNA)" (voice, cast,
                logo, font, thumbnail layout, brand colours); and
                "Reference pacing (not a rule)"
  theme.json    the look: palette, line, textures, lighting and grade,
                characters, labels and cards, signature devices;
                plus "reference_pacing" (measured shot length, cuts per
                minute, camera moves, transitions; never a rule)
  overrides/    visual components only (characters, sets, labels, cards,
                grade, devices) that replace the kit's defaults
  test/         the 20-second test: the look with neutral, varied motion
                (a slow push, a pan, one continuous transition), never the
                reference's cut rhythm
```

A look describes how a video **looks**: line and shape language, texture,
lighting and grade, palette, character and world style, labels and cards,
signature visual devices. The reference's measured pacing is kept only as
**reference pacing**. A video's plan follows it only when the look's **Also
copy pacing** switch (`copy_pacing`, set by a person in the Hub) is on;
otherwise the plan sets pacing from the video's own story.

The Hub stores the folder path in the variant's `kit_preset`. A production
run uses the card's variant on top of the kit, or the kit's default look when
the card has none. A variant never changes the voice, the cast, the logo,
the font, the thumbnail layout or the brand colours.

## Shorts

Every kit also has `src/shorts/`: the vertical `Short` composition
(1080 × 1920, 30 fps) with its own entry point, so the kit's `Root.tsx` and
long compositions are untouched. Render with
`npx remotion render src/shorts/index.ts Short <out.mp4>`. A run writes its
own `src/shorts/ShortScene.tsx` and never commits it. For a new kit run
`pipeline/shorts/install.sh kits/<kit>`. Details: `pipeline/shorts/README.md`.

| Quick · <any style> (Snowy Studio) | `kits/quick-start/` | shared Quick Start kit | No look of its own: each video copies it to `work/<episode>/kit` and writes the style channel's Guide Style into its theme; never committed per channel |
