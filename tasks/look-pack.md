# Build a channel's look pack in the background (Snowy Studio)

The job text is `look_pack <channel_id>`. The channel's Guide got a new Style (a person changed the look in the
Studio), so build its look now, before anyone presses Make sample: the sample then starts from it.
`CLAUDE.md` › Snowy Studio: look packs, and › the Guide is direction, not a cage, apply. Keep it to about 15 minutes.

1. `bin/hub get_guide channel_id=<id> > $W/guide.json` (`W=work/look-<id>`). A Quick Start channel ("Quick · …")
   or a Guide with no Style: nothing to do, stop.
2. `python3 tools/look_pack.py pull <id> --kit $W/kit --guide $W/guide.json --json $W/lookpack.json`.
   `same_look` → stop (it is ready).
3. `none` → build the base kit in `$W/kit` as in `tasks/production-worker.md` › "A channel with no kit" steps 1–3
   (structure, the look, the contents; no sample composition, no git). `changed` / `starter` → change only the parts
   in `changed`. Follow the Guide's Look (`docs/ART_DIRECTION.md`); characters by who draws them (`bin/hub
   has_work` → `claude_draws_characters`): Claude draws everything → design the channel's main people and two or
   three likely supporting people in code in the Look, each with its walk, a gesture, a talking mouth; Use my
   characters → the cast's characters and their sets. Add the sets, props and components this channel's videos
   will need (from the Guide's basics and golden recipe).
4. `npm install` in `$W/kit`, then render 4–6 stills of the characters and sets (`npx remotion still`) and look at
   them (`tools/stills_review.py`); fix what is weak once.
5. `python3 tools/look_pack.py push <id> --kit $W/kit --guide $W/guide.json --made-by warmup --guide-version <the
   Guide's version>`. Nothing else is saved: no sample, no note.
