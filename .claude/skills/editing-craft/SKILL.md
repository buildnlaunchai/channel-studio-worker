---
name: editing-craft
description: Editing and animation craft toolbox for Caparison videos — built with the pipeline/motion library, read with TASTE.md — entrances and exits (never a pop), motion principles, rhythm, eye-trace, match cuts, camera, living frames, kinetic type, pattern interrupts, J/L-cuts, color script, callbacks, endings, sound — each with when it helps, when it hurts, how often and a Remotion how-to; plus the energy defaults and the variety rules. Read before writing or checking a video plan (Plan, Plan check), before animating (Animation) and before judging a render (QC).
---

# Editing craft toolbox

**This is a toolbox, never a checklist.** Nothing here is required. Pick
the few tools this story needs, use them where they clearly help, and leave
the rest in the box. You may break any guideline here when the story is
better for it; say why in the plan (the scene's `story_reason`, or the
`continuity.reason`). The Plan check judges whether the reason serves the
story, not whether a guideline was followed.

**Hard gates are different.** Measurable mistakes (a late hook, a beat gap
over 45 s, a 9-word label, energy flat for over 60 s, an element that pops
on or off screen in one frame, a plan scene, text or cue missing from the
shots, a frozen frame nobody planned, text off its word, SFX louder than the
voice) are checked by `tools/measure.py` and always fixed. They are
listed in `tasks/production-worker.md`, not here.

## Build it with pipeline/motion; read the Craft techniques and TASTE.md first

- **Craft techniques** (contract 13): technique cards people approved in
  the Hub's Craft Lab, learned from reference videos they like. The active
  ones for a video's channel and format come in `get_episode` →
  `techniques` (what happens, when to use, when to avoid, a Remotion
  how-to, a sample render, maybe a `pipeline/motion` component, and a
  person's `person_note`, which wins over the card's text). Read them
  before choosing techniques (Plan, Plan check) and before building them
  (Animation). They are tools like the ones below: the plan picks its 2–3
  signature moves from them when they fit the story, prefers the less-used
  ones, and names each one it uses (`scenes[].techniques`); never a
  checklist, never over the DNA, the look or a hard gate. **Never two that
  conflict** in one video (`conflicts_with`, both ways; contract 15).
- **`TASTE.md`** (repo root) holds approved techniques kept in the repo.
  An approved card is a strong default, still not a rule: the story
  decides, and a plan that skips a card says why.
- **`pipeline/motion`** (`'@motion'` in every kit; `pipeline/motion/README.md`)
  has the ready-made, tuned version of almost every tool below: `Enter`,
  `Stagger`, `DrawOn`; `SpokenWords`, `LineReveal`, `MaskWipe`, `Highlight`,
  `Underline`, `Counter`, `Typewriter`, `QuoteCard`, `TitleCard`,
  `LowerThird`, `Callout`, `ShortsCaptions`; `Scenes` transitions, `Morph`,
  `matchTransform`; `Camera` with parallax layers, speed ramps, drift and
  shakes; `Float`, `Sway`, `Breathe`, `Flicker`, `Particles`, `Glow`,
  `LightRays`, `Scrim`, `Finish`; `useBlink`, `mouthAt`, `headTiltAt`,
  `poseAt`. Animation assembles shots from them and the kit's sets and
  characters; it does not re-animate basic shapes by hand. The Remotion
  how-tos below explain what the components do and cover what they do not.
- **Remotion API:** the official `remotion-best-practices` skill (and the
  skills it routes to, e.g. `remotion-markup`) for compositions, sequencing,
  fonts, audio, transitions and rendering. In production runs, the task file
  decides what to render; do not open Studio.
- **Reference reel:** `kits/lost-jobs/src/motion-demo/` (`MotionDemo`,
  `MotionShort`).

## The story sets the pace

Energy comes from what happens in the story at that moment, never from habit
or from a reference video.

| What happens | Usual energy |
|---|---|
| set-up, reflection | low (1–2) |
| explanation | medium (2–3) |
| escalation, danger | high (4–5) |
| a reveal | builds, lands, then breathes (3 → 4–5 → 2) |
| twist, payoff | high (4–5) |
| emotional close | low (1–2) |

Default shot length per energy. **Starting points, not rules**: going
outside a range is fine when the plan says why.

| Energy | Shot length |
|---|---|
| 1 | 6–8 s |
| 2 | 4–6 s |
| 3 | 3–4 s |
| 4 | 1.5–3 s |
| 5 | short bursts, or one fast continuous move, for a short stretch |

