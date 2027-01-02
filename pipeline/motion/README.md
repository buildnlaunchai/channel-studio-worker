# pipeline/motion: the shared motion library

Ready-made, tuned motion for every kit (Remotion 4, TypeScript, only `react`
and `remotion`). Animation **assembles shots from these components and the
kit's own sets and characters** instead of animating basic shapes from
scratch, so every video gets the same polish: eased entrances, kinetic type,
motivated camera moves, living frames.

- **Theme-driven:** fonts, palette, texture and motion defaults come from the
  kit's `src/motion-theme.ts` (`defineTheme`), passed once with
  `<MotionTheme theme={theme}>`. Components never hard-code a font or color.
- **Never a pop:** every component enters and leaves over at least 6 frames,
  eased (`ease.out` is easeOutCubic, never expo: expo moves ~60 % in two
  frames and measures as a pop). Wipes and masks start slowly.
- **16:9 and 9:16:** sizes come from `useVideoConfig()`.
- **Deterministic:** all randomness is seeded (`random()` from remotion), so
  chunked renders match.
- `pipeline/motion/tools/envelope.py`: a VO line's loudness per frame, for
  lip sync.

## Wiring

Every kit (and `pipeline/film`, and variant previews with their own
project) has the alias in `remotion.config.ts` (it finds `pipeline/motion/src`
by walking up, so a copy of the kit under `work/<episode>/` works too) and in
`tsconfig.json` (`paths`). Import from `'@motion'`:

```tsx
import { MotionTheme, Enter, SpokenWords, Scenes, Scene, Camera, LayerG, Particles, Finish } from '@motion';
import { theme } from '../motion-theme';

export const Episode = () => (
  <MotionTheme theme={theme}>
    <Scenes>{/* … */}</Scenes>
    <Finish />  {/* the look's texture, grain and vignette, on top of everything */}
  </MotionTheme>
);
```

A new kit copies an existing `remotion.config.ts` and writes its
`src/motion-theme.ts` from its `GUIDE.md` (fonts, palette, texture).

**Reference reel:** `kits/lost-jobs/src/motion-demo/` (`MotionDemo` 16:9,
`MotionShort` 9:16) uses almost every component below in a real look.

## Theme

```ts
// kits/<kit>/src/motion-theme.ts
import '@fontsource/baloo-2/800.css';
import { defineTheme } from '@motion';
export const theme = defineTheme({
  name: 'lost-jobs',
  fonts: { title: "'Baloo 2', sans-serif", label: "'Montserrat', sans-serif", caption: "'Baloo 2', sans-serif" },
  colors: { ink: '#1E2235', accent: '#E2474B', highlight: '#F2B33D', glow: '#FFD27A' },
  text: { titleShadow: '3px 5px 0 rgba(0,0,0,0.28)' },
  texture: { grain: 0.2, paper: 'noise', paperOpacity: 0.1, vignette: 0.4 }, // or paper: staticFile('wash.png')
});
```

Defaults for every look: a subtle paper tooth (`paper: 'noise'`), light
moving grain and a soft vignette, so flat vector never reads as a flat
slide. Turn them down in the theme, not off, unless `GUIDE.md` says why.

## Easing and helpers (`ease.ts`)

```ts
ramp(f, 10, 24, 'out')          // eased 0→1 between frames 10 and 24, clamped
ease.out / in / inOut / smooth / ramp (speed ramp) / back (overshoot) / whip
springs.snappy / smooth / bouncy / gentle
sec(1.5)                        // 45 frames
noise1('seed', f / 30); wander('seed', f / 60)   // smooth seeded noise
```

## Entrances and exits (`enter.tsx`)

```tsx
<Enter at={12} type="rise" frames={14} out={90} outType="fade">
  <Label>THE KNOCKER-UPPER</Label>
</Enter>
<Enter as="g" at={20} type="pop">{/* an SVG group */}</Enter>
<Stagger at={30} each={4} type="slide" dir="left">{items}</Stagger>
<DrawOn d="M 0 0 C 80 -40 160 40 240 0" at={20} frames={18} stroke="#fff" strokeWidth={6} />
const { style } = useEnter({ at: 10, type: 'mask', dir: 'right' });   // for custom elements
```

