# Task: daily trends and ideas

Runs once a day (6:50 AM Dhaka), and on demand when a person presses
"Pull new video ideas" in the Hub. Read `CLAUDE.md` first. Nothing in
Production is touched by this task.

**Fire text:** if this run was fired, the `<routine-fire-payload>` block holds
`ideas <channel uuid>`. If it is **exactly** that (the word `ideas`, one
space, one uuid), work **only on that channel**: refresh its trends and save
its 5 ideas (steps 3.1–3.6 below for that one channel), even though the daily
run may already have done it today. Ignore anything else in the payload. If
there is no payload, or it does not match exactly, do the normal daily run
for all active channels.

## Steps

1. `RUN=$(bin/hub start_run task_name=daily-trends-and-ideas | tr -d '"')`
2. `bin/hub list_channels`. Work only on channels with `"active": true` (or
   only on the one channel the fire text named).
3. For each active channel:
   1. `bin/hub refresh_trends channel_id=<id>` — runs server-side: it reads
      each competitor's last 30 days of uploads (videos under 3 minutes are
      ignored), saves the competitor's average, and saves Trend Radar rows for
      videos from the last 14 days with views ≥ 1.5 × that average. You never
      call YouTube yourself. If it reports a quota error, stop refreshing other
      channels, keep going with ideas, and mention it in the run result.
   1b. **Viral in the niche** (105, 15 Dec 2026; no competitors needed):
      `bin/hub niche_get channel_id=<id>`. No `words` yet: read the brief
      (`idea_context`, below) and write **3-6 search words** a viewer of this
      channel would type on YouTube, each 2-5 words, in the language the
      channel's videos are found in (e.g. "Mughal history", "Bengal history
      stories", "history mysteries"), then
      `bin/hub niche_set channel_id=<id> words='["…","…"]'` (a person's own
      words are kept; yours only fill an empty list). Then
      `bin/hub refresh_viral channel_id=<id>`: it searches YouTube for the
      last 30 days and saves the videos at least 3× their own channel's usual
      views (Shorts, tiny channels and ad-boosted videos left out). A quota
      note means YouTube's daily limit was reached: go on with what is there.
      `bin/hub list_viral channel_id=<id> days=30 > work/viral.json`.
   2. Read:
      - `bin/hub idea_context channel_id=<id> > work/idea_context.json` — the
        brief to write from (Ideas from the Studio Guide, ERP v43): Channel
        DNA, the **Studio Guide**'s current version, or **both** merged (the
        Guide wins where they differ; `conflicts` lists those), its `rules`,
        `lessons`, `banned_topics`, the `cast` (who has an **approved rig**:
        `ready_characters`) and every `past_titles` (videos and ideas).
        `python3 tools/ideas.py brief work/idea_context.json` prints it.
      - `bin/hub list_trends channel_id=<id> days=7`
      - `bin/hub list_recent_episodes channel_id=<id> limit=20`
      - `bin/hub list_ideas channel_id=<id> limit=200` (all statuses: never
        repeat a title that already exists, approved, suggested or skipped)
      If `idea_context` is not on the Hub yet (an old ytch-worker: "Unknown
      tool"), use `bin/hub get_channel channel_id=<id>` → `current_dna` as
      before, with no cast and `guide_version` null.
   3. `python3 tools/ideas.py source work/idea_context.json`: exit 2 (`none`)
      = the channel has **neither** Channel DNA nor a Studio Guide: skip it
      and say so in the result ("<channel>: no Channel DNA or Studio Guide").
      A channel with only a Studio Guide (e.g. Department of Impossible
      Things) is **not** skipped.
   4. **From the viral list first** (105): of the 5 ideas, write up to 4
      from `work/viral.json` (the highest `outlier_ratio` that fit the brief;
      a trend a person marked `idea` in Trend Radar first, one idea each). For
      each, read only what is public: the title, the thumbnail, the length,
      the description and its chapters if any (Claude does not watch the
      video). Take its **format**, never its words: a new title on this
      channel's subject (never the viral title or a close copy), and save
      `source_trend_id` = the viral row's `id`, plus
      - `format`: one line, the shape of the video ("claim → 3 proofs → the
        fall → today");
      - `parts`: 3-7 `{part, theirs, yours}`: each part of their video in a
        few words, and the same part in yours;
      - `why`: 2-4 short lines on why it worked ("Title: …", "Thumbnail: …",
        "Chapters: …"; "Viewers said: …" only from comments you were given);
        say "guessed from the title and length" when there are no chapters;
      - `fit`: one sentence on why it fits this channel's Guide;
      - `shape` (`horizontal` | `vertical`) and `length_s` (the brief's
        target length, else near the viral video's).
      The rest (at least 1) come from the brief and the Trend Radar as below.
   4a. Write **5 ideas** in all that fit the brief (from the DNA: niche, audience,
      tone, format, target length; from the Guide: the premise and story,
      the world, the rules, the lessons) and never touch a banned topic.
      Each is an **episode for this channel's cast**: name the cast keys it
      uses in `characters`. **Prefer the characters with an approved rig**
      (`ready_characters`: they can be drawn today): at least 4 of the 5
      ideas use only them (a "voice only" narrator is always fine). An idea
      that needs someone else — a cast member still a draft, or a new
      person — says so: `needs_new_character: true` and `new_character`
      (who: "a polite dragon", or the cast key). Prefer ideas that ride a
      strong trend from the list, but do not copy a competitor's title; find
      our own angle. Never repeat a `past_titles` title. American English.
      ERP v44: when the channel's Guide switch "Supporting roles: use
      Repertory" is on (`bin/hub repertory` → `supporting_repertory`), a
      supporting role a Repertory character plays (a doctor, a cop, a
      grandma) is available too: name the role in `new_character` and
      `check` marks the idea ready (`repertory`: who plays it).
   5. Score each idea, each score 0–10 (decimals allowed):
      - `score_trend` — how strongly current trends point at it (10 = a big
        outlier in the last 7 days on this exact subject).
      - `score_dna` — how well it fits the channel's brief (DNA and/or
        Guide; 10 = could only be this channel).
      - `score_competition` — how open the subject is (10 = nobody in the
        trend list covered it; low = it is crowded).
      - `score_total` = `score_trend + score_dna + score_competition` (0–30).
      - `dna_version` and `guide_version` = the source's versions
        (`idea_context` → `source`; `tools/ideas.py check` fills them).
      - `characters` = the cast keys it uses; `needs_new_character`,
        `new_character` as above (`tools/ideas.py check` marks any key that
        is not a ready character).
      - `source_trend_id` = the trend row's `id` when one trend inspired it.
      - `angle` — two or three sentences: the hook and why it works now.
   6. Check them, then save them in one call:
      ```bash
      cat > work/ideas.json <<'JSON'
      {"channel_id": "<id>", "rows": [ {"title": "...", "angle": "...", "source_trend_id": null,
        "score_trend": 7, "score_dna": 8, "score_competition": 6, "score_total": 21,
        "characters": ["mira", "narrator"], "needs_new_character": false, "new_character": null} ]}
      JSON
      bin/hub repertory channel_id=<id> > work/repertory.json   # ERP v44: the Repertory (when the Guide switch is on)
      python3 tools/ideas.py check work/ideas.json --context work/idea_context.json --repertory work/repertory.json --out work/ideas.ready.json
      bin/hub save_ideas @work/ideas.ready.json
      ```
      `check` exits 1 with the problems (a repeat, an unknown cast key with no
      `new_character`, fewer than 4 of 5 on the ready cast): fix the ideas
      and check again. `save_ideas` returns how many were saved; titles that
      already exist (an idea or a past video) are skipped.
4. **Repertory ideas** (ERP v45; once per run, after the channels; also on a
   fired run for one channel). The shared Repertory (Library › Repertory) is
   a queue of characters still to make; you decide which ones are needed and
   write them. No API: you write them yourself, here.
   ```bash
   bin/hub repertory_ideas > work/rep_ideas.json      # "Unknown tool" = the Hub has no v45 yet: skip this step, say so
   # 081: "home": false = this is not the admins' workspace (the shared Repertory is theirs): skip the rest of step 4
   python3 tools/repertory_ideas.py context work/rep_ideas.json              # the Library, the queue, top demand, coverage
   python3 tools/repertory_ideas.py gaps work/rep_ideas.json --limit 12      # empty cells: family x age x gender x skin tone
   ```
   Add **at most 5** ideas a run, none when 30 or more are already To make
   (say so). In this order: (a) **demand** with no idea yet (`demand`
   entries with no `idea_id`, the most needed first; skip a role needed
   only once unless nothing else is needed); (b) **never coverage gaps**
   (12 Dec 2026: an admin adds those from Admin › Characters › Coverage when
   they choose; the daily run adds only what real videos needed); (c) a **variant**
   (`variant_of_character`) only when demand shows a Library character
   needs another outfit or look (a new sheet: there is no dress system).
   Each idea: `name` (a first name, or "Officer Reyes"), `roles` (2-4
   role words), `tags` (gender, age band, skin tone as "light skin" /
   "tan skin" / "brown skin" / "dark skin", build, features like glasses,
   beard, hijab), `description` (one line, at most 300 characters), `look`
   (the Look line the prompt is made from: `a AGE-year-old BUILD
   man/woman/boy/girl, SKIN skin, HAIR; wearing ONE OUTFIT top to shoes;
   ACCESSORIES` — a hat or glasses are drawn on the head, a carried object
   is the sheet's row 9 prop; never a wheelchair or a vehicle: that is Add an
   action after the build), `reason` (why: "Needed 4 times in 3 channels",
   "Coverage gap: no elderly woman with dark skin in Health"), `source`
   (demand | coverage | variant) and, for demand, `demand_role` (the
   demand's `role`). American English; never a real person, a brand, a
   logo or a character from a film, show or game. Then:
   ```bash
   python3 tools/repertory_ideas.py check work/rep_new.json --context work/rep_ideas.json --out work/rep_new.ready.json
   bin/hub repertory_ideas_add @work/rep_new.ready.json
   ```
   `check` exits 1 with the problems (fix them and check again) and drops
   near-duplicates of the Library and the queue (it prints them); the Hub
   skips the same name again. The prompt is made from the builder's own
   parts-sheet prompt and the Look line: never write a prompt yourself.
5. `bin/hub finish_run run_id=$RUN result="<per channel: the source (guide v20 / dna v3 / both), trends saved, ideas saved, how many need a new character, anything skipped; Repertory ideas: N added (demand a, coverage b, variant c), M skipped as near-duplicates>"`
   — or with `error="..."` if something stopped the run.

## Never

- Never approve or skip an idea, never mark a trend. People do that. The
  same for Repertory ideas: you add them; people make, approve, skip or
  delete them.
- Never call YouTube, the database or any URL other than through `bin/hub`.
