# Task: Studio sample ("Try a sample")

Started by the Hub when a person presses **Make sample** in a channel's
**Studio**. The fire text is exactly `studio_sample <uuid>` (`tools/routing.py`
checks it; `tasks/style-analyze.md` routes here).

**8 Dec 2026, reference first: this file is the whole job.** Of `CLAUDE.md`
only the hard rules, the safety rules and the Hub cheat sheet apply to a
sample; its long production sections (sets, shot planner, cast rules, look
packs) are for full videos and do NOT apply here (13 Dec 2026: the Repertory
DOES: see People below). **People move freely** (`CLAUDE.md` ›
People move freely) DOES apply: a sample is where the person sees it.

## What you make, and how to think about it

A **~30 s clip** (18–32 s, aim for 30): the opening of a video this channel
would really make. The person will watch it and tell you in the Studio chat
what to change; every change goes into the Guide and the next sample shows it.

Work the way you would if the person had sent you the reference video in a
chat and said "don't copy it, but make me something that looks and feels
like this":

1. **The Guide's Style is your brief.** `$W/claim.json` → `snapshot.style`:
   `Look`, `Animation`, `Camera`, `Depth and light`, `On-screen text`,
   `Pacing`, `Voice`, `Script`, `Sound`, `How to build`, written from the
   reference (`From reference`). Follow every concrete thing in it: the line
   weight, the hex colours, the gradient, the layers, the camera move, the
   caption size and colours, the shot length. Where it is silent, do what the
   reference does.
2. **Look at the reference, at full size.** `Reference frames` holds 20–40
   pictures of it: full 1080p key frames and close crops of each subject
   (`…-crop-orca.jpg`, `…-crop-polaroid.jpg`). Open every one before you
   draw, and open a subject's crop again while you draw that subject. (Older
   Guides have only 2–4 contact sheets; their tiles are small, so look at
   them zoomed in.)
3. **Rules and lessons** (`snapshot.rules`, `snapshot.learned`) are the
   person's own words: they win over the Style.
   **A Guide of three lists (27 Dec 2026)** (`snapshot.guide.sections` has one with id `lists`): the Rules are the person's
   **Musts**: check every one before you save, and a Must wins over the Style, the Look options and the reference. The
   Style is **Inspiration**: reach that level and beat it, never copy it; leave a line of it when the story needs
   something better, and say so in the summary. What is in **Claude decides**, or written nowhere, is yours: choose the
   best for this story, not the usual.
4. **The Guide is the floor, not the ceiling.** Never below the reference's
   level, and always try to beat it: a better shot, a clearer diagram, a
   richer subject, a stronger moment. The Style tells you how it looks; the
   story and the shots are yours.
5. **Make it good.** Every line of the voice gets its own picture (a new shot
   or a clear change inside the shot) about as often as the Style's Pacing
   says; the frame is full and balanced, never a small thing in one corner of
   an empty frame; the subject is big enough to read; text sits inside its box
   (`<Fit>`) and in the safe area; nothing pops on or off in one frame.

Never the reference's footage, characters, logos, music or fonts; never a
real person's likeness or voice.

**Never a silent sample.** Narration planned (Voice is not "No voice") means
every line has audio and the speech check finds it in the final mix, or the
sample **fails** with a plain reason and a suggestion.

**A wordless channel is not a silent sample (20 Dec 2026).** When the Guide
(Style › Voice, or a rule) or the person's note says the videos have no
narrator AND no dialogue, the Voice option does not matter: make the sample
with No voice. `start` does it by itself (its brief says `wordless`); when you
only see it later (the person's note in another language, a rule `start`
missed), run `python3 tools/sample_run.py wordless $SAMPLE --reason "<their
words>"` before `voice`. The save then tells the Hub it was made wordless on
purpose, and the Hub saves it as a No voice sample. **Never fail a sample
because its Voice option was Cast while the Guide is wordless**, and never add
a voice the Guide forbids. Music and sound effects still play (a wordless
sample is never silent).