Types: `fade`, `slide`, `rise` (fade + travel + scale, the workhorse),
`scale`, `pop` (spring, from 40 % size), `mask` (clipped reveal with a little
travel), `wipe`, `blur`, `drop`. Exits take the same types or `with_scene`.
`style` on `Enter` is for layout: the motion always wins over opacity,
transform, filter and clipPath.

## Kinetic text (`text.tsx`)

```tsx
// words on their spoken word (pipeline/vo alignment, seconds)
<SpokenWords words={words} keyWords={['light']} type="rise" size={78} out={180} />
const words = matchWords('seventy lamps a night', voWords) ?? spreadWords('seventy lamps a night', 3.2, 4.4);
<LineReveal lines={['And the lamplighters', 'went home.']} at={30} each={8} />
<MaskWipe at={20}><h1>PAID TO LIGHT THE CITY</h1></MaskWipe>
<Highlight at={42} color="#fff">DUSK</Highlight>   <Underline at={50}>DAWN</Underline>
<Counter to={70} at={60} showFrom={20} prefix="$" decimals={0} />   // odometer roll, US format
<Typewriter text={'WANTED: LAMPLIGHTER\nApply at City Hall.'} at={40} cps={22} />
<QuoteCard lines={['I put the stars', 'on the street.']} by="A lamplighter" at={12} out={200} />
<TitleCard title="PAID TO LIGHT THE CITY" sub="The job that ended with a switch" at={4} out={98} />
<Letters text="BEFORE ALARM CLOCKS" at={10} type="drop" />
<LowerThird name="The lamplighter" role="Paid by the city, by the lamp" at={50} out={230} />
<Callout point={{ x: 420, y: 560 }} card={{ x: 500, y: 360 }} lines={['PAID: A FEW PENNIES', 'PER HOUSE']} at={60} />
<ShortsCaptions words={words} perPage={3} />   // 9:16: plate, spoken word highlighted, safe margins
```

Captions and spoken words leave together (no orphan word); a lone last word
joins the page before it; the caption plate blurs and dims what is behind
it so no other text shows through.

## Transitions (`transitions.tsx`)

```tsx
<Scenes>
  <Scene id="street" from={0} dur={315}><Street /></Scene>
  <Scene id="title" from={315} dur={120} in={{ type: 'iris', frames: 26, center: { x: 0.5, y: 0.46 } }}><Title /></Scene>
  <Scene id="panels" from={435} dur={240} in={{ type: 'liquid', frames: 36, color: '#5DBDB1' }}><Panels /></Scene>
  <Scene id="route" from={675} dur={420} in={{ type: 'push', frames: 18, dir: 'left' }}><Route /></Scene>
</Scenes>
```

