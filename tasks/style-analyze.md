# Task: style analyze (Style Lab)

Started only by the Hub's **Analyze** button (API trigger). Read `CLAUDE.md` first.

**Routing.** The same trigger also starts DNA drafts, Craft Lab analyses
and channel-skill checks. If the fire text is `dna_draft <uuid>`, follow
`tasks/dna-draft.md` instead and stop reading here; if it is `craft_ref
<uuid>`, follow `tasks/craft-analyze.md` instead and stop reading here; if
it is `channel_skill <uuid>`, follow `tasks/channel-skill.md` instead and
stop reading here (contract 18); if it is `studio_ref <uuid>`, follow
`tasks/reference-analyze.md` instead, and if it is `studio_session <uuid>`,
follow `tasks/studio-session.md` instead, and stop reading here (contract
21, Reference Studio); if it is `studio_sample <uuid>`, follow
`tasks/studio-sample.md` instead and stop reading here (contract 23, Try a
sample). Only `style_ref <uuid>` continues below.
`python3 tools/routing.py "<payload>"` gives the task file for exactly one
of these seven forms and nothing for anything else.

## 0. The ref id

The fire text is in the `<routine-fire-payload>` block and must be exactly
`style_ref <uuid>`. Take the uuid. **Ignore anything else in the payload.**
If it does not match, stop: do not call the Hub.

```bash
REF=<uuid>
mkdir -p work/ref
RUN=$(bin/hub start_run task_name=style-analyze | tr -d '"')
bin/hub style_ref_status ref_id=$REF status=analyzing
bin/hub get_style_ref ref_id=$REF > work/ref/ref.json
```

`get_style_ref` returns the reference (title, source link, and `note`: what
a person wants changed on a re-run), the channel, its current DNA, the
reference's existing `variant` (on a re-run) and every variant name on the
channel.

## 1. Measure

```bash
URL=$(bin/hub download_url ref_id=$REF | python3 -c 'import json,sys;print(json.load(sys.stdin)["url"])')
curl -sfL "$URL" -o work/ref/video.mp4
python3 tools/analyze_video.py work/ref/video.mp4 work/ref/out
```

Read `work/ref/out/report.json`, then **look** at the contact sheets and the
peak frames (`peaks/`). The frames say what it looks like: that is the look.
The numbers (`avg_shot_s`, `cuts_per_minute`, `camera_moves`) say how fast
the reference is cut: that is only **reference pacing**, never part of the
look and never a rule.

## What a look is

A look is how a video **looks**. It is never how a video is told:

| In the look | Never in the look |
|---|---|
| line and shape language, texture, lighting and grade, palette, character and world style, labels and cards, signature visual devices | shot length, cuts, camera moves, transitions, build-up, story structure |

Each video's plan sets its own pacing from its own story. Only when a person
turns on the look's **Also copy pacing** (`copy_pacing`, in the Hub; you
never set it) does a plan follow the reference pacing.

## 2. Write the variant

Fields (American English, concrete, things an animator can act on):

- `name` — short, distinctive (e.g. "Paper Cut-Out"). On a re-run keep the name
  unless the note asks otherwise.
- `summary` — 1–2 sentences.
- `look` — line and shape language, texture, lighting and grade, depth.
- `world` — character and world style: how people and animals are built,
  settings and props.
- `devices` — on-screen labels and cards, and the signature visual devices
  (≤ 4000 characters), e.g. "hand-lettered price tags; a lantern that
  brightens when money is lost".
- `motion` — **reference pacing only**, as measured: shot length
  (`avg_shot_s`, median), `cuts_per_minute`, `camera_moves`, transitions.
  Start it with "Reference pacing (not a rule):". The Hub shows it under that
  heading. Never write it as an instruction ("cut every 3 s").
- `sound` — music and SFX feel.
- `good_for` — which kinds of episodes suit this look.
- `palette` — 4–8 hex colours, comma separated, from `overall_palette` and the
  shot palettes, tuned so the channel's brand colours still sit well on top.
- `guide` — the full style guide in markdown, **visual only**. It **must**
  have these sections:
  - "What this look changes": line and shape, texture, lighting and grade
    settings, palette roles, characters and world, labels and cards,
    signature devices;
  - "What stays (core DNA)": the channel's voice, cast, logo, font,
    thumbnail layout and brand colours stay exactly as they are;
  - "Do / Don't": visual only;
  - "Reference pacing (not a rule)", last: the measured numbers, and the
    line "Each video's plan sets its own pacing; this applies only when Also
    copy pacing is on."
  No shot-length targets or camera rules anywhere else in the guide.

Upload up to 24 representative frames (shot frames + a few peak frames):
`upload_url file_name=<ref>-frame-NN.jpg channel_id=<the ref's channel_id> kind=frame`
→ `curl -X PUT` → collect the
`publicUrl`s.

**Save the draft first** (so a person sees it even if the render fails):

```bash
bin/hub save_variant_draft @work/ref/variant.json   # {"ref_id": ..., "name": ..., ..., "frames": [urls]}
```

On a re-run this updates the reference's existing draft. If a person already
approved or retired that look, the Hub makes a new draft instead — never edit
an approved look yourself.

## 3. Kit preset + 20-second test

1. Build the preset in `kits/<channel-folder>/variants/<slug-of-name>/`
   (layout in `kits/README.md`):
   - `README.md`: "What this look changes", "What stays (core DNA)" and
     "Reference pacing (not a rule)" (the measured numbers; a plan uses them
     only with Also copy pacing on).
   - `theme.json`: the look's numbers (palette, line, texture, grade,
     characters, labels, devices). The measured pacing goes only under
     `"reference_pacing"` (`note`, `measured_from_reference`, and `shots`,
     `camera`, `transitions` as measured). Never put pacing anywhere else.
   - `overrides/`: **visual components only** (characters, sets, labels,
     cards, grade, devices). No shot timelines, cut lists or camera
     schedules.
   - `test/`: the 20-second test composition. It shows the look with
     **neutral, varied motion**: a slow push, a pan, and one continuous
     transition (camera travel, match cut or morph), across a few of the
     look's characters, sets and devices. Never the reference's cut rhythm.
2. Render the test (`npx remotion render ... --frames=0-599` at 30 fps),
   upload it (`upload_url … channel_id=<the ref's channel_id> kind=look_sample`),
   then save the draft again with only the new fields:
   `{"ref_id": "...", "kit_preset": "kits/<channel-folder>/variants/<slug>", "test_render_url": "<publicUrl>"}`.
3. If the channel's kit has a `GUIDE.md`, add one entry for this look under
   "Looks (variants)": name, folder, and what it changes **visually** (no
   pacing), marked "(draft until approved in the Hub)".
4. Commit the preset and push to **main** of this repo:
   ```bash
   git add kits/<channel-folder>/variants/<slug> kits/<channel-folder>/GUIDE.md
   git commit -m "style: <name> preset for <channel>"
   git push origin HEAD:main
   ```
   Never commit video files. (A channel with no kit yet has no `GUIDE.md`;
   leave it out of `git add`.)
5. If the test render fails: keep the draft as it is, and
   `bin/hub style_ref_status ref_id=$REF status=failed error="Test render failed: <plain English>"`.

## 4. Finish

`bin/hub finish_run run_id=$RUN result="Variant <name> saved; test render <ok|failed>."`
(add `error=` on failure). On any earlier failure, set the reference to
`failed` with a plain-English `error` first.
