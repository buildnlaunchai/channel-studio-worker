# Character style (`character_style <uuid>`, 052, 3 Dec 2026)

A person gave 1–5 pictures of a drawing style they like (Guide chat › Character reference, or Guide › People ›
Character style). You write the style down and draw a **sheet of four new people** in it, in code (SVG), so the person
can accept it, ask for a change or reject it. Once accepted, every person you draw for this channel follows it (videos,
reference videos, samples: `CLAUDE.md` › Character style).

**The style, never the characters.** Take only how the pictures draw people: head shape and size against the body,
eyes, line, colours, proportions, clothes when asked. Never copy a character, a mascot, a logo or a real person's face.
The four people are your own, new. A picture of a real person gives only a drawing style (if there is no drawing style
in it, say so in the summary and draw from the rest). A picture of a famous character gives only general traits ("thick
outline, round head"), never that character.

## Steps

1. `W=work/cs-<uuid8>; python3 tools/character_style.py start <uuid> --out $W` → `$W/brief.json` (exit 3: stop, nothing
   to do). Report what you do with `bin/hub character_style_progress style_id=<uuid> claim_id=<claim> text="…"`
   ("Looking at the pictures", "Writing the style", "Drawing the sheet", "Checking the sheet"); `stop: true` → stop.
2. **Look at every picture** (Read each file in `pictures`). `takes` says what to take (`false` = do not take it: use
   your own choice that fits the rest). `change_note` + `based_on` = a change of an earlier version: start from its
   `spec` and `svg`, change only what the note asks.
3. Write `$W/spec.json`:
   `{"summary": "<1-2 plain sentences>", "traits": {"head": "...", "eyes": "...", "line": "...", "colours": "...",
   "proportions": "...", "clothes": "..."}, "palette": ["#hex", ...6-10], "rules": ["<do / don't a drawer needs>", ...]}`.
   Specific numbers where they help ("head = 1/3 of the height", "outline 3 px, #1F1B16, round joins").
4. Draw `$W/sheet.svg` (viewBox 0 0 1600 1000, a warm light background, shapes only: no scripts, pictures or outside
   links), with these ids:
   - `person-1` … `person-4`: a man in his 30s, a woman in her 30s, a child about 9, an elder about 70, standing,
     full body, different skin tones and hair, each with a small name label under them;
   - `turns`: one of them from the front, three-quarter and the side;
   - `faces`: one face with neutral, happy, surprised, worried and angry;
   - the palette as swatches (inside any group, or its own `palette` group).
   Draw each person as reusable code: a `<g>` per body part (head, hair, torso, arms, legs) so a video can reuse it.
5. `python3 tools/character_style.py check $W/sheet.svg` (fix every problem), `python3 tools/character_style.py render
   $W/sheet.svg --out $W/sheet.png`, then **look at the PNG**: the four read as one family of drawings, faces read at
   small size, nothing cut by the edges, the palette is used. Fix and render again (at most 3 passes).
6. `python3 tools/character_style.py save <uuid> <claim> --channel <channel id> --spec $W/spec.json --svg $W/sheet.svg
   --png $W/sheet.png`. The card shows it with Accept / Change / Reject.
7. Anything you cannot do (no picture downloaded, nothing to draw from): `python3 tools/character_style.py fail <uuid>
   <claim> "<one plain sentence and what to do>"`.