Scene starts stay on the VO; the previous scene plays on under the
transition. Types: `cut` (only where the plan says), `dissolve`, `push` and
`whip` (with directional motion blur), `slide`, `wipe` (accent edge),
`liquid`, `iris`, `zoom` (zoom-through), `flare`, `match` (`from`/`to` boxes:
the old scene moves so its element lands on the new one's). Helpers:
`matchTransform(a, b, t)` for match cuts inside a scene, and
`<Morph from={flamePath} to={bulbPath} at={60} fromColor toColor />` for shape
morphs.

## Camera (`camera.tsx`)

```tsx
const keys = [{ at: 0, x: 760, y: 560, zoom: 1 }, { at: 300, x: 1240, y: 380, zoom: 1.75, ease: 'ramp' }];
<Camera keys={keys} shake={[{ at: 209, amp: 4, frames: 9 }]} drift={3}>
  <svg width={1920} height={1080}>
    <LayerG depth={0.2}><FarSkyline /></LayerG>      {/* far: moves 20 % */}
    <LayerG depth={1}><Street /><Character /></LayerG>
    <LayerG depth={1.6}><g filter="url(#blur)"><Foreground /></g></LayerG>
  </svg>
</Camera>
const glass = toScreen(cameraAt(f, keys, 1920, 1080), { x: 1240, y: 340 });  // pin effects to a world point
```

`ease` per key = the speed curve into that key (`ramp` = speed ramp).
`<Layer depth blur>` is the HTML version. Shakes decay; keep them rare.

## Living frames (`living.tsx`)

```tsx
<Float amp={6} period={90}>…</Float>   <Sway deg={3} origin="50% 0%">…</Sway>   <Breathe>…</Breathe>
const k = useFlicker('lamp', 0.12);      <Flicker amount={0.1}>…</Flicker>
<Particles kind="snow" count={120} wind={0.5} />   // also dust, sparks (burst at an emitter), embers, rain
<Glow x={960} y={400} r={300} />   <GlowSvg x={1240} y={340} r={300} flicker={0.12} />   // HTML / inside an svg world
<LightRays x={960} y={-100} angle={90} spread={60} />
<Scrim side="top" size={0.35} />          // soft dark gradient behind text over a busy area
<Finish />                                // Texture + Grain + Vignette from the theme (or each alone)
```

## Characters (`character.tsx`)

The kit's rig draws the face and limbs; these give it the numbers.

```ts
const blink = useBlink('hero');                       // 0 open … 1 shut, natural intervals
const env = require('./env-L012.json').env;           // tools/envelope.py on the VO line
const mouth = mouthAt(env, f, lineStartFrame);        // or envelopeFromWords(words) without audio
const tilt = headTiltAt(f, 'hero', 3) + nodAt(f, 140);
const pose = poseAt(f, { wave: 0 }, [{ at: 60, pose: { wave: 1 }, frames: 20, ease: 'inOut' }, { at: 140, pose: { wave: 0 } }]);
```

```bash
python3 pipeline/motion/tools/envelope.py work/vo/L012.wav work/<episode>/env-L012.json
```

## Look: 2.5D Depth (`depth.tsx`, contract 29)

For a channel with the **Look: 2.5D Depth** switch on (off by default:
`tools/depth_look.py`). A scene is a stage of up to five planes under one
eased virtual camera; the numbers come from `tools/depth_look.py`
(`depth-rules.generated.ts`), the maths is `depth-math.ts` (tested with
Deno: `depth-math_test.ts`).

| Plane | Speed | What lives there |
|---|---|---|
| `far` | 0.15 | sky, distant city (haze 15 %, contrast 0.8, blur 1.5 px) |
| `distant` | 0.35 | far buildings, the back wall (haze 10 %, blur 0.6 px) |
| `middle` | 0.6 | the setting (haze 4 %); a floor is `<DepthFloor>` |
| `subject` | 1.0 | the character or object the line is about |
| `foreground` | 1.4 | a frame edge, a lamp, papers (soft 6 px unless `sharp`) |

```tsx
import { DepthLook, DepthStage, DepthPlane, DepthFloor, ForegroundCross, LitFigure, DepthFinish, useLightFlicker } from '@motion';
import { DEPTH_LOOK } from './depth-look';          // python3 tools/depth_look.py look <claim|episode> --project <dir>

const depth = { planes: ['far', 'distant', 'middle', 'subject', 'foreground'], camera: { push: 0.03, truck: 90 },
                occlusion: { at_s: 3.4, for_s: 2.2, from: 'right' } };          // the plan's / recipe's block
const lights = { key: { x: 300, y: 560, color: '#ffc27a' }, rim: { x: 900, y: 600, color: '#c9a2ff' },
                 rim2: { x: 1900, y: 120, color: '#8fb4ff' }, bounce: null, ambient: '#26305e' };

<DepthLook on={DEPTH_LOOK}>
  <DepthStage depth={depth} haze="#2a3160" floor={{ horizon: 0.62, feet: 0.92 }}>
    <DepthPlane plane="far"><City /></DepthPlane>
    <DepthPlane plane="distant"><BackWall /></DepthPlane>
    <DepthFloor><Floor /></DepthFloor>
    <DepthPlane plane="subject">
      <LitFigure box={{ x: 1060, y: 150, w: 560, h: 900 }} lights={lights}><LibraryRig … height={900} /></LitFigure>
    </DepthPlane>
    <DepthPlane plane="foreground" sharp><Desk /></DepthPlane>
    <ForegroundCross width={260}><Column /></ForegroundCross>
  </DepthStage>
  <DepthFinish />
</DepthLook>
```

- **The camera**: `push` 2–4 % (far planes grow less), `truck` px on the
  subject plane, eased in and out; the stage is scaled once (`stageCover`)
  so no plane's edge ever shows. `tilt` (one per video, ≤ 10°, perspective
  1200 px) eases in, holds, eases back; `rack` blurs the plane losing focus
  2–6 px over 10–15 frames; `occlusion` sends the `<ForegroundCross>` piece
  across the subject once.