- A plan scene can hold several shots; Animation splits a long scene into
  shots of about this length (or one long continuous move when the scene
  is a single camera path).
- The DNA's channel rules (e.g. "the camera is always moving") still apply.
  The look's reference pacing applies only when `copy_pacing` is on.
- A scene whose energy contradicts what happens in it (a calm 2 on the
  twist, a frantic 5 on the quiet close) is a story problem. A shot length
  outside the default range is not.

## Variety: every video should feel different

Everything below is a guideline, never a quota: the shot planner (`.claude/skills/shot-planner/SKILL.md`) decides
each video's shots, sets, interaction and colour from its story and the Guide's Direction.

- **Signature moves.** Each plan names 2–3 signature moves chosen for this
  story, in `rules_applied.look` as items that start `Signature move:`
  (e.g. `Signature move: the lamp flame is the match-cut anchor between
  eras`). They come from the active Craft techniques when one fits the
  story (the less-used first), else from this toolbox. Every other
  technique is used only where it clearly helps.
- **Do not repeat the channel.** Before choosing them, read the channel's
  last three plans in the Hub (`bin/hub list_recent_episodes
  channel_id=<id> limit=10`, then `get_episode` for the three newest other
  cards with a `plan.final`; read `rules_applied.look` and
  `hook.visual_0_2s`, and the technique ids in `scenes[].techniques`). Do
  not reuse the same signature moves (a technique included) or the same
  opening device.
- **Overuse is a craft issue.** Any technique used so often that a viewer
  could predict it (every scene ends on a push-in, every number counts up,
  every scene change is a J-cut) is flagged by the Plan check and QC.

## The toolbox

Each tool: **what it does · when it helps · when it hurts · how often ·
Remotion how-to.** Frame math below assumes 30 fps
(`useCurrentFrame()`, `interpolate`, `spring`, `Easing` from `remotion`).

### Rhythm

**Varied shot lengths.** Alternating long and short shots gives a pulse; the
same length over and over feels mechanical.
- Helps: explanation stretches, montages, any scene longer than ~15 s.
- Hurts: random variation with no link to the words feels jittery.
- How often: everywhere, quietly.
- Remotion: build shot lists from the VO cue sheet; let shot ends fall on
  the line ends, not on a fixed grid. `<Series>` with `durationInFrames`
  per shot from `Math.round((end - start) * 30)`.

**Cut on phrase ends and beats.** A cut that lands where the voice finishes a
phrase (or on a music downbeat) feels invisible; a cut mid-word feels like
a mistake.
- Helps: always, unless a cut is meant to interrupt.
- Hurts: never as such; a deliberate mid-phrase cut is an interruption tool.
- How often: default for every cut.
- Remotion: cut times from the cue sheet's line ends or the word
  timestamps (`pipeline/vo/` alignment), snapped to the nearest frame;
  music downbeats from the bed's BPM.

**A breath after a reveal.** Hold 1–2 s after the key line lands, before
the next idea, so the viewer can feel it.
- Helps: reveals, payoffs, the emotional close.
- Hurts: after small facts it reads as dead air.
- How often: at the 2–4 biggest moments of a long video.
- Remotion: extend the shot past the line end (`hold` or a very slow
  ease-out drift); the next line's VO starts after the breath only if the
  voice-over already has that pause (never stretch the voice).

**Silence before a twist.** Music drops out a half-second to two seconds
before the twist line; the line then lands in near silence or with one hit.
- Helps: the one twist of the story.
- Hurts: more than once or twice a video, it becomes a tic.
- How often: once, maybe twice.
- Remotion/audio: a music cut or fast fade (100–300 ms) in the music stem;
  no visual trick needed.

### Eye-trace and continuity

**Eye-trace across cuts.** Put the next shot's point of interest where the
viewer's eye already is.
- Helps: fast stretches (energy 4–5) where the eye must not hunt.
- Hurts: never; ignoring it makes fast cuts tiring.
- How often: every cut at energy 3+.
- Remotion: note the subject's screen position at the end of shot A
  (x, y in %) and frame shot B so its subject starts within ~10 % of it.

**Match on action, shape and color.** Cut from one thing to another that
moves, looks or is colored the same (a coin → the moon; a hand reaching →
a hand landing).
- Helps: time jumps, place changes, comparisons (then vs now).
- Hurts: forced matches with no story link feel like a gimmick.
- How often: a few per video; a good one can be a signature move.
- Remotion: align the matched element's center and size on the cut frame;
  carry the motion (same velocity and direction) across the cut.