**Where the time goes:** most of it on the picture. The main subjects (the
animals, people, objects, the backdrop and the card templates) are what the
eye judges first; a blob where the reference has a real illustration loses
the sample however good the rest is. **Fast** (`draft`, 720p): the subjects
compared with the reference once, the frames looked at once. **Best**
(`best`, 1080p): the subjects compared and improved **three** times, the
frames looked at twice.

## The plumbing

Every step is one command: `python3 tools/sample_run.py <step> $SAMPLE …`
(`$W` = `work/sample-$SAMPLE`). Exit codes: **0** go on; **3** STOP (a person
cancelled, or a newer run took over) → `python3 tools/sample_run.py stop
$SAMPLE --at <step>` and end. Never save or fail
after a stop; **4** the step needs you (it printed
what): fix it, run it again; **5** cannot be made → `python3
tools/sample_run.py fail $SAMPLE --error "<printed error>" --suggestion
"<printed suggestion>"`; **1** a tool broke: fix it once, else `fail`.

Run each step in the foreground with a 10-minute timeout (`render` in the
background, then wait). A step cut off twice → `fail` with "The <step> step
did not finish (it was cut off twice)." and "Make sample again; if it stops at
the same step, tell an Admin."

## 1. Start

```bash
SAMPLE=<uuid>      # from the payload, nothing else
python3 tools/sample_run.py start $SAMPLE --session-url <this session's https link, if you have it>
```

The brief names `$W`, the options (voice mode, SFX, Music, quality), the
idea or `reuse`, and the files: `claim.json` (the Guide: `snapshot.style`,
rules, cast with voices, subtitles), `guide.json`, `characters.json`.

Build in a Remotion project from the base kit (`tasks/production-worker.md` ›
"A channel with no kit"), or the channel's kit when it has one, in `$W/kit`;
`'@motion'` is there for eased entrances, text, camera and transitions, and
`<DepthSpace>` for real depth when the Style asks for layers and parallax.
(`python3 tools/look_pack.py pull <channel_id> --kit $W/kit --guide
$W/claim.json --json $W/lookpack.json` first: `same_look` means the backdrop,
subjects and components from the last sample are ready to reuse.)

### Improve this sample (9 Dec 2026)

When the brief has `improve`, the person liked a sample and wants only some
things changed: `improve.notes` (each a `text`, most with `at_s`, the second
of the sample it is about). The brief's `improve.do` says the rest:

- `script.md` is already the parent's script: keep it word for word (the voice
  then comes from the cache, the timing stays).
- 9 Dec 2026: the parent's voice and sound come with its project
  (`improve.audio_kept`): `voice` and `sound` return at once and nothing is made
  again. Only a note about a voice line (`redo.voice`) or the sound or music
  (`redo.sound`) makes them again. A new sample from scratch writes its own
  script and voice.
- `improve.project` is the parent's Remotion project: `npm install` there and
  build in it. Change ONLY what the notes ask, at their times; every other shot,
  subject, caption and sound stays exactly as it is. (No project kept, an older
  sample: rebuild it from the look pack as close to the parent as you can,
  watching `improve.parent_url`.)
- Skip the subject passes (`assets`): the subjects are the parent's. One
  `review` pass: check each note is done and nothing else moved.
- `render --project <improve.project>`, `check`, `save`. The summary lists
  each note and what you changed for it, in one line each.
- 9 Dec 2026, a review like a video's: a note may have `kind` (shot, text,
  sound, character, other), `box` (the spot the person marked, 0-1 of the
  frame), `frame` (the parent's frame at that time with the box in yellow:
  look at it first), `files` and `remember` (also a Guide rule now: keep
  doing it).
- 1 Jan 2027: `kind` is the app's guess; **the words win**. Each of `files`
  has a `look` to open: `like` = a reference the shot must plainly resemble
  (rebuild it, never paste it), `use` = the file (`made`) is in the shot.
- `review` answers `compare` (reference | before | now): open it first and
  fill in its lines in `passN.md`. Hardly any difference = not done.

### Retry from this step (18 Dec 2026)