- **The floor**: `<DepthFloor>` shears a ground plate so the horizon moves
  with the distant plane and the subject's `feet` row moves exactly with the
  subject (a person never slides on the floor).
- **Light on a cut-out**: `<LitFigure>` lights any drawing by its own alpha
  (an SVG filter): the shade side falls to `ambient`, the key and the bounce
  wrap it from their side (light multiplies color, so ink stays ink), a rim
  of each rim light's color runs along the edge facing it, and a soft
  contact shadow sits at its `feet` (`null`: none, e.g. behind a desk). For
  a moving `<LibraryActor>` give `box` = the stage and `figure` = where the
  actor is (`actorAt(planMoves(…), frame, h)`). A background's lights:
  `useLocationLights(loc, subjectX)`.
- **The finish**: `<DepthFinish />` = texture, film grain (0.16), vignette
  and a gentle light flicker (≤ 3 %, slow: never a flash);
  `useLightFlicker(seed)` for a lamp's own glow.
- **OFF** (the switch): the same code renders the flat look of today —
  every plane moves as one block, no tilt, rack, haze, blur or light passes,
  the theme's own `<Finish>`.
- **Backgrounds**: `kits/libraries/DepthLocation.tsx` puts a channel
  background's plates on their planes; `tools/depth_planes.py split` fakes
  planes from one flat picture.
- **Cost**: about 1.4–1.7× a flat render (`samples/depth-look/`: the 10 s DIT
  proof, `render.sh`).

## Look: 3D (`three/`, imported as `'@motion/three'`)

An engine for real 3D shots (three.js; needs `python3 tools/toolchain.py add <project> three`). It is not part of
`'@motion'`, so 2D projects never load it. 1 unit = 1 metre, y is up, a thing faces +z, everything comes from the frame.
It has **no ready places, people, things or moods**: the rules are in `CLAUDE.md` › Look: 3D. The quality to beat, and
how such things are built, is in `three/floor/` (never copied: `tools/space_3d.py` refuses it).

- **The shot** `<Space3D light camera handheld shadow={{ size, at }} sight vignette over>`: `light` is a `Light3` you write
  (sky colours, sun colour, power, height and direction, fill, haze, stars, exposure). `camera` = keys
  `[{ f, pos, look, fov, roll }]` (one flowing move), a named move `{ type, target, distance, height, angle, amount, fov }` (the
  2.5D names), or `(frame) => ({ pos, look, fov })` to follow a thing. `shadow.size` = half the shadowed area: small is sharp.
  `sight` = how far one sees, in metres. `useWorld()` gives your own parts the frame, light and camera.
- **The lens** `lens={{ focus, blur, sharp, glow }}`: `focus` = a place (`[x, y, z]`, follow a moving subject with it) or metres from
  the camera (default: where it looks); `blur` 0.006 to 0.02; `sharp` = how deep the sharp zone is (0.1 = a tenth of the distance
  to each side); `glow` 0..1. `null` = all sharp. Through a lens haze and see-through things mix as real light does, so the
  haze looks thinner and a light beam stronger: check a still, then set `sight` and the alphas.
