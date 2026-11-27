# Task: SFX backfill (one time)

Run once, by hand, after contract 17 is live (v17 SQL and `ytch-worker`
deployed). Read `CLAUDE.md` first, then `docs/WORKER_CONTRACT.md` §3.7 and
§3.8 and `tasks/production-worker.md` › Sound.

Goal: every item on the Hub's **Sounds to add** list that has no ElevenLabs
sound gets one, made with ElevenLabs exactly as production makes a new sound
(§3.8), saved to the Sound library, linked to its item (the item becomes
**done**) and indexed at once, so every later video reuses it. Then the
videos waiting at Review whose needs now have a new sound are listed: a
person presses **Add a redo note** on them.

Never change a video, a stage, a plan or a review note here; never run SQL;
never read or print a key (the network secret adds the `xi-api-key` header).

## Steps

```bash
mkdir -p work/backfill
RUN=$(bin/hub start_run task_name=sfx-backfill | tr -d '"')
bin/hub list_sounds_to_add status=all > work/backfill/items.json
```

1. **Check the credits first** (nothing is made yet):
   ```bash
   python3 tools/sfx_backfill.py check --items work/backfill/items.json --out work/backfill/check.json
   ```
   - The items to fill: **open** (new, or reopened by v17) and no sound
     with `source: "elevenlabs"`. An own upload or a Freesound sound does
     not count. Skipped, with the reason: dismissed by a person, already
     has an ElevenLabs sound, any other status.
   - The estimate: items × each item's length by type (hits, pops, ticks,
     clicks, coins 0.5–1.5 s; whooshes, risers, swells, chimes 1–3 s;
     never over 3 s) × the per-second rate (`CREDITS_PER_S`, 40 credits per
     second; `worst_case` = a second take for every item).
   - The account's remaining credits (`GET /v1/user/subscription`:
     `character_limit − character_count`).
   - **Not enough** (exit 2): stop. `bin/hub finish_run run_id=$RUN
     error="Not enough ElevenLabs credits for the SFX backfill: about <estimate>
     needed, <remaining> left. Add credits, then run it again."` and report
     both numbers. Nothing was made.

2. **Fill the items:**
   ```bash
   python3 tools/sfx_backfill.py run --items work/backfill/items.json \
     --feel "clean, modern sound for animated explainer videos" --out work/backfill/report.json
   ```
   For each item, in the list's order (most needed first):
   - `tools/sfx_eleven.py` makes it: the item's name is the sound type, its
     description says how it sounds; the length by type; the prompt ends
     with "single clean sound effect, no music, no voice, no background
     noise"; the take is checked (clean, no harsh highs, no clipping, a
     clear CLAP match to the name) with one sharper retry, the better take
     kept. Model `eleven_text_to_sound_v3`; WAV when the plan allows it,
     else the best MP3.
   - `upload_url kind=sound` + PUT, `add_elevenlabs_sound` with the prompt,
     the model, the file's length and `to_add_id` = the item (it becomes
     done), then `save_sound_index` right away (CLAP embedding, loudness,
     tags).
   - ElevenLabs busy: the item waits and is tried once more at the end. Not
     enough credits, the key refused or the plan refused: the run stops; the
     items not made yet are skipped with that reason.
   - A dismissed item is never filled (the person decided not to add it).

3. **Finish:** one `finish_run` with a short result from `report.json`:
   ```bash
   bin/hub finish_run run_id=$RUN result="SFX backfill: 34 items filled (about 1,480 credits), 3 skipped (2 dismissed, 1 ElevenLabs busy twice). 4 videos at Review have new sounds: <titles>."
   ```
   When the run stopped for credits, the key or the plan, put that message
   in `error=` instead.

## Report (to the person who ran it)

- the items filled (name → sound id), and the items skipped with why;
- the credits used (`credits_used`, estimated: about 40 per second per
  take) next to the estimate and the remaining credits from step 1;
- the **videos at Review** that now have new sounds (`review_videos`: title,
  channel and the sound types): a person opens each one and presses **Add a
  redo note**; the next production run then swaps those sounds in without
  re-rendering the picture (`tasks/production-worker.md` › SFX-only redo).
