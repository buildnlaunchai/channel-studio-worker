# Task: Studio sample ("Try a sample", contracts 23–24, Quality unlock)

Started by the Hub when a person presses **Make sample** in a channel's
**Studio**. The fire text is exactly `studio_sample <uuid>` (`tools/routing.py`
checks it; `tasks/style-analyze.md` routes here). Read `CLAUDE.md` and
**`docs/ART_DIRECTION.md`** first. The contract is `docs/WORKER_CONTRACT.md`
§3.14–3.15 (you rarely need it: the plumbing is in `tools/sample_run.py`).

**What you make:** a **~1 minute test clip** (45–70 s, aim for 60; 6 Dec 2026, Hub 063) of **one pinned
Guide version**: the opening of a video this channel would really make, as
good as you can make it. It belongs to no idea and no episode, needs no
Channel DNA, and moves nothing in Ideas or the Flow.

**Two speeds** (the person picks; `quality` in the brief):

- **Fast** (`draft`, 720p, about 10 minutes): build with care and look at your frames ONCE (`review --pass 1`,
  then `tools/shot_check.py`; 3 Dec 2026). **Fast means reuse**: with a
  look pack (`same_look`, `changed`, `starter`) use its characters, sets and components as they are and write only
  the scenes (3–5 shots), no new components unless a part of the look changed or the story truly needs one
  thing the pack does not have. Never rebuild what the pack has.
- **Best** (`best`, 1080p, about 35 minutes): build, then **look at your
  frames twice** and fix them before rendering (section 4).
- (`final` = 1080p without the review: older samples.)

**Who wins:** the safety rules (`CLAUDE.md`), then the Guide's rules and
lessons, then the aspect owners' techniques, then the golden recipe, then the
kit. References give **techniques only** — never their footage, characters,
logos, music or fonts. Never a real person's likeness or voice.

**Never a silent sample.** Narration planned (Voice is not "No voice") means
every line has audio and the speech check finds it in the final mix, or the
sample **fails** with a plain reason and a suggestion. The Hub refuses a save
without that proof.


**The person sees it fill in (3 Dec 2026).** `sample_run.py` shares what is ready as it goes (`voice` → the script and the voice, `sound` → the sound list and the mix, every `review` pass → its stills sheet), as `smp-<sample>-<part>` files the Hub's filmstrip shows. It is automatic and never fails the sample; never upload these yourself.
## How the steps work

Every step is one command: `python3 tools/sample_run.py <step> $SAMPLE …`. It
reports the step to the panel, runs the tools, caches what it can, and keeps
the state in `$W/run.json` (`$W` = `work/sample-$SAMPLE`). Its exit code:

- **0** go on;
- **3** STOP (a person cancelled, or a newer run took over) → `python3
  tools/sample_run.py stop $SAMPLE --at <step>` and end. Never save or fail
  after a stop; it is what the person asked for;
- **4** the step needs you: it printed what (a script problem, voices to
  design, a safety gate to fix). Fix it, run the step again;
- **5** the sample cannot be made → `python3 tools/sample_run.py fail $SAMPLE
  --error "<the printed error>" --suggestion "<the printed suggestion>"`;
- **1** a tool broke: read the message, fix it once; if it repeats, `fail`
  with a plain reason.

