# Adding a character library

A new library is **data, not code**: one folder `kits/libraries/<id>/` with
the original files, a license and a `library.json`. Nothing else in the
worker or the Hub names a library, so after a build (and a sync in the Hub)
it appears in `<LibraryRig>`, `<LibraryActor>`, the previews,
`tools/characters.py` and the Hub's Character Builder on its own.

There are **three kinds** (`"kind"` in `library.json`):

| Kind | What the pack is | Example | How it moves |
|---|---|---|---|
| `parts` (the default) | cut-out **SVG parts** assembled into a figure (legs, top, head, face…) | Open Peeps, Humaaans | glides with a step bob and a lean; actions are poses the character already has |
| `frames` | **whole-character PNG frames**, one picture per pose, with walk/run cycles | Kenney Toon Characters | plays its real walk and run cycles, feet locked to the ground; actions are frame sequences |
| `rig` | **our own art sheets** of one character's body parts (torso, limbs, hands, head, eyes, brows, mouths), cut into pieces on bones | Caparison Rigs (Mira Hale) | walks on its own leg cycle with the stance foot planted; gestures are poses; blinks, expressions, lip sync; front and three-quarter views |

Pick `frames` when the pack draws every pose of every character as one
picture (sprite sheets, "Poses" folders); pick `parts` when it gives loose
parts to combine; pick `rig` for one of our own characters drawn as body
parts on white sheets (see "A rig character" at the end).

## The one prompt

Put the downloaded pack in `~/Projects/dit-assets/<name>/`, then give Claude
Code (in `caparison-hub-worker`) exactly:

> add the library in ~/Projects/dit-assets/<name>

## What Claude Code must do (and produce)

1. **License first.** Find the pack's license file (and the pack's own
   site if there is none). If it is **not free for commercial use**, stop
   and say so: nothing is copied. Otherwise write `LICENSE.md` with the
   license, its link, the exact wording it came from, what was copied and
   what was not. (`library.json` refuses `commercial_use: false`.)