**Morphs and camera travel.** The shape changes into the next one, or the
camera moves through one connected world into the next scene.
- Helps: one connected world; explanations that zoom from big to small.
- Hurts: slow morphs in a fast stretch; travel that goes nowhere.
- How often: the default way between scenes in most plans; vary the kind.
- Remotion: interpolate SVG paths (`@remotion/paths` `interpolatePath`),
  or animate one camera transform (`translate` + `scale` on a world group)
  across both scenes.

### Camera

**Eased, motivated moves with parallax.** Every move reveals or stresses
something; foreground, subject and background move at different speeds.
- Helps: every shot that is not a deliberate hold.
- Hurts: unmotivated drift on everything; the same move scene after scene.
- How often: most shots; vary direction and kind.
- Remotion: one camera `interpolate(frame, [a, b], [x0, x1], {easing:
  Easing.bezier(0.45, 0, 0.55, 1)})`; layers at 0.3× / 1× / 1.6× of the
  camera offset for background / subject / foreground.

**Speed ramps.** A move that accelerates into the moment and slows on it.
- Helps: arriving at a reveal; a whip into a new scene.
- Hurts: on calm or explanatory stretches.
- How often: sparingly, at the bigger moments.
- Remotion: `Easing.bezier(0.7, 0, 0.2, 1)` or a custom curve; a
  directional motion blur (an SVG `feGaussianBlur` with `stdDeviation`
  "N 0") at the fastest frames.

**Small impact shake.** A few frames of decaying shake on a hit.
- Helps: a single physical impact (a stamp, a slam, a crash).
- Hurts: anything more than rare: it cheapens every hit.
- How often: rare (0–2 per video).
- Remotion: offset = `A * Math.exp(-t*12) * Math.sin(t*60)` for 6–10
  frames, A ≤ 8 px at 1080p.

### Living frames

**Secondary motion.** Nothing looks dead: breathing, blinks, cloth and hair
sway, drifting dust, flickering light, water.
- Helps: every held shot, especially at energy 1–2.
- Hurts: busy motion that competes with the subject or the text.
- How often: always, low amplitude.
- Remotion: `Math.sin(frame / 30 * 2π * f)` with f 0.2–0.5 Hz for
  breathing, random blink every 2–5 s (seeded by `random()` from
  `remotion`), a slow noise drift on particles.

**Deliberate stillness.** A frame that stops for emotion (a character goes
still, the camera holds) works because everything else moved.
- Helps: grief, shock, the emotional close.
- Hurts: unplanned stillness reads as a frozen render (QC flags it).
- How often: rare; mark it in the plan (`speed_curve: hold`) so QC knows.
- Remotion: freeze the character rig, keep 1–2 tiny ambient motions (dust,
  light) so it is still, not frozen.

### Entrances and exits: never a pop

**This one is a hard gate, not a choice:** no element appears or disappears
in a single frame (`measure.py render` finds pops; `plan-vs-shots` checks
every text and element in `shots.json`). Which entrance to use is craft.

| Entrance / exit | Good for | Remotion (30 fps) |
|---|---|---|
| **Fade** (≥ 6–8 frames) | quiet labels, ambient props, energy 1–2 | `opacity: interpolate(f, [s, s + 8], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)})` |
| **Slide** (12–20 px at 1080p, with the fade) | labels and cards, text that arrives with the camera | `translateY` from 16 to 0 on the same eased curve as the opacity |
| **Scale** (0.92 → 1, or a `spring`) | icons, props, a number that lands | `spring({frame: f - s, fps: 30, config: {damping: 15, mass: 0.6}})` → scale and opacity |
| **Mask reveal** | headlines, a word that is revealed, maps | a `clipPath: inset(0 ${100 - p}% 0 0)` or an SVG mask whose width follows `p` |
| **Draw-on** | line art, arrows, routes, underlines, signatures | `@remotion/paths` `evolvePath(p, d)` → `strokeDasharray` / `strokeDashoffset` |
| **Blur-in** | dreamy or memory moments, soft focus pulls | `filter: blur(${(1 - p) * 8}px)` with the fade |

- **Always eased** (`Easing.out`, `Easing.inOut`, `Easing.bezier`, or a
  `spring`), never linear, never a cut-in.
