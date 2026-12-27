# Task: reference analyze (Reference Studio, contracts 21 and 22)

Started by the Hub when a person adds a reference video in a channel's
**Studio** (or presses **Analyze again**). The fire text is exactly
`studio_ref <uuid>` (`tools/routing.py` checks it; `tasks/style-analyze.md`
routes here). Read `CLAUDE.md` first; the contract is
`docs/WORKER_CONTRACT.md` §3.12, with §3.13 (contract 22: progress and
cancel).

**What you make:** the reference's measured **techniques** — hook timings,
shot lengths (average and per section), the cut list, motion moves, palette
hexes, type, text and sound behaviour, and a short recipe — and, most
important (8 Dec 2026, Hub 067), the **style bible** (2b): the reference
written up the way you would brief an editor who must make videos that look
and feel like it. The bible becomes the channel's Guide Style: the brief every
sample and video of this channel follows. One reference must be enough for a
first sample that looks like it.

Never its footage, characters, logos, music or fonts in a video. You never
keep the video: every local copy is deleted at the end, also when you fail or
are told to stop. A few frames (contact sheets) are kept as the bible's
`frames`, for Claude's own eyes when it builds (never shown in a video).

## 0. The reference id

```bash
REF=<uuid>                      # from the payload, nothing else
W=work/ref-$REF && mkdir -p $W
RUN=$(bin/hub start_run task_name=reference-analyze | tr -d '"')
bin/hub reference_claim reference_id=$REF session_url=<this session's https link, if you have it> > $W/claim.json
CLAIM=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["reference"].get("claim_id") or "")' $W/claim.json)
```