2. **Inventory.** List the pack (ignore `__MACOSX`, `.DS_Store`, composed
   scenes, backgrounds). **Parts:** which folders are part types (pose or
   body, legs, top, head, face, hair, accessories, …), how many files each,
   their canvases (`viewBox`), their fills, any transforms. **Frames:** the
   characters, the poses per character (the same names for every character?),
   which are **cycles** (walk, run, climb: the frame order by number) and which
   are **single poses** (idle, talk, point, sit, jump, hurt, …), PNG and/or
   vector, their sizes, and **the foot line** (`report` prints each frame's
   opaque box; is the ground the frame's bottom?). Prefer vector files, but
   only if Chrome (which renders the videos) draws them exactly like the
   pack's PNGs: render one beside its PNG and look. Say what will not be
   copied and why.
3. **Copy the files unchanged** (byte for byte; check with `cmp`). Parts:
   only the part SVGs, into `kits/libraries/<id>/svg/<type folders>/`.
   Frames: one folder per character (`png/<character>/`), the original file
   names (the frame name is the text after the last `_`: `…_walk0.png` →
   `walk0`).
4. **Measure, never guess.** Parts: the joins from the pack's own composed
   figures or templates (where each part's top-left sits in a figure, per
   pose family), the sway pivot (the hip), the tilt pivot (the neck, inside
   the head), and the ground. Frames: the build measures everything (opaque
   boxes, the ground drop of a `lock` action, the walk and run stride from
   the planted foot); you only set the `contact_band` if the feet are drawn
   unusually.
5. **Write `library.json`** (formats below): id = the folder name, name,
   license, credit line, art style, views, `facing` (the way the figures
   face, so a walk turns them toward where they go), and then the kind's own
   fields. Name the **actions** people will ask for (wave, point, sit, jump,
   …) with the pack's own drawings; an action the pack cannot draw is left
   out (the plan check then says what the character can do instead).
6. **Build and check:** `python3 tools/rig_library.py build`, then
   `report <id>`; fix every warning that matters. Render the sheets
   (`npx remotion still src/index.ts Sheet-<id>-<type> …` in
   `kits/libraries/preview/`; a frames library also has `Sheet-<id>-actions`)
   and **look at them**: parts: every part on the default character, heads
   on necks, tops on waists, feet on the ground; frames: every action's
   frames on the red ground line.
7. **Preview:** render `LibrariesPreview` (one character from every library,
   side by side, with credit lines) and `MotionPreview` (a frames character
   walks in, waves, talks and runs off beside a parts cast member). For a
   frames library, render `FootCheck` as a PNG sequence and check that the
   planted foot holds still between frames (README › Moving).
8. **Tests:** the whole worker suite (numpy, scipy, soundfile, ffmpeg, 0
   skipped). Add a short test of the new library's counts and one resolved
   character to `tools/tests/test_rig_library.py` (a frames library: its
   frame count, the walk drop and stride).
9. **Docs:** a section in `kits/libraries/README.md` (counts, joins or
   actions, limits: what it cannot do).
10. **Commit** on a branch (`feat/library-<id>`): the files, `LICENSE.md`,
    `library.json` and the generated `parts.json`, `index.json`,
    `libraries.generated.ts`. Do not push. Tell the person to run
    `npm run sync-libraries` in Caparison-ERP (and commit and deploy there).

No code changes. If the pack needs something the format cannot say (a new
SVG feature, a part that moves in a new way, frames that are not on one
canvas), stop and describe it instead of special-casing the library in code.

## `library.json` (schema `caparison.library/1`)

```jsonc
{
 "schema": "caparison.library/1",
 "id": "humaaans",                                  // = the folder name
 "name": "Humaaans",
 "license": {"name": "CC0 1.0 Universal (public domain)", "url": "https://…", "file": "LICENSE.md",
             "commercial_use": true, "attribution_required": false},
 "credit": "Characters: Humaaans by Pablo Stanley (humaaans.com), CC0",   // shown wherever its characters are
 "art_style": "Flat vector people with no outlines …",                    // shown in the builder; a look guide may cite it
 "source": "where the files came from and what was copied",
 "views": ["front"],                                 // add "back" only when the pack has back views
 "parser": "tree",                                   // "paths": flat M/C/L/Z paths + translate (needed for faces and measured ground lines)
                                                     // "tree": any safe SVG (shapes, groups, transforms, masks); unsafe elements refused
 "families": {                                       // pose families; anchors are points in the figure
  "standing": {"label": "Standing", "anchors": {"hip": [155, 180]}, "lean": 1},
  "sitting":  {"label": "Sitting",  "anchors": {"hip": [155, 180]}, "lean": 0.5}
 },
 "mix_families": true,                               // may one character stand in one scene and sit in another?
 "ground": {"mode": "canvas"},                       // "align" (paths only): every root part stands on one measured line;
                                                     // "exclude": [ids], "canvas_families": [families whose ground is the canvas]
 "view_pad": 20,
 "part_types": [                                     // in the builder's order
  {"id": "bottom", "label": "Legs and shoes", "root": true, "poseable": true, "canvas": [300, 239], "at": [0, 187],
   "folders": {"standing": "svg/bottom/standing", "sitting": "svg/bottom/sitting"}},  // the root: one folder per family; ids "<family>/<slug>"
  {"id": "body", "label": "Top and arms", "poseable": true, "folder": "svg/body", "at": [22, 82]},
  {"id": "head", "label": "Head and hair", "folder": "svg/head", "at": [82, 0], "tilt": {"pivot": [66, 100]}}
  // also: "attach": {"anchor": "neck"} (a family anchor) or {"to": "head", "at": [x, y]} (inside another part),
  //       "optional": true (may be left out; a "* None" file gives a "none" part)
 ],
 "draw_order": ["head", "bottom", "body"],
 "sway": {"pivot": "hip", "cut": false, "upper": ["body", "head"]},   // cut: true = the root is one drawing, cut at the pivot
 "tint": {"label": "Skin tone", "fills": {"#B28B67": 1, "#997659": 0.86}, "presets": ["#B28B67", "#915B3C"]},  // or null
 "face": null,                                        // or {type, split, expressions, blink, talk} (see open-peeps/library.json)
 "outfits": {"body": {"pointing-forward": "blue-sweater", "pointing-up": "blue-sweater"}},  // poseable type → part → group
 "defaults": {"bottom": "standing/skinny-jeans", "body": "pointing-forward", "head": "short-1"},
 "silhouette": {"bottom": "standing/baggy-pants", "body": "long-sleeve", "head": "short-2"}
}
```

A parts library may also say how it faces and what it can do (both
optional):

```jsonc
 "facing": "right",                                  // "front" (default), "left" or "right"
 "actions": {                                        // the actions a plan may ask for; "jump" (a hop) is built in
  "point": {"label": "Point", "poses": {"body": ["pointing-forward", "pointing-up"]}},  // one of these poses…
  "sit":   {"label": "Sit", "family": "sitting"}     // …or any pose of this family
 }
```

A character can do an action only when **its own poses** (its outfit) have
one of them: an Open Peeps agent whose poses include `standing/pointing-
finger-2` can point; one in an outfit with a single pose can only hop.

`tools/rig_library.py` checks every field and names the one to fix. The
catalog (`index.json`) gives the Hub each part's thumbnail (its own SVG),
family, outfit, and for faces whether it blinks and talks.

## `library.json` for `"kind": "frames"`

```jsonc
{
 "schema": "caparison.library/1",
 "kind": "frames",
 "id": "kenney-toon", "name": "Kenney Toon Characters",
 "license": {…}, "credit": "…", "art_style": "…", "source": "…",
 "views": ["front"],
 "canvas": [192, 256],                               // every frame's size (each is checked)
 "facing": "right",                                  // the way the walk and run cycles move
 "ground": {"mode": "canvas", "contact_band": 4},    // the ground is the frame's bottom; feet = 4 px above it
 "characters": {                                     // character id -> its label and its folder of frames
  "robot": {"label": "Robot", "folder": "png/robot"}
 },
 "actions": {                                        // every frame name = the text after the file's last "_"
  "idle": {"label": "Idle", "frames": ["idle"]},                                    // a single pose
  "walk": {"label": "Walk", "frames": ["walk0", "…", "walk7"], "fps": 10, "loop": true, "lock": true},
  "run":  {"label": "Run", "frames": ["run0", "run1", "run2"], "fps": 10, "loop": true, "lock": "cycle"},
  "wave": {"label": "Wave", "frames": ["switch0", "interact"], "fps": 4, "loop": true},  // a gesture made of two poses
  "punch": {"label": "Punch", "frames": ["attack0", "attack1", "attack2"], "fps": 8},    // played once
  "jump": {"label": "Jump", "frames": ["jump"], "hop": true}                          // shown during a hop
 },
 // lock: true = every frame on the ground line; "cycle" = the whole cycle moved by one
 // amount (keeps a run's flight frame in the air); none = as drawn
 "roles": {"idle": "idle", "walk": "walk", "run": "run", "talk": "talk"},   // talk optional: else a small bob
 "tint": {"label": "Color wash", "mode": "wash", "strength": 0.35, "presets": ["#7FB2E5"]},  // or null
 "defaults": {"character": "male-person"},
 "silhouette": {"character": "male-person"}
}
```

The build reads every frame (it must be `canvas` sized and not empty), adds
each character's per-action `drop` (lock) and, for the walk and run roles,
the **advance** of every step: how far the planted foot moves between two
frames (found `contact_band` px above the ground in both), so the figure
moves exactly that far when the picture changes and the foot stays put.
Steps without a planted foot in both frames (a passing pose, a flight
frame) take the mean. A frames library has one part type, `character`; the
Hub stores a character as `parts: {"character": "<id>"}` (no poses), so it
needs no new database fields. The catalog lists, per character, a thumbnail
for every action and every frame file (the Hub copies them).

## A rig character (`"kind": "rig"`)

Our own characters (no third-party license): the art sheets are in
`~/Projects/dit-assets/<name>/` (a reference sheet with the whole figure,
and sheets of body parts on white: torso, hips, thighs, lower legs with the
feet, upper arms, forearms, hands, the head without a face, eyes, brows,
mouths; a three-quarter torso, coat or legs where the view needs them). The
prompt is the same (`add the library in ~/Projects/dit-assets/<name>`, or add
the character to an existing rig library), and Claude Code:

1. **Inventory first.** Copies the sheets unchanged into
   `kits/libraries/<id>/<character>/source/` (`cmp`), names every piece in
   `<character>/cutout.json` (sheet, box; `skin: true` where skin shows; the
   reference figures as `ref-*`), then `python3 tools/rig_cutout.py
   inventory <id> <character> --out contact.png` lists every piece found
   per sheet with its box and draws a labeled contact sheet. A piece may be
   part of a drawing (two boxes: the coat skirt's left and right panels),
   `coat: true` matches the coat's color to `coat_reference`, and
   `erase_arcs: [[cx, cy, r, "above"|"below"]]` paints out a joint cap's
   circle where it crosses the limb (fit the circle on the outline first) (a piece with no
   name is "not used"; a named piece with no drawing is "MISSING"). **Stop
   and say so** when a needed piece is missing or unusable.
2. **Cut**: `python3 tools/rig_cutout.py cut <id> <character>` writes
   `pieces/<piece>.png` (transparent, full resolution, the outline kept and
   un-matted against its own ink so no white halo shows, skin matched to the
   reference). Look at a few on a dark color.
3. **Rig** (`<character>/rig.json`, schema `caparison.rig/1`; units = pixels
   of the reference figure, piece points in the piece's own pixels):
   - `pieces`: `{scale (number or [x, y]), pivot?, aim?, clip?, fade?, contacts?}`
     — `aim` = the way a hand points in its picture (degrees, 90 = down), so
     it turns to point down its forearm; `clip` = the part of the piece to
     draw (a rect [x0, y0, x1, y1] or a polygon [[x, y], …]); `fade` = the
     rect clip's bottom px fade out (a join that blends into the piece
     under it); `contacts` = the sole's ground points (the feet).
   - `slots`: `{eye|brow|mouth|hand: {pattern: "eye-{state}-{side}", states,
     default, scale?}}`: the piece a slot bone draws changes with its state.
   - `views`: `{front: {label, faces: "camera", root, bones, draw},
     three-quarter: {…, faces: "side"}}` — each bone `{id, parent, at,
     piece | slot, pivot, rot?, scale?, side?, mirror?}`: its joint is the
     point `at` on its parent's piece, its own `pivot` sits there (put both
     at the center of the art's round joint caps, so a bend shows no gap);
     `draw` lists every bone once, back to front. A bone may have its own
     `clip`, so two bones can draw parts of one piece: Mira's `face` is the
     head above the neck (drawn over the torso's neck, whose top outline is
     cut off under the jaw: no seam; the head's own neck goes under it), her
     `shoulder_*` is the upper arm's dome (under the coat; the arm itself,
     clipped at the shoulder line, goes over it). Joints: put the parent
     over the child, clip the parent's cap off at the joint and paint out
     the child's inner arc (`erase_arcs`): a bend then shows a smooth knee or
     elbow, never a circle (the arc is filled from its neighbors, never
     blurred). A hand slot piece's `pivot` is its wrist and `aim` the way
     the wrist points into the hand, so with angle 0 the hand continues the
     forearm; never mirror a hand to fix its direction. The side view faces the
     library's `facing`; it is mirrored to face the other way. Walking and
     running happen in the side view.
   - `poses` (gestures): `{label, views: {<view>: {angles, slots, mirror?,
     front_of?, wiggle?, reach?}}}` — `front_of` draws those bones over everything
     in its own order (the last on top); `reach` = two-bone IK `{bones:
     [upper, lower], end, tip, to, at, path?, period?, bend?}`: the point
     `tip` of the `end` bone's piece lands on `at` of the `to` bone's piece
     (moving along `path`, piece px, every `period` frames), `bend` (1 or -1)
     picks the elbow side (the pen on the clipboard, a hand on the hip);
     `wiggle` = `{bone: [degrees, period frames]}` while it is held.
   - `gaits`: `walk` and `run`: `{view, frames (at 30 fps), curves: {name:
     [[phase, degrees], …]}, bones: {bone: [curve, phase offset, gain?]}, smooth?}`
     (a coat panel: a curve of the forward or the back thigh, a negative
     offset = a lag, a gain under 1)
     — the build measures them so the stance foot stays planted (`smooth` =
     an even speed, and the build reports how far the foot then slides).
   - `idle` (breathing, sway), `face`: `{expressions: {id: {eye, brow,
     mouth}}, blink: [eye states], visemes: {rest, mbp, ee, eh, ah, wide, oh,
     oo, fv: mouth state}}`.
   Fit it with `rig_cutout.py`'s `compose` (Pillow, quick) beside the
   reference figure; then `python3 tools/rig_cutout.py thumbs <id>
   <character>` (one picture per view, for the Hub).
4. **`library.json`**: `"kind": "rig"`, `facing` (the side view's way),
   `characters: {<id>: {label, rig, default_view, thumbs: {view: png}}}`,
   `actions: {id: {label, pose? | gait?, loop?}}`, `roles` (idle, walk, run:
   walk and run are actions with `gait`), `tint` (`mode: "wash"`) or null,
   `defaults` and `silhouette` (`{character, view}`).
5. **Build, check, look**: `python3 tools/rig_library.py build` and
   `report <id>`; in `preview/`: `Sheet-<id>-actions`,
   `Sheet-<id>-expressions`, `RigPreview` and `RigFootCheck` (a PNG
   sequence: the planted foot holds still).
6. **Tests and docs** as for the other kinds; a cast member may then use it
   (`parts: {"character": <id>, "view": <view>}`, `expression`, `tint`).

A rig character is stored with no new database fields. Its pieces reach
the renderer like a frames library's frames (`libraries.generated.ts` here,
the Hub's synced copies there).