- **Exits matter as much as entrances:** an element leaves with its own
  animation, or with the scene's transition (`"exit": {"type":
  "with_scene"}` in `shots.json`), never by vanishing in one frame.
- **Stagger** related items (3–5 frames apart) so a group reads in order.
- **One shared helper** keeps it consistent: `pipeline/motion`'s
  `<Enter type="mask" at={s} frames={12}>` (and `Stagger`, `DrawOn`, the
  text components); every element goes through it.
- Curves: `ease.out` (easeOutCubic) for entrances, `ease.in` for exits,
  `inOut` for wipes and masks. Never expo-out: it moves ~60 % in two frames
  and measures as a pop.
- Fast energy wants short entrances (6–10 frames); calm energy can take
  15–30 frames. Never shorter than 6.

### Motion principles

Rules that keep motion feeling crafted rather than generated. Taken, with
thanks, from two MIT-licensed community skills: **remotion-motion-graphics**
by haidrrrry (github.com/haidrrrry/claude-remotion-skill) and
**video-motion-graphics** by Dylan Tarre
(github.com/dylantarre/animation-principles). Adapted to our looks and gates.

- **Two or three properties per entrance.** A lone fade is for quiet ambient
  pieces; labels and objects arrive with fade + travel + a little scale
  (`Enter type="rise"`).
- **Exits are quicker than entrances** (about two thirds as long, ≥ 6
  frames).
- **Stagger by size:** words 3 frames apart, cards and list items 4–5, big
  blocks 6. Nothing in a group enters all at once.
- **Timing starting points:** text reveal 15–25 frames, eased out; lower
  third in 12–18, out 8–12; scene transitions 10–20 frames, eased in and
  out.
- **Holds are a tool.** Fast move → stillness → next move. Contrast reads
  expensive; constant motion reads amateur. Give a long video a few real
  holds (marked `speed_curve: hold` in the plan).
- **Anticipation and follow-through.** A big move gets 2–4 frames of
  wind-up the other way; secondary parts (a scarf, a sign, a coat tail)
  settle 4–8 frames after the main move stops.
- **Arcs.** Hands, props and thrown things travel on curves, not straight
  lines.
- **Overshoot for accents only** (`ease.back`, `pop`): playful moments and
  stamps, within what the look allows.
- **One hero per frame:** the accent color and any glow go on one element.
- **Idle things breathe:** anything on screen over ~2 s gets low micro-motion
  (`Float`, `Sway`, `Breathe`, `Flicker`); a still image gets a slow push or
  pan, alternating in and out between shots.
- **Motion blur** on anything moving more than ~30 px a frame (the `push`,
  `whip` and `zoom` transitions add it; `Counter` blurs spinning digits).
- **Direct the eye with staging:** depth of field (soft far and near
  layers), the vignette and a light pool on the subject.
- **Layout:** pixel gaps, not `em`, between big text blocks; keep text off
  the frame edges and inside the safe areas.
- **SFX lead the picture** by 2–3 frames (early feels synced, late feels
  broken).
- **Look before you ship:** render stills at key frames and check them;
  watch for elements visible before their entrance (a missing clamp), text
  touching edges, and wrong layer order.

### Kinetic typography

Text should move with the voice and with intent, not a plain fade on
everything. Vary it across the video, and match it to the look.

**Per-word or per-line reveals.** A line builds as it is spoken: each word
(or phrase) masks or slides in on its own spoken word.
- Helps: the hook, a quote, the promise, a key definition.
- Hurts: long sentences (keep labels ≤ 7 words); every label built this way.
- How often: a few key lines.
- Remotion: split the text into words; word i enters at its timestamp
  from the `pipeline/vo` alignment (or 3–5 frames after the previous one),
  each with a short eased slide + fade or mask.

**Words and numbers on the spoken word.** On-screen text appears when the
voice says it, not before or after.
- Helps: numbers, names, the key term of a line.
- Hurts: every word on screen (it becomes captions, and competes with the
  picture).
- How often: the show marks; a key word now and then.
- Remotion: word timestamps from the `pipeline/vo` alignment; show the
  text at the word's start frame (± 2 frames), keep it on screen at least
  words ÷ 3 + 0.5 s.

**Numbers that count up.** A number rolls to its value as it is said.
- Helps: one or two numbers the story hinges on.
- Hurts: every number: it becomes a habit and slows reading.
- How often: sparingly.
- Remotion: `Math.round(interpolate(frame, [s, s + 18], [0, value],
  {extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)}))`,
  formatted with `toLocaleString("en-US")`.

**Emphasis on a key word.** One word in a label scales, changes color or is
underlined.
- Helps: the single word the line turns on.
- Hurts: emphasis on every label (nothing stands out).
- How often: a few per video.
- Remotion: a `spring({frame: frame - wordStart, fps: 30, config:
  {damping: 14}})` scale from 1 to 1.12, or the look's accent color.

### Pattern interrupts

**Change of scale, perspective or palette; a map or diagram moment; a
silent beat.** A sudden shift resets attention.
- Helps: before a long explanation, after ~30–45 s of the same visual mode,
  at a beat.
- Hurts: interrupts with no story reason; too many in a row.
- How often: at some beats, not at all of them.
- Remotion: a cut or travel to an extreme wide or extreme close-up; a map
  plate with an animated route (`@remotion/paths` `evolvePath`); a palette
  swap through the look's grade; a held frame with music out.

### Sound into picture

**J-cuts and L-cuts.** The next scene's sound starts before its picture
(J), or the last scene's sound runs under the new picture (L).
- Helps: a few strong scene changes, where the sound pulls the viewer into
  the next place.
- Hurts: **used often it becomes tiring**: every scene change starts to feel
  the same.
- How often: rarely: a few strong scene changes per video.
- Remotion/audio: shift the ambience or music cue 0.3–1.0 s before the cut
  (J) or let it tail 0.5–1.5 s past it (L); the voice never moves.

**Music** comes from a person's music request, else a bed composed with
`tools/music.py` from the plan's mood map; never library music picked by
itself, never Freesound.

**Fewer, better sounds.** SFX on key actions, reveals and transitions only,
not on every movement. Each planned cue gets an **ElevenLabs** sound —
never silence: the sound type's own one, a close one from the Sound
library, else one made with ElevenLabs for it (a clear, concrete prompt:
what makes the sound, the material, the action, close or dry; ≤ 3 s) and
saved for the next video; never Freesound, a code-made or an uploaded
sound. All processed (`tools/mixdown.py process`) and well under the
voice. A long library sound
is fine: it is cut to the part the cue needs (a hit's onset and tail, a
riser's peak at the end, a steady stretch of ambience), and every sound
blends in and out with curved fades — never a hard cut.
An entrance often wants a matching sound: a soft whoosh under a slide, a
soft pop under a scale-in, a pencil scribble under a draw-on (on the key
ones only).
- Helps: a sound on the reveal makes it land.
- Hurts: a sound on every movement is noise; raw field recordings sound
  harsh.
- How often: QC fails more than about 1 SFX per second over a stretch.

### Color and callbacks

**Color script along the emotional arc.** Plan the palette per stretch:
warm or cool, bright or dark, saturated or muted, following the arc.
- Helps: long videos with a clear emotional shape.
- Hurts: shifts so strong they break the look (the look's palette stays).
- How often: one plan per video, shifts at the big beats.
- Remotion: grade per chapter (CSS `filter` on the world group:
  `saturate()`, `brightness()`, `hue-rotate()` within the look's limits).

**Visual callbacks; an ending image that echoes the opening.** Bring back an
object, framing or move from earlier, changed by what happened.
- Helps: payoffs, endings.
- Hurts: a callback the viewer will not remember (too small, too early).
- How often: one or two; the ending echo is nearly always good.
- Remotion: reuse the same component and framing; change one thing (light,
  scale, who holds it).

### Endings without dead air

- End on the last image while the last line lands; the music resolves under
  it; cut to black or the end card within 1–1.5 s.
- No long fade to black, no silent tail (QC fails more than 1.5 s of silence
  at the end).
- Remotion: the final shot ends ≤ 1 s after the last word; the end card
  starts on the music's last downbeat.

## What QC checks as mistakes (not taste)

These stay hard checks in QC (`tools/measure.py render`, `plan-vs-shots`
and `audio`):
- pops: an element that appears or vanishes in one frame, or a whole-frame
  cut that no shot plans;
- a clear miss against the plan: a scene, a transition, a camera move, an
  on-screen text or a planned SFX that is not there (a planned cue is never
  silent: every cue has an ElevenLabs sound, reused or made);
- frozen frames with no motion at all that the plan did not ask for
  (`speed_curve: hold` is asking for it);
- text that appears off its spoken word, or too briefly to read;
- a clear contradiction with the plan's energy (e.g. a frozen 10 s shot
  where the plan says high energy).

Everything else in this file is taste: at most a review note, never an
automatic fix.
