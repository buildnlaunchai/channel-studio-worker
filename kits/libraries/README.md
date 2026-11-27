# Character libraries

Shared, channel-independent character art. Every on-screen person in
every channel's videos and Studio samples is drawn from here, with one
component, **`<LibraryRig library="…">`** (or **`<LibraryActor>`** when it
moves) — never drawn in code, except a **Look figure** (a Guide cast member
with no Character, drawn from its Look: "Look figures" below). A channel's
**cast** (who looks how) is not kept here: it comes from the Hub
(Studio › Characters, `bin/hub channel_characters`, `tools/characters.py`).
This folder is **not a style kit** (no `package.json` or `src/Root.tsx`).

```
kits/libraries/
  <id>/                    one folder per library (a folder with a library.json IS a library)
    library.json           the hand-written manifest (ADDING_A_LIBRARY.md has the format)
    svg/ or png/           the library's original files, copied unchanged
    LICENSE.md             its license (commercial use required)
    parts.json             generated: every part (anchors, face split) or frame (box, drop, stride) (never edit)
  open-peeps/              Open Peeps by Pablo Stanley, CC0 — ink line, faces that blink and talk (parts)
  humaaans/                Humaaans by Pablo Stanley, CC0 — flat color, faceless (no blink or talk) (parts)
  kenney-toon/             Kenney Toon Characters, CC0 — six game-sprite characters, 45 poses each, walk and run cycles (frames)
  caparison-rigs/          Caparison Rigs, our own art — Mira Hale, a cut-out character on bones: walk, gestures, face, lip sync (rig)
  index.json               generated: the catalog (every library, its part types, parts and actions with thumbnails, frame files)
  libraries.generated.ts   generated: library id → parts.json, and every frame PNG (bundled) for <LibraryRig>
  assets.d.ts              lets TypeScript import a frame PNG (Remotion bundles it as a URL)
  rig-core.tsx             the renderer and the motion planner (pure React; also copied into the Hub by npm run sync-libraries)
  LibraryRig.tsx           <LibraryRig> and <LibraryActor> for Remotion (frame from useCurrentFrame)
  cast.ts                  a channel's cast (characters.json) → <LibraryRig> / <LibraryActor> props; silhouettes
  look-figure.ts           a Look figure spec (characters.json → figures) → a one-character rig-core library (<FigureRig>, <FigureActor>)
  look-figure_test.ts      its Deno test (deno.test.json maps react for it)
  location-core.tsx        hub batch 1: a channel's background (four plates, parallax, fog, breathing lights; pure React, also synced to the Hub)
  LocationScene.tsx        <LocationScene> for Remotion: a background with the scene's people on its ground (groundAt)
  location-core_test.ts    its Deno test (no flash, no plate edge, the floor band, the layer order)
  backgrounds.json         generated (tools/backgrounds.py json): the backgrounds prompt for the Hub
  custom-actions.json      generated (tools/custom_action.py json): Add an action's rules and prompt for the Hub
  seeds/dit.json           the Department of Impossible Things cast as Hub seed data (v26 and v27 SQL insert the same)
  preview/                 a small Remotion project: the side-by-side preview, the motion preview and the sheets
  ADDING_A_LIBRARY.md      how a new library is added (one prompt, no code changes)
```

**No library is named in shared code.** `rig-core.tsx`, `LibraryRig.tsx`,
`cast.ts`, `tools/rig_library.py` and `tools/characters.py` read everything
from the manifests; a test (`LibraryCheckTest.test_shared_code_names_no_library`)
keeps it that way.

## Use (in a kit, or a video's copy of one)

```bash
python3 tools/characters.py fetch <channel_id> --out $W/characters.json   # the channel's cast from the Hub, checked
```

```tsx
import { LibraryRig, speechFromWords } from '<repo>/kits/libraries/LibraryRig';
import { castMember, silhouette, type Cast } from '<repo>/kits/libraries/cast';
import castFile from './characters.json';
const cast = castFile as Cast;

// a cast member: always the same parts; only its own poses (one outfit)
<LibraryRig {...castMember(cast, 'agent', [{ from: 72, parts: { pose: 'standing/pointing-finger-2' } }])}
    speech={speechFromWords(clip.words, fps, startFrame)} height={900} />
// a library with one pose part type also takes a pose id: castMember(cast, 'agent', 'standing/resting-2')

// someone who is not in the cast
<LibraryRig {...silhouette(cast.characters[0].library)} height={900} flip />

// a frames library character holding an action (a string = one of its actions)
<LibraryRig {...castMember(cast, 'bot', 'wave')} height={600} />

// a cast member that moves: the plan's motion → frames → <LibraryActor> on a stage
const moves = movesFromPlan(person.motion, fps, scene.start_s);
<LibraryActor {...castActor(cast, 'bot', moves)} stageWidth={1920} floorY={860} height={520}
    speech={speechFromWords(clip.words, fps, startFrame)} />
```

