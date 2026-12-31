# Task: reference videos (production, contract 21)

`tasks/production-worker.md` sends a claimed card here when `get_episode`
says `mode: "reference"`: a video of a channel in **Reference mode**. Its
pinned **Studio Guide is the rulebook** (Snowy Studio: its Look is followed, the rest is direction,
`CLAUDE.md` › Snowy Studio: the Guide is direction, not a cage) (`docs/WORKER_CONTRACT.md`
§3.12). Do the card's one stage below, then go back to
`tasks/production-worker.md` › "4. Finish" (`finish_stage`, the suggestion
on a failure, the next card, `finish_run`).

**The path:** `topic → script → [a person, unless the channel auto-approves scripts: "Script ready"] → voice →
build [→ a person: "Sample ready"] → render → qc → review`. No plan or plan check. **9 Dec 2026: a full video is
made like a long sample** (`tasks/studio-sample.md` is the method): it starts from the **floor** (the sample the
person approved) and is built chapter by chapter, kept on the Hub between runs, always at Best quality (1080p).

**What decides what — only the Guide:**
- **Ignore** Style Lab looks, Craft Lab techniques, channel skills,
  `LESSONS.md` and `TASTE.md` for these videos (`get_episode.techniques`,
  `skills` and `variant` are not used). The channel DNA's narrator voice is
  not used either: voices come from the Guide's cast.
- **Each aspect** (hook, pacing, motion, look, text, sound) follows **the
  reference that owns it** in the pinned Guide; an aspect nobody owns
  follows the channel kit's default.
- Then the Guide's **rules**, the **lessons learned** (`learned`, with this
  video's own `this_video` ones), the **basics** and **style**, and the
  **golden recipe** when there is one (aim for it). The Guide's `golden.floor`
  (9 Dec 2026) is a sample the person approved: watch it (`url`); this video is
  at least that good, with its own story and shots (a minimum, never a template).
- Who wins: the safety rules (`CLAUDE.md`), then a person's notes and review
  comments on this video, then the Guide's rules and lessons, then the
  owners' techniques, then the golden recipe, then the kit.
- **Fonts** (contract 20) still apply: the people's `fonts` beat the kit's.
- References give **techniques only** — never their footage, characters,
  logos, music or fonts. Never a real person's likeness or voice.

## Redo video (hub batch 4)

A card whose `get_episode` → `video_version.n` is 2 or more is a **Redo
video** version (a human note `Redo video V<n> (from: …)`): run
`python3 tools/redo_video.py plan work/episode.json --stage <stage>` first
and follow `tasks/production-worker.md` › "Redo video" — the pinned Guide
is the channel's current one (`video_version.guide_version`), `build` makes
every scene again, `sfx` / `music` change only that audio on the previous
version's picture, and the earlier version and its YouTube upload are never
touched.

## 0. The snapshot

```bash
EP=<card id>; W=work/$EP; mkdir -p $W
bin/hub get_episode episode_id=$EP > work/episode.json
python3 tools/reference.py snapshot work/episode.json --json $W/guide.json
```

`$W/guide.json` has every aspect's owner (`source: reference` with its
`analysis` and `recipe`, or `source: kit`), the rules and lessons, the cast
with each voice, `subtitles` (on/off), the sample state and note, a person's
`voiceover`, and the kit (`kit.style_kit_url`; the channel's kit folder is
in `kits/README.md`; a channel with no kit gets the base kit once, as in
`tasks/production-worker.md` › "A channel with no kit"). Read
`work/episode.json` → `notes` (a Send back, Rewrite or Redo note says
exactly what to change) and `review.comments` on a feedback round.

- **The look pack** (`CLAUDE.md` › Snowy Studio: look packs): before building, `python3 tools/look_pack.py pull
  <channel_id> --kit <the kit dir> --guide work/episode.json --json $W/lookpack.json` (the kit dir is `$W/kit` for
  a Quick Start video, else `kits/<slug>/`). Quick Start: copy `kits/quick-start/` into `$W/kit` first, then pull:
  `same_look` / `starter` with nothing in `changed` → the theme and the characters are already in the style's
  look: do not write them again. After the build: `push … --made-by reference`. This video's scenes go in
  `src/this-video/`.

