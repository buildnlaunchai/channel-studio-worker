# Task: reference analyze (Reference Studio, contracts 21 and 22)

Started by the Hub when a person adds a reference video in a channel's
**Studio** (or presses **Analyze again**). The fire text is exactly
`studio_ref <uuid>` (`tools/routing.py` checks it; `tasks/style-analyze.md`
routes here). Read `CLAUDE.md` first; the contract is
`docs/WORKER_CONTRACT.md` §3.12, with §3.13 (contract 22: progress and
cancel).

**What you make:** the reference's measured **techniques** — hook timings,
shot lengths (average and per section), the cut list, motion moves, palette
hexes, type, text and sound behaviour, and a short recipe. **Techniques
only**: never its footage, characters, logos, music or fonts. You never keep
or reuse the video: every local copy is deleted at the end, also when you
fail or are told to stop.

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
6. `python3 tools/reference.py analysis-check $W/analysis.json` must say
   `"ok": true`.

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

`summary` is your message in the Studio chat: 3–6 short lines — what you
measured that matters (the hook, the cutting speed, the motion, the look,
the text, the sound) and which aspects this reference is best for. End with
the question: "Which parts should it give? (The rest stay with their current
reference.)" The Hub adds the question's aspect chips and adds the reference
to the Guide (a proposed change; applied at once when the channel applies
changes automatically). Never take an aspect for it yourself.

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