| Prop | What |
|---|---|
| `library` | a library id (a folder here) |
| `parts` | `{part type: part id}` — exact ids (`parts.json`, `index.json` or the sheets) |
| `timeline` | pose changes `[{from, parts: {poseable type: id}}]` in frames |
| `expression` | a face expression from the library's `face.expressions` (wins over `parts.face`) |
| `talking` / `speech` | steady talking, or speech spans `[[from, to], …]` (`speechFromWords` turns `tools/eleven_tts.py` word times into them); faces only |
| `blink` | seeded random blinks (default on): every 2.3–5.3 s, 3–4 frames, only the eyes change; faces only |
| `sway` | 0 = still, 1 = default: the upper body leans about 1° and breathes from the hip; the tilting part (the head) tilts against it |
| `flip`, `tint`, `seed` | mirror; the library's tint fills (Open Peeps: the paper; Humaaans: the skin, with its shade); timing |
| `poseChange` | `fade` (default) or `squash`; either way a new pose settles onto the ground over 6 frames |
| `silhouette` | one flat color for every shape (someone not in the cast) |
| `height`, `style`, `debug` | size (width follows the family's view box), placement, anchor dots |
| `action`, `actionFrame`, `actionStep` | frames libraries: the action shown (default idle; the talk pose while speaking), frames since it began, or the exact frame of its sequence |

`<LibraryActor>` takes the same props (no `height`/`style`/`action`), plus
`moves`, `stageWidth`, `floorY` (the floor's y, the feet stand on it),
`height`, `startX` / `face` (before the first move) and `poses`.

## Moving (every library)

A move starts at its frame `at` (or when the move before it ends, whichever
is later); `x` is where the feet stand on the stage, 0 = left edge, 1 =
right edge:

| Move | What happens |
|---|---|
| `{do: "place", x, face?}` | stands there before anything else (only the first move: later it would jump) |
| `{do: "enter", from: "left"\|"right", x, gait?: "walk"\|"run"}` | comes in from off the stage, facing where it goes |
| `{do: "exit", to, gait?}` | turns if needed and leaves the stage |
| `{do: "walk_to", x}`, `{do: "run_to", x}` | turns if needed, walks or runs there, stops |
| `{do: "face", dir}` | turns: a 6-frame flip through the middle, never a pop |
| `{do: "action", action, frames?}` | does one of its actions in place (a hold of 1.5 s, a sequence once, a hop 0.7 s) |
| `{do: "face", dir: "front"}` | a rig character turns to the camera (`left` / `right` turn it back to its side view) |
| `{do: "expression", expression}` | wears this expression from here on (a rig character, or a parts library with faces) |
| `{do: "hold", hold, prop?, hand?, for_s?, surface?, x?, from?, other?}` | hub batch 3, rig characters: what the hands hold from now on (no time of its own; the next move starts with it, except a `put_down` or `take_out`, which the next move waits for). `carry` = both hands on the sides of a box, no arm swing, the box in front of the arms and moving with the hands; `hold` = one hand (a cup, a file, a watch); `take_out` = the hand goes to the pocket (`from: "pocket"`) or to what the other hand holds (`from: "other_hand"`, `other: "envelope"`) and brings it up; `put_down` = the hand sets it on a surface `surface` (its height, 0–1 of the figure's height) at stage `x` and lets go — it stays there (walk the character to the table first: a figure does not bend); `phone_ear` = a mobile against the near ear while talking (top at eye level, bottom at the jaw, the hand cupping it from behind, the elbow down); `phone_look` (hub batch 5) = a phone looked at, one hand at chest height, the screen toward the face, the other arm relaxed; `phone_dial` = as `phone_look`, the other hand's finger on it; `phone_handset` (hub batch 5) = a landline handset, earpiece on the ear, mouthpiece near the mouth along the jaw. A phone prop held or carried becomes `phone_look`, a handset prop (`handset`, `landline`, `receiver`, `telephone` in its key, or `HeldProp.kind`) at the ear `phone_handset`; no prop ever covers the eyes or the mouth; `none` = the hands go back to the body (a held prop goes back into the pocket). `prop` = a prop key of the video (one design per named prop, `heldProps`); `hand` `left` \| `right` (default right); `for_s` = how long the change takes |

**Holding things** (hub batch 3, `rig-core` `holdPose`): a hold changes only the arm bones — two-bone IK puts each
hand where the object is, measured from the rig's own shoulders and arm length, so it fits every rig — on top of
whatever the body does: the natural walk, its planted feet and the legs are exactly as without it. The elbows always
bend the same way (outward facing the camera, down side-on: they never flip between frames). The prop
(`heldProps`: `{node, size: [w, h] as 0–1 of the figure's height}`) is drawn at the hand — a carried box between
both hands, under the hands in front of the body, over the arms — and moves with the hand frame by frame; it eases in
when taken out, fades into the pocket on `none`, and after a `put_down` RigActor draws it on the stage where the hand
left it. `castActor(cast, key, moves, heldProps)` refuses a hold that names a prop it was not given. Check:
`deno test --no-check --allow-read --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/hold_test.ts`;
proof stills: `pipeline/motion/samples/hold-poses/render.sh` → `out/hold-poses/`.

- **Frames libraries** play the real walk or run cycle and move **only when
  the picture changes, by exactly the measured step** (`advance` in
  `parts.json`), so the planted foot holds still on screen (classic
  animation on threes: the 10 fps cycle and the move stay together). Every
  walk frame stands on the floor (`lock`); the run keeps its flight frame
  (`lock: "cycle"`). Measured in a render (`FootCheck`, 512 px tall): the
  planted foot stays within 1 px for the whole time it is down.
- **Parts libraries** glide (they have no walk cycle): 0.8 heights per
  second walking, 2.2 running, with a step bob (1.2 % / 2.8 % of the
  height), a lean into the move (2.5° / 7°) that eases in and out, and the
  sway paused while moving. An action changes to one of the character's own
  poses (same outfit) and back; `jump` is a hop.
- **Expressions read on every rig character** (hub batch 5, `rig-core`
  `EXPRESSION_RULES`, applied at draw time whatever a rig stored; the build
  side is `tools/autorig.py` `EXPRESSIONS` and the made `tight` / `tense`
  mouths, and `tools/freestyle.py` `face_extra_parts`): **angry** = lowered,
  pinched brows + angry eyes + a frown or tight closed mouth (never a smile,
  a grin or teeth: `SMILE_MOUTHS`); **worried** = raised inner brows + wider
  eyes + a small tense mouth; **tired** = half-closed lids + flat, lower
  brows + a relaxed mouth. Tests: `expressions_test.ts`.
- **Rig libraries** walk and run the **natural** way (batch 2, `rig-core`
  `naturalGaitTrack`), worked out from each rig's own bones when it is
  drawn — so every rig character (Mira, built, uploaded and draft
  characters, animals on their own stored leg curves) walks this way,
  characters built before it too; the stored curves play only for a rig
  with no feet to walk on. The legs follow keyed curves like a 2D
  animator's (contact, down, passing, up; eased), the thigh and the
  shin's turn keyed so the foot (one piece with the shin) lands on its
  heel, is flat mid-stance and peels off its toe. Every frame the body
  moves exactly as far as the planted contact moved back and sits so that
  contact is on the floor: the planted foot **never slides** (tests:
  0 for the foot the body stands on; while both feet are down, the other
  one creeps at most a fraction of a percent of a leg).
  Proportions: a walk step is about 0.4 of the leg (0.35-0.47 for every
  weight and energy), the back thigh swings back about 12° (the old walk:
  13°) and the heel lifts early, so the back foot leaves the floor before it
  trails far behind the hips (a planted foot at most 0.32 of a leg behind
  them, beyond where it stands); a run steps about 0.75 of the leg. The
  stride is fitted so the walk ends on its mark: a whole number of steps,
  the whole stride bent by at most 20 % (the leg's swing and its roll
  together, so the travel follows), the first and last strides taking up
  the rest. The hips and chest
  counter-rotate, the arms swing opposite the legs a few frames later
  (elbows bend more forward, hands trail), the head is steadier than the
  chest; anticipation before the first step, a settle after the last, a
  run that leaves the ground. **Hub batch 5 (no limp):** both steps are
  identical in timing and length on screen — a 3/4 rig's hips are drawn
  side by side, so while walking they gather under the body (`HIP_GATHER`,
  a `nudge` of the hip joints) and both heels land on one line; both feet
  walk on one sole and one floor level; no per-cycle variation; the hips
  and chest sway once per step, at most `SWAY_MAX` (1°) either way; the
  bob is an eased cosine of `WALK_BOB` (2.5 %) of the height, lowest just
  after each heel lands and highest at passing, with the planted thigh
  squashing or stretching a few % (`LEG_GIVE`) so the sole sits exactly on
  the floor and the weight changes feet without a drop; the foot leaving
  lifts a hair clear (`TOE_CLEAR`) instead of sliding. Facing the camera,
  a walk (`action: walk` while facing front) steps toward us in place
  (`frontGaitPose`: the swing foot lifts, its thigh drawn shorter; the
  same bob; both steps mirror). Tests: `walk-symmetry_test.ts`. **Weight and
  energy** (`gaitStyle` on `<LibraryActor>`/`planMoves`, a rig's
  `motion`, a cast member's `motion`, else `gaitStyleFromText(name +
  role)`: "Nonna", "grandma" → heavy and slow; "kid", "delivery" →
  bouncy) change timing, stride, knee bend, lean and swing. A turn
  between views is a 6-frame turn with a slight squeeze; from one side to
  the other it turns through the front. A gesture eases in with a small
  settle and out before its time is up. Proof:
  `pipeline/motion/samples/natural-walk/render.sh` (before/after).
- **Talking**: faces move their mouths (as before); a frames library shows
  its talk pose with a small bob, or only the bob when it has none; a rig
  character's mouth follows `lipSync` (`visemesFromWords(words, fps,
  start)`: each word's letters → mouth shapes, the word's time shared
  among them) or, with only `speech` spans, a seeded talk cycle.
- `characterActions` / `memberActions` list what a character can do;
  `planMoves` refuses anything else with the list. `tools/characters.py
  people` checks a plan's moves before Animation (WORKER_CONTRACT.md
  §3.17).

## How a library is drawn (rig-core)

Each part type sits at its **offset** in the figure per pose family (an
anchor of the family, a fixed point, or a point inside the part it hangs
from). The **root** part type (Open Peeps: `pose`; Humaaans: `bottom`; a frames library: `character`)
decides the family. **Sway** leans the upper part types from the family's
pivot; with `cut: true` (Open Peeps, whose pose is one drawing) the root is
cut at the pivot (legs clipped below, upper body masked above, so no seam
shows). The **tilt** part (the head) and everything hanging from it tilt
together. **Faces** (Open Peeps) are split into brows, eyes, nose and mouth
by the build: a blink swaps only the eyes, talking only the mouth.

A **frames** library draws one picture per frame (an `<img>`: Remotion's
`<Img>` in a video, which waits for the picture; a plain one in the Hub),
picked from the action's sequence at its own fps, dropped onto the ground
line by its `drop`, mirrored for `flip`, breathing from the feet (`sway`),
with the tint as an SVG color-wash filter and a silhouette as a one-color
filter. Its files reach the renderer through `assetUrl`: the bundled
imports in `libraries.generated.ts` here, the synced copies in the Hub.

A **rig** library draws one picture per bone (`<img>`s like a frames
library's, so the same `assetUrl` and `Img`), each placed by forward
kinematics (`rigPose`: a bone's joint is a point on its parent's piece; the
same math as `tools/rig_library.py rig_pose`, which the build uses to
measure the gaits) and stacked in the view's draw order (a gesture may bring
a bone to the front). At each frame `rigFrameState` decides the view, the
bone angles (the gait's curves, or idle breathing and sway plus a
gesture's pose), the slots (expression, blink, the mouth from `lipSync`,
the gesture's hands) and the body's drop. The camera-facing view is never
mirrored; tint and silhouette are the same filters as a frames library's.

## The libraries

**Caparison Rigs** (`caparison-rigs/`, `kind: rig`, our own art): **Mira
Hale**, the DIT lead (rookie field agent). From five ChatGPT sheets
(`mira-hale/source/`, copied unchanged): 62 pieces cut by
`tools/rig_cutout.py` (61 drawn: the coat skirt as left and right panels;
the three reference figures are only for checking), skin matched to the
reference sheet, the arms' and skirt's mustard to the coat's, the joint
caps' circles painted out where they cross a limb. Two views: **front**
(faces the camera) and **three-quarter** (faces right, mirrored to face
left), 19 bones each: hips, thighs, lower legs with the boots, the coat
skirt over the thighs (made 7.5 % longer, to the knees, as in the
reference; it follows the hips a little later), torso, head, eyes, brows,
mouth, upper arms, forearms, hands, and the bones that draw part of a
piece: the jaw (the head above the neck, drawn over the neck), the
shoulders (the upper arm's dome, under the coat). The torso is
`source/torso-v2.png` (a shirt collar with points and a visible neck): its
neck's top outline is cut off and sits under the jaw, so the head's neck
and the torso's neck join with no seam. Joints at the neck,
shoulders, elbows, wrists, hips and knees, on the centers of the art's
round caps; the parent is clipped at the joint and drawn over the child, so
a bend shows a smooth knee or elbow and no circle. The coat skirt is two
panels hung from the upper coat (which fades over their tops: no seam);
in a walk or run the front panel swings forward with whichever leg is
forward and the back panel with the leg behind, a little later, so no leg
pokes out of the coat. Write and hand on hip use two-bone IK (the pen tip
stays on the clipboard, the fist on the hip at the belt line, elbow out).
She writes with her right hand in both views (never mirrored: the back of
the hand to the camera, the wrist straight on the forearm, the fingers
toward the pen tip); in three-quarter the far hand holds the board in
front of her, inside the figure box. Walk: 32 frames (1.07 s)
a cycle, 717 units (0.7 of her height) a cycle, the body bobs 18 units,
the arms counter-swing, the coat sways; run: 20 frames, 1077 units a cycle
(an even speed: the stance foot slides up to 51 units a cycle). Gestures:
`point`, `open_palm`, `fist`, `write` (the pen's tip moves over the
clipboard), `hand_on_hip`, in both views. Expressions: `neutral`,
`suspicious`, `shocked`, `tired`, `determined`, `smile` (eyes, brows and
mouth together); a blink (half, shut, shut, half); lip sync with the eight
talking and rest mouths (`mbp`, `ee`, `eh`, `ah`, `wide`, `oh`, `oo`, `rest`;
`fv` uses `ee`); `smile` and `frown` are expression mouths. Checked by
`RigLookTest` (tools/tests): the jaw over the neck (the v2 torso, no
seam), no visible joint circle at any frame (caps painted out crisply, no
blur), the coat's join, the pen tip on the board and the board in view
and inside the figure box, the writing hand on the forearm's line, the far
shoulder behind the coat, the hand on the hip, legs inside the coat. Limits: no back
or profile view (the side reference is not cut: no profile head); one
drawing per hand (mirrored for the other side) and no 3/4 arms or hips (the
front ones are reused, mostly under the coat); hand on hip uses the fist;
the coat's join is a 10 px fade (not a redrawn seam); the feet do not
bend at the ankle (the boot is part of the lower leg, so it rolls heel to
toe); the run has no flight phase (a jog).

**Open Peeps** (`open-peeps/`, `parser: paths`): 64 poses (standing,
sitting, bust), 46 heads, 30 faces, 17 facial hair, 9 accessories. Measured
anchors (neck per family, face, facial hair, accessory in the head), every
pose on one ground line per family (`drop`). Limits: the arms are part of
the outfit, so a character changes pose only within its outfit group (a
few groups have 4 poses, most have 1); seven faces never blink (brow and
eye are one stroke); dark glasses hide blinks; `sitting/bike` and
`sitting/wheelchair` draw past the view box.

**Kenney Toon Characters** (`kenney-toon/`, `kind: frames`): 6
characters (Female adventurer, Female person, Male adventurer, Male person,
Robot, Zombie), each the pack's 45 HD poses (192 × 256 palette PNGs, 270
files), as 32 actions: `idle`, `walk` (8 frames, 10 fps), `run` (3 frames,
10 fps), `talk`, `wave` (switch0 ↔ interact, 4 fps), `point`, `reach_down`,
`hands_up`, `cheer` (2 frames), `jump` (hop), `think`, `hold`, `arms_wide`,
`look_aside`, `back_turned`, `hands_behind`, `duck`, `hit`, `hurt`, `fall`,
`fall_over`, `lie_down`, `slide`, `push`, `push_back`, `pull`, `punch` (3
frames, once), `kick`, `flying_kick`, `climb` (2 frames), `hang`, `rope`.
The ground is the frame's bottom (every idle-like pose touches it). Measured:
`walk0` is drawn 2 px up (dropped onto the floor), the walk moves 143–144 px
per cycle (steps 10–24.5 px; 5 of 8 steps from a planted foot), the run
120–129 px per cycle (both female characters draw the whole run 5 px up: the
cycle is dropped together, so its flight frame stays in the air). The
cycles face right. Tint is a **color wash** (35 % multiply over the whole
character). Limits: **no sit pose** (`duck` is a crouch; a plan's `sit` is
refused), no blink and no moving mouth (the talk pose has its mouth open),
the wave is two poses (an arm up, then out), the Vector SVGs are not used
(Chrome draws their filters with halos and seams), one size of art (192 ×
256, so above about 2.5× it softens), `back_turned` is a back view but
`from_behind` stays refused (the outfit still shows who it is).

**Humaaans** (`humaaans/`, `parser: tree`): 12 bottoms (8 standing, 4
sitting, each with its own seat or wheelchair), 10 tops with arms, 18 heads
(hair, hijabs, turbans), all at the pack's fixed joins (head (82, 0), top
(22, 82), bottom (0, 187)), drawn head → bottom → top. Limits: **no
faces**, so no blink, talk or expression; one character may stand and sit
in the same outfit (`mix_families`), but only the blue jeans and the blue
sweater have pose mates; no back views. Tint recolors the skin
(`#B28B67`, its shade `#997659` at 0.86).

## Look figures (a Guide cast member with no Character)

In a Studio sample or a Reference-mode video, a Guide cast member
(Studio › Guide › Cast) who speaks or is on screen and has **no Character**
is drawn in code from its **Look** (hair, clothes, colours, props, glasses,
hats), its **age** and its **role** (gender words: "mother", "her son",
"waitress", …), in the **Guide's style** (its palette, outline on or off and
its weight, flat or shaded):

```bash
python3 tools/characters.py fetch <channel_id> --guide $W/claim.json --out $W/characters.json   # → characters.json "figures"
python3 tools/look_figures.py spec "Curly red hair, green hoodie, coffee mug" --role "barista, she" --age 20s   # one spec, to look at
```

```tsx
import { FigureRig, FigureActor, speechFromWords } from '<repo>/kits/libraries/LibraryRig';
import { castFigure, figureActor, person } from '<repo>/kits/libraries/cast';

<FigureRig {...castFigure(cast, 'rosa', 'explain')} speech={speechFromWords(rosaWords, fps)} height={900} />
<FigureActor {...figureActor(cast, 'rosa', movesFromPlan(p.motion, fps, scene.start_s))} stageWidth={1920} floorY={980} height={600} />
const who = person(cast, 'rosa');   // {kind: 'rig', props} for a Character (it always wins), else {kind: 'figure', props}
```

- **One design per person per video**: `tools/look_figures.py` writes one
  spec per person into `characters.json`, and every shot draws from it
  (the same Look, role, age, key and style always give the same spec).
- **Poses** (the body only; hair, face, glasses and hat never change):
  `stand`, `explain`, `point`, `wave`, `think`, `cross_arms` (not while it
  holds a prop). Actions in a plan's motion: those poses and `jump`.
- **Living**: `look-figure.ts` builds a one-character parts library for
  rig-core, so a figure blinks, its mouth cycles three shapes inside speech
  spans (`speechFromWords`), the head sways, a pose change fades, and it
  enters, walks, runs, turns and hops like any parts character. Expressions:
  `calm` (default), `happy`, `serious`, `worried`, `surprised`, `explaining`.
- `figureHead(spec)` gives the head's place in the figure (for a close-up).
- **Rules**: a Character with the same key or name always wins (the figure
  is dropped, even from an older characters.json); a Look that says
  **voice only** (or "off screen", "never seen") is never drawn; what a
  figure cannot show is listed in the spec's `unshown`.
- Check: `deno test --no-check --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/look-figure_test.ts`
  (also run by `tools/tests/test_look_figure_draw.py` when deno is
  installed); contact sheets: `FiguresSheet`, `FiguresFaces`,
  `FiguresPreview` below.

## Built characters and lip sync (contract 28)

A character made in the Hub's **New character** (Upload rig, Freestyle,
OpenAI) is a one-character rig library `built-<key>-<tag>` built by
`tools/character_build.py` (`tools/parts_sheet.py` cuts a parts sheet,
`tools/autorig.py` rigs it, `tools/freestyle.py` takes Claude's own design).
Its files live in R2, not here: `tools/characters.py fetch --public
<kit>/public` downloads them into the kit's `public/built/<id>/` and puts its
manifest in `characters.json` → `built`; `castMember` / `castActor` call
`registerCast(cast)`, so `<LibraryRig library="built-…">` draws it like any
library. Every character talks with Rhubarb's nine mouths:
`lipSync={lipSyncFor(line, fps, start)}` (rig-core; Rhubarb's cues from
`clips.json` → `mouth`, else the word times). The still preview sheet, the
thumbnails and the lip-sync strip are Remotion stills in
`preview/src/Character.tsx`, rendered by `preview/render-character.mjs`.
`samples/` holds Desmond's sample parts sheet and two Freestyle designs;
`parts-sheet.json` is the sheet's layout and prompts for the Hub
(`python3 tools/parts_sheet.py json --out kits/libraries/parts-sheet.json`).

## Build, check, preview

```bash
python3 tools/rig_library.py build       # every library.json + svg/ → parts.json, index.json, libraries.generated.ts
python3 tools/rig_library.py check       # all manifests valid and every generated file current (exit 1 when stale)
python3 tools/rig_library.py list        # the installed libraries and their credits
python3 tools/rig_library.py report humaaans
python3 tools/rig_library.py resolve open-peeps '{"parts": {"pose": "walking-1", "head": "bun", "face": "smile"}}'
python3 tools/rig_library.py report kenney-toon   # a frames library: actions, drops, measured strides
python3 -m unittest tools.tests.test_rig_library tools.tests.test_characters tools.tests.test_look_figures tools.tests.test_look_figure_draw
python3 tools/look_figures.py figures kits/libraries/seeds/figures-guide.json --out kits/libraries/seeds/figures.json   # the figures preview's specs

cd kits/libraries/preview && npm install
npx remotion render src/index.ts LibrariesPreview ../../../out/libraries-preview.mp4   # one character from EACH library, side by side
npx remotion render src/index.ts CastPreview ../../../out/cast-preview.mp4             # two DIT cast members from the seed
npx remotion render src/index.ts MotionPreview ../../../out/motion-preview.mp4         # a frames character walks in, waves, talks, runs off; a parts one glides in
npx remotion render src/index.ts FootCheck ../../../work/foot --sequence --image-format=png   # transparent frames: measure the planted foot
npx remotion render src/index.ts RigPreview ../../../out/rig-preview.mp4                # a rig character: walks in, turns, talks (lip sync), gestures, writes, walks off
npx remotion render src/index.ts RigFootCheck ../../../work/rigfoot --sequence --image-format=png
npx remotion still src/index.ts Sheet-caparison-rigs-expressions ../../../work/libs/expressions.png   # every expression, every view, and the mouth shapes
npx remotion still src/index.ts Sheet-caparison-rigs-actions ../../../work/libs/rig-actions.png       # every gesture, every view, and the walk
npx remotion still src/index.ts RigCloseups-joints ../../../work/libs/joints.png   # close-ups: collar, joints, seam, write, hip, skirt, shoulders
npx remotion still src/index.ts Sheet-caparison-rigs-final ../../../out/mira/final-sheet.png   # one still: rest and write in both views (one tinted), talking, three expressions
npx remotion still src/index.ts Sheet-kenney-toon-actions ../../../work/libs/actions.png  # a frames library: every action's frames
npx remotion still src/index.ts Sheet-humaaans-body ../../../work/libs/body.png       # Sheet-<library>-<type> for every type
npx remotion still src/index.ts FiguresSheet ../../../work/libs/figures.png         # every Look figure of seeds/figures.json in every pose
npx remotion still src/index.ts FiguresFaces ../../../work/libs/faces.png           # their faces: calm, blink, the talking mouths, expressions
npx remotion render src/index.ts FiguresPreview ../../../out/figures-preview.mp4    # they change pose and talk in turn; one walks in, waves, walks off
```

After a build, the Hub needs the new catalog: in Caparison-ERP run
`npm run sync-libraries` (docs/yt-channel-hub/CHARACTERS.md).