- **A video in a library style's look (Hub 107, 15 Dec 2026).** When `work/episode.json` → `look` is set (a person
  picked a library style for THIS video only), take ONLY the look from it: `look.look` (its Look, Palette, Fonts,
  Depth and light) replaces the Guide's Style keys of the same names, and `look.look_options` (texture, space)
  replaces the channel's Texture and Space. Everything else is the channel's: the cast and its rigs (always the
  channel's own characters, drawn in the style's line and palette), voices, camera, pacing, motion, sound, on-screen
  text, rules, lessons and the floor (the floor's quality bar and craft; only its look gives way). `look.pack.url`
  (a `.tar.gz` of the style's look pack, public) may be downloaded into `$W/stylepack/` and used for its theme,
  palette, textures, sets and props, never its characters or `src/this-video/`. Never `look_pack.py push` for such a
  video (the channel's own pack stays the channel's look), and say in the stage note which look it used. `look` null
  = the channel's Guide, as always.

- **Look: 3D** (`CLAUDE.md` › Look: 3D): when `python3 tools/space_3d.py on --channel <channel_id> --episode
  work/episode.json` says on, every shot is real 3D. Before the shot list: `space_3d.py brief --channel <channel_id> --episode
  <the card's id>`, then `$W/build/world.json`; a long video may visit several places, all its own. `handoff.py finish` checks it.

- **Look options** (`CLAUDE.md` › Look options): this channel's Texture, Space, Camera, Movement and Extras from `bin/hub has_work` → `look_options`, used as direction.

## Quick Start videos (Snowy Studio)

A card with a person's note that starts **"Quick Start video"** was made on the Quick Start page: an idea, a
ready-made style (this channel is that style's channel, "Quick · <style>"), a shape, a length and a quality.
Everything below still applies; the note decides these four things (it wins over Basics):

- **The look** is the Guide's Style section (Look, Characters, Motion, On-screen text, Sound, Avoid, Palette,
  Fonts). Follow it closely: it is the whole point of the style.
- **The kit: `kits/quick-start/`, shared, never pushed.** A Quick Start channel ("Quick · <style>") never gets
  a kit of its own and nothing is ever committed or pushed for it ("A channel with no kit" does not apply).
  For each video: `rm -rf $W/kit && rsync -a --exclude node_modules kits/quick-start/ $W/kit/ && (cd $W/kit && npm
  install)`, then write `$W/kit/src/theme.ts` and `$W/kit/src/motion-theme.ts` from the Guide's Style (Palette
  colours, the two Fonts loaded with `@remotion/google-fonts`, line, texture, grade), and build, render and
  upload the video from `$W/kit`. `kits/quick-start/README.md` says what lives where.
- **People** (the note's "People" line): when it says to add them, do it at the start of the script stage,
  before writing: one entry per person the story needs (never a real person or a famous character; make an
  original one) in `$W/quick-cast.json`: `[{key, name, role, age, look, personality, speech_style}]`, where
  `look` describes them in this style (shapes, colours from the Palette, clothes, one prop). Then
  `bin/hub quick_cast_add episode_id=$EP people=@$W/quick-cast.json`, `bin/hub get_episode episode_id=$EP >
  work/episode.json` again and redo the snapshot: the video is now pinned to the Guide with these people. They
  are designed by Claude in the style (`appearance: new`); never parts sheets. Their voices are made as
  for any cast member without one.
- **Shape:** "VERTICAL 9:16" means the whole video is 1080 × 1920: give the kit a vertical composition with the
  same theme, compose every scene for a phone (no reframed 16:9), `SafeBox` for text and `ShortsCaptions` (word by
  word, timed from the VO) inside the Shorts safe area, and render at 1080 × 1920. Otherwise 1920 × 1080.
- **Length:** the script aims at the note's length (about 150 spoken words a minute), within about 15 %.
- **Quality:** Fast draft: about one scene per 20–30 s, simple moves, one review pass. Good: as usual. Best:
  about one scene per 6–10 s, richer motion, and a still of every scene checked against the Style before the
  render.
- **Script check off:** the Hub moves the card from Script ready to Voice by itself; nothing to do.

## Script

- The card's story is the story: `CLAUDE.md` › the person's story is the story (known characters, what to leave out,
  when to stop and ask).
- A **multi-speaker script with speaker tags from the cast only**: one
  spoken line per id, `L001 NAME: …` (or `L001 [key] …`), in the channel's
  voice (basics, style, rules) and its length (basics "Length"; else 8–10
  min for a long video, 30–50 s for a Short). Start with a short `## Cast`
  list (who speaks). Tags in [brackets] are not spoken (`[show: …]`,
  `[pause 0.5]`). A character the story needs but the cast does not have:
  use a cast member instead and say in the stage note that the Guide could
  add one — never invent a speaker.
- **Places** (hub batch 1): `python3 tools/backgrounds.py fetch <channel_id>
  --out $W/locations.json --public <project>/public`; a scene set in one of
  the channel's backgrounds draws it with `<LocationScene>` and its people
  on the ground (`tasks/production-worker.md` › Backgrounds).
- **Look: 2.5D Depth** (contract 29): when `channel.look_depth` is on,
  every recipe shot gets a `depth` block and every scene is built on the
  depth stage (`tasks/production-worker.md` › Look: 2.5D Depth: fetch the
  backgrounds with `--depth`, `<DepthLocation>`, `<LitFigure>`,
  `<DepthFinish>`). Off: as before.
- **Snowy Studio first** (`CLAUDE.md` › Snowy Studio: the Guide is direction, not a cage): the Guide's
  Look is followed and the rest of it is direction. Channels in `bin/hub has_work` →
  `claude_draws_characters`: draw every person yourself in code in the Guide's Look (and the channel's accepted
  Character style first: `bin/hub character_style_get channel_id=<id>`, CLAUDE.md › Character style) and skip the
  On screen item below. Never a video with nobody on screen because the cast is empty or voice-only.
- **On screen** (contract 25): `python3 tools/characters.py fetch
  <channel_id> --guide $W/episode.json --out $W/characters.json`; every
  person shown is a cast member drawn with `<LibraryRig>`, a Repertory
  character, a person Claude designs (`appearance: new`; never one whose Look
  says voice only) or off screen (`tasks/production-worker.md` › Characters:
  the channel's cast); never the same character twice in one shot, a
  silhouette only as an art choice. 3 Dec 2026 (`CLAUDE.md` › Snowy Studio, 3 Dec 2026): Only Claude channels draw
  everyone in code; otherwise cast, then the Repertory (role match, else the nearest), else Claude draws the person in
  code — never a rig, draft or proposal, never the nearest cast member. Sets: Set design first (`tools/set_design.py`),
  nothing reused from other videos; shots pass `tools/shot_check.py` before the render. Every
  speaking person's mouth follows `lipSyncFor(line, fps, start)` (Rhubarb,
  else word times). **People move freely** (`CLAUDE.md` › People move freely):
  in every shot decide how each person moves for the story (free `pose` keys:
  sit, reach, lie down, ride, swim, climb…; walks; hands that talk; `hold`),
  never only standing with an expression; look at the posed stills before
  rendering — `tasks/production-worker.md` › New characters in a
  script, Lip sync.
- The **hook** follows the hook owner's analysis (its timings: first line by
  `first_voice_s`, the hook ending by about `hook_end_s`), the build-up and
  line lengths the pacing owner's.