- **Light from behind** `<BackLight at={subject} color power side up far>`: stays on the far side of the subject as the camera moves.
- **Materials** `<Mat color is="matte|cloth|paint|metal|glass|skin|glow" rough opacity glow double />`; any three.js mesh,
  geometry, `<pointLight>` or `<spotLight>` works inside too.
- **Make a solid**: `<Loft ribs>` (a skin over ribs: hulls, cars, torsos, faces), `<Turned profile>` (round bodies), `<Wing>`
  (aerofoils), `<Cut outline holes thick>` (flat outlines with thickness), `<Pipe path drawn>` (pipes, cables, a route that draws
  itself), `<Lump size rough grain seed>` (rocks, bushes, hair), `<Ball>`, `<Block>`, `<Limb>`, `<Copies list>` with `scatter()`
  (many of one thing), `<At at turn tilt bank size>`.
- **Land and air**: `<Terrain id height color grain>` (you write the height and colour functions; `fbm`, `ridge`, `noise2`),
  `<Water color rough waves>` (also wet asphalt), `<Clouds>`, `<Trail from>` (smoke, dust, vapour), `<Weather kind>`, `<Puffs list>`.
- **People** `<Figure3D height bones draw acts rest walk seat ground seed>`: joints, balance, walking and running with planted
  feet, breathing, blinking. You give the bones (shares of the height), draw each part at its joint, and write the poses
  (`acts`: `{ from, pose }` or `{ from, to, go: [places], gait }`).

## Layout rules (`layout.ts`, `layout-components.tsx`, hub batch 3)

```tsx
<FitBox text="CASE 7: THE LOST HOUR" w={520} h={140} font="mono" upper />      // wraps, shrinks only as needed, padded
<FacadeSign facade={{ x: 400, y: 120, w: 900, h: 760 }} entrance={{ x: 760, y: 560, w: 180, h: 320 }} text="CITY ARCHIVE" />
<Door at={45} w={180} h={360} hinge="left" inside={<Hallway />}><DoorPanel /></Door>   // shut until frame 45
<Camera keys={followKeys(xAt, 0, 300, { w: 1920, h: 1080, stageW: 3600 })}>…</Camera>  // a walk across a code-drawn set
<EndHold />                                                                     // the last ENDING_BLACK_S (2 s) are black
const fit = fitText(text, { w, h }, { font: 'sans', max: 72, min: 18 });       // fit.fits, fit.lines, fit.size
const need = visibleRect(cameraAt(f, keys, 1920, 1080), 0.3, 1920, 1080);      // draw a depth-0.3 layer at least this big
```

The same numbers feed the layout gate (`kits/libraries/layout-check.ts`, run by `tools/visual_gates.py`): text that
does not fit, a sign not above its entrance, a character cut by the frame, a cropped head, a prop behind a head, a
layer edge that shows, a door already open, a named prop drawn two ways. Locations track with
`followShift` (kits/libraries/location-core) and overscan by `OVERSCAN` (2 %); `<DepthStage track trackReach>`
tracks under Look: 2.5D Depth.

## Adding a component (Craft Lab)

When a Craft Lab technique (`tasks/craft-analyze.md`) needs a reusable piece
the library does not have, the Craft Lab run adds it: the component in the
file of its kind (or a new file) exported from `src/index.ts`, its entry in
this README with a snippet, and a 3–6 s test sample in
`kits/lost-jobs/src/motion-demo/samples/<Component>.tsx`, registered in that
kit's `Root.tsx` as `Sample<Component>`. Same rules as every component here:
theme-driven, never a pop, 16:9 and 9:16, seeded randomness, only `react`
and `remotion`. The technique card names the file in `motion_component`.

## In shots.json

List the components a shot uses (`"components": ["Camera", "SpokenWords",
"Particles:snow", "Scenes:iris"]`) and the Craft technique ids it builds
(`"techniques": ["<id>"]`), mark count-ups as `"enter": {"type":
"count_up", "frames": 36}` and speed-ramped camera moves in
`camera.moves[]` (`speed_curve: "ramp"`), so QC's pop check knows the frame
moves fast there on purpose.