When the brief has `resume`, a run of this sample stopped (the Hub stopped it for no news, or a person pressed
**Retry from <step>**) and this run carries on from it. `resume.do` says what came back from its checkpoint: the
script (`script.md`, keep it word for word), the voice and the sound (`voice` and `sound` return at once), the shot
list (`build/recipe.json`) and, when the stopped run had started the visuals, its Remotion project in `resume.project`
with its asset and review notes. Make only what is missing: no new script, no new voice, no asset passes for subjects
already drawn; `npm install` in the project and go on from the shot it was on. Nothing kept (`resume.do` says "as
new") = make the sample as new from the same idea and options. Say in the summary that it carried on from the
stopped run (`resume.auto` = the Hub retried it by itself).

Every run keeps its own checkpoint as it goes (`voice`, `sound`, each `review` pass and the start of `render` call
`checkpoint`, best effort): nothing to do for it, and a failed checkpoint never fails the sample.

### Space is 3D (23 Dec 2026)

When the brief has `space_3d`, the whole sample is real 3D: follow `CLAUDE.md` › Look: 3D (it applies to samples). Open
its `floor` pictures (the least it may look like), read `earlier_worlds`, write `$W/build/world.json` for a world of its
own, and build every shot in `<Space3D>` with its `lens`. `review` and `render` refuse a flat shot, a missing lens or an
earlier video's world.

### The floor (9 Dec 2026)

When the brief has `floor`, the person approved a sample as the floor: watch
`floor.clip` and the stills in `floor.stills` before you plan. When
`floor.project` is set it is unpacked in `$W/project`: **build in it** (keep its
kit, characters, animals, sets, components and caption style; write this
sample's own scenes; its subjects need only one comparison pass). No project
(an older sample): rebuild its look from the clip first, then build on it. Your sample
must be at least that good (drawing, people and animals, light, motion,
captions, sound) and better where you can. It is a minimum, never a
template: a different topic gets its own story, sets, shots and layout;
never copy its script, shots or captions.

### Trying a ready style (30 Dec 2026)

When the brief has `trial`, the person tries a library style on this channel and will compare this sample with the
channel's own. Follow `trial.do`. `claim.json` already holds the Guide as it would be with the style, `floor` is the
**style's** approved sample, and `trial.look_options` (Texture, Space, Camera, Movement, Extras) win over the channel's
from `has_work`. The Musts, cast, voices and story are the channel's own. When a Must cannot be kept together with the
style, keep the Must and say so in the summary.

## 2. The script

`python3 tools/sample_run.py step $SAMPLE writing_script`

**The person's own story (31 Dec 2026).** The `idea` has no length limit: it can
be one line or a whole story with its people, places, shots and lines. When the
brief has `story`, read ALL of `$W/idea.md` first (in parts when it is long:
`wc -c`, then `sed -n`). It is the person's brief for this sample: what they say
about people, places, looks, order, lines and mood is followed as written, and
wins over your own choices (the safety rules and the Guide's Rules still hold).
A sample is still ~30 s: tell the part they ask for, else the opening of their
story up to its first strong moment, and never squeeze the whole story into 30
seconds. The words can be in any language; the script stays in the Guide's
language. `--title` is a short name for it (3-8 words, at most 120 characters),
never the story itself. In `--summary` say which part you made; anything of
theirs you left out, and why, is its first sentence (the chat shows it beside
the sample). Never make another story in place of theirs: `CLAUDE.md` › the
person's story is the story says what to do with known characters, and when to
stop before the voice (`python3 tools/sample_run.py fail $SAMPLE --error "<what
you will not make, and why>" --suggestion "<the nearest version of their story
you would make>"`).

`reuse` set → its `script` and `title` as they are. Else the person's `idea`,
else a topic this channel would make. Write the first ~30 s the way the
Style's `Script` says videos open (its pattern, never the reference's words),
in American English, ~70–80 spoken words. Write `$W/script.md` by voice mode:

- `cast`: a `## Cast` list, then `L001 NAME: …` lines from the cast only;
- `voice`: add `{"key": "narrator", "name": "Narrator", "voice": {"voice_id":
  "<options.voice.voice_id>", "name": "<its name>", "source": "sample"}}` to
  `snapshot.cast` in your local `$W/claim.json` only; every line `L001
  NARRATOR: …`;
- `none`: `[visual only] S1 0–6 s: …` beats with their on-screen text.

People (13 Dec 2026: a sample casts like a video; the brief's `people` says
who is available): for every person the story needs, in this order,
1. the channel's own cast character who IS that person (`characters.json`,
   `<LibraryActor>` with `castActor` and `lipSync`; a cast member plays only
   themselves);
2. else a **Repertory** character, the shared character library
   (`$W/repertory.json`, when its `supporting_repertory` is on): write the
   people to `$W/people.json` (`[{"name", "kind": "new", "role", "look"}]`,
   the cast ones `"kind": "cast", "cast_key"`) and run
   `python3 tools/repertory.py people $W/people.json --cast $W/characters.json
   --repertory $W/repertory.json --out $W/people.ready.json`: each one it
   gives `kind: "repertory"` is played by that `character_id`. Copy their
   files into the kit once it exists: `python3 tools/repertory.py fetch
   <channel_id> --out $W/repertory.json --public $W/kit/public`, then draw them
   with `<LibraryActor>` and `cast.ts` `repertoryActor(repertory, characterId,
   moves)` (call them by the story's name; a speaker gets the sample's voice
   for that line). Never mark someone `new` whom the Repertory can play;
3. else (no switch, nobody near, a costume or animal role) draw them in code
   in the Style.
The same person keeps one character, and one character never plays two
people. Say in the summary who played whom. **Move them the way the story needs, not only
their stored actions** (`CLAUDE.md` › People move freely): free `pose` moves
with keys (sit, reach, lie down, ride, swim, duck…), walks, gestures while
they talk, and look at the stills of every posed shot before the render. Animals, objects and places you draw in code
in the Style.

## 3. Voice and sound

```bash
python3 tools/sample_run.py voice $SAMPLE
```

Exit 4 with `voices_to_make` (cast mode): design each voice with ElevenLabs
Voice Design from the character, save it with `bin/hub cast_set_voice
channel_id=<channel> character_key=<key> voice_id=<id> source=auto
name="<name>"`, put it in `$W/claim.json`, run `voice` again. Never a Voice
Library voice.

With SFX on, write the cues that matter to `$W/sfx/cues.json` (`[{id, at_s,
type, cue, description, length_s}]`), then:

```bash
python3 tools/sample_run.py sound $SAMPLE --music-mood "<the Style's Sound in two or three words>" --feel "<the look and sound feel>" \
    --music-style "<THIS sample's music in one sentence: its place, era, instruments, what it carries>"
```

With Settings › Music on ElevenLabs the sample gets its own music made from
these words (13 Dec 2026; it used to be the same bed made in code every
time); code makes it only when ElevenLabs cannot. Write `--music-style` from
this sample's story, never the same words twice.

## 4. The picture

`python3 tools/sample_run.py step $SAMPLE building --detail "<what you are drawing>"`

1. **Write the shot list** in `$W/build/recipe.json` (`schema:
   "ytch.recipe/1"`: hook, shots with `start_s`/`end_s` on the voice timeline,
   motion, look, text, sound) and check it: `python3 tools/reference.py
   recipe-check $W/build/recipe.json`. One shot per line or faster, as the
   Pacing says.
2. **Draw the main subjects first, in the kit** (each animal, person or
   object the shots need, the backdrop, the card and infographic templates,
   the caption component), the way the Style's `Look` and `How to build` say.
   A subject from the last sample (the look pack) is your starting point:
   make it better, never start it again. Draw like an illustrator: the real
   anatomy and silhouette (an orca's eye patch, saddle patch, white belly and
   chin, a shark's gill slits and countershading), the outline weight, the
   two-tone shading, highlights, marks and texture the reference has.
   List them in `$W/build/assets.json` (`[{"name": "orca", "ref": "<its crop
   or a key frame URL from Reference frames>"}]`) and add an `Assets`
   composition: one frame per entry, in that order, the subject big on its
   backdrop. Then:

   ```bash
   python3 tools/sample_run.py assets $SAMPLE --project <project dir> --pass 1
   ```

   Each `assets/pass1/<name>.png` is the reference (left) next to yours
   (right). Open every one at full size; in `pass1.md` write, per subject,
   what is weaker than the reference and what you change; change it. Best:
   `--pass 2` and `--pass 3`, the same again. `review` refuses until these
   passes are written.
3. **Fonts:** load the Style's fonts from npm (`@fontsource/<family>`, files
   in the project, so the render needs no network). Write
   `$W/build/fonts.json`: `[{"family": "Raleway", "loaded": true}]`; when a
   family cannot be loaded, use the closest one you have and write
   `{"family": "Raleway", "loaded": false, "used_instead": "Montserrat"}`. The
   sample is never failed for a font: `save` tells the person.
4. **Build the shots** from those pieces in `src/this-video/`. Composition
   `Sample`, 1920×1080 (1080×1920 when the Guide says vertical), everything
   driven by the frame number, never more than 3 flashes in a second.
   **People move with their own bodies** (13 Dec 2026, Horror sample 4: a girl
   slid across a field with her feet still, a dad's tea cup sat on top of his
   hand):
   - A person who goes somewhere WALKS or RUNS there: `motion` `walk_to` /
     `run_to` (or `enter` / `exit`), or a `pose` / `puppet` move with `x` for
     riding, swimming, crawling. Never move a character by animating the
     `SpaceItem`'s `x`, a div's `left` or a `transform` around it: `render`
     scans the window first and stops (exit 4, with the times) when a person
     travels with no walk. A camera move you wrote yourself goes on a div with
     `data-camera` so it is not taken for a slide.
   - Something in a hand is HELD: a `hold` move (`hold` / `carry` /
     `take_out` / `put_down` / the phone kinds) or a pose's `attach` on
     `hand_r` / `hand_l`, with the prop in `heldProps`. The hand closes on it
     and is drawn in front of it; never draw the cup, torch or book in the
     scene over the hand.
   - Every shot over 3 s where a person is on screen: their body does
     something (a gesture on the stressed word, a turn to the other person, a
     step, a sip, a look away), not one pointing arm held for seconds.
5. **Look, then fix:**

   ```bash
   python3 tools/sample_run.py review $SAMPLE --project <project dir> --pass 1
   ```

   It renders a still of every shot, a contact sheet, and the same stills under
   the reference frames (`ref/sheet.png`). Open both sheets. In `pass1.md`
   write, per shot, what does not yet look like the reference (line, colours,
   depth, light, caption, how full the frame is, how big the subject is) and
   what you change. Change it. Best: `--pass 2`, the same again.
   `$W/build/shots.json` (per shot: size, people and boxes with each person's `moves`: what their body does, texts and boxes)
   lets `tools/shot_check.py` point out text out of its box and empty frames:
   advice, never a gate.

## 5. Render, check, save

```bash
python3 tools/sample_run.py render $SAMPLE --project <project dir> [--vertical]
python3 tools/sample_run.py check $SAMPLE
```

`check` exit 4: fix the one thing it names (the mix → `sound` again; the
picture → the project, then `render`), check again. Then:

```bash
python3 tools/sample_run.py save $SAMPLE --title "<title>" --summary "<2–4 sentences>"   # also keeps the project (Improve starts from it)
python3 tools/look_pack.py push <channel_id> --kit $W/kit --guide $W/claim.json --made-by sample --guide-version <the Guide version>
```

The summary, for the person: what you followed from the Style, what you
changed after looking at your frames, anything in the Guide you could not
follow and why, and one question that would help the next sample ("Should the
captions be bigger, like the reference?").

## 6. On failure and on stop

Anything you cannot fix (a line with no audio, a voice not in the account,
ElevenLabs out of credits, a render that keeps failing): `python3
tools/sample_run.py fail $SAMPLE --error "<what failed>" --suggestion "<what
the person should do>"`. Exit 3 anywhere: `python3 tools/sample_run.py stop
$SAMPLE --at <step>`.