A refusal (not uploaded, removed, already analyzed, or "A person cancelled
this analysis") → stop: `bin/hub finish_run run_id=$RUN result="Reference
$REF: nothing to do (<the refusal>)."` The claim answers the reference
(`filename`, `size_bytes`, `claim_id`), its `file_url`, the channel and the
current Guide (`guide.body`, `guide.references` with who gives which aspect
now).

## Progress and cancel (contract 22, every step)

The person watches a bar on the reference card and can press **Cancel**
(or **Remove**) at any time. So at the start of **every** step below, report
it with `tools/progress.py` — it sends the step and the percent of the whole
analysis (`docs/WORKER_CONTRACT.md` §3.13) and asks the Hub whether to go on:

- exit code **0** → go on (also when the Hub could not be reached: progress
  never stops the work by itself);
- exit code **3** → **STOP** (a person cancelled or removed the reference,
  or a newer analysis took over): go straight to **6. Stopped**. Never
  ignore it, never finish the step first.

An empty `$CLAIM` (a Hub before v23) skips every report; the rest is the same.
In a step that takes more than a minute, report again with `--part` (how far
into the step, 0–1) and a short `--detail` whenever you can.

## 1. Download (any size) — `downloading`

Check the free disk first (`df -k work`; the file is `size_bytes`). Stream
it, never into memory; the tool reports the bytes about every 15 s and
checks for a cancel each time:

```bash
python3 tools/progress.py download "$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["file_url"])' $W/claim.json)" $W/video \
  --ref $REF --claim "$CLAIM" --size <size_bytes>
ffprobe -v error -show_entries format=duration:stream=codec_type,width,height,r_frame_rate -of json $W/video > $W/probe.json
```

Exit code 3 → **6. Stopped**. Exit code 1 (it failed 3 times), or no video
stream → **5. On failure**.

## 2. Measure

1. **Cuts, shots, motion, palette:**
   `python3 tools/progress.py ref $REF $CLAIM measuring_cuts` (exit code 3 →
   **6**), then `python3 tools/analyze_video.py $W/video $W/out` (cuts from
   frame differences; per-shot camera moves; palette). Cross-check the cuts
   with ffmpeg scene detection:
   `ffmpeg -i $W/video -vf "select='gt(scene,0.3)',showinfo" -an -f null - 2>&1 | grep -o 'pts_time:[0-9.]*'`;
   where they disagree, look at the frames around the cut and keep the
   right one. Between the two:
   `python3 tools/progress.py ref $REF $CLAIM measuring_cuts --part 0.6 --detail "<n> cuts found"`.
2. **Frames:** `python3 tools/progress.py ref $REF $CLAIM sampling_frames`
   (exit code 3 → **6**). Look at the contact sheets and a few frames around
   the first 10 s (`ffmpeg -ss <t> -i $W/video -frames:v 1 $W/f-<t>.jpg`):
   when the first on-screen text appears, how text moves and where it sits,
   its case and weight, its height as a share of the frame (`size_ratio`).
3. **Hook timings:** `python3 tools/progress.py ref $REF $CLAIM measuring_hook`
   (exit code 3 → **6**). `first_cut_s` (the first cut),
   `first_text_s` (first on-screen text, or null), `first_voice_s` (first
   speech: transcribe the first 60 s with faster-whisper as in
   `tasks/dna-draft.md`, or `ffmpeg … silencedetect`; null when nobody
   speaks), `hook_end_s` (where the hook ends: the first beat change, the
   title, or the end of the opening question — say why in the recipe).
4. **Sound:** `python3 tools/progress.py ref $REF $CLAIM measuring_sound`
   (exit code 3 → **6**). Extract the audio (`ffmpeg -i $W/video -vn -ac 2
   -ar 44100 $W/audio.wav`) and run `python3 tools/measure.py audio
   $W/audio.wav --json $W/audio.json`: loudness and the transient events.
   `music_bed`: is there music under the voice (listen to a few quiet
   passages); `sfx_per_min`: counted transients that are sound effects, per
   minute.
5. **Start the JSON from the numbers**, then fill the rest:
   `python3 tools/progress.py ref $REF $CLAIM writing_analysis` (exit code 3
   → **6**), then `python3 tools/reference.py analysis-from-report
   $W/out/report.json --hook-end <hook_end_s> --json $W/analysis.json`. Add
   `hook.first_text_s`, `hook.first_voice_s`, `type`, `text.behaviour` (and
   `words_per_card`, `on_word`), `sound` and `recipe`: 3–8 sentences a
   builder can follow ("Cold open on the answer in 0.5 s; shots of about 2
   s, faster in the hook; slow push-ins on talking shots; one to three
   yellow words at a time on the spoken word; a whoosh on hook cuts; a soft
   music bed under the voice."). Describe **how** it is made, never what is
   in it (no names, characters, logos, brands, song titles).
6. Write the **style bible** (2b) into `$W/analysis.json` → `bible`.
7. `python3 tools/reference.py analysis-check $W/analysis.json` must say
   `"ok": true`.

## 2b. The style bible — this is the job

Watch the reference closely: the contact sheets, then 20–40 full-size frames
across the whole video (the opening, every kind of shot, a caption on screen,
a card or infographic, the ending), and a few seconds of motion around some
cuts (`ffmpeg -ss <t> -t 3 … -vf fps=10,scale=480:-1,tile=6x5`). Listen to the
first minute. Then write `bible.fields`, in plain English, **concrete enough
that someone who never saw the video could rebuild its look**: sizes in px at
1080p, hex colours, seconds, percentages, what is drawn and how, what moves and
how. Never vague ("cinematic", "engaging"): say what makes it so.

| Field | What to write |
|---|---|
| `Look` | Drawing style (line weight and colour, fills, shading tones, texture), how subjects are drawn (proportions, side or front, cute or realistic), backgrounds (gradient stops with hex, skies, sets), the palette with hex and what each colour is for, recurring devices (paper cards, polaroids, maps, silhouettes, checklists, infographics) and how each looks. |
| `Animation` | Cut-out, rig or frame by frame; how subjects move (drift, bob, wiggle, speed); how cards, icons and infographics enter (slide, drop, stamp, tick, count up); transitions (hard cut, wipe, match). |
| `Camera` | The move on most shots (slow push-in 100→108 %, pan, drift), the opening shot, letterbox, how often it is still. |
| `Depth and light` | Layers (near, mid, far; size, contrast and tint for depth), blur and depth of field, particles, light shafts, vignette, haze, grain. |
| `On-screen text` | Captions: where, size (px at 1080p), font family guess and weights, case, colours, how they build (word by word, phrase), key-word rule (which words, which colour). Labels, numbers and titles. |
| `Pacing` | Average and median shot length, the hook's faster cutting, how often a new picture comes (every line, every sentence), micro-beats inside a shot (a caption changes, an icon pops). |
| `Voice` | Gender, age, accent, pitch, pace (words per minute), tone, humour; a narrator or characters. |
| `Script` | How it opens (the first 3 sentences, as a pattern, never its words), the structure (countdown, myth bust, story), sentence length, how sections end, the payoff and the call to action. |
| `Sound` | Music bed (always on, mood, how loud under the voice), sound effects (which kinds, how often), loudness. |
| `How to build` | How to make this look in our pipeline (Remotion, SVG, `'@motion'`, 2.5D `<DepthSpace>`): the reusable pieces to build once (the backdrop, the subjects, the card templates, the caption component) and the tricks that matter most for the look. |

Each field 300–2500 characters (`Look`, `Animation`, `Camera`, `On-screen
text` and `Pacing` are required; `analysis-check` refuses thin ones). Describe
**how** it is made, never what it is about (no channel name, no presenter, no
logos, no song titles).

**Frames (9 Dec 2026: full size, the samples draw from them):** the sample
worker draws by looking at these, so they must show detail.

- **20–30 key frames at 1920×1080** (JPEG quality 90): one of every kind of
  shot (the opening, each recurring backdrop, a surface or establishing shot,
  each card, polaroid, checklist, globe or map, chart, title card, a caption
  on screen, the ending). `ffmpeg -ss <t> -i $W/video -frames:v 1 -q:v 3
  $W/key-<n>.jpg`; name each by what it shows: `key-07-title-card.jpg`.
- **A close crop of each recurring subject and device** (every animal,
  person, vehicle or object drawn again and again, and each card template),
  the subject filling the crop, at least 600 px wide: `ffmpeg -ss <t> -i
  $W/video -frames:v 1 -vf "crop=w:h:x:y" -q:v 3 $W/crop-orca.jpg`.
- One or two contact sheets of the whole video for the overview.

Upload each (`bin/hub upload_url file_name=ref-<REF>-<its name>.jpg
channel_id=<channel> kind=frame`, PUT; `log_asset` is not needed) and put the
public URLs in `bible.frames`, crops first (at most 40).

## 2c. A Guide of three lists (27 Dec 2026)

Only when the claim's `guide.lists.on` is true. This reference's own entry in `guide.references` may have `want`: the
person's words for what to take from it ("only the camera and the night mood"). Look hardest at that.

Write `analysis.list_items` too: `[{"topic": "camera", "text": "…", "pictures": ["https://…"]}]`, 1 to 30 items.

- With `want`: **only** what it asks for, nothing else from the video. Without it: what makes this video good, at most
  12 items.
- One idea an item, in plain words, with the numbers that matter (seconds, hex, px, percent). The technique, never the
  content (no names, logos, characters, footage).
- `topic`: look, people, motion, camera, light, text, pacing, voice, story, sound or other. `pictures`: at most 4 of
  your uploaded frames that show it.

The bible is still written (samples open its frames). The Hub makes the items a draft of **Inspiration**: it can never
touch a Must or another reference's items, and nothing changes until the person saves it. So `summary` ends with "Look
at the list in the **Guide** tab and press Save. Nothing has changed yet." instead of "I wrote this into your Guide's
Style."

## 3. Save (and talk to the person)

Ask once more right before saving — a cancel may have come while you wrote:

```bash
python3 tools/progress.py ref $REF $CLAIM writing_analysis --part 1 --detail "Saving"   # exit code 3 → 6. Stopped
```

Write `$W/save.json` (leave `claim_id` out only when `$CLAIM` is empty):

```json
{"reference_id": "<REF>", "claim_id": "<CLAIM>", "status": "analyzed", "analysis": {…},
 "summary": "<the chat message>"}
```

`summary` is your message in the Studio chat: 4–8 short lines — the look in
one sentence, then what makes it work (the drawing, the depth and light, the
captions, the pacing, the voice), then "I wrote this into your Guide's Style.
Press Make sample to see it, and tell me here what to change." The Hub adds
the reference to the Guide, gives it every aspect no other reference gives and
writes the bible into the Style (applied at once when the channel applies
changes automatically and the Style is empty or came from a reference; a Style
the person wrote waits for their approval). An analysis without a bible (old
runs) still gets the old "Which parts should it give?" question.

```bash
bin/hub reference_save_analysis @$W/save.json
```

A refusal with `problems` → fix each and call again. A refusal "A person
cancelled this analysis; nothing was saved" or "Another run analyzes this
reference now; nothing was saved" → **6. Stopped** (nothing reached the
Guide).

## 4. Clean up (always)

```bash
rm -rf $W
bin/hub finish_run run_id=$RUN result="Reference $REF analyzed: <one line>."
```

## 5. On failure

```bash
bin/hub reference_save_analysis reference_id=$REF claim_id=$CLAIM status=failed error="<plain English: what failed and what to do, e.g. The file has no video stream. Upload the video again.>"
rm -rf $W
bin/hub finish_run run_id=$RUN error="<the same>"
```

(Without a `$CLAIM`, leave `claim_id=` out.) If that call is refused because
a person cancelled → **6. Stopped** instead.

## 6. Stopped (a person cancelled or removed it, or a newer analysis took over)

The tool printed the Hub's answer (`reason`: `cancelled`, `removed` or
`superseded`). Stop cleanly, at once:

```bash
rm -rf $W
bin/hub finish_run run_id=$RUN result="Reference $REF: stopped at <step> — <cancelled by a person | removed by a person | a newer analysis took over>; nothing saved."
```

After a stop, never call `reference_save_analysis` (neither `analyzed` nor
`failed`), never post anything, and never report it as an error: it is what
the person asked for.