- Check it: `python3 tools/reference.py script $W/script.md --episode
  work/episode.json --json $W/speakers.json` (exit 1 names every problem).
- Save: `upload_url file_name=script.md episode_id=$EP kind=script` → PUT →
  `log_asset kind=script`; **`bin/hub set_speakers episode_id=$EP
  run_id=$RUN speakers='<the speakers list>'`** (the Hub's preflight then
  shows the person "N voices will be created in ElevenLabs").
- **The scene plan** — reference videos have no Plan stage, so this short
  scene-by-scene visual plan is what the person reviews with the script.
  Write `$W/scene-plan.json`: `{"episode_id", "run_id", "scenes": [{"lines":
  "L001–L003", "shows": "…", "camera": "…", "on_screen": "…"}]}` — one scene
  per beat, in script order, every spoken line in exactly one scene
  (usually 6–20 scenes for a long video, 3–6 for a Short). `shows` is what
  we see (1–2 sentences, from the look and motion owners and the Guide's
  rules; the hook scene follows the hook owner's timings); `camera` the
  move (the motion owner's); `on_screen` only text that matters (a number,
  a label; subtitles are separate). Check it, then save it:
  `python3 tools/reference.py scenes $W/scene-plan.json --script $W/script.md
  --episode work/episode.json` (exit 1 names every problem), then `bin/hub
  save_scene_plan @$W/scene-plan.json`. `finish_stage` refuses a script
  without it.
- **Who is on screen** (Snowy Studio): `bin/hub set_cast_needs episode_id=$EP people=@$W/cast-needs.json`,
  one entry per person seen in the video, in order of first appearance: `{name, kind, cast_key?, role?,
  scenes}` — `kind` is `cast` (a channel cast member, with its `cast_key`), `repertory` (a Repertory
  character plays them) or `new` (nobody has a character for them yet); `scenes` = in how many scenes.
  A voice-only narrator is left out. The video panel and the card show it: "3 characters · 2 new".
  **Repertory first (4 Dec 2026)**, unless the channel is Only Claude: `python3 tools/repertory.py fetch <channel_id>
  --out $W/repertory.json`, then `python3 tools/repertory.py people $W/cast-needs.json --cast $W/characters.json
  --repertory $W/repertory.json --out $W/cast-needs.ready.json --episode $EP` and save **that** file. It casts every
  `new` person the Repertory can play (role match, else the nearest, else an everyday person such as a shareholder,
  a customer or a neighbour gets the least used Repertory adult or child): `kind: repertory` with `character_id` and
  `played_by`. Only a role that needs its own outfit or body (an astronaut, a knight, an animal), a main character
  (`importance: "main"`) or a person with a `reason` stays `new` (a real public figure: `"reason": "a real person,
  drawn as an original figure"`). Build draws each `repertory` person with `repertoryActor(repertory,
  character_id, moves)` in every scene they are in; never draw them in code instead.
- `finish_stage ok=true` → **Script ready** when the channel does not
  auto-approve scripts: a person reads the script with its scene plan, may add
  their own voice-over, then approves or asks for a rewrite (a rewrite runs
  this stage again; save a new scene plan). With auto-approve on (Hub 074, 9 Dec
  2026) the card goes straight on to Voice: the whole video is made while
  nobody watches, so write the script as if it were final.

## Voice

- **A person's voice-over** (`voiceover` set): only **align** it — download
  it, transcribe it with word timestamps (faster-whisper, as in
  `tasks/dna-draft.md`), match the words to the script lines, write the
  timeline in the `assemble` shape (`$W/vo/timeline.json`: lines and words),
  then the music and the mix as below. Never re-voice it.
- **Otherwise:**
  1. **Missing voices** (`voices_to_make` from `tools/reference.py script`):
     make each with **ElevenLabs Voice Design** from the character's age,
     accent, personality and speech style (never a real person). The calls
     as the ElevenLabs docs give them (checked 20 Nov 2026):
     `POST https://vlriwrwboanzghwydvuu.supabase.co/functions/v1/ytch-worker/el/v1/text-to-voice/design` with
     `{"voice_description": "<age, gender, accent, personality, speech style, recording quality>", "model_id": "eleven_multilingual_ttv_v2", "text": "<one of their lines, 100–1000 characters>"}`
     (`eleven_ttv_v3` is the other model it takes). The answer is JSON:
     `previews: [{generated_voice_id, audio_base_64, media_type, duration_secs}]`
     (note `audio_base_64`); listen to the previews, keep the best, then
     `POST /v1/text-to-voice` with `{"voice_name": "<channel> – <name>", "voice_description": …, "generated_voice_id": …}`
     → its `voice_id`. A 409 ("a generation for this preview is already in
     progress") → retry the call once. Save it at once:
     `bin/hub cast_set_voice channel_id=<id> character_key=<key> voice_id=<id> source=auto name="<name>"`.
     A voice a person picked from the shared library that is not in the
     account yet: add it first — a library voice is used only after it is
     added — with `POST /v1/voices/add/<public_user_id>/<voice_id>` (the
     library listing's `public_owner_id`) and `{"new_name": …}`, and save the
     `voice_id` it **returns** (it can differ from the library's) with
     `source=suggested`. Read `work/episode.json` again afterwards.
  2. **TTS line by line** (contract 24: `tools/eleven_tts.py`, which follows
     the docs and never leaves a line silent):
     `python3 tools/reference.py tts-plan $W/script.md --episode work/episode.json --json $W/vo/jobs.json`
     (exit 1: a speaker still has no voice), then
     `python3 tools/eleven_tts.py run $W/vo/jobs.json --out-dir $W/vo --clips-out $W/vo/clips.json --model <model> --fail-json $W/vo/fail.json`.
     It calls `POST /v1/text-to-speech/<voice_id>/with-timestamps?output_format=mp3_44100_192`
     (→ `mp3_44100_128` when the plan refuses) with `{"text", "model_id", "voice_settings"?, "previous_text", "next_text"}`
     — hub batch 3: each line's model is its speaker's (Studio › Guide ›
     Cast › Model), else the channel default (Guide › Voice model,
     `basics.voice_model`), else `--model auto` = the account's newest
     expressive model (`tools/eleven_tts.py models`; eleven_v4 > eleven_v3);
     never a Flash, Turbo or conversational model. On an expressive model
     (v3 and newer) the script's directions in brackets become audio tags
     (`[beat]` → `[short pause]`, `[whispering]` → `[whispers]`, a short
     delivery note as itself; a stage direction is dropped), so write them
     in the script where the delivery matters. Every clip is tidied
     (`tools/vo_tidy.py`): it ends after its last word (a trailing breath or
     the start of another sound is removed, never the word), fades out and
     gets a soft room-tone tail — `clips.json` points at the tidied `.wav`.
     The answer is **JSON, not audio**: `audio_base64` plus `alignment`
     (`characters`, `character_start_times_seconds`,
     `character_end_times_seconds`), turned into word times; every clip is
     checked for speech, and a line already made (same voice, model,
     settings, text and context) comes from the cache. Exit 5 = a line has
     no audio: fail the stage with the reason and the suggestion in
     `$W/vo/fail.json` — never go on without the voice. Never time-stretch
     or pitch-shift a voice.
  3. **Assemble** in script order: `python3 tools/reference.py assemble
     $W/vo/clips.json --gap 0.25 --json $W/vo/timeline.json --wav $W/vo/vo.wav`
     (the line starts and every word's time in the video: `vo_words` for the
     build and QC; `--wav` joins the clips into one `vo.wav` and refuses a
     missing or silent clip). Pauses: `"pauses": {"L003": 0.5}` in clips.json.
- **Music** (the sound owner's analysis: `music_bed`) — a person's music
  request first (Review › Add music, `music_requests`), otherwise the
  **music cues** (hub batch 3, as tasks/production-worker.md › Voice ›
  Music): decide from the script at most 3 moods (one when one mood covers
  the story) and a cue list (`python3 tools/music_cues.py plan <a plan
  with scenes> --length <s>` proposes one; write it to `$W/music/music.json`
  and `check` it), then `loops` (one 60 s ElevenLabs loop per mood, the
  channel's library loop first, the cost logged), `build` and `save`
  (Review › Music cues); a mood ElevenLabs cannot make is composed with code
  (`tools/music.py`). Never library music by yourself, never Freesound.
  `log_music_use` after the mix, with `python3 tools/music_cues.py uses $W/music/music.json --loops
  $W/music/loops.json` in the list (every ElevenLabs or own loop, so the credits name it). A music comment redoes only its mood's loop
  (`music_cues.py redo --at <s>`, `loops --redo`), then remix and mux.
- Mix and master with `tools/mixdown.py` (`mix --narration planned`, then
  `master`: −14 LUFS, true peak −1 dB); `mix` refuses a VO with no speech. Upload `vo` and `music` (`log_asset`), with the timeline
  as an `other` file and an `Voice: …` note (model, voices, who made which).
- `finish_stage ok=true` → build.

## Build

**Already built?** First, before anything else in this stage: `python3 tools/handoff.py resume --episode
work/episode.json --run $RUN --note "<what was made>"`. Exit 0 = an earlier run of this stage already uploaded this
round's Animation source after the card came to this stage (`stage_entered_at`; it failed or stopped only at the
hand-off, also before a Retry): the recipe is saved again, the stage is finished, build nothing. Exit 5 = build as
below.

**Sample first** (`sample.state == "pending"`, the channel's "Make a 30 s
sample first"): build only the hook and what follows it, 18–32 s
(`python3 tools/reference.py sample-window $W/build/recipe.json`), with the
same recipe and project as the full build; render it, upload
(`upload_url file_name=<ep>-sample.mp4 episode_id=$EP kind=sample` → PUT),
`bin/hub save_sample episode_id=$EP run_id=$RUN r2_key=<key> duration_s=<s>`,
then `finish_stage ok=true note="Sample ready: …"` → **Sample ready** (a
person approves it or asks for a redo; `sample.note` is the redo note: do
exactly that). Otherwise (no sample, or the sample was approved) build the whole video
**like a long sample** (9 Dec 2026). The person liked how samples are made:
light rules, the Guide's Style as the brief, the reference's frames looked at
full size, the subjects compared with them, your own stills looked at and
fixed. Do the same here, for every chapter:

0. **Where it stands.** `python3 tools/floor.py restore --episode
   work/episode.json --out $W/project`: `{"done": N, "of": M}` = an earlier run
   of this stage built chapters 1–N already: go on with N+1 in that project
   (`npm install` there). `{}` = a fresh build:
   `python3 tools/floor.py fetch --from work/episode.json --out $W/floor
   --project $W/project` gives the **floor** (golden.floor of the pinned Guide):
   its clip and a still every 4 s (watch them), and its **project** in
   `$W/project`: start from it (its kit, characters, animals, sets, components,
   caption style, camera language), with this video's own story and shots; it
   is a minimum, never a template (`do` says it). No floor, or no project: the
   channel kit and look pack as before (`look_pack.py pull`).
1. **`recipe.json` first** (`schema: "ytch.recipe/1"`, §3.12): `hook`
   (`end_s`, how it opens — from the hook owner), `shots` (every shot with
   `start_s`, `end_s`, what it shows, its camera move, `texts: [{text,
   at_s}]` on their spoken words from `$W/vo/timeline.json`, `hold: true`
   only for a planned still), `motion` (the motion owner's moves), `look`
   (the look owner's palette, kept with the kit's brand colours), `text`
   (`subtitles` from the Guide, the text owner's behaviour), `sound` (`cues:
   [{id, at_s, type}]` for the SFX, the sound owner's density). Shot lengths
   follow the pacing owner's `shots.avg_s` and `per_section`. Start from the
   approved scene plan (`work/episode.json` → `scene_plan.scenes`): the
   recipe's shots refine it, they do not replace what the person approved.
   `python3 tools/reference.py recipe-check $W/build/recipe.json`, then
   `bin/hub save_recipe @$W/build/save-recipe.json` (`{"episode_id",
   "recipe"}`).
2. **The Remotion project** from the channel kit and `'@motion'`
   (`pipeline/motion`) as a **starting point** (`docs/ART_DIRECTION.md`:
   restyle toward the Guide's Look, gradients, glow, blur, soft shadows, rim
   light and grain when they serve the frame; the pinned toolchain of
   `tools/toolchain.py`): every shot of the recipe, never a raw pop (eased
   entrances ≥ 6 frames), subtitles only when the Guide turns them on,
   the people's fonts. **SFX only from ElevenLabs** through `tools/sfx.py`
   (`fill`, then `log`), exactly as in `tasks/production-worker.md` › Sound.
2b. **Chapter by chapter** (the recipe's shots in chapters of 30–45 s, on
   their lines): for each chapter, like a Best sample: draw what is new in it
   (a new animal, person, place, chart) and compare it with the reference
   crops and the floor's stills, up to three times, fixing what is off; then
   shoot its stills (`python3 tools/stills_review.py shoot … --frames <the
   chapter's frames>`), write what is weak, fix it, shoot again (two passes),
   and `python3 tools/ref_review.py run` against the Guide's frames. Then keep
   it: `python3 tools/floor.py keep --episode work/episode.json --project
   $W/project --done <N> --of <M>`. When this run has used most of its time
   (about 25 minutes in this stage) and chapters are left: `bin/hub
   release_episode episode_id=$EP run_id=$RUN note="Build: chapters 1–N of M
   done"` and end the run; the next run goes on from step 0. Never a lower
   quality to save time: always 1080p, every chapter looked at twice.
3. **Compare before the full render:** render 6–10 stills across the video
   (`npx remotion still … --frame=<n>`) and compare them with the owners'
   analysis numbers: average shot length (the recipe's vs `shots.avg_s`,
   within ±25 %), the palette (the stills' main colours vs `look.palette`),
   the text size (text height ÷ frame height vs `type.size_ratio`). Then
   **look at the stills** (`python3 tools/stills_review.py shoot …`, full
   size): judge each against `docs/ART_DIRECTION.md` › 2 and fix what is
   weak. Fix any big gap first and say what you compared in the stage note.
   Then **share the stills** (4 Dec 2026: the video page's Overview › Visuals
   › Shots shows each shot's still): `python3 tools/share_stills.py --episode
   work/episode.json --stills $W/review/pass1 --recipe $W/build/recipe.json
   --sets $W/build/sets.json --set-stills <the set stills folder>`
   (the last pass's folder; one still per shot, a failed upload is only a
   warning; 10 Dec 2026: `--sets`/`--set-stills` fill the page's Visuals ›
   Sets with the sets you designed and their wide / medium / close stills). **Then scan the whole timeline** (6 Dec 2026: one still per shot
   missed six empty stretches between them): `python3 tools/stills_review.py
   scan --project $W/project --composition <Comp> --out $W/review/scan
   --recipe $W/build/recipe.json --build $W/build` (a small frame every
   0.5 s, one browser). Exit 1 names each empty stretch and its shots: fix
   those shots and scan again until it passes. The hand-off refuses an
   empty stretch in `build/scan.json` (exit 3).
4. **Finish through `tools/handoff.py finish`**, as Animation does today:
   write the recipe's shot list as `$W/shots-build.json`, then
   `python3 tools/handoff.py finish --episode work/episode.json --run $RUN
   --source $W/project --shots "$W/shots-*.json" --sfx-cues work/sfx_cues.json
   --sfx-dir work/sfx --stems work/stems --note "<the stage note>"`. It
   uploads every output, checks them on the Hub and calls `finish_stage`
   (→ render), or fails the stage with its own suggestion when an upload
   did not reach the Hub. **Exit 3 (`fix_first`)**: something is missing
   here (e.g. `work/sfx/fill.json`: run `tools/sfx.py fill`); nothing was
   sent and the stage is still yours: make it and run finish again. Only
   if this run cannot make it, fail the stage with that message (4 Dec
   2026: failing first and handing off after left the card "Build failed").

## Render

As `tasks/production-worker.md` › Render (unpack the build's
`animation_source`, render the whole video, the thumbnail in the Heading
font, `log_asset kind=render` and `kind=thumbnail`, the publish kit), with
no plan: the recipe is the shot list. `finish_stage ok=true` → qc.

## QC: the safety gates only

```bash
python3 tools/measure.py audio work/render.mp4 --json $W/qc/audio.json
python3 tools/reference.py qc work/render.mp4 --episode work/episode.json --audio $W/qc/audio.json \
    --recipe $W/build/recipe.json --words $W/vo/timeline.json --cues work/sfx_cues.json \
    --narration planned --vo-stem work/stems/vo.wav --json $W/qc/safety.json
```

Only these are hard gates: loudness −14 LUFS (± 1) and true peak ≤ −1
dBTP; photosensitivity (≤ 3 flashes in any second); no frozen frame of 4 s
or more; no frame drawn as a repeated grid (`render.tiled`, 4 Dec 2026: a
tiled render is fixed by rendering those chunks again, never by re-mixing); no silent planned SFX cue; text on its word within 0.3 s when the
Guide turns subtitles on (16 Dec 2026: only the subtitles: `shots.json` texts with `kind: "subtitle"`; labels, plates,
cards and stamps are design, never this gate; any script, Bangla included); and (contract 24) **speech present**: every
spoken line's voice is in the final mix (`audio.speech_present`). Every other gate (question and promise times,
beat gaps, labels, energy, plan adherence) is skipped. A failed safety gate
is a technical problem: fix it **once** (a new render, `log_asset
kind=render`), measure again. **Empty frames never fail a video** (6 Dec 2026: the Bezos video failed QC three times on them). In order:
(1) the real fix, once: open the newest `Animation source:`, put the subject on screen through each empty stretch (the
gate names the times; the shot's people, chart, document, map or object from its first frame to its last: no late
entrance, no early exit, no gap between beats), re-render only those chunks, concat, mux, measure again;
(2) whatever is still empty (or no time is left for (1)): `python3 tools/frame_check.py patch work/render.mp4 --out
work/render-filled.mp4` (each stretch filled with the nearest frame that has content under a slow push; the sound is
kept), `log_asset kind=render`, measure again, and add one review note per filled stretch ("Filled automatically:
check this moment"). `render.empty_frames` is then ok: never `finish_stage ok=false` for empty frames.
Then save the QC report (`schema: "ytch.qc/1"`,
one check per safety gate, `bin/hub save_qc_report`), and `finish_stage
ok=true` → Review. Still failing after the one fix → save the QC report anyway (every check,
`ok: false` on the failing ones: the video page shows it as a checklist),
then `finish_stage ok=false` with a suggestion (`retry`, or `send_back` to
`build` / `voice` / `render` with the exact fixes).

## Send back, feedback, failures

A feedback round from the new Review page (4 Dec 2026): run `python3 tools/review_media.py prep work/episode.json
--out <kit>/public/review --json work/review.json` and follow each comment's kind and files exactly as
`tasks/production-worker.md` › Revision rounds says (Use this / Make it look like this, voice line, text, timing, cut,
scope, remember, pending screenshots, and "Show me the changed shots first" → `bin/hub stills_check_save` before the
hand-off). The hand-off's craft gate (brief, sets, shots with stills: no empty frame, no bad text) applies to every
Build, the first one included, with the whole-timeline scan (`build/scan.json`); QC's `render.empty_frames` gate
checks the render and fills what is left (never a failed QC for it).

**A big round is never a reason to fail, and neither is a kit missing from this repo** (5 Dec 2026: the Bezos
video's round 2, a full restyle and about 40 shot changes, failed with "too large for one automatic run, and the
channel's kit is not in the worker repo"). A person's feedback is the work; do all of it:

- **Where the project comes from**, in this order: the previous round's `Animation source:` note (download it and
  unpack it: that IS this video's project, kit and `src/this-video/` included); else `tools/look_pack.py pull` (the
  channel's look pack); else the base kit ("A channel with no kit"). Never stop because `kits/<slug>/` is not in
  the repo: reference channels and Snowy Studio channels keep their look in the Hub, not here.
- **Work in parts across runs**, like Animation's chapters (`tasks/production-worker.md` › Work in the plan's
  chapters): list the comments' changes, group them by scene (M parts; a full restyle is part 1: theme, palette,
  sets, then the scenes in order), and do as many parts as fit in about 35 minutes. After each part keep the SFX
  (`tools/sfx.py keep`), pack the project (no `node_modules`, `build/`, renders) as
  `work/<ep>-build-partN.tar.gz`, upload it (`kind=animation_source`, `episode_id`) and add the note
  `Build part N/M: <publicUrl> — <what this part changed>`. Time up with parts left: `bin/hub release_episode
  episode_id=$EP run_id=$RUN note="Build: N of M parts done (round R)."`, `finish_run`, stop; the release fires
  the next run, which downloads the newest `Build part N/M:` of this round and goes on from part N+1.
- **Every part done:** the stills of every shot, the craft gate, then the hand-off as usual (`Animation source:`).
- Fail only for what you truly cannot do (a service that is down after its retry, a file that cannot be read), with
  the suggestion; never for the size of the work.

A reference video's suggestion targets are `script`, `voice`, `build` or
`render` (`qc` only as a retry) — never `plan` or `animation`. Pictures and
SFX are fixed in `build`, narration in `voice`, words in `script`. A
feedback round changes only what its comments ask (revision rounds, as in
`tasks/production-worker.md`); a lesson the person wants kept belongs in the
Guide — say so in your reply to the comment ("Add it in Studio to keep it
for every video").