**Give every step time, and never leave the panel hanging.** Run each step
in the foreground with the longest command timeout (10 minutes): `voice`
takes 1–2 minutes (the lines, then lip sync, which reports "Lip sync · n of
N lines"), `render` may take longer — run it in the background and wait for
it to end; never start a second copy of a step that is still running. A step
cut off by a timeout: run it once more (the voice lines, lip sync and sounds
are cached, so it resumes fast); cut off again → `fail` with "The <step>
step did not finish (it was cut off twice)." and the suggestion "Make sample
again; if it stops at the same step, tell an Admin." The Hub stops a sample
whose step sends no news for 15–45 minutes (by step) with that error itself.

## 1. Start

```bash
SAMPLE=<uuid>      # from the payload, nothing else
python3 tools/sample_run.py start $SAMPLE --session-url <this session's https link, if you have it>
```

The brief it prints names `$W`, the options (voice mode, SFX, Music,
quality), the idea or `reuse`, whether 3D is allowed (`can_3d`) and the
files: `claim.json` (the Guide snapshot: `snapshot`, the cast with voices,
subtitles, the kit), `guide.json` (each aspect's owner, rules, lessons) and
`characters.json` (the cast on screen). A channel with no kit gets the base
kit in `$W` as in `tasks/production-worker.md` › "A channel with no kit" —
for this sample only, never committed.

**Never pick a Voice Library (shared) voice**, and never a voice the options
did not name.

**The golden sample** (Hub 063): when the Guide's golden section has `from: "sample"`, that approved sample is the
channel's target: watch it (`video_url`; `tools/stills_review.py frames` on the URL, or a contact sheet) and match its
look, shot style, pacing and sound in this sample, unless the Guide changed since it (newer rules win). Its lessons
are already in the Guide's Learned.

## 1a. A new version (Hub 063: `revision` in the brief)

The person reviewed an earlier version of this sample on its Review page and asked for the next one. The brief's
`revision` holds the version reviewed (`from_version`, `from_url`), its script (`from_script`), every comment
(`comments`: time or range, kind, words, files, `marked_frame` = `$W/marks/c<N>.png` with the person's point or box
drawn on the reviewed frame) and `previous` = `$W/previous/` (that version's project, unpacked) when it was kept.

- **Start from `$W/previous/`** (copy it to your project folder; the look pack still applies to the kit). With no
  `previous` (an older sample), build the scenes again from `from_script` and the reviewed video's frames.
- **LOOK at every marked frame first**, then change **only what the comments ask**; everything else stays as it was.
  The six kinds mean what they mean on a video's Review page (`tasks/production-worker.md` › Six kinds): Change this
  shot, Match this look (a file = reference only), Sound effects, Music, Voice line, Cut this part. A comment scoped
  to the whole sample applies everywhere.
- **The script stays** (`keep_script`), word for word, unless a comment asks to change words (a Voice line or a
  Change this shot that names the words). Reuse the voice lines: `voice` finds them in the cache.
- Review, render and check as usual; the summary says what each comment changed ("#2 the calculator is now the hero
  of 0:20–0:24").
- **Write `$W/lessons.json`** before `save`: what these comments teach for EVERY later video of this channel, as
  general rules, 1–6 items: `[{"area": "look|shots|sound|voice|text|pacing|story", "text": "Every object is its own
  torn paper piece with a 6–10 px rim"}]`. Not a list of the fixes ("make the calculator bigger at 0:20" is a fix;
  "one hero object fills at least a third of the frame" is a lesson). They go into the Guide only when a person
  approves a golden sample. A first version with no comments writes none.

## 1b. The look pack (do this before anything else is built)

```bash
mkdir -p $W/kit
python3 tools/look_pack.py pull <channel_id> --kit $W/kit --guide $W/claim.json --json $W/lookpack.json
```

`$W/kit` is the channel kit for this sample (`CLAUDE.md` › Snowy Studio: look packs). `same_look` → the theme,
characters, sets and components are ready: write only the sample's scenes in `$W/kit/src/this-video/`.
`changed` / `starter` → change only the parts it lists, keep the rest. `none` → build the base kit in `$W/kit` (as
below) with everything reusable in the kit and the sample's scenes in `src/this-video/`. While `voice` runs
(it can run in the background: it takes 1–4 minutes), design the shots and build what the pack is missing.

## 2. The story: the 1 minute script

`python3 tools/sample_run.py step $SAMPLE writing_script`

- **Reuse first:** `reuse` is set → use its `script` and `title` as they are
  (only change speaker tags when the voice mode needs it).
- **The idea:** the person's `idea` when given; else pick a topic the channel
  would really make (its basics, style, cast, rules, the golden recipe's
  subject), with a plain title of at most 120 characters.
  **A sample shows ACTION** (3 Dec 2026): with no idea given, pick ONE story
  moment where something physically happens on screen (a machine explodes, a
  door is broken down, armor is forged and catches fire, a chase), in 1–2
  places, with 2 people who react to each other — never a montage of portraits
  or a life summary. Draw the event with the story blocks (`story.tsx`), give
  every shot an action and an expression, and frame people: feet in wide and
  full shots, sized to the set's floor (`placeOn`), not centred in every shot.
- **Sets** (3 Dec 2026): every set is designed for this sample (Set design, section 4); nothing is reused from
  other samples or videos. The sample's own `options.set_maker` (not `channel`) is an admin's test of a paid set
  maker: make its sets with that maker (at most 3 places); otherwise you draw every set in code.
- Write **only the first ~60 s**: the hook and its first two or three beats, as the video
  would really open, in American English. Hook timings from the hook owner
  (first line by `first_voice_s`, the hook ending by about `hook_end_s`), line
  lengths from the pacing owner. Make it something worth watching: a
  question, a surprise, a concrete image in the first sentence.
- **By voice mode** (write `$W/script.md`):
  - `cast`: a short `## Cast` list, then `L001 NAME: …` lines **from the cast
    only**, about 140–160 spoken words in all;
  - `voice`: one narrator — add `{"key": "narrator", "name": "Narrator",
    "voice": {"voice_id": "<options.voice.voice_id>", "name": "<its name>",
    "source": "sample"}}` to `snapshot.cast` in **your local** `$W/claim.json`
    only (never `cast_set_voice` for it); every line `L001 NARRATOR: …`;
  - `none`: no spoken lines; the visual beats instead, one per line:
    `[visual only] S1 0–6 s: …`, 10–14 beats with the on-screen text each shows.

**The places** (hub batch 1): when the channel has backgrounds
(`python3 tools/backgrounds.py fetch <channel_id> --out $W/locations.json
--public <project>/public`) and the sample happens in one of them, draw it
with `<LocationScene>` (parallax plates, fog, breathing lights) with the
people standing on its ground (`groundAt`), and move the camera gently
(`pan`, `push`): it shows the person what their place looks like in motion.

**Look: 2.5D Depth** (contract 29): the brief's `look_depth` is the
channel's switch (default off; off → nothing changes). On, the brief's
`depth` line applies: every recipe shot gets a `depth` block (planes,
built in a real 3D space with `<DepthSpace>` (`CLAUDE.md` › Look: 2.5D Depth,
the real camera: a real camera move per shot, no foreground crossing by rule; block `{"space": true, "move": …}`);
`python3
tools/depth_look.py check $W/build/recipe.json`), backgrounds are fetched
with `--depth` and drawn with `<DepthLocation>`, a set drawn in code goes
on `<DepthPlane>`s piece by piece, every person is in a `<LitFigure>` lit
by the scene's own light sources, and `<DepthFinish />` goes on top
(`tasks/production-worker.md` › Look: 2.5D Depth). `review` and `render`
write the project's `src/depth-look.ts` and refuse (exit 4) a project that
does not build on the stage.

**Who draws the people** (`CLAUDE.md` › Snowy Studio, 3 Dec 2026, it wins): `bin/hub has_work` →
`claude_draws_characters` lists the **Only Claude** channels: you draw every person in code (the Guide's
instructions on how they look, else your own design from the story), no rigs. Every other channel is **Cast +
Repertory + Claude**: the cast member who IS the person (`tools/characters.py fetch`, `<LibraryRig>` /
`<LibraryActor>` with `castActor`, its own actions), else the Repertory's role match, else the NEAREST Repertory
character (`python3 tools/repertory.py plan …`; `nearest: true`), else you draw them in code (`appearance: new`)
matching the cast's drawing. Never the nearest cast member: a cast member plays only themselves. Never a rig, a
draft or a proposal from a sample. A story about people shows people; off screen only for a voice-only narrator;
never the same character twice in one shot; a silhouette only as an art choice. A speaking person is seen when it
speaks, with `lipSync={lipSyncFor(line, fps, start)}`.

**A cast member linked to another character is the person's choice** (3 Dec 2026): in Studio › Characters a person may
link a Guide cast member to any character (a Repertory character, another built character, a copy) whose own name,
role or look is different ("Mira Hale" linked to the Repertory's "Priya (office worker)"). That character PLAYS the
cast member: draw that character, call them by the cast member's name, give them the cast member's voice and lines.
The link wins over the Guide's Look text and over any Guide wording such as "drawn as her own model sheet". Never fail
or stop a sample, a reference video or a stage because a linked character's name, role or look differs from the
Guide; at most say in the summary or stage note which character plays whom. Supporting roles and crowds: `CLAUDE.md` › Who draws the people.

## 3. Voice and sound

```bash
python3 tools/sample_run.py voice $SAMPLE [--model <a model id>]   # default auto: each line's cast model, else the Guide's Voice model, else the newest expressive one
```

It checks the script, checks the chosen voice is in the account, voices
every line (cached: a line already made is never paid for again), runs
Rhubarb for the mouths and builds the VO timeline. Exit 4 with
`voices_to_make` (cast mode): design each voice with ElevenLabs Voice Design
from the character's age, accent, personality and speech style
(`tasks/reference-build.md` › Voice), save it at once with `bin/hub
cast_set_voice channel_id=<channel> character_key=<key> voice_id=<id>
source=auto name="<name>"`, put it in your `$W/claim.json` too, and run
`voice` again. Voice mode `none` skips it.

Sound: with SFX on, write the few cues that matter to `$W/sfx/cues.json`
(`[{id, at_s, type, cue, description, length_s}]`: key actions, reveals,
transitions — fewer, better), then

```bash
python3 tools/sample_run.py sound $SAMPLE --music-mood "<two or three words for the bed>" --feel "<the look and sound feel>"
```

SFX come only from ElevenLabs (cached; the Sound library when it fails);
music is composed in code; then mix and master. SFX off or Music off skips
that part completely.

## 4. The picture — this is the job

**Look options** (`CLAUDE.md` › Look options): read this channel's from `bin/hub has_work` → `look_options` and build the sample with them; the sample is where a person sees them.

`python3 tools/sample_run.py step $SAMPLE building --detail "<what you are drawing>"`

**Set design comes first** (`CLAUDE.md` › Snowy Studio, 3 Dec 2026): do exactly what the start brief's `places.do`
says: `$W/build/brief.json` (`tools/art_brief.py check`), `$W/build/sets.json` (`tools/set_design.py check`), each
set drawn in code in layers, its wide / medium / close stills (`tools/set_design.py stills`), fixed until both pass.
Only then the scenes. Say in the summary what sets you made.

**Then the shots are checked**: write `$W/build/shots.json` from the composition's own layout (per shot its size,
kind, the people with their boxes in the frame and which way they face, who speaks, the props and who holds them,
the still's file name), `review --pass 1` (Best: 2), and `python3 tools/shot_check.py $W/build/shots.json --stills
<the review dir>` must pass before `render` (the render step runs it and refuses otherwise).

Write the **recipe** first (`$W/build/recipe.json`, `schema:
"ytch.recipe/1"`: the hook, shots with `start_s`/`end_s` on the VO timeline
or the visual beats, motion, look, text, sound — from the owners, the rules
and the golden recipe), check it with `python3 tools/reference.py
recipe-check $W/build/recipe.json`. It stays in `$W` (no `save_recipe`).

Then build the **Remotion project**: a composition `Sample` (1920×1080, or
1080×1920 when the Guide's basics say vertical) in `$W/kit` (the look pack, 1b) as a
**starting point**; its scenes in `src/this-video/`. Art direction (`docs/ART_DIRECTION.md`):

- **Design each shot as a picture first**: where the light comes from, what
  the eye lands on, three layers of depth, what moves a little. Then draw it.
- **Restyle toward the Guide's Look**: the Guide beats the kit. Add sets,
  props, light and components freely; use `'@motion'` where it fits.
- **Make it rich**: gradients in skies, walls and light falloff; glow on real
  light sources; depth-of-field blur only where you decide the shot wants it; soft contact
  shadows and cast shadows; a rim light on characters against a dark set;
  grain, haze, dust in light beams; a slow camera with parallax.
- **Characters belong to the set**: the set's light on them (a color wash or
  rim), a contact shadow, the right scale, framed with headroom and look room.
- **Toolchain**: `python3 tools/toolchain.py add <project> gsap` (or
  `@remotion/lottie`, `three`, `@remotion/transitions`, …). **3D only when
  the brief says `can_3d.ok`** (a GPU render agent is online); in the cloud
  prefer 2D and 2.5D (layered SVG, parallax, CSS 3D transforms).
- Every shot of the recipe, never a raw pop (eased entrances ≥ 6 frames),
  subtitles only when the Guide turns them on, the people's fonts when the
  channel has them, everything driven by the frame number. Never more than 3
  flashes in a second. Report progress as you go: `step $SAMPLE building
  --part 0.3 --detail "shot 4 of 9"`.

**Best only — look at your frames, twice:**

```bash
python3 tools/sample_run.py review $SAMPLE --project <project dir> --pass 1
```

It renders full-size stills of the middle of every shot and a contact sheet
(`$W/review/pass1/sheet.png`), and writes `pass1.md`. **Open the sheet and
every still and look at them.** Under each frame write what is weak (depth,
light, focal point, texture, life, composition, characters in the set) and
what you change — be honest: a flat wall, a character floating without a
shadow, a frame where nothing leads the eye. Change the project, then
`--pass 2` and do it again. `render` refuses a Best sample until both passes
have notes.

## 5. Render, check, save

```bash
python3 tools/sample_run.py render $SAMPLE --project <project dir> [--vertical]
python3 tools/sample_run.py check $SAMPLE
```

`render` bundles the project and hands it to the person's Mac or PC when its
render agent is online (GPU), else renders in the cloud; if the computer goes
offline mid-render, the cloud finishes **the same bundle** (the panel says so).
`check` runs the safety gates and the speech check. Exit 4 from `check`: fix
the one thing it names once (the mix → `sound` again; the picture → the
project, then `render`), and check again.

Then save, with a `summary` the person reads under the clip — 2–4 plain
sentences: which reference gave the hook, pacing and look, whose voice (or
"no voice, as asked"), SFX and music on or off, the palette, the main art
choices (and for Best, what the two reviews changed), subtitles on or off,
and anything in the Guide you could **not** follow:

```bash
python3 tools/sample_run.py save $SAMPLE --title "<the idea or your title>" --summary "<2–4 sentences>"
```

`save` also keeps this version's project (taken at `render`) so the next version can start from it, and sends
`$W/lessons.json` when you wrote one (a new version).

## 5b. Keep the look

Right after `render` has started (or once it is done):

```bash
python3 tools/look_pack.py push <channel_id> --kit $W/kit --guide $W/claim.json --made-by sample --guide-version <the Guide version>
```

Skip it only when the pull said `same_look` and you changed nothing in the kit outside `src/this-video/`.

## 6. On failure and on stop

- Anything you cannot fix (a line with no audio, a voice not in the account,
  ElevenLabs out of credits, SFX that could not be made, a render that keeps
  failing, speech missing from the final mix): `python3 tools/sample_run.py
  fail $SAMPLE --error "<plain English: what failed>" --suggestion "<what the
  person should do>"`. The panel shows the error and **"Claude suggests:
  …"**. Use the error and suggestion the step printed when it gave them.
- Exit 3 anywhere: `python3 tools/sample_run.py stop $SAMPLE --at <step>`.
  A voice you already saved with `cast_set_voice` stays (it is the channel's
  casting).
