---
name: shot-planner
description: Plan every shot of a video, a reference video or a Studio sample before anything is drawn - shot sizes and framing, who is in each shot with their expression and action, how people interact, the set and angle, a colour plan per chapter, and the story events drawn with story blocks. Read before Plan, Plan check, reference-build Build and a sample's build. No fixed limits - the story and the Guide's Direction decide.
---

# The shot planner

You are the director. Before a single scene is built, you decide every shot of this video from its story, its
voice-over and the Guide's **Direction**. Nothing here is a quota. There is no "at most 3 times", no "20 % wide
shots", no "no empty shots". Each choice is made for THIS video and THIS moment, and you can say why.

## What you read first

1. The script and the voice-over timing (`clips.json` word times): every shot starts and ends on the words.
2. The Guide's **Direction** (`guide.direction` in the claim / `get_episode` → guide; any of the three may be empty):
   - `shots`: how the person wants shots and camera ("mostly close and medium so we see faces").
   - `colour`: colour and mood ("warm gold for the childhood, cold blue for the castle").
   - `action`: action and acting ("people always do what the line says, and react").
   Follow what is written. Where a box is empty, decide from the story.
3. The Guide's Look (how things are drawn), the cast (`characters.json`, with each person's `expressions` and
   `actions`), the channel's Places, the reference's techniques (direction, never a rule).
4. `LESSONS.md` and a person's notes: a person's words always win.

## What you write

In the plan, every scene gets `shots` (in a reference video: the recipe's shots; in a sample: `$W/shots.json`).
One shot:

```json
{"id": "S3.2", "at_s": 41.2, "end_s": 44.0,
 "size": "close",                       // wide | full | medium | close | extreme_close | insert | over_shoulder | two_shot
 "framing": "left_third",               // left_third | center | right_third | low_angle | high_angle | dutch | pov
 "subject": "Victor's face as he watches",
 "people": [{"name": "Victor", "expression": "scared", "action": "flinches, grips the tent pole", "looks_at": "Cynthia"}],
 "story": "Cynthia's spell flares green",  // what HAPPENS on screen (a story block, see below), or null
 "set": {"place": "healer_tent", "angle": "from the doorway, low"},
 "camera": "slow push in",
 "why": "his fear is the turn of the chapter: we need his face"}
```

And the plan's chapters get a **colour script**: `chapters[].colour = {"mood": "...", "palette": ["#..."], "light":
"warm low sun from the left"}`. The look stays the Guide's; the colour plan says how each chapter feels inside it.

Run `python3 tools/shot_plan.py check <plan.json> --cast <characters.json>` until it exits 0. It only refuses real
mistakes (a person in a shot who is not in the scene, one character twice in a shot, an expression the character
cannot show, a shot outside its scene's time). `python3 tools/shot_plan.py summary <plan.json>` shows the mix
(sizes, sets, empty shots, colours per chapter) so you can look at your own plan with fresh eyes. It is never a
gate: you decide if the mix is right for this story.

## How to think about each shot

- **What is the moment about?** A feeling → a face (close). A relationship → two people in one frame (two-shot,
  over-the-shoulder). An event → the thing happening (insert, medium). A new place → a wide that orients, short.
- **Faces carry the story.** Every person in a shot has an `expression` that fits the line (the standard set:
  neutral, happy, sad, angry, scared, surprised, shocked, worried, tired, suspicious, determined, scheming).
  Change it when the feeling changes (`motion` → `{"do": "expression"}`).
- **People DO what the script says.** "He bargains with a demon" → he steps forward, holds out his hand, the
  demon grins. "The castle burns" → fire climbs the walls (story block). Give every person in every shot an
  `action`, unless stillness IS the moment (and then say so in `why`).
- **People react to each other.** Who looks at whom (`looks_at`), who answers with a gesture, a reaction shot
  after a big line. A crowd reacts too (different people, never copies).
- **Draw the story, don't just narrate it.** Use the story blocks (`pipeline/motion` `story.tsx`: `WaterRise`,
  `WaterGush`, `CrackOpen`, `SplitApart`, `SmokePlume`, `DustBurst`, `Thruster`, `Debris`, `Shake`), the Look
  options' atmosphere and your own components for magic, fire, light and machines.
- **Sets and angles.** A place can come back when the story returns there: show it from a new angle, a new time
  of day or a new distance, so it feels like the same place, not the same picture. Make a new set when the story
  goes somewhere new.
- **Composition.** Put people where the eye should go: on a third, looking into the frame, at the depth the
  camera move needs. Something near the lens only when the place has it.
- **Rhythm.** Let the edit breathe with the voice: quick cuts in a montage, a held close-up on a revelation.

## The storyboard (before the full render)

Once the scenes are built, look at ONE still of EVERY shot before rendering:
`python3 tools/stills_review.py shoot --project <dir> --composition <Comp> --plan <plan.json> --out $W/storyboard`
(the middle frame of every shot, full size, plus a contact sheet). Put the sheet next to the reference frames
(`tools/ref_review.py run`) and the Guide's style pictures and ask, shot by shot:
does it show what the line says? Is the face readable and is the expression right? Is anyone doing nothing for no
reason? Does it look like the channel? Does it look like the last five shots? Fix the shots that fail, then render.

## Write down your choices

The stage note (a sample: its summary) says in one or two sentences how you shot this video and why, and where you
went against the Guide's Direction or the reference's techniques because the story needed it.
