// rig-core: draws one character from any installed character library
// (kits/libraries/<id>/parts.json, built by tools/rig_library.py) at a given
// frame. Pure React, no Remotion: <LibraryRig> (Remotion) and the Hub's
// Character Builder (a browser preview, copied by `npm run sync-libraries`)
// both draw with this file, so a character looks the same in both.
//
// Everything a library needs is in its manifest: the part types and where
// each sits per pose family (`offset`), the draw order, the sway pivot and
// whether the root part is cut there, which part tilts (and what hangs from
// it), the tint fills, and the face rules (blink, talk) when it has faces.
//
// Living: a seeded blink (3-4 frames, only the eyes change), talking (the
// mouth cycles open shapes during speech spans, or steadily while
// `talking`), an idle sway (the upper body leans and breathes from the hip,
// the head tilts against it, the legs stay planted), and a pose change that
// never pops (the new pose fades in over the old in 2 frames, then the old
// fades out under it, or a 2-frame squash); a new pose settles onto the
// ground over 6 frames. A silhouette draws every shape in one color.
//
// A "frames" library (kind: "frames") draws a whole-character picture per
// pose instead: named actions (sequences with fps and loop, or single
// poses), each frame dropped onto the ground line where the build says so,
// a breathing idle, a talk pose (or a small bob) while speaking, a color
// wash for the tint. The pictures come through `assetUrl` (and `Img`, so
// Remotion can wait for them); rig-core never fetches anything itself.
//
// A "rig" library (kind: "rig") draws a cut-out character: its pieces (PNG
// pictures) on bones with joints at the neck, shoulders, elbows, wrists, hips
// and knees, placed by forward kinematics in the view's draw order. It has
// views (one that faces the camera, one that faces the side), a real walk and
// run (keyed curves per bone; the build measured how far the body moves and
// drops each frame so the stance foot stays planted), idle breathing,
// gestures (poses that ease in and settle), blinks, expressions (eyes, brows
// and mouth together) and lip sync (mouth shapes from the voice's word times).
//
// Moving (every library): `planMoves` turns moves (enter / exit from a side,
// walk_to, run_to, face, an action) into a schedule, and `<RigActor>` draws
// the figure on a stage at any frame. A frames library plays its real walk
// or run cycle and moves exactly as far as the measured planted foot moves
// (the build's `advance`), so the feet never slide; a parts library glides
// with a step bob and a slight lean. A turn is a quick flip through the
// middle, never a one-frame pop; entering and leaving start and end off
// the stage. A rig character walks in its side view, turns to the camera
// (`face` front) or back with a quick turn, and changes expression with an
// `expression` move.
import React from 'react';

export type PathLayer = { d: string; fill: string; dx: number; dy: number; clip?: string };
export type TreeNode = { el: string; a: Record<string, string>; c?: TreeNode[] };
export type Layer = PathLayer | TreeNode;
export type Pt = [number, number];
export type Box = [number, number, number, number];
export type RigFamily = { label?: string; canvas?: Pt; anchors: Record<string, Pt>; lean: number; ground: number; view: Box; drawn?: Box };
export type RigType = { id: string; label: string; root: boolean; optional: boolean; poseable: boolean; tilt?: { pivot: Pt }; tilt_by?: string; offset: Record<string, Pt> };
/** One frame of a frames library: its file (in the library folder) and its opaque box [x0, y0, x1, y1). */
export type RigFrame = { file: string; bbox: Box };
/** Per character and action (frames libraries): `drop` puts each frame on the ground line; `advance` = how far each step moves (canvas px). */
export type RigActionData = { drop?: number[]; advance?: number[]; stride?: number; measured?: number };
export type RigPart = {
    name: string; file: string; canvas: Pt; family?: string; outfit?: string; drop?: number; layers?: Layer[];
    fill?: string; brows?: string; eyes?: string; nose?: string; mouth?: string; blink_ok?: boolean;
    frames?: Record<string, RigFrame>; actions?: Record<string, RigActionData>;
    /** Rig libraries: the character's rig, its views, a thumbnail per view and its expressions. */
    rig?: CutoutRig; views?: string[]; thumbs?: Record<string, string>; expressions?: string[];
};
export type RigFace = {
    type: string; expressions: Record<string, string>; blink: { face: string; skip?: string[] };
    talk: { groups: Record<string, string[]>; face_group?: Record<string, string>; closed?: Record<string, string> };
};
/** An action: frames libraries play `frames` (at `fps`, looping or once); parts libraries change to one of the character's own `poses` or a pose of `family`; `hop` = a jump. */
export type RigAction = {
    label: string; frames?: string[]; fps?: number; loop?: boolean; lock?: boolean | 'cycle'; hop?: boolean;
    poses?: Record<string, string[]>; family?: string;
    /** Rig libraries: a pose of the character's rig (a gesture), or its walk or run. */
    pose?: string; gait?: string;
};
export type RigManifest = {
    version: number; library: string; name: string; credit: string; kind?: 'parts' | 'frames' | 'rig';
    license: { name: string; url: string; commercial_use: boolean; attribution_required: boolean };
    parser: 'paths' | 'tree' | 'frames' | 'rig'; views: string[];
    /** Which way the drawn figures face (a walk turns them to face where they go). */
    facing?: 'front' | 'left' | 'right';
    canvas?: Pt;
    families: Record<string, RigFamily>; mix_families: boolean; types: RigType[]; draw_order: string[];
    sway: { pivot: string; cut: boolean; upper?: string[] } | null;
    tint: { label: string; fills?: Record<string, number>; presets?: string[]; mode?: 'wash'; strength?: number } | null;
    face: RigFace | null;
    actions?: Record<string, RigAction>;
    /** Frames and rig libraries: the action used for standing, walking, running and talking. */
    roles?: Partial<Record<'idle' | 'walk' | 'run' | 'talk', string>>;
    /** Hub batch 5: a library of generic background people (the shared Extras), found by this flag. */
    extras?: boolean;
    /** Rig libraries: every character's expressions, and every file the library draws. */
    expressions?: string[]; files?: string[];
    defaults: Record<string, string>; silhouette: Record<string, string>;
    parts: Record<string, Record<string, RigPart>>;
};

/** A file of a library (frames libraries) -> a URL: Remotion's bundled import, or the Hub's public copy. */
export type AssetUrl = (file: string) => string;
/** The image element: Remotion's <Img> (it waits for the picture) or a plain <img>. */
export type ImgLike = (p: { src: string; alt: string; style: React.CSSProperties; key?: string }) => React.ReactElement;

export const isFrames = (m: RigManifest): boolean => m.kind === 'frames';

/** Frame spans [from, to) when the character speaks. */
export type Speech = Array<[number, number]>;
/** From frame `from` on, these pose parts (poseable part types only) replace the character's own. */
export type PoseKey = { from: number; parts: Record<string, string> };

export type RigFigureProps = {
    manifest: RigManifest;
    frame: number;
    /** part type -> part id (exact ids from the library's parts). */
    parts: Record<string, string>;
    /** Pose changes in frames (only poseable types change). */
    timeline?: PoseKey[];
    /** A face expression name (the library's face.expressions); wins over parts.face. */
    expression?: string;
    /** true = the mouth moves at a steady rate; ignored when `speech` is given. */
    talking?: boolean;
    speech?: Speech;
    /** Auto blink at seeded random intervals (default true). */
    blink?: boolean;
    /** Idle sway strength: 0 = still, 1 = default (about 1 degree from the hip). */
    sway?: number;
    flip?: boolean;
    /** Replaces the library's tint fills (Open Peeps: the paper; Humaaans: the skin), each at its shade. */
    tint?: string | null;
    poseChange?: 'fade' | 'squash';
    seed?: number;
    /** Rendered height in px (width follows the family's view box). */
    height?: number;
    style?: React.CSSProperties;
    /** Draws every shape in this one color (someone who is not in the cast). */
    silhouette?: string | null;
    /** Draws the anchors (for checking alignment). */
    debug?: boolean;
    /** A page-unique id (React useId), so clip and mask ids never clash. */
    uid: string;
    /** Frames libraries: the action shown (default: the idle role; the talk role while speaking). */
    action?: string;
    /** Frames libraries: frames since the action started (default: `frame`), for its sequence. */
    actionFrame?: number;
    /** Frames libraries: the exact frame of the action's sequence (a walk or run step from planMoves); wins over actionFrame. */
    actionStep?: number;
    /** The video's frames per second (frames libraries play their sequences at their own fps). */
    fps?: number;
    /** Frames libraries: a file of the library -> its URL. */
    assetUrl?: AssetUrl;
    /** Frames and rig libraries: the image element (Remotion's <Img>, else <img>). */
    Img?: ImgLike;
    /** Rig libraries: the view (default: parts.view, else the character's default view). */
    view?: string;
    /** Mouth shapes (lipSyncFor: Rhubarb's A-H/X, else the word times' visemes); wins over `speech` for the mouth.
     *  Rig libraries draw each shape; parts libraries open or close their mouth; frames libraries talk while it is open. */
    lipSync?: Viseme[];
    /** Rig libraries: the action's length in frames, so a gesture eases out before it ends. */
    actionEnd?: number;
    /** Rig libraries (batch 2): this frame's pose of a planned walk or run (RigActor passes it from planMoves). */
    gaitPose?: GaitPose;
    /** Rig libraries (batch 2): the character's weight and energy for its walk and run (default: its rig's own). */
    gaitStyle?: GaitStyle;
    /** Rig libraries (hub batch 3): what the hands hold this frame (RigActor passes it from the plan's hold moves). */
    hold?: HoldState | null;
    /** The props a hold may name: key -> its picture and size (castActor fills it from the plan's props). */
    heldProps?: Record<string, HeldProp>;
    /** 4 Dec 2026, rig libraries: who this character is looking at while not talking (-1 = screen left .. 1 = screen
     *  right): the eyes and the head turn a little that way (listening to someone). */
    lookAt?: number | null;
    /** 4 Dec 2026, rig libraries: Claude moves the character itself (Puppet), on top of everything else. */
    puppet?: Puppet | null;
};

/**
 * 4 Dec 2026: a rig character moved by the video's own code, not only by the actions its build named. A shot can put
 * the hands on a gun's grip or a steering wheel, the feet on pedals, the hips on a seat, lay the body down in a bed:
 * any pose, from any rig, in the figure's own units (the units its parts are drawn in; a prop drawn in an SVG with
 * the figure's viewBox, over or under it, shares them, so an anchor on a prop is a target here).
 */
export type Puppet = {
    /** degrees on top of the rest pose, per bone (torso, head, upper_arm_r, forearm_l, thigh_r, shin_l, ...) */
    angles?: Record<string, number>;
    /** slot states that win over the face and the gestures: {hand_r: 'grip', eye: 'closed', mouth: 'x'} */
    states?: Record<string, string>;
    /** a hand or a foot put on a point (figure units), the two bones above it solved (IK); bend picks the elbow or
     *  knee side (default: the one nearest the current pose); tip = the point of the end piece that lands (piece px) */
    reach?: Array<{ end: 'hand_r' | 'hand_l' | 'foot_r' | 'foot_l'; at: Pt; bend?: 1 | -1; tip?: Pt }>;
    /** bones drawn last, in this order */
    front?: string[];
    /** the whole body turned about the hips (degrees; lying down = 90 or -90) and moved (figure units) */
    body?: { turn?: number; dx?: number; dy?: number };
    /** a pose that holds: no idle sway and no talk gestures (breathing stays) */
    still?: boolean;
    /** how much of the pose (0-1; default 1): a puppet move eases in and out with it */
    weight?: number;
    /** 12 Dec 2026: props fixed to a bone (a cup in the hand, reins, a sword, a hat on the head): drawn on that bone,
     *  so they move with it whatever the pose does. `prop` = a key of heldProps (the video's props) or the
     *  character's own prop; `at` = where on the bone's piece (0-1 of it; default its middle: a hand's palm);
     *  `angle` on top of the bone's; `behind` = drawn under that bone (a shield behind the arm). */
    attach?: Array<{ prop: string; bone: string; at?: Pt; angle?: number; size?: Pt; grip?: Pt; behind?: boolean }>;
};

/**
 * 12 Dec 2026: a FREE pose key. Claude moves a rig character any way a shot needs (swim strokes, riding, lying under a
 * blanket, a reach, a stumble): no fixed list of actions. Keys are eased into each other. Unlike a Puppet given in
 * figure units, a pose key's distances are in BODY HEIGHTS: `reach[].at` from `reach[].from` (the hips by default;
 * shoulder, or ground = under the hips on the floor), x > 0 in front of the character (the way it faces in a side
 * view; to its left in the drawing facing us), y > 0 down; `body.dx`/`body.dy` too. Angles are degrees on top of
 * the rest pose (clamped to what a body can do: POSE_LIMITS).
 */
export type FreePoseKey = Omit<Puppet, 'reach' | 'weight'> & {
    /** when (frames from the start of the move; movesFromPlan turns `t_s` seconds into this) */
    t: number;
    /** how the move gets here from the key before: eased (default), linear, or held then jumps (a snap) */
    ease?: 'ease' | 'linear' | 'hold';
    reach?: Array<{ end: 'hand_r' | 'hand_l' | 'foot_r' | 'foot_l'; at: Pt; from?: 'hip' | 'shoulder' | 'ground'; bend?: 1 | -1 }>;
};

/** How far each kind of bone may turn from rest (degrees): a free pose never breaks a body. */
export const POSE_LIMITS: Array<[RegExp, number]> = [
    [/^head/, 70], [/^neck/, 45], [/^(torso|chest|spine)/, 110], [/^(pelvis|hips?)$/, 60],
    [/^(forearm|shin)/, 160], [/^(hand|foot)/, 85], [/^(upper_arm|thigh)/, 180],
];
export const clampPoseAngle = (bone: string, deg: number): number => {
    const lim = (POSE_LIMITS.find(([re]) => re.test(bone)) || [null, 180])[1];
    return Math.max(-lim, Math.min(lim, deg));
};

const easeOf = (u: number, kind: FreePoseKey['ease']): number => (kind === 'linear' ? u : kind === 'hold' ? (u < 1 ? 0 : 1) : u * u * (3 - 2 * u));

/** The free pose at a frame of a pose move (keys in body heights; L turns them into figure units). */
export const freePoseAt = (keys: FreePoseKey[], frame: number, L: Pick<PuppetLandmarks, 'hip' | 'shoulder' | 'ground' | 'H'>, fwd: 1 | -1 = 1): Puppet => {
    const ks = [...keys].sort((a, b) => a.t - b.t);
    if (!ks.length) return {};
    let i = 0;
    while (i < ks.length - 1 && ks[i + 1].t <= frame) i++;
    const A = ks[i];
    const B = i < ks.length - 1 && frame > A.t ? ks[i + 1] : A;
    const u = B === A ? 0 : easeOf(Math.min(1, Math.max(0, (frame - A.t) / Math.max(1, B.t - A.t))), B.ease);
    const mix = (a = 0, b = 0) => a + (b - a) * u;
    const angles: Record<string, number> = {};
    for (const bone of new Set([...Object.keys(A.angles || {}), ...Object.keys(B.angles || {})])) {
        angles[bone] = clampPoseAngle(bone, mix(A.angles?.[bone], B.angles?.[bone]));
    }
    const H = L.H;
    const bd = (k: 'turn' | 'dx' | 'dy') => mix(A.body?.[k], B.body?.[k]);
    const body = A.body || B.body ? { turn: bd('turn'), dx: bd('dx') * H * fwd, dy: bd('dy') * H } : undefined;
    // the hips and the shoulder move with the body; the ground stays where it is
    const moved = (p: Pt): Pt => (body ? [p[0] + body.dx, p[1] + body.dy] : p);
    const anchor = (from?: string): Pt => (from === 'shoulder' ? moved(L.shoulder) : from === 'ground' ? [L.hip[0], L.ground] : moved(L.hip));
    const reach: NonNullable<Puppet['reach']> = [];
    const ends = new Set([...(A.reach || []).map((r) => r.end), ...(B.reach || []).map((r) => r.end)]);
    for (const end of ends) {
        const ra = (A.reach || []).find((r) => r.end === end); const rb = (B.reach || []).find((r) => r.end === end);
        const pa = ra ? ptAdd(anchor(ra.from), [ra.at[0] * H * fwd, ra.at[1] * H]) : null;
        const pb = rb ? ptAdd(anchor(rb.from), [rb.at[0] * H * fwd, rb.at[1] * H]) : null;
        // the same hand or foot in both keys glides between them; in one key only, it lets go at the middle
        if (pa && pb) reach.push({ end, at: [mix(pa[0], pb[0]), mix(pa[1], pb[1])], ...((u < 0.5 ? ra : rb)!.bend ? { bend: (u < 0.5 ? ra : rb)!.bend } : {}) });
        else if (pa && u < 0.5) reach.push({ end, at: pa, ...(ra!.bend ? { bend: ra!.bend } : {}) });
        else if (pb && u >= 0.5) reach.push({ end, at: pb, ...(rb!.bend ? { bend: rb!.bend } : {}) });
    }
    const side = u < 0.5 ? A : B;
    return {
        ...(Object.keys(angles).length ? { angles } : {}),
        ...(side.states ? { states: side.states } : {}),
        ...(reach.length ? { reach } : {}),
        ...(side.front ? { front: side.front } : {}),
        ...((A.attach || B.attach) ? { attach: (u < 0.5 ? A.attach || B.attach : B.attach || A.attach) } : {}),
        ...(body ? { body } : {}),
        ...((A.still || B.still) ? { still: true } : {}),
    };
};

/**
 * 12 Dec 2026: a SCENE PROP a free pose brings with it: whatever the body uses (a horse, a bicycle, a boat, a bed with
 * its blanket, a ladder, a chair), drawn by Claude in the character's style as SVG shapes and moving with the pose.
 * `layer` back = behind the character (the horse's far side, the bed), front = over it (the near legs, the blanket).
 * Placed by its bottom middle at `at` (BODY HEIGHTS from `from`: the ground under the hips by default, or the hips;
 * x > 0 in front of the character), `w` body heights wide, its drawing in a `box` [w, h] of its own units. `pieces`
 * are its parts (a body, each leg, the head), each turning about its `pivot` (box units) on its own keys; `keys`
 * move the whole prop (dx, dy in body heights, rot in degrees). `loop` (frames) repeats the keys (a gallop).
 */
export type ScenePropKey = { t: number; dx?: number; dy?: number; rot?: number };
export type ScenePropPiece = { svg: string; pivot?: Pt; keys?: ScenePropKey[]; loop?: number };
export type SceneProp = {
    id: string; layer: 'back' | 'front'; from?: 'ground' | 'hip'; at: Pt; w: number; box: Pt;
    pieces: ScenePropPiece[]; keys?: ScenePropKey[]; loop?: number;
};

const SVG_TAGS = new Set(['g', 'path', 'circle', 'ellipse', 'rect', 'polygon', 'polyline', 'line']);
const SVG_ATTRS: Record<string, string> = {
    d: 'd', cx: 'cx', cy: 'cy', r: 'r', rx: 'rx', ry: 'ry', x: 'x', y: 'y', width: 'width', height: 'height', points: 'points',
    x1: 'x1', y1: 'y1', x2: 'x2', y2: 'y2', fill: 'fill', stroke: 'stroke', 'stroke-width': 'strokeWidth',
    'stroke-linejoin': 'strokeLinejoin', 'stroke-linecap': 'strokeLinecap', opacity: 'opacity', 'fill-opacity': 'fillOpacity',
    'stroke-opacity': 'strokeOpacity', transform: 'transform', 'fill-rule': 'fillRule',
};
const SVG_VALUE = /^[#a-zA-Z0-9 .,\-+()%]{0,20000}$/;
const svgCache = new Map<string, React.ReactNode>();
/** Claude's SVG shapes -> React elements, ONLY shapes, colours and transforms (no script, link, text, style, url()):
 *  anything else in the string is dropped. Cached by the string. */
export const safeSvg = (svg: string): React.ReactNode => {
    const hit = svgCache.get(svg);
    if (hit !== undefined) return hit;
    type El = { tag: string; props: Record<string, string>; kids: El[] };
    const root: El = { tag: 'g', props: {}, kids: [] };
    const stack: El[] = [root];
    const re = /<\s*(\/)?\s*([a-zA-Z]+)([^<>]*?)(\/)?\s*>/g;
    let m: RegExpExecArray | null;
    let depth = 0;
    while ((m = re.exec(String(svg || '').slice(0, 60000)))) {
        const [, close, rawTag, attrs, self] = m;
        const tag = rawTag.toLowerCase();
        if (!SVG_TAGS.has(tag)) continue;
        if (close) { if (stack.length > 1 && stack[stack.length - 1].tag === tag) stack.pop(); continue; }
        const props: Record<string, string> = {};
        const ar = /([a-zA-Z-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g;
        let a: RegExpExecArray | null;
        while ((a = ar.exec(attrs))) {
            const k = SVG_ATTRS[a[1].toLowerCase()];
            const v = (a[2] ?? a[3] ?? '').trim();
            if (k && SVG_VALUE.test(v) && !/url|script|expression/i.test(v)) props[k] = v;
        }
        const el: El = { tag, props, kids: [] };
        stack[stack.length - 1].kids.push(el);
        if (!self && tag === 'g' && depth < 12) { stack.push(el); depth++; }
    }
    let n = 0;
    const make = (e: El): React.ReactNode => React.createElement(e.tag, { key: n++, ...e.props }, ...e.kids.map(make));
    const out = make(root);
    if (svgCache.size > 400) svgCache.clear();
    svgCache.set(svg, out);
    return out;
};

const propKeyAt = (keys: ScenePropKey[] | undefined, frame: number, loop?: number): { dx: number; dy: number; rot: number } => {
    if (!keys || !keys.length) return { dx: 0, dy: 0, rot: 0 };
    const ks = [...keys].sort((a, b) => a.t - b.t);
    let f = frame;
    if (loop && loop > 0) f = ((frame % loop) + loop) % loop;
    let i = 0;
    while (i < ks.length - 1 && ks[i + 1].t <= f) i++;
    const A = ks[i], B = i < ks.length - 1 && f > A.t ? ks[i + 1] : A;
    const u = B === A ? 0 : easeOf(Math.min(1, Math.max(0, (f - A.t) / Math.max(1, B.t - A.t))), 'ease');
    const mix = (a = 0, b = 0) => a + (b - a) * u;
    return { dx: mix(A.dx, B.dx), dy: mix(A.dy, B.dy), rot: mix(A.rot, B.rot) };
};

/** A free pose's scene props this frame, in the figure's units: [behind the character, over it]. */
export const scenePropsAt = (props: SceneProp[] | undefined, frame: number, L: Pick<PuppetLandmarks, 'hip' | 'ground' | 'H'>, fwd: 1 | -1 = 1): [React.ReactNode, React.ReactNode] => {
    const draw = (layer: 'back' | 'front') => (props || []).filter((p) => p.layer === layer).map((p) => {
        const H = L.H;
        const base: Pt = p.from === 'hip' ? L.hip : [L.hip[0], L.ground];
        const k = propKeyAt(p.keys, frame, p.loop);
        const ax = base[0] + (p.at[0] + k.dx) * H * fwd, ay = base[1] + (p.at[1] + k.dy) * H;
        const [bw, bh] = p.box;
        const sc = (p.w * H) / Math.max(1, bw);
        return (
            <g key={p.id} data-prop={p.id} transform={`translate(${ax} ${ay}) rotate(${k.rot * fwd}) scale(${sc * fwd} ${sc}) translate(${-bw / 2} ${-bh})`}>
                {p.pieces.map((pc, i) => {
                    const q = propKeyAt(pc.keys, frame, pc.loop ?? p.loop);
                    const pv = pc.pivot || [bw / 2, bh / 2];
                    return <g key={i} transform={`translate(${q.dx} ${q.dy}) rotate(${q.rot} ${pv[0]} ${pv[1]})`}>{safeSvg(pc.svg)}</g>;
                })}
            </g>
        );
    });
    const b = draw('back'), f = draw('front');
    return [b.length ? <g>{b}</g> : null, f.length ? <g>{f}</g> : null];
};

export class RigError extends Error {}

const FADE = 6;
const SETTLE = 6;

/** A deterministic random number in [0, 1) for a key (FNV-1a hash, one mulberry32 step). */
export const rand = (key: string): number => {
    let h = 2166136261 >>> 0;
    for (let i = 0; i < key.length; i++) { h ^= key.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; }
    let t = (h + 0x6d2b79f5) >>> 0;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};

const need = <T,>(table: Record<string, T> | undefined, id: string, what: string, lib: string): T => {
    const v = table ? table[id] : undefined;
    if (v === undefined) throw new RigError(`${lib}: unknown ${what} "${id}" (python3 tools/rig_library.py resolve ${lib} '<spec>' checks a character)`);
    return v;
};

/**
 * Hub batch 6: does this library hold the character `parts` names? (its root part, e.g. {character: 'dave'}). A plan
 * that names someone with no character of their own, resolved against ANOTHER character's library (Dave in Jake's
 * built-jake-9c5fe6), used to throw "unknown character" from deep inside a draw and take the whole Hub page down.
 * Check first; draw MissingFigure instead.
 */
export const hasCharacter = (m: RigManifest | null | undefined, parts: Record<string, string> | null | undefined): boolean => {
    if (!m || !parts || !Array.isArray(m.types)) return false;
    const root = m.types.find((x) => x.root);
    if (!root) return false;
    const id = parts[root.id];
    return typeof id === 'string' && !!m.parts && !!m.parts[root.id] && m.parts[root.id][id] !== undefined;
};

/** Hub batch 6: "Dave has no character yet: build one in Characters" (the name as a person reads it). */
export const missingCharacterText = (name: string): string => {
    const n = (name || 'This person').trim().replace(/[-_]+/g, ' ');
    const who = n.charAt(0).toUpperCase() + n.slice(1);
    return `${who} has no character yet: build one in Characters`;
};

/**
 * Hub batch 6: a plain stand-in for someone with no character (a placeholder, never a guess at their look): a soft
 * grey figure with a question mark, `height` px tall, standing on its feet. Drawn by the Hub's previews (and by any
 * renderer that must show *something*); a video's planner flags the person before rendering instead.
 */
export const MissingFigure = ({ height = 300, name = '', color = '#9AA3AD', style }: {
    height?: number; name?: string; color?: string; style?: React.CSSProperties;
}): React.ReactElement => (
    <svg width={height * 0.42} height={height} viewBox="0 0 84 200" role="img" aria-label={missingCharacterText(name)} style={style}>
        <title>{missingCharacterText(name)}</title>
        <circle cx="42" cy="28" r="20" fill={color} />
        <path d="M14 66 Q42 50 70 66 L66 128 L56 128 L54 196 L44 196 L42 140 L40 196 L30 196 L28 128 L18 128 Z" fill={color} />
        <text x="42" y="36" textAnchor="middle" fontSize="24" fontFamily="system-ui, sans-serif" fontWeight={700} fill="#FFFFFF">?</text>
    </svg>
);

export const rootType = (m: RigManifest): RigType => {
    const t = m.types.find((x) => x.root);
    if (!t) throw new RigError(`${m.library}: no root part type`);
    return t;
};

/** TTS word times ({start, end} in seconds) -> speech spans in frames; gaps under `join` frames are bridged. */
export const speechFromWords = (words: Array<{ start: number; end: number }>, fps: number, offsetFrames = 0, join = 4): Speech => {
    const spans: Speech = [];
    for (const w of words) {
        const a = Math.round(w.start * fps) + offsetFrames;
        const b = Math.max(a + 2, Math.round(w.end * fps) + offsetFrames);
        const last = spans[spans.length - 1];
        if (last && a - last[1] < join) last[1] = Math.max(last[1], b);
        else spans.push([a, b]);
    }
    return spans;
};

/** Is the frame inside a blink? Intervals of 2.3-5.3 s at 30 fps, each blink 3 or 4 frames. */
export const isBlinking = (frame: number, seed: number): boolean => {
    let t = 20 + Math.floor(rand(`rig-blink-start-${seed}`) * 50);
    for (let i = 0; t <= frame; i++) {
        const len = rand(`rig-blink-len-${seed}-${i}`) < 0.5 ? 3 : 4;
        if (frame < t + len) return true;
        t += len + 70 + Math.floor(rand(`rig-blink-gap-${seed}-${i}`) * 90);
    }
    return false;
};

/** The face a character shows: an expression's face, else parts[face type]. Null when the library has no faces. */
export const faceFor = (m: RigManifest, parts: Record<string, string>, expression?: string): string | null => {
    if (!m.face) return null;
    if (expression) return need(m.face.expressions, expression, 'expression', m.library);
    return parts[m.face.type] ?? null;
};

/** The mouths a face cycles through while talking (as tools/rig_library.py talk_cycle). */
export const talkCycle = (m: RigManifest, face: string): string[] => {
    if (!m.face) return [];
    const t = m.face.talk;
    const group = t.groups[(t.face_group && t.face_group[face]) || 'default'];
    const closed = (t.closed && t.closed[face]) || face;
    return group.map((x) => (x === 'own' ? closed : x));
};

/** Can this face blink? (it has eyes, and they are not already closed) */
export const canBlink = (m: RigManifest, face: string | null): boolean => {
    if (!m.face || !face) return false;
    const p = m.parts[m.face.type][face];
    return !!(p && p.blink_ok) && !(m.face.blink.skip || []).includes(face);
};

/** Can this face talk? (it has a mouth of its own) */
export const canTalk = (m: RigManifest, face: string | null): boolean => {
    if (!m.face || !face) return false;
    const p = m.parts[m.face.type][face];
    return !!(p && p.mouth);
};

/** Which face's mouth to draw at a frame: the face's own, or one from its talk cycle. */
export const mouthAt = (m: RigManifest, frame: number, ownFace: string, speech: Speech | undefined, talking: boolean, seed: number,
    lipSync?: Viseme[]): string => {
    const cycle = talkCycle(m, ownFace);
    if (!cycle.length) return ownFace;
    if (lipSync) {
        // a library without mouth shapes: closed (its own face) or open (a face of its talk cycle, one per shape)
        const shape = lipShapeAt(lipSync, frame);
        if (!shape || CLOSED_SHAPES.has(shape)) return ownFace;
        return cycle[(shape.charCodeAt(0) + shape.length) % cycle.length];
    }
    let start: number | null = null;
    if (speech) {
        const s = speech.find(([a, b]) => frame >= a && frame < b);
        if (s) {
            if (s[1] - frame <= 1) return ownFace;      // the mouth closes on the last frame of a span
            start = s[0];
        }
    } else if (talking) start = 0;
    if (start === null) return ownFace;
    let t = start, i = 0;
    for (;;) {
        const len = 3 + Math.floor(rand(`rig-talk-${seed}-${start}-${i}`) * 3);
        if (frame < t + len) break;
        t += len; i++;
    }
    return cycle[i % cycle.length];
};

/** A #RRGGBB color times a shade factor (0.86 = 14% darker). */
export const shade = (hex: string, factor: number): string => {
    if (factor === 1) return hex;
    const n = parseInt(hex.slice(1), 16);
    const ch = (v: number) => Math.max(0, Math.min(255, Math.round(v * factor))).toString(16).padStart(2, '0');
    return `#${ch((n >> 16) & 255)}${ch((n >> 8) & 255)}${ch(n & 255)}`.toUpperCase();
};

/** The parts at a frame: the character's own, with the timeline's pose parts on top. */
export const partsAt = (parts: Record<string, string>, timeline: PoseKey[] | undefined, frame: number):
    { cur: Record<string, string>; prev: Record<string, string> | null; since: number; next: number | null } => {
    if (!timeline || !timeline.length) return { cur: parts, prev: null, since: Infinity, next: null };
    const keys = [...timeline].sort((a, b) => a.from - b.from);
    let k = -1;
    for (let i = 0; i < keys.length; i++) if (keys[i].from <= frame) k = i;
    const at = (i: number) => (i < 0 ? parts : { ...parts, ...keys[i].parts });
    const nextKey = keys.find((x) => x.from > frame);
    return { cur: at(k), prev: k >= 0 ? at(k - 1) : null, since: k >= 0 ? frame - keys[k].from : Infinity, next: nextKey ? nextKey.from : null };
};

type Paint = (fill: string | undefined) => string | undefined;

const isPath = (l: Layer): l is PathLayer => (l as PathLayer).d !== undefined && (l as TreeNode).el === undefined;

// props are typed on the parameter (not React.FC), so the file checks the same with or without React's types
const Tree = ({ node, paint, uid }: { node: TreeNode; paint: Paint; uid: string; key?: string | number }): React.ReactElement => {
    const props: Record<string, string> = {};
    for (const [k, v] of Object.entries(node.a)) {
        if (k === 'id') props.id = `${uid}-${v}`;
        else if (k === 'href') props.href = `#${uid}-${v.slice(1)}`;
        else if (v.startsWith('url(#')) props[k] = `url(#${uid}-${v.slice(5)}`;
        else if (k === 'fill' || k === 'stroke' || k === 'stopColor') props[k] = paint(v) ?? v;
        else props[k] = v;
    }
    // a group's fill is inherited by its children: paint it once here; a child's own fill wins
    return React.createElement(node.el, props, node.c ? node.c.map((c, i) => <Tree key={i} node={c} paint={paint} uid={uid} />) : undefined);
};

const Layers = ({ layers, paint, uid }: { layers: Layer[]; paint: Paint; uid: string; key?: string | number }): React.ReactElement => (
    <>
        {layers.map((l, i) => {
            if (!isPath(l)) return <Tree key={i} node={l} paint={paint} uid={`${uid}-${i}`} />;
            const clip = l.clip ? `${uid}-c${i}` : undefined;
            return (
                <g key={i} transform={l.dx || l.dy ? `translate(${l.dx} ${l.dy})` : undefined}>
                    {clip ? <clipPath id={clip}><polygon points={l.clip} /></clipPath> : null}
                    <path d={l.d} fill={paint(l.fill)} fillRule="evenodd" clipPath={clip ? `url(#${clip})` : undefined} />
                </g>
            );
        })}
    </>
);

/** Every id the library knows, for sheets and checks. */
export const rigParts = (m: RigManifest) => ({
    types: m.types.map((t) => t.id),
    parts: Object.fromEntries(m.types.map((t) => [t.id, Object.keys(m.parts[t.id])])) as Record<string, string[]>,
    expressions: m.face ? Object.keys(m.face.expressions) : [],
    families: m.families,
});

// ---------------------------------------------------------------- frames libraries

/** Is the frame inside a speech span (or `talking`)? */
const speaking = (frame: number, speech: Speech | undefined, talking: boolean): boolean =>
    speech ? speech.some(([a, b]) => frame >= a && frame < b) : talking;

/** A small talking bob, 0..1: one rise and fall per seeded 3-5 frame syllable (as the mouths change).
 *  Hub batch 6: no longer drawn (it shook the head); talkHead moves the head and the frames' bob. Kept for callers. */
export const talkBob = (frame: number, seed: number, speech: Speech | undefined, talking: boolean): number => {
    let start: number | null = null;
    if (speech) { const s = speech.find(([a, b]) => frame >= a && frame < b); if (s) start = s[0]; } else if (talking) start = 0;
    if (start === null) return 0;
    let t = start, i = 0, len = 3;
    for (;;) {
        len = 3 + Math.floor(rand(`rig-talk-${seed}-${start}-${i}`) * 3);
        if (frame < t + len) break;
        t += len; i++;
    }
    return Math.sin((Math.PI * (frame - t + 0.5)) / len);
};

/** The action's sequence index at `actionFrame` frames since it started (loops wrap; one-shot sequences hold the last frame). */
export const sequenceIndex = (a: RigAction, actionFrame: number, fps: number): number => {
    const n = (a.frames || []).length;
    if (n <= 1) return 0;
    const k = Math.floor((Math.max(0, actionFrame) * (a.fps || fps)) / fps);
    return a.loop ? k % n : Math.min(n - 1, k);
};

/** What a frames character shows at a frame: the action, its sequence index, the file and the drop (canvas px). */
export const framesPick = (m: RigManifest, character: string, opts: {
    frame: number; action?: string; actionFrame?: number; actionStep?: number; fps?: number; speech?: Speech; talking?: boolean;
}) => {
    const roles = m.roles || {};
    const c = need(m.parts[m.types[0].id], character, 'character', m.library);
    let id = opts.action || roles.idle || Object.keys(m.actions || {})[0];
    const talkingNow = speaking(opts.frame, opts.speech, !!opts.talking);
    if (talkingNow && roles.talk && id === roles.idle) id = roles.talk;
    const a = need(m.actions, id, 'action', m.library);
    const frames = a.frames || [];
    const fps = opts.fps || 30;
    const i = opts.actionStep !== undefined ? ((opts.actionStep % frames.length) + frames.length) % frames.length
        : sequenceIndex(a, opts.actionFrame ?? opts.frame, fps);
    const name = frames[i];
    const fr = need(c.frames, name, 'frame', m.library);
    const data = (c.actions && c.actions[id]) || {};
    return { action: id, index: i, file: fr.file, bbox: fr.bbox, drop: (data.drop && data.drop[i]) || 0, talking: talkingNow };
};

/** Every file a frames character draws (to preload pictures in a browser before playing). */
export const characterFiles = (m: RigManifest, character: string): string[] => {
    const c = m.parts[m.types[0].id] && m.parts[m.types[0].id][character];
    return c && c.frames ? Array.from(new Set(Object.values(c.frames).map((f) => f.file))) : [];
};

const PlainImg: ImgLike = ({ src, alt, style }) => <img src={src} alt={alt} style={style} draggable={false} />;

/** A whole-character frame, with its tint wash or silhouette as an SVG filter, breathing and a talk bob. */
const FramesFigure = (props: RigFigureProps): React.ReactElement => {
    const {
        manifest: m, frame, parts, talking = false, speech: rawSpeech, sway = 1, flip = false, tint, seed = 1, height = 900, style,
        silhouette, debug = false, uid: rawUid, action, actionFrame, actionStep, fps = 30, assetUrl, Img = PlainImg,
    } = props;
    const uid = 'rig' + rawUid.replace(/[^a-zA-Z0-9]/g, '');
    const typeId = m.types[0].id;
    const fam = m.families[need(m.parts[typeId], parts[typeId], 'character', m.library).family || ''];
    const [, , vw, vh] = fam.view;
    const k = height / vh;
    const w = vw * k;
    // a frames library has no mouth shapes: it shows its talk pose while the lip sync's mouth is open
    const speech = props.lipSync ? speechFromLipSync(props.lipSync) : rawSpeech;
    const pick = framesPick(m, parts[typeId], { frame, action, actionFrame, actionStep, fps, speech, talking });
    if (!assetUrl) throw new RigError(`${m.library}: a frames library needs assetUrl (LibraryRig passes the bundled files; the Hub passes its copies)`);
    // breathing from the feet; while speaking a small bob (a body bob when the library has no talk pose)
    const ph = rand(`rig-sway-${seed}`) * Math.PI * 2;
    const breathe = 1 + sway * 0.008 * Math.sin(frame / 21 + ph * 1.7);
    // hub batch 6: the talking bob follows the phrase's nods (smooth, 0..1), never a per-syllable bounce
    const bob = talkHead(frame, fps, seed, talkPlan(fps, props.lipSync, speech, talking)).nod / TALK_HEAD.nod[1];
    const bobAmp = m.roles && m.roles.talk ? 0.008 : 0.018;
    const sy = breathe - bob * bobAmp;
    const fid = `${uid}-f`;
    let filter: React.ReactNode = null;
    if (silhouette) {
        filter = (
            <filter id={fid} colorInterpolationFilters="sRGB">
                <feFlood floodColor={silhouette} result="c" />
                <feComposite in="c" in2="SourceAlpha" operator="in" />
            </filter>
        );
    } else if (tint && m.tint) {
        const s = m.tint.strength ?? 0.35;
        filter = (
            <filter id={fid} colorInterpolationFilters="sRGB">
                <feFlood floodColor={tint} result="c" />
                <feComposite in="c" in2="SourceAlpha" operator="in" result="m" />
                <feBlend in="m" in2="SourceGraphic" mode="multiply" result="b" />
                <feComposite in="b" in2="SourceGraphic" operator="arithmetic" k1={0} k2={s} k3={1 - s} k4={0} result="x" />
                <feComposite in="x" in2="SourceAlpha" operator="in" />
            </filter>
        );
    }
    const t = `translateY(${pick.drop * k}px) scale(${flip ? -1 : 1}, ${sy})`;
    return (
        <div style={{ position: 'relative', width: w, height, overflow: 'visible', ...style }} data-action={pick.action} data-frame={pick.index}>
            {filter ? <svg width={0} height={0} style={{ position: 'absolute' }} aria-hidden>{filter}</svg> : null}
            <div style={{ position: 'absolute', left: 0, top: 0, width: w, height, transform: t, transformOrigin: '50% 100%' }}>
                <Img src={assetUrl(pick.file)} alt="" style={{ display: 'block', width: w, height, filter: filter ? `url(#${fid})` : undefined }} />
            </div>
            {debug ? <div style={{ position: 'absolute', left: 0, right: 0, top: height - 2, height: 2, background: '#E5484D' }} /> : null}
        </div>
    );
};

// ---------------------------------------------------------------- rig libraries (cut-out pieces on bones)

/** A piece of a rig character: its file, size (px), scale, pivot, the way it points (`aim`), a clip and ground contacts (piece px). */
/** A clip, in the piece's pixels: a rect [x0, y0, x1, y1] or a polygon [[x, y], …]. */
export type RigClip = Box | Pt[];
/** `fade`: the bottom `fade` px of a rect clip fade out (a join that blends into the piece under it). */
export type RigPieceDef = { file: string; size: Pt; scale?: number | Pt; pivot?: Pt; aim?: number; clip?: RigClip; fade?: number; contacts?: Pt[];
    /** 12 Dec 2026, a thigh: where it is really drawn across, [y, x0, x1] per row band (tools/autorig.py measures it). */
    edges?: Array<[number, number, number]> };
/** A bone: its joint is the point `at` on its parent's piece; it draws a piece, or a slot's piece for the slot's state. */
export type RigBoneDef = {
    id: string; parent?: string; at?: Pt; piece?: string; pivot?: Pt; rot?: number; slot?: string; side?: string; mirror?: boolean;
    scale?: number | Pt; follow?: string;
    /** Draws only this part of its piece (wins over the piece's clip): a bone may draw part of another bone's piece. */
    clip?: RigClip;
    /** A prop (hub batch 1: a scooter, a stove): drawn only while a pose `show`s it. */
    prop?: boolean;
};
/** A view: `faces` camera (drawn facing us) or side (drawn facing the library's facing); `shift` puts every view on one ground line. */
export type RigViewDef = { label: string; faces: 'camera' | 'side'; root: Pt; bones: RigBoneDef[]; draw: string[]; shift: number;
    /** 4 Dec 2026: seen from behind (sheet B's back view): the character's right is on screen right (sideOf swaps r and l). */
    away?: boolean };
export type RigPoseView = {
    angles?: Record<string, number>; slots?: Record<string, string>; mirror?: Record<string, boolean>; front_of?: string[];
    /** bone -> [degrees, period in frames]: a small repeated movement while the pose is held. */
    wiggle?: Record<string, [number, number]>;
    /** Two-bone IK: the point `tip` of the `end` bone's piece lands on `at` of the `to` bone's piece (moving along `path`). */
    reach?: RigReach;
    /** How far the whole body lowers while the pose holds (rig units, + = down): an animal that sits or lies down. */
    drop?: number;
    /** Hub batch 1 (custom actions): the prop bones drawn while the pose holds, bones that keep turning (degrees a
     * frame: a wheel) and a bounce of the whole figure [rig units, period in frames] (a scooter on the road). */
    show?: string[]; spin?: Record<string, number>; bob?: [number, number];
};
export type RigReach = {
    bones: [string, string]; end: string; tip: Pt; to: string; at: Pt; path?: Pt[]; period?: number; bend?: 1 | -1;
};
/** A walk or run cycle: keyed curves per bone, sampled once per frame at 30 fps; the build measured `advance` and `drop` per sample. */
export type RigGaitDef = {
    view: string; frames: number; curves: Record<string, Array<[number, number]>>;
    /** bone -> [curve, phase offset] or [curve, phase offset, gain]. */
    bones: Record<string, [string, number] | [string, number, number]>;
    advance: number[]; drop: number[]; stride: number; slide?: number; smooth?: number;
};
export type CutoutRig = {
    pieces: Record<string, RigPieceDef>;
    slots: Record<string, { pattern: string; scale?: number | Pt; states: string[]; default: string }>;
    views: Record<string, RigViewDef>;
    poses?: Record<string, { label: string; views: Record<string, RigPoseView> }>;
    gaits?: Record<string, RigGaitDef>;
    idle?: { breathe?: { torso?: number; period?: number }; sway?: Record<string, number>;
        /** 4 Dec 2026: false = the old idle (straight arms, one slow sway); default on (see LIVELY). */
        lively?: boolean };
    /** Batch 2: how the character walks and runs (weight and energy, 0-1 each; see GaitStyle). */
    motion?: GaitStyle;
    /** Hub batch 5: props the character always carries (a lantern), drawn from its own piece when a hold names them and
     *  the video passes no HeldProp of that name: size in rig units, grip 0-1 of its own box. */
    props?: Record<string, { piece: string; size: Pt; grip?: Pt }>;
    face?: { expressions: Record<string, Record<string, string>>; blink: string[]; visemes: Record<string, string> };
    default_view: string;
};

export const isRig = (m: RigManifest): boolean => m.kind === 'rig';

/** An affine (a, b, c, d, e, f) as CSS and SVG matrix(): x' = a x + c y + e, y' = b x + d y + f. */
export type Affine = [number, number, number, number, number, number];
export const mulAffine = (m: Affine, n: Affine): Affine => [
    m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1], m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3],
    m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5],
];
const tr = (x: number, y: number): Affine => [1, 0, 0, 1, x, y];
const rot = (deg: number): Affine => { const r = (deg * Math.PI) / 180; return [Math.cos(r), Math.sin(r), -Math.sin(r), Math.cos(r), 0, 0]; };
const sc = (x: number, y: number): Affine => [x, 0, 0, y, 0, 0];
export const applyAffine = (m: Affine, x: number, y: number): Pt => [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]];
const pair = (v: number | Pt | undefined, d = 1): Pt => (v === undefined ? [d, d] : typeof v === 'number' ? [v, v] : [v[0], v[1]]);

/** A periodic curve [[phase 0-1, value], …] at `phase`: cubic Hermite with Catmull-Rom tangents (as tools/rig_library.py curve_at). */
export const curveAt = (keys: Array<[number, number]>, phase: number): number => {
    const n = keys.length;
    if (n === 1) return keys[0][1];
    let p = ((phase % 1) + 1) % 1;
    const ps = keys.map((k) => k[0]);
    const vs = keys.map((k) => k[1]);
    let i = n - 1;
    for (let j = 0; j < n; j++) if (ps[j] <= p) i = j;
    const j = (i + 1) % n;
    const p0 = ps[i];
    const p1 = ps[j] + (j <= i ? 1 : 0);
    if (p < p0) p += 1;
    const span = Math.max(1e-9, p1 - p0);
    const t = (p - p0) / span;
    const tangent = (k: number) => {
        const a = (k - 1 + n) % n, b = (k + 1) % n;
        const pa = ps[a] - (a >= k ? 1 : 0);
        const pb = ps[b] + (b <= k ? 1 : 0);
        return (vs[b] - vs[a]) / Math.max(1e-9, pb - pa);
    };
    const m0 = tangent(i) * span, m1 = tangent(j) * span;
    const t2 = t * t, t3 = t2 * t;
    return (2 * t3 - 3 * t2 + 1) * vs[i] + (t3 - 2 * t2 + t) * m0 + (-2 * t3 + 3 * t2) * vs[j] + (t3 - t2) * m1;
};

/** {bone: degrees} of a gait at a phase (0-1 of its cycle). */
export const gaitAngles = (g: RigGaitDef, phase: number): Record<string, number> =>
    Object.fromEntries(Object.entries(g.bones).map(([b, e]) => [b, (e.length > 2 ? (e[2] as number) : 1) * curveAt(g.curves[e[0]], phase + e[1])]));

/** The piece a bone draws: its own, or its slot's piece for the state (by bone id, else by slot). */
export const rigPieceOf = (rig: CutoutRig, b: RigBoneDef, states: Record<string, string>): string => {
    // 4 Dec 2026: a shot may swap a bone's piece for another of the rig's (states["piece:thigh_r"] = "thigh-sit": a
    // seated thigh seen from the front, from the pack's sheet B)
    const swap = states[`piece:${b.id}`];
    if (swap && rig.pieces[swap]) return swap;
    if (b.piece) return b.piece;
    const slot = rig.slots[b.slot || ''];
    const state = states[b.id] || states[b.slot || ''] || slot.default;
    return slot.pattern.replace('{state}', state).replace('{side}', b.side || '');
};

/** 4 Dec 2026: a front pose's bone or slot name for the view: seen from behind the r and l sides swap (a front pose
 *  that lifts the arm on screen right lifts the one on screen right from behind too, which is the other arm). */
export const sideOf = (name: string, away: boolean): string =>
    !away ? name : name.endsWith('_r') ? `${name.slice(0, -2)}_l` : name.endsWith('_l') ? `${name.slice(0, -2)}_r` : name;
const sidesOf = <T,>(o: Record<string, T> | undefined, away: boolean): Record<string, T> =>
    Object.fromEntries(Object.entries(o || {}).map(([k, v]) => [sideOf(k, away), v]));

export type PlacedBone = { frame: Affine; image: Affine; piece: string; clip?: RigClip; fade?: number;
    /** 12 Dec 2026: cut edges inked (piece px) where the piece is drawn: the hips' sloped sides read as their outline. */
    ink?: Array<[Pt, Pt]>; inkWidth?: number;

    /** Hub batch 6: where a polygon clip's `fade` ends (piece px, y): the tapered hips fade into the thighs. */
    fadeTo?: number };

/** A bone's drawn width (rig units, before any angle): its piece's width (a rect clip's, if narrower) times its scale. */
const boneWidth = (rig: CutoutRig, b: RigBoneDef | undefined): number | null => {
    if (!b || !b.piece) return null;
    const pd = rig.pieces[b.piece];
    if (!pd) return null;
    const c = b.clip || pd.clip;
    const w = c && typeof c[0] === 'number' ? Math.min(pd.size[0], (c as Box)[2] - (c as Box)[0]) : pd.size[0];
    return w * Math.abs(pair(pd.scale !== undefined ? pd.scale : 1)[0] * pair(b.scale)[0]);
};
const hipWidenCache = new WeakMap<CutoutRig, Record<string, number>>();

/** The share of a thigh piece's width outside its drawn outline (the cut margin): the hips' fit measures inside it. */
export const HIP_FIT_INSET = 0.06;
/** 12 Dec 2026: from the side the hips are at least this share of the torso's bottom width (no pinched waist) ... */
export const HIP_UNDER_TORSO = 0.92;
/** ... widened at most this much past their drawn width for it */
export const HIP_WIDEN_MAX = 1.35;

/**
 * Hub batch 6 (v2): hips cut straight at the crotch (jeans: the hips piece blends into the thighs) are never drawn
 * wider than the thighs' outer span at rest. Any width past the legs there shows as a hard step, a see-through fade or
 * a bare cut (Rico in Walk, Run and Point after phase 2). How much wider than stored they may be (Infinity: hips with
 * their own drawn bottom — shorts, a skirt — have no limit).
 */
export const hipFit = (rig: CutoutRig, view: RigViewDef): number => {
    const bones = Object.fromEntries(view.bones.map((b) => [b.id, b]));
    const pel = bones.pelvis;
    const pd = pel && pel.piece ? rig.pieces[pel.piece] : undefined;
    const c = pel && (pel.clip || (pd && pd.clip));
    if (!pel || !pd || !c || typeof c[0] !== 'number') return Infinity;
    const [x0, , x1] = c as Box;
    const px = (pel.pivot || pd.pivot || [pd.size[0] / 2])[0];
    const hs = Math.abs(pair(pd.scale !== undefined ? pd.scale : 1)[0] * pair(pel.scale)[0]);
    const lo: number[] = [], hi: number[] = [];
    for (const id of ['thigh_r', 'thigh_l']) {
        const t = bones[id];
        const tp = t && t.piece ? rig.pieces[t.piece] : undefined;
        if (!t || !tp || !t.at) return Infinity;
        const w = tp.size[0];
        const tpx = (t.pivot || tp.pivot || [w / 2])[0];
        const k = Math.abs(pair(tp.scale !== undefined ? tp.scale : 1)[0] * pair(t.scale)[0]) / hs;     // thigh px -> hip px
        lo.push(t.at[0] + (HIP_FIT_INSET * w - tpx) * k);
        hi.push(t.at[0] + ((1 - HIP_FIT_INSET) * w - tpx) * k);
    }
    const L = Math.min(...lo), R = Math.max(...hi);
    if (!(x1 > px && px > x0)) return Infinity;
    return Math.max(0, Math.min((R - px) / (x1 - px), (px - L) / (px - x0)));
};

/**
 * Hub batch 6: how much wider (x) the hips' PIECE is drawn in a view that does not face us. Built rigs narrowed the
 * hips in three-quarter to the legs' span (at most 0.8 of their width facing us) while the jacket above them stayed
 * nearly as wide: in Walk, Run and Point the shorts or skirt looked much narrower than the torso's bottom and the legs
 * hung from a thin waist. Now the hips are as wide against that view's torso as they are facing us (hips / torso the
 * same in every view). Only the piece is drawn wider: the legs keep their joints (1 = as stored; facing us always 1).
 */
export const hipWiden = (rig: CutoutRig, viewId: string): number => {
    let memo = hipWidenCache.get(rig);
    if (!memo) hipWidenCache.set(rig, (memo = {}));
    if (memo[viewId] !== undefined) return memo[viewId];
    let f = 1;
    const view = rig.views[viewId];
    const frontId = Object.keys(rig.views).find((k) => rig.views[k].faces === 'camera');
    if (view && frontId && view.faces !== 'camera') {
        const bone = (v: string, id: string) => rig.views[v].bones.find((b) => b.id === id);
        const hf = boneWidth(rig, bone(frontId, 'pelvis')), tf = boneWidth(rig, bone(frontId, 'torso'));
        const hv = boneWidth(rig, bone(viewId, 'pelvis')), tv = boneWidth(rig, bone(viewId, 'torso'));
        if (hf && tf && hv && tv) f = Math.max(0.75, Math.min(1.6, ((hf / tf) * tv) / hv));
        // (hips cut at the crotch blend into the thighs: never wider than the legs' span there — smooth first)
        f = Math.min(f, Math.max(1, hipFit(rig, view)));
    }
    memo[viewId] = f;
    return f;
};

/**
 * Forward kinematics of one view (as tools/rig_library.py rig_pose): each bone's frame (origin at its
 * joint) and its piece's image matrix, in rig units. `grow` multiplies a bone's scale (breathing).
 */
/** 14 Dec 2026 (a person: "the same eye in both eye places"): a built character has ONE drawing per eye state and per
 *  brow state. Facing us the second one was mirrored, but in three-quarter it was the same drawing twice: one eye's
 *  lashes, corner and slant (angry, sad) on the wrong side. The second eye and brow are now mirrored in every view, as
 *  a rig with its own left and right pieces (a `{side}` pattern, like Mira Hale's) draws them. Built at draw time. */
export const pairedFlip = (rig: CutoutRig, b: RigBoneDef): boolean =>
    (b.id === 'eye_l' || b.id === 'brow_l') && !b.piece && !!b.slot && !!rig.slots[b.slot]
    && !(rig.slots[b.slot].pattern || '').includes('{side}');

export const rigPose = (rig: CutoutRig, viewId: string, opts: {
    angles?: Record<string, number>; states?: Record<string, string>; mirror?: Record<string, boolean>; offset?: Pt; grow?: Record<string, Pt>;
    /** Hub batch 5: a bone's joint moved by this much (rig units, in its parent's frame): a walk gathers the hips. */
    nudge?: Record<string, Pt>;
} = {}): Record<string, PlacedBone> => {
    const view = rig.views[viewId];
    const { angles = {}, states = {}, mirror = {}, offset = [0, 0], grow = {}, nudge = {} } = opts;
    const out: Record<string, PlacedBone & { scale: Pt; pivot: Pt }> = {};
    for (const b of view.bones) {
        const piece = rigPieceOf(rig, b, states);
        const pd = rig.pieces[piece];
        const r = (b.rot || 0) + (angles[b.id] || 0);
        let frame: Affine;
        if (!b.parent) frame = mulAffine(tr(view.root[0] + offset[0], view.root[1] + offset[1]), rot(r));
        else {
            const par = out[b.parent];
            const [ax, ay] = b.at || [0, 0];
            const nd = nudge[b.id];
            frame = mulAffine(par.frame, mulAffine(tr((ax - par.pivot[0]) * par.scale[0] + (nd ? nd[0] : 0), (ay - par.pivot[1]) * par.scale[1] + (nd ? nd[1] : 0)), rot(r)));
        }
        const base = pair(pd && pd.scale !== undefined ? pd.scale : b.slot ? rig.slots[b.slot].scale : 1);
        const mul = pair(b.scale);
        const g = grow[b.id] || [1, 1];
        const scale: Pt = [base[0] * mul[0] * g[0], base[1] * mul[1] * g[1]];
        const pivot: Pt = b.piece && b.pivot ? b.pivot : pd && pd.pivot ? pd.pivot : pd ? [pd.size[0] / 2, pd.size[1] / 2] : [0, 0];
        const flip = mirror[b.id] ?? b.mirror ?? pairedFlip(rig, b);
        // hub batch 6: the hips' piece as wide against the torso as facing us (the legs keep their joints: `scale` below)
        const wide = b.id === 'pelvis' ? hipWiden(rig, viewId) : 1;
        let image = frame;
        if (pd && pd.aim !== undefined) image = mulAffine(image, rot((90 - pd.aim) * (flip ? -1 : 1)));
        image = mulAffine(image, mulAffine(sc((flip ? -scale[0] : scale[0]) * wide, scale[1]), tr(-pivot[0], -pivot[1])));
        // a bone's own clip has no fade (facing us the hips are cut there); facing away, taperHips cuts the hips in a V
        out[b.id] = { frame, image, piece, scale, pivot, clip: b.clip || (pd && pd.clip), fade: b.clip || b.id === 'pelvis' ? undefined : pd && pd.fade };
    }
    if (view.faces !== 'camera') taperHips(rig, view, out);
    return out;
};

/** The inverse of an affine (a, b, c, d, e, f). */
const invAffine = (m: Affine): Affine => {
    const [a, b, c, d, e, f] = m;
    const det = a * d - b * c;
    return [d / det, -b / det, -c / det, a / det, (c * f - d * e) / det, (b * e - a * f) / det];
};

/** The share of a thigh piece's width taken as its fill (its ink and the cut margin outside): the hips end inside it. */
export const THIGH_INSET = 0.12;
/** The line colour a cut edge is inked in (the built characters' dark ink). */
export const INK_LINE = '#1b1a1f';

/** The hips' band at the crotch cut (their px): the build's own stored `fade` (tools/autorig.py stored 12 % of their
 *  height), else 12 % of the piece; 0 when the hips have no crotch cut (Mira's hips, solid under her coat). */
export const hipFade = (rig: CutoutRig, piece: string): number => {
    const pd = rig.pieces[piece];
    if (!pd || !pd.clip || typeof pd.clip[0] !== 'number') return 0;
    return pd.fade ? pd.fade : Math.max(3, 0.12 * pd.size[1]);
};

/** 12 Dec 2026: where a thigh is really drawn across, at a row of its piece (px): the build's measured `edges`
 *  ([y, x0, x1] rows, tools/autorig.py), else the piece's width less THIGH_INSET each side (older builds). */
export const thighSpan = (pd: RigPieceDef, y: number): [number, number] => {
    const e = pd.edges;
    if (e && e.length) {
        let k = 0;
        while (k < e.length - 1 && e[k + 1][0] <= y) k++;
        const A = e[k], B = e[Math.min(e.length - 1, k + 1)];
        const t = B[0] > A[0] ? Math.max(0, Math.min(1, (y - A[0]) / (B[0] - A[0]))) : 0;
        return [A[1] + (B[1] - A[1]) * t, A[2] + (B[2] - A[2]) * t];
    }
    const w = pd.size[0];
    return [THIGH_INSET * w, (1 - THIGH_INSET) * w];
};

/**
 * In a view that does not face us, hips cut straight at the crotch (a built rig's shorts, their hems cut off) end in
 * a V over the legs, fully opaque (12 Dec 2026: the see-through fade showed as a smudge at the waist on every built
 * character, the thighs' own lines showing through it). Above the band the hips keep their own drawn (inked) sides;
 * in the band their bottom runs from the thighs' outer edges (as really drawn, for THIS pose) down to the crotch
 * between the legs, so nothing hangs past a swinging leg and no flat cut runs across the legs.
 * Facing us the legs stand under the corners (the build's own straight cut). Hips without a crotch cut keep theirs.
 */
const taperHips = (rig: CutoutRig, view: RigViewDef, out: Record<string, PlacedBone & { scale: Pt; pivot: Pt }>) => {
    const pel = out.pelvis;
    const c = pel && pel.clip;
    if (!c || typeof c[0] !== 'number') return;
    const [x0, y0, x1, y1] = c as Box;
    const band = hipFade(rig, pel.piece);
    const yt = Math.max(y0, y1 - band);                                 // the top of the band
    pel.fade = undefined;
    pel.fadeTo = undefined;
    const legs = ['thigh_r', 'thigh_l'].map((id) => [view.bones.find((b) => b.id === id), out[id]] as const).filter(([b, p]) => b && b.at && p);
    if (legs.length < 2 || !band || !(yt < y1)) return;
    // 12 Dec 2026: the legs' REAL outline under the hips, in the hips' px: each thigh's drawn edges (the build's measured
    // rows, else its width less the inset), turned with the leg for this pose, below the joint's centre (its round top is
    // hidden under the hips). Mira Hale's rig never stepped at the waist: from the side her hips were drawn at 0.66 of
    // their front width, over legs that walk close together. Built hips are drawn facing us, so from the side (and more
    // in a walk or run, where the legs gather under the body) they stood out past the legs like a box.
    const legOutline = (inv: Affine) => {
        const pts: Pt[] = [], js: number[] = [];
        for (const [, p] of legs) {
            const pd = rig.pieces[p.piece];
            if (!pd) return null;
            js.push(applyAffine(inv, p.frame[4], p.frame[5])[0]);
            const rows = pd.edges && pd.edges.length ? pd.edges.map((e) => e[0])
                : Array.from({ length: 9 }, (_, i) => (i / 8) * 0.7 * pd.size[1]);
            for (const y of rows) {
                if (y < p.pivot[1] || y > 0.7 * pd.size[1]) continue;
                for (const x of thighSpan(pd, y)) pts.push(applyAffine(inv, ...applyAffine(p.image, x, y)));
            }
        }
        return pts.length >= 4 && js.length === 2 ? { pts, js } : null;
    };
    const spanAt = (pts: Pt[]): [number, number] => {
        const exit = pts.filter((q) => q[1] >= y1 - band && q[1] <= y1 + 2 * band);
        const pool = exit.length ? exit : pts;
        return [Math.min(...pool.map((q) => q[0])), Math.max(...pool.map((q) => q[0]))];
    };
    let inv = invAffine(pel.image);
    let lo = legOutline(inv);
    if (!lo) return;
    {   // narrow the drawing itself to the legs (a little wider than them, never under 0.6 of its width), about its centre;
        // 12 Dec 2026 (Vince): never narrower than the torso's bottom just above (a loose shirt's hem), or the waist
        // pinched in under the shirt like a corset: the hips start as wide as the torso and only their sides curve in
        const [l, r] = spanAt(lo.pts);
        const cx = (lo.js[0] + lo.js[1]) / 2;
        let fTorso = 0;
        const tor0 = out.torso, tpd0 = tor0 ? rig.pieces[tor0.piece] : undefined;
        if (tor0 && tpd0) {
            const yb = tpd0.size[1];
            const a = applyAffine(inv, ...applyAffine(tor0.image, HIP_FIT_INSET * tpd0.size[0], yb))[0];
            const b = applyAffine(inv, ...applyAffine(tor0.image, (1 - HIP_FIT_INSET) * tpd0.size[0], yb))[0];
            fTorso = Math.abs(b - a) / Math.max(1, x1 - x0);
        }
        // (the torso may be wider than the hips are drawn: the three-quarter view narrows the hips by its own scale while
        // a loose shirt keeps its width, so here the hips may widen up to HIP_WIDEN_MAX to meet it)
        const fLegs = Math.min(1, (1.03 * Math.max(r - cx, cx - l) * 2) / Math.max(1, x1 - x0));
        const f = Math.max(0.6, fLegs, Math.min(HIP_WIDEN_MAX, HIP_UNDER_TORSO * fTorso));
        if (Math.abs(f - 1) > 0.001) {
            pel.image = mulAffine(pel.image, mulAffine(tr(cx, 0), mulAffine(sc(f, 1), tr(-cx, 0))));
            inv = invAffine(pel.image);
            lo = legOutline(inv);
            if (!lo) return;
        }
    }
    const outline = lo.pts, joints = lo.js;
    const M0 = (joints[0] + joints[1]) / 2;
    // and never wider than the torso's bottom just above them
    let tx0 = x0, tx1 = x1;
    const tor = out.torso, tpd = tor ? rig.pieces[tor.piece] : undefined;
    if (tor && tpd) {
        const yb = tpd.size[1];
        const a = applyAffine(inv, ...applyAffine(tor.image, HIP_FIT_INSET * tpd.size[0], yb))[0];
        const b = applyAffine(inv, ...applyAffine(tor.image, (1 - HIP_FIT_INSET) * tpd.size[0], yb))[0];
        // 13 Dec 2026 (Rig Studio, Officer Reyes): the torso's WIDTH, about the hips' own middle as well as where the torso
        // is: a torso moved sideways in Rig Studio cut the hips under it (the pants were sliced where the torso left)
        const hw = Math.abs(b - a) / 2;
        tx0 = Math.max(x0, Math.min(M0 - 1, Math.min(a, b, M0 - hw)));
        tx1 = Math.min(x1, Math.max(M0 + 1, Math.max(a, b, M0 + hw)));
    }
    const yw = y0 + 0.25 * (yt - y0);                                   // the waistband keeps its own sides
    // where each side meets the legs: their outer edge just under the hips' bottom (where a leg comes out)
    const [el, er] = spanAt(outline);
    // (always a little in from the corner: a corner left square shows as a step where the leg turns away)
    const ins = 0.05 * (tx1 - tx0);
    const L = Math.min(M0 - 1, Math.max(tx0 + ins, el)), R = Math.max(M0 + 1, Math.min(tx1 - ins, er));
    // each side curves from the waistband to that point, like a seat and a belly (a round corner, never a box or a notch)
    const curve = (xTop: number, xLeg: number): Pt[] => [0.25, 0.5, 0.75, 1].map((t) => {
        const u = 1 - t;
        return [u * u * xTop + 2 * u * t * xLeg + t * t * xLeg, u * u * yw + 2 * u * t * yw + t * t * yt] as Pt;
    });
    const left = curve(tx0, L), right = curve(tx1, R);
    const M = Math.max(L + 1, Math.min(R - 1, M0));
    pel.clip = [[tx0, y0], [tx1, y0], [tx1, yw], ...right, [M, y1], ...left.slice().reverse(), [tx0, yw]];
    // the new sides are inked like the drawing's own outline, only where the hips are drawn (masked by their picture)
    const pd = rig.pieces[pel.piece];
    const seg = (pts: Pt[]) => pts.slice(1).map((q, i) => [pts[i], q] as [Pt, Pt]);
    pel.ink = [...seg([[tx0, y0], [tx0, yw], ...left]), ...seg([[tx1, y0], [tx1, yw], ...right])];
    pel.inkWidth = Math.max(2, 0.03 * (pd ? Math.min(pd.size[0], pd.size[1]) : 100));
};

const deg = (m: Affine) => (Math.atan2(m[1], m[0]) * 180) / Math.PI;
const wrap180 = (d: number) => ((((d + 180) % 360) + 360) % 360) - 180;

/** Where a reach aims (rig units): `at` on the `to` bone's piece, moved along `path` at frame `t` (as rig_library.reach_target). */
export const reachTarget = (placed: Record<string, PlacedBone>, r: RigReach, t = 0): Pt => {
    let [ax, ay] = r.at;
    if (r.path && r.path.length) {
        const n = r.path.length;
        const ph = (((t / (r.period || 24)) % 1) + 1) % 1;
        ax += curveAt(r.path.map((p, i) => [i / n, p[0]] as [number, number]), ph);
        ay += curveAt(r.path.map((p, i) => [i / n, p[1]] as [number, number]), ph);
    }
    return applyAffine(placed[r.to].image, ax, ay);
};

/**
 * Two-bone IK (as tools/rig_library.py solve_reach): new angles for r.bones (an upper arm and its forearm) so the
 * `tip` of the `end` bone's piece lands on the target; `bend` picks the elbow side, else the side nearer the
 * pose's own angles. The hand keeps its angle to the forearm.
 */
export const solveReach = (rig: CutoutRig, viewId: string, angles: Record<string, number>, r: RigReach, opts: {
    states?: Record<string, string>; mirror?: Record<string, boolean>; grow?: Record<string, Pt>; t?: number;
    /** 4 Dec 2026 (puppet): a point to reach in the figure's own units (the props' coordinates), and the figure's offset */
    target?: Pt; offset?: Pt;
} = {}): Record<string, number> => {
    const [b1, b2] = r.bones;
    const placed = rigPose(rig, viewId, { angles, states: opts.states, mirror: opts.mirror, grow: opts.grow, offset: opts.offset });
    const [tx, ty] = opts.target || reachTarget(placed, r, opts.t || 0);
    const u = placed[b1].frame, f = placed[b2].frame;
    const [sx, sy] = [u[4], u[5]];
    const [ex, ey] = [f[4], f[5]];
    const tip = applyAffine(placed[r.end].image, r.tip[0], r.tip[1]);
    const thU = deg(u), thF = deg(f);
    const l1 = Math.hypot(ex - sx, ey - sy);
    const phi1 = (Math.atan2(ey - sy, ex - sx) * 180) / Math.PI - thU;
    const l2 = Math.hypot(tip[0] - ex, tip[1] - ey);
    const phi2 = (Math.atan2(tip[1] - ey, tip[0] - ex) * 180) / Math.PI - thF;
    let d = Math.hypot(tx - sx, ty - sy);
    d = Math.min(Math.max(d, Math.abs(l1 - l2) + 1e-6), l1 + l2 - 1e-6);
    const psi = (Math.atan2(ty - sy, tx - sx) * 180) / Math.PI;
    const beta = (Math.acos(Math.max(-1, Math.min(1, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)))) * 180) / Math.PI;
    let best: [number, number, number] | null = null;
    for (const sgn of r.bend === 1 || r.bend === -1 ? [r.bend] : [1, -1]) {
        const dir1 = psi + sgn * beta;
        const ex2 = sx + l1 * Math.cos((dir1 * Math.PI) / 180), ey2 = sy + l1 * Math.sin((dir1 * Math.PI) / 180);
        const dir2 = (Math.atan2(ty - ey2, tx - ex2) * 180) / Math.PI;
        const d1 = wrap180(dir1 - phi1 - thU);
        const d2 = wrap180(dir2 - phi2 - (dir1 - phi1) - (thF - thU));
        const cost = Math.abs(d1) + Math.abs(d2);
        if (!best || cost < best[0]) best = [cost, d1, d2];
    }
    const out = { ...angles };
    out[b1] = (out[b1] || 0) + (best as [number, number, number])[1];
    out[b2] = (out[b2] || 0) + (best as [number, number, number])[2];
    return out;
};

/** A view's draw order with a pose's `front_of` bones moved to the end, in the pose's order (the last is on top). */
export const rigDrawOrder = (draw: string[], frontOf: string[] = []): string[] =>
    [...draw.filter((b) => !frontOf.includes(b)), ...frontOf.filter((b) => draw.includes(b))];

/** The rig character a rig library's parts name. */
export const rigOf = (m: RigManifest, parts: Record<string, string>): { id: string; rig: CutoutRig } => {
    const id = parts[m.types[0].id];
    const c = need(m.parts[m.types[0].id], id, 'character', m.library);
    if (!c.rig) throw new RigError(`${m.library}: character "${id}" has no rig (rebuild with tools/rig_library.py build)`);
    return { id, rig: c.rig };
};

/** The view a rig character is drawn in: the given one, its parts' view, else its default. */
export const rigViewOf = (rig: CutoutRig, parts: Record<string, string>, view?: string): string => {
    const v = view || parts.view || rig.default_view;
    if (!rig.views[v]) throw new RigError(`unknown view "${v}" (its views: ${Object.keys(rig.views).join(', ')})`);
    return v;
};

/** The first view that faces the camera / the side (null when the rig has none). */
export const rigViewFacing = (rig: CutoutRig, faces: 'camera' | 'side'): string | null =>
    Object.keys(rig.views).find((v) => rig.views[v].faces === faces) || null;

// ---- lip sync

/**
 * A mouth shape over frames [from, to): a viseme class of the rig's face.visemes (rest, mbp, ee, eh, ah, wide, oh,
 * oo, fv) from the word times, or one of Rhubarb Lip Sync's nine mouth shapes (A-H, X) from the voice itself.
 */
export type Viseme = { from: number; to: number; shape: string };

/** Rhubarb Lip Sync's mouth shapes (contract 28): A = closed (M, B, P), B = slightly open, teeth (K, S, T, EE),
 *  C = open (EH, AE), D = wide open (AA), E = rounded (AO, ER), F = puckered (UW, OW, W), G = F/V (teeth on lip),
 *  H = L (tongue up), X = rest (silence). Every character source provides all nine. */
export const RHUBARB_SHAPES = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'X'] as const;
/** A Rhubarb shape -> the nearest word-time viseme class (rigs drawn before contract 28 have only the classes). */
export const RHUBARB_CLASS: Record<string, string> = { A: 'mbp', B: 'ee', C: 'eh', D: 'ah', E: 'oh', F: 'oo', G: 'fv', H: 'eh', X: 'rest' };
/** A word-time viseme class -> the Rhubarb shape (rigs drawn for contract 28 have only the nine shapes). */
export const CLASS_RHUBARB: Record<string, string> = { rest: 'X', mbp: 'A', ee: 'B', eh: 'C', ah: 'D', wide: 'D', oh: 'E', oo: 'F', fv: 'G' };
/** Shapes that read as a closed mouth (libraries without mouth shapes show their closed face). */
export const CLOSED_SHAPES = new Set(['X', 'A', 'rest', 'mbp']);
/** One Rhubarb mouth cue, in seconds (tools/lipsync.py → clips.json → `mouth`). */
export type MouthCue = { start: number; end: number; value: string };

/** Rhubarb's mouth cues (seconds) -> mouth shapes in frames (every cue at least 1 frame; X = rest). */
export const visemesFromRhubarb = (cues: MouthCue[], fps: number, offsetFrames = 0): Viseme[] => {
    const out: Viseme[] = [];
    for (const c of cues) {
        if (!(RHUBARB_SHAPES as readonly string[]).includes(c.value)) continue;
        const from = Math.round(c.start * fps) + offsetFrames;
        const to = Math.max(from + 1, Math.round(c.end * fps) + offsetFrames);
        const last = out[out.length - 1];
        if (last && last.to > from) last.to = from;                 // no overlap (rounding)
        if (last && last.shape === c.value && last.to >= from) { last.to = to; continue; }
        out.push({ from, to, shape: c.value });
    }
    return out.filter((v) => v.to > v.from);
};

/**
 * A voice line's mouth: Rhubarb's cues when the line has them (`mouth`, from tools/lipsync.py), else the
 * word-time mouth (`words`, visemesFromWords) — the fallback when Rhubarb is missing or failed on that line.
 */
export const lipSyncFor = (clip: { mouth?: MouthCue[] | null; words?: Array<{ word?: string; start: number; end: number }> | null },
    fps: number, offsetFrames = 0): Viseme[] =>
    clip.mouth && clip.mouth.length ? visemesFromRhubarb(clip.mouth, fps, offsetFrames) : visemesFromWords(clip.words || [], fps, offsetFrames);

/** Frame spans where a lip sync's mouth is open (libraries that only talk or not: the frames' talk pose). */
export const speechFromLipSync = (lip: Viseme[], join = 3): Speech => {
    const out: Speech = [];
    for (const v of lip) {
        if (CLOSED_SHAPES.has(v.shape) && v.shape !== 'A' && v.shape !== 'mbp') continue;
        const last = out[out.length - 1];
        if (last && v.from - last[1] <= join) last[1] = Math.max(last[1], v.to);
        else out.push([v.from, v.to]);
    }
    return out;
};

/** The lip sync's shape at a frame (undefined between shapes). */
export const lipShapeAt = (lip: Viseme[], frame: number): string | undefined => {
    const v = lip.find((x) => frame >= x.from && frame < x.to);
    return v ? v.shape : undefined;
};

/** A face's mouth state for a shape: the rig's own mapping, else the shape's class (older rigs) or letter (newer rigs). */
export const rigMouthFor = (vis: Record<string, string>, shape: string | undefined): string | undefined => {
    if (!shape) return undefined;
    return vis[shape] || vis[RHUBARB_CLASS[shape] || ''] || vis[CLASS_RHUBARB[shape] || ''];
};

const VOWELS = 'aeiouy';
/** A word's letters -> viseme classes, by simple English spelling rules (digraphs first; a silent final e is skipped). */
export const wordVisemes = (word: string): string[] => {
    const w = word.toLowerCase().replace(/[^a-z]/g, '');
    const out: string[] = [];
    const DI: Record<string, string> = {
        th: 'ee', sh: 'ee', ch: 'ee', ph: 'fv', wh: 'oo', qu: 'oo', oo: 'oo', ou: 'oh', ow: 'oh', oa: 'oh', oe: 'oh',
        ee: 'ee', ea: 'ee', ie: 'ee', ey: 'ee', ai: 'eh', ay: 'eh', ei: 'eh', au: 'ah', aw: 'ah', ng: 'ee', ck: 'ee',
    };
    const ONE: Record<string, string> = {
        a: 'wide', e: 'eh', i: 'eh', o: 'oh', u: 'ah', y: 'ee', m: 'mbp', b: 'mbp', p: 'mbp', f: 'fv', v: 'fv', w: 'oo', r: 'oh', l: 'eh',
    };
    for (let i = 0; i < w.length;) {
        if (i === w.length - 1 && w[i] === 'e' && w.length > 2 && !VOWELS.includes(w[i - 1])) break;    // a silent final e
        const two = w.slice(i, i + 2);
        if (DI[two]) { out.push(DI[two]); i += 2; continue; }
        if (i > 0 && w[i] === w[i - 1]) { i++; continue; }     // a double letter is one sound
        out.push(ONE[w[i]] || 'ee');
        i++;
    }
    return out.length ? out : ['eh'];
};

/**
 * TTS word times ({word, start, end} in seconds) -> mouth shapes in frames: each word's span is shared
 * among its sounds (vowels longer), every shape at least 2 frames (short consonants merge into their
 * neighbors), and the mouth rests between words that are 3 or more frames apart.
 */
export const visemesFromWords = (words: Array<{ word?: string; start: number; end: number }>, fps: number, offsetFrames = 0): Viseme[] => {
    const out: Viseme[] = [];
    for (const w of words) {
        const a = Math.round(w.start * fps) + offsetFrames;
        const b = Math.max(a + 2, Math.round(w.end * fps) + offsetFrames);
        let shapes = wordVisemes(w.word || 'a');
        const weight = (s: string) => (['wide', 'ah', 'oh', 'oo', 'eh'].includes(s) ? 1.5 : s === 'mbp' ? 0.9 : 1);
        // fit: at most one shape per 2 frames; drop consonants (the shortest) first
        while (shapes.length > 1 && shapes.length * 2 > b - a) {
            const k = shapes.findIndex((s, i) => weight(s) === 1 && i > 0) >= 0 ? shapes.findIndex((s, i) => weight(s) === 1 && i > 0) : shapes.length - 1;
            shapes = shapes.filter((_, i) => i !== k);
        }
        const total = shapes.reduce((s, x) => s + weight(x), 0);
        // boundaries from the cumulative weights; every shape at least 2 frames, all inside the word
        const n = shapes.length;
        let acc = 0, t = a;
        const before = out.length;
        shapes.forEach((s, i) => {
            acc += weight(s);
            let end = i === n - 1 ? b : Math.round(a + ((b - a) * acc) / total);
            end = Math.min(Math.max(end, t + 2), b - 2 * (n - 1 - i));
            if (i === n - 1) end = b;
            const last = out[out.length - 1];
            if (last && last.shape === s && last.to >= t) last.to = end;
            else out.push({ from: t, to: end, shape: s });
            t = end;
        });
        const prev = before > 0 ? out[before - 1] : undefined;
        if (prev && a - prev.to > 0 && a - prev.to < 3) prev.to = a;      // a short gap between words: no rest in between
    }
    return out;
};

const OPEN_CYCLE = ['eh', 'ah', 'ee', 'oh', 'mbp', 'wide', 'ee', 'oo'];

/** The mouth state at a frame: the lip sync's shape, else a seeded talk cycle during speech, else the expression's own mouth. */
export const rigMouthAt = (rig: CutoutRig, frame: number, own: string, lipSync: Viseme[] | undefined, speech: Speech | undefined, talking: boolean, seed: number): string => {
    const vis = (rig.face && rig.face.visemes) || {};
    if (lipSync) {
        const shape = lipShapeAt(lipSync, frame);
        if (!shape || shape === 'rest' || shape === 'X') return own;
        return rigMouthFor(vis, shape) || own;
    }
    let start: number | null = null;
    if (speech) {
        const s = speech.find(([a, b]) => frame >= a && frame < b);
        if (s) { if (s[1] - frame <= 1) return own; start = s[0]; }
    } else if (talking) start = 0;
    if (start === null) return own;
    let t = start, i = 0;
    for (;;) {
        const len = 3 + Math.floor(rand(`rig-talk-${seed}-${start}-${i}`) * 3);
        if (frame < t + len) break;
        t += len; i++;
    }
    const shape = OPEN_CYCLE[Math.floor(rand(`rig-vis-${seed}-${start}-${i}`) * OPEN_CYCLE.length)];
    return vis[shape] || own;
};

/** Where a frame is inside a blink: -1 = not blinking, else the blink frame's index (3 or 4 frames, as isBlinking). */
export const blinkIndex = (frame: number, seed: number): { i: number; len: number } => {
    let t = 20 + Math.floor(rand(`rig-blink-start-${seed}`) * 50);
    for (let i = 0; t <= frame; i++) {
        const len = rand(`rig-blink-len-${seed}-${i}`) < 0.5 ? 3 : 4;
        if (frame < t + len) return { i: frame - t, len };
        t += len + 70 + Math.floor(rand(`rig-blink-gap-${seed}-${i}`) * 90);
    }
    return { i: -1, len: 0 };
};

const smooth01 = (t: number) => { const x = Math.max(0, Math.min(1, t)); return x * x * (3 - 2 * x); };
/** A gesture comes in (smoothstep over `t` 0-1), then settles: a 7 % overshoot that eases back (t 1-1.6). */
const settleIn = (t: number) => (t < 1 ? smooth01(t) : 1 + 0.07 * Math.sin(Math.PI * Math.min(1, (t - 1) / 0.6)));

// ---------------------------------------------------------------- talking head motion (hub batch 6)
//
// Before batch 6 a speaking head shook: the nod was one rise and fall per seeded 3-5 frame "syllable", and with a lip
// sync (Rhubarb, the usual case) its span was [frame - 2, frame + 3] — a span that started anew EVERY frame, so each
// frame drew a fresh random syllable length: the head jumped between 0.6 and 1.2 deg at random (0.6 deg/frame, a
// reversal every frame or two), and it kept going through Rhubarb's X (silence), which the check did not know.
// Now the head moves with the PHRASE, slowly: a small nod (2-3 deg) at a phrase start and on stressed syllables (an
// open vowel: D/E/C), a gentle tilt (|tilt| <= 3 deg) that drifts to a new angle per phrase and eases over 0.5-1.5 s,
// holds through a short breath, settles to rest in a pause and is exactly still in silence. Every curve is a smooth
// step or a raised cosine sized so the angle changes at most TALK_HEAD.maxRate deg per frame at 30 fps and never
// turns back within ~0.4 s. Rigs (every cut-out, Hub-built, Freestyle and the Extras) and frames libraries (the bob).

export const TALK_HEAD = {
    /** deg per second (0.3 deg/frame at 30 fps, the whole head) — nod + tilt budgets below sum under it */
    maxRate: 9,                 // the idle sway adds ~1 deg/s: the talk budgets leave room for it
    nodRate: 5.7,
    tiltRate: 1.8,
    /** back to rest in a pause (no nod then, so it may use the nod's budget): done within ~0.7 s */
    settleRate: 5.7,
    nod: [2, 3] as [number, number],
    tiltMax: 3,
    /** seconds: a gap this short is inside a phrase; a pause this long settles to rest; the closest two tilt moves */
    join: 0.3,
    hold: 0.8,
    minMove: 0.45,
    tiltDur: [0.5, 1.5] as [number, number],
    /** a phrase longer than this drifts once more in the middle */
    drift: 3.5,
};

/** Phrases (frame spans) and stressed frames from a lip sync, speech spans or `talking` (one endless phrase). */
export type TalkPlan = { phrases: Array<[number, number]>; stress: number[] };
const STRESS_SHAPES = new Set(['D', 'E', 'C', 'ah', 'wide', 'oh', 'eh']);
const SILENT_SHAPES = new Set(['X', 'rest']);
const talkPlanCache = new WeakMap<object, Map<number, TalkPlan>>();

export const talkPlan = (fps: number, lipSync?: Viseme[], speech?: Speech, talking?: boolean): TalkPlan => {
    const src = (lipSync && lipSync.length ? lipSync : speech && speech.length ? speech : null) as object | null;
    if (src) {
        const hit = talkPlanCache.get(src)?.get(fps);
        if (hit) return hit;
    }
    const join = TALK_HEAD.join * fps;
    const spans: Array<[number, number]> = [];
    const stress: number[] = [];
    if (lipSync && lipSync.length) {
        for (const v of lipSync) {
            if (SILENT_SHAPES.has(v.shape)) continue;
            spans.push([v.from, v.to]);
            if (STRESS_SHAPES.has(v.shape)) stress.push(v.from);
        }
    } else if (speech && speech.length) for (const s of speech) spans.push([s[0], s[1]]);
    else if (talking) spans.push([0, 1e9]);
    spans.sort((a, b) => a[0] - b[0]);
    const phrases: Array<[number, number]> = [];
    for (const s of spans) {
        const last = phrases[phrases.length - 1];
        if (last && s[0] - last[1] <= join) last[1] = Math.max(last[1], s[1]);
        else phrases.push([s[0], s[1]]);
    }
    const plan = { phrases, stress };
    if (src) {
        let m = talkPlanCache.get(src);
        if (!m) talkPlanCache.set(src, (m = new Map()));
        m.set(fps, plan);
    }
    return plan;
};

type TiltKey = { at: number; to: number; settle?: boolean };

/** The tilt moves (frame, target angle) of a plan: one per phrase (and a mid drift), back to 0 after a long pause. */
const tiltKeys = (plan: TalkPlan, fps: number, seed: number): TiltKey[] => {
    const keys: TiltKey[] = [];
    const minGap = TALK_HEAD.minMove * fps;
    const push = (at: number, to: number) => {
        const last = keys[keys.length - 1];
        if (last && at < last.at + minGap) at = last.at + minGap;
        keys.push({ at, to });
    };
    let sign = rand(`talk-tilt-sign-${seed}`) < 0.5 ? -1 : 1;
    plan.phrases.forEach(([a, b], i) => {
        const next = plan.phrases[i + 1];
        const mag = (v: number) => sign * (1 + (TALK_HEAD.tiltMax - 1) * v);
        push(a, mag(rand(`talk-tilt-${seed}-${i}`)));
        sign = -sign;
        if (b - a > TALK_HEAD.drift * fps && b < 1e8) { push(Math.round((a + b) / 2), mag(rand(`talk-drift-${seed}-${i}`)) * 0.6); sign = -sign; }
        // a short breath holds the tilt; a pause settles to rest (unless the next phrase comes first)
        if (b < 1e8 && (!next || next[0] - b >= TALK_HEAD.hold * fps)) {
            const at = Math.max(b, keys[keys.length - 1].at + minGap);
            if (!next || at < next[0]) keys.push({ at, to: 0, settle: true });
        }
    });
    return keys;
};

/** The tilt at a frame: each move eases from where the head is to its target (a smooth step, rate-limited). */
const tiltAt = (keys: TiltKey[], frame: number, fps: number): number => {
    const [dMin, dMax] = [TALK_HEAD.tiltDur[0] * fps, TALK_HEAD.tiltDur[1] * fps];
    let cur = { from: 0, to: 0, at: -1, dur: 1 };
    const value = (c: typeof cur, f: number) => c.from + (c.to - c.from) * smooth01((f - c.at) / c.dur);
    for (const k of keys) {
        if (k.at > frame) break;
        const from = value(cur, k.at);
        // a smooth step's steepest slope is 1.5 x (change / duration): keep it under the tilt's rate
        const rate = (k.settle ? TALK_HEAD.settleRate : TALK_HEAD.tiltRate) / fps;      // deg per frame
        let to = k.to;
        const most = (rate * dMax) / 1.5;
        if (Math.abs(to - from) > most) to = from + Math.sign(to - from) * most;
        const dur = Math.max(dMin, Math.min(dMax, (1.5 * Math.abs(to - from)) / rate));
        cur = { from, to, at: k.at, dur };
    }
    return value(cur, frame);
};

type NodKey = { at: number; amp: number; dur: number };

/** The nods of a plan: one at each phrase start and on stressed syllables, never overlapping, finished in the phrase. */
const nodKeys = (plan: TalkPlan, fps: number, seed: number, upTo = Infinity): NodKey[] => {
    const out: NodKey[] = [];
    const [lo, hi] = TALK_HEAD.nod;
    let n = 0;
    for (const [a, b] of plan.phrases) {
        if (a > upTo) break;
        let t = a + Math.round(0.1 * fps);
        for (;;) {
            const amp = lo + (hi - lo) * rand(`talk-nod-${seed}-${n}`);
            const dur = Math.ceil((amp * Math.PI * fps) / TALK_HEAD.nodRate);       // a raised cosine's slope: amp*pi/dur
            // on a stressed syllable when one is near
            const s = plan.stress.find((f) => f >= t && f <= t + 0.4 * fps);
            const at = s ?? t;
            if (at + dur > b || at > upTo) break;                                   // a nod ends inside its phrase
            out.push({ at, amp, dur });
            n++;
            t = at + dur + Math.round((0.3 + 0.9 * rand(`talk-gap-${seed}-${n}`)) * fps);
        }
    }
    return out;
};

/** The talking head's angle at a frame (deg; 0 = rest): the phrase's tilt plus a nod (chin down = +). */
export const talkHead = (frame: number, fps: number, seed: number, plan: TalkPlan): { tilt: number; nod: number; angle: number } => {
    if (!plan.phrases.length) return { tilt: 0, nod: 0, angle: 0 };
    const tilt = tiltAt(tiltKeys(plan, fps, seed), frame, fps);
    let nod = 0;
    for (const k of nodKeys(plan, fps, seed, frame)) {
        if (k.at > frame) break;
        if (frame < k.at + k.dur) { nod = (k.amp * (1 - Math.cos((2 * Math.PI * (frame - k.at)) / k.dur))) / 2; break; }
    }
    return { tilt, nod, angle: tilt + nod };
};
/** Frames a gesture takes to come in and to go out. */
export const GESTURE_IN = 7;
export const GESTURE_OUT = 6;
/** Frames a walk or run takes to come into its stride and out of it. */
export const GAIT_EASE = 6;

/**
 * 4 Dec 2026: a rig character standing or talking no longer reads as a robot. The idle had straight arms hanging
 * dead down, one slow sine (about 1 degree), the same for every bone, and nothing moved while a line was said unless
 * the plan named a gesture. Now (rig.idle.lively, default on): the elbows are a little bent and the arms off the body,
 * the sway is two slow waves per bone (forearms a beat behind the upper arms), the weight shifts from leg to leg every
 * few seconds, the hands gesture with the words (talkGestures) and the eyes go to whoever is talking (lookAt).
 */
export const LIVELY = {
    /** relaxed rest angles added on top of the rig's own (degrees; 'r' = the character's right). */
    restSide: { upper_arm_r: -4, forearm_r: -16, upper_arm_l: -3, forearm_l: -12 } as Record<string, number>,
    restFront: { upper_arm_r: 5, forearm_r: -9, upper_arm_l: -5, forearm_l: 9 } as Record<string, number>,
    /** the idle sway's strength over the rig's own amplitudes */
    body: 1.8, head: 2.0, arm: 1.6, follow: 1.4, breathe: 1.3,
    /** the weight shift's angles at its fullest (degrees) */
    shift: { pelvis: 1.8, torso: -2.6, head: 1.6 },
    /** frames a talk gesture takes to come in and to go out; a stressed syllable's beat (degrees, frames) */
    gestureIn: 8, gestureOut: 10, beat: 6, beatFrames: 8,
    /** a talk gesture's beat lasts this long (s), starts this many frames before the words */
    gestureMin: 1.4, gestureMax: 3.2, lead: 4,
    /** listening: how far the eyes move (eye widths) and the head turns (degrees) toward the one talking */
    lookEyes: 0.14, lookHead: 3,
};

/** The gestures a talking character picks from (a rig's own poses with these names; the first ones are the calmest). */
export const TALK_GESTURES = ['small_open', 'explain', 'open_palm', 'count', 'hand_on_chest', 'shrug', 'lean_in'];

/** The weight shift at a frame (-1 .. 1): it holds on one leg 3-6 s, then moves over in about a second (seeded). */
export const weightShift = (frame: number, fps: number, seed: number): number => {
    const keys: Array<[number, number]> = [];
    let t = -Math.round(rand(`rig-shift-0-${seed}`) * 3 * fps), v = rand(`rig-shift-s-${seed}`) < 0.5 ? -1 : 1, k = 1;
    while (t <= frame) {
        keys.push([t, v]);
        t += Math.round((3 + 3 * rand(`rig-shift-${k}-${seed}`)) * fps);
        v = -v * (0.6 + 0.4 * rand(`rig-shift-a-${k}-${seed}`));
        k++;
    }
    const [at, to] = keys[keys.length - 1];
    const from = keys.length > 1 ? keys[keys.length - 2][1] : 0;
    return from + (to - from) * smooth01((frame - at) / (1.1 * fps));
};

export type TalkGesture = { pose: string; from: number; to: number; amount: number };
// by the rig AND the plan: one talk plan is shared by everyone in a scene, and each rig has its own gestures
// (23 Dec 2026: keyed by the plan alone, a rig got the gestures of the rig drawn before it, and drawing a pose it does
// not have threw "Cannot read properties of undefined (reading 'views')")
const talkGestureCache = new WeakMap<object, WeakMap<object, Map<string, TalkGesture[]>>>();

/** A talking character's gestures: every phrase cut into beats of 1.4-3.2 s, each a gesture of the rig's own (or a
 *  rest, now and then), never the same one twice in a row; led a few frames ahead of the words, overlapping the next. */
export const talkGestures = (rig: CutoutRig, view: string, plan: TalkPlan, fps: number, seed: number): TalkGesture[] => {
    const hit = talkGestureCache.get(rig)?.get(plan)?.get(`${fps}-${seed}-${view}`);
    if (hit) return hit;
    const pool = TALK_GESTURES.filter((g) => rig.poses && rig.poses[g] && (rig.poses[g].views[view] || Object.keys(rig.poses[g].views).length));
    const out: TalkGesture[] = [];
    let last = '';
    let n = 0;
    if (pool.length) for (const [a, b] of plan.phrases) {
        if (b >= 1e8) continue;
        let t = a;
        while (t < b - 0.6 * fps) {
            const len = Math.round((LIVELY.gestureMin + (LIVELY.gestureMax - LIVELY.gestureMin) * rand(`talk-g-len-${seed}-${n}`)) * fps);
            const end = Math.min(b, t + len);
            const r = rand(`talk-g-${seed}-${n}`);
            if (r >= 0.2 || n === 0) {
                const choices = pool.filter((g) => g !== last);
                // the calm gestures more often than the big ones
                const i = Math.min(choices.length - 1, Math.floor(choices.length * Math.pow(rand(`talk-g-pick-${seed}-${n}`), 1.6)));
                const pose = choices[i] || pool[0];
                out.push({ pose, from: t - LIVELY.lead, to: end + Math.round(0.25 * fps), amount: 0.6 + 0.35 * rand(`talk-g-amt-${seed}-${n}`) });
                last = pose;
            } else last = '';
            t = end;
            n++;
        }
    }
    let byPlan = talkGestureCache.get(rig);
    if (!byPlan) talkGestureCache.set(rig, (byPlan = new WeakMap()));
    let m = byPlan.get(plan);
    if (!m) byPlan.set(plan, (m = new Map()));
    m.set(`${fps}-${seed}-${view}`, out);
    return out;
};

// ---------------------------------------------------------------- the natural walk and run (batch 2)
//
// A rig character's walk and run are made here, when it is drawn, from its own bones: every rig (Mira, a built,
// uploaded or draft character, an animal) walks this way, the characters built before this too. The legs follow
// keyed curves like a 2D animator's keys (contact, down, passing, up; eased between them); the knee bends as the
// foot lands (down) and through the passing position, and the foot, one piece with the shin, lands on its heel and
// rolls off its toe. Where the body is comes from the feet, not from a speed: every frame the body moves exactly as
// far as the planted foot's contact (heel, then toe) moved back, and sits so that contact is on the floor, so a
// planted foot NEVER slides, at any speed, while starting or stopping. The stride is fitted so a walk ends exactly
// where it was planned (a whole number of steps, from a passing position to a passing position). The hips and chest
// counter-rotate a little, the arms swing opposite the legs a little later (follow-through; the elbows bend more on
// the forward swing, the hands trail), the head is steadier than the body and lags a touch. A walk starts with
// anticipation (the weight shifts back, the body tips in) and stops with a settle (the body tips on and back, the
// arms swing down); cycles vary a little (timing, swing, nod) so a long walk never looks copy-pasted. A run has a
// moment in the air between steps. Weight and energy (GaitStyle, per character: rig.motion, a cast member's
// motion, or guessed from its name and role) change timing, stride, knee bend, lean and swing.

/** 0-1 each; 0.5 = an ordinary adult. A heavy, slow grandmother: weight 0.85, energy 0.2; a bouncy teen: weight 0.3, energy 0.85. */
export type GaitStyle = { weight?: number; energy?: number };
/** A walk's or run's pose at one frame: the view, the bones' angles and how far the body is lowered (rig units, + = down). */
export type GaitPose = { view: string; angles: Record<string, number>; dy: number;
    /** Hub batch 5: the hips gathered under the body while walking (rigPose nudge), and bones drawn shorter (a front
     *  view's step toward the camera). */
    nudge?: Record<string, Pt>; grow?: Record<string, Pt> };
/** A foot at a frame: planted (its leg is in its stance) and where its heel and toe are (rig units, the walk's own x). */
export type GaitFoot = { leg: string; planted: boolean; heel: Pt; toe: Pt };
export type GaitTrackFrame = GaitPose & { x: number; feet: GaitFoot[]; locked: string | null };
/** A whole walk or run from standing to standing (or from off screen / to off screen), one entry per video frame. */
export type GaitTrack = {
    kind: Gait; frames: GaitTrackFrame[]; distance: number; legLength: number; ground: number;
    /** Body travel per cycle (rig units), frames per cycle, anticipation and settle frames, the stride gain the fit chose. */
    stride: number; cycle: number; antic: number; settle: number; gain: number; params: GaitParams;
};

type Keys = Array<[number, number]>;
/**
 * A person's leg through one cycle, from its heel contact (0): contact, down, passing, up, push off, swing. The thigh
 * is keyed, and so is the shin's turn in the world (0 = the foot flat: the foot is one piece with the shin) — the
 * foot lands on its heel (toe up), is flat through the middle of its stance, then peels off its toe; the knee is
 * whatever lies between them (it bends as the foot lands: the down; and most as the leg swings through).
 */
const LEG_KEYS: Record<Gait, { thigh: Keys; shin: Keys; duty: number }> = {
    // a short step (about 0.4 of the leg): the back thigh tops out near 11 degrees (the old walk's 13) and the heel
    // lifts early, so the foot leaves the floor before it trails far behind the hips
    walk: {
        thigh: [[0, -16], [0.12, -11], [0.28, 0], [0.42, 9], [0.52, 12], [0.58, 9], [0.64, 1], [0.72, -8], [0.8, -14], [0.88, -17], [0.94, -17]],
        shin: [[0, -11], [0.08, -2], [0.16, 0], [0.3, 1], [0.42, 7], [0.5, 14], [0.56, 22], [0.62, 40], [0.7, 54], [0.78, 44], [0.85, 22], [0.91, 0], [0.97, -8]],
        duty: 0.56,
    },
    // proportionally shorter run (about 0.8 of the leg a step, the walk's ratio to its old stride): the back thigh
    // near 14, a short roll onto the toe, an early push-off, a short flight
    run: {
        thigh: [[0, -15], [0.1, -6], [0.22, 5], [0.32, 11], [0.4, 13], [0.5, -1], [0.68, -21], [0.86, -23]],
        shin: [[0, -6], [0.08, 0], [0.18, 5], [0.28, 14], [0.36, 22], [0.44, 50], [0.56, 92], [0.68, 88], [0.8, 46], [0.9, 4]],
        duty: 0.4,
    },
};
/** Hub batch 5: a 3/4 walk gathers the hips this much toward the body's middle line (1 = both feet on one line). */
export const HIP_GATHER = 1;
/** 12 Dec 2026: of that, this share is a shift of the hip joints; the rest is a turn of each thigh (the hips keep their width). */
export const HIP_GATHER_SHIFT = 0.3;
/** Hub batch 5: the walk's body bob, top to bottom, as a share of the figure's height (low at contact, high at passing). */
export const WALK_BOB = 0.025;
/** Hub batch 5: the hips and the chest sway at most this many degrees either way while walking. */
export const SWAY_MAX = 1;
/** A person's legs: the right one lands at the half cycle, the left at the whole. */
const BIPED_LEGS = [{ upper: 'thigh_r', lower: 'shin_r', plant: 0.5 }, { upper: 'thigh_l', lower: 'shin_l', plant: 0 }];

/** The numbers of one gait (lengths in leg lengths, angles in degrees, times in seconds or 30 fps frames). */
export type GaitParams = {
    quad: boolean; frames: number; stride: number; knee: number; duty: number; flight: number;
    lean: number; leanOsc: number; pelvis: number; steady: number; nod: number;
    arm: number; armBias: number; elbow: [number, number]; hand: number; lag: number; antic: number; settle: number; vary: number;
};

const unit = (v: number | undefined) => 2 * (Math.max(0, Math.min(1, v ?? 0.5)) - 0.5);
/** A gait's numbers for a character's weight and energy. */
export const gaitParams = (kind: Gait, style: GaitStyle = {}, quad = false): GaitParams => {
    const e = unit(style.energy), w = unit(style.weight), heavy = Math.max(0, w);
    const common = { lean: 0, leanOsc: 0, pelvis: 0, steady: 0.85, nod: 0, arm: 0, armBias: 0, elbow: [0, 0] as [number, number], hand: 0, lag: 0.08 };
    if (quad) {
        return kind === 'run'
            ? { ...common, quad, frames: 22 * (1 + 0.15 * w) * (1 - 0.1 * e), stride: 1 + 0.12 * e - 0.1 * w, knee: 1, duty: 0.4, flight: 0.03, leanOsc: 1.6, nod: 1.2, antic: 0.15, settle: 0.4, vary: 0.06 }
            : { ...common, quad, frames: 36 * (1 + 0.2 * w) * (1 - 0.1 * e), stride: 1 + 0.1 * e - 0.1 * w, knee: 1, duty: 0.65, flight: 0, leanOsc: 0.8, nod: 0.8, antic: 0.15, settle: 0.45, vary: 0.06 };
    }
    // hub batch 5: a person's two steps are identical (no random timing or swing: an uneven step reads as a limp), the
    // hips and the chest stay level (each sways at most SWAY_MAX degrees either way, once per step)
    return kind === 'run'
        // 4 Dec 2026: a run reads as a run: the body well forward (it was 9 degrees: upright on screen), the arms pumping
        // further with the elbows at a right angle and the fists closed (RUN_FISTS), a longer moment in the air
        ? { ...common, quad, frames: 20 * (1 + 0.15 * w) * (1 - 0.1 * e), stride: 1 + 0.12 * e - 0.15 * w, knee: 1 + 0.1 * e, duty: LEG_KEYS.run.duty,
            flight: 0.06 + 0.03 * e - 0.025 * heavy, lean: 15 + 3 * e + 2 * heavy, leanOsc: 1, pelvis: 0.9, steady: 0.9, nod: 1.4,
            arm: 46 * (1 + 0.25 * e - 0.2 * heavy), armBias: 6, elbow: [88, 14], hand: 4, lag: 0.05, antic: 0.2, settle: 0.55, vary: 0 }
        // 4 Dec 2026: a walk a little more alive: leaning into it, the arms swinging further with soft elbows, a clearer nod
        : { ...common, quad, frames: 32 * (1 + 0.2 * w) * (1 - 0.12 * e), stride: 1 + 0.05 * e - 0.12 * w, knee: 1 + 0.25 * e + 0.15 * heavy,
            duty: LEG_KEYS.walk.duty, flight: 0, lean: 4 + 1.5 * e + 4 * heavy, leanOsc: 0.8 + 0.2 * e, pelvis: 0.8, steady: 0.85, nod: 1.1 + 0.5 * e,
            arm: 21 * (1 + 0.45 * e - 0.35 * heavy), armBias: 2, elbow: [14, 18 + 6 * e], hand: 8, lag: 0.08, antic: 0.2 + 0.06 * heavy,
            settle: 0.45 + 0.12 * heavy, vary: 0 };
};

/** Guess a character's weight and energy from its name, role and look (a person can always set rig.motion or a cast member's motion). */
export const gaitStyleFromText = (text: string): GaitStyle => {
    const t = ` ${(text || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ')} `;
    const has = (words: string[]) => words.some((x) => t.includes(` ${x} `));
    if (has(['nonna', 'grandma', 'grandmother', 'granny', 'grandpa', 'grandfather', 'elderly', 'old', 'senior', 'aged', 'retired', 'nana', 'abuela', 'abuelo', 'oma', 'opa'])) return { weight: 0.85, energy: 0.2 };
    if (has(['kid', 'child', 'boy', 'girl', 'teen', 'teenager', 'young', 'energetic', 'bouncy', 'delivery', 'courier', 'runner', 'athlete', 'student'])) return { weight: 0.3, energy: 0.85 };
    if (has(['heavy', 'big', 'burly', 'large', 'stocky', 'bulky', 'giant'])) return { weight: 0.8, energy: 0.4 };
    if (has(['tired', 'sleepy', 'sad', 'weary', 'exhausted'])) return { weight: 0.6, energy: 0.25 };
    return {};
};

export const gaitStyleOf = (rig: CutoutRig, given?: GaitStyle | null): GaitStyle => ({ ...(rig.motion || {}), ...(given || {}) });

/** `level` (hub batch 5): how far this foot's sole sits above the lowest foot's at rest (rig units): a 3/4 drawing puts
 *  one foot a hair higher, and on one shared floor that foot would land late — an uneven step. */
type FootDef = { upper: string; lower: string; plant: number; contacts: Pt[]; level?: number };
type GaitSetup = { quad: boolean; feet: FootDef[]; ground: number; L: number; stored: RigGaitDef | undefined;
    /** Hub batch 5: each hip's nudge (its parent's frame) that puts both legs under the body's middle line, so a 3/4 walk's
     *  feet land on one line and every step is the same length on screen; the figure's height (rig units). */
    gather: Record<string, Pt>; height: number;
    /** 12 Dec 2026: the rest of each foot's way to the middle line, by turning its thigh (degrees at full stride) */
    tilt: Record<string, number> };
const SETUPS = new WeakMap<CutoutRig, Map<string, GaitSetup | null>>();

/** The legs a natural gait moves in a view (a person's two, or an animal's four, each foot with ground contacts). */
const gaitSetup = (rig: CutoutRig, view: string, kind: Gait): GaitSetup | null => {
    let byRig = SETUPS.get(rig);
    if (!byRig) { byRig = new Map(); SETUPS.set(rig, byRig); }
    const key = `${view}|${kind}`;
    if (byRig.has(key)) return byRig.get(key) || null;
    const v = rig.views[view];
    let out: GaitSetup | null = null;
    if (v) {
        const bones = Object.fromEntries(v.bones.map((b) => [b.id, b]));
        const contactsOf = (lower: string) => {
            const pd = bones[lower] ? rig.pieces[rigPieceOf(rig, bones[lower], {})] : undefined;
            return pd && pd.contacts && pd.contacts.length ? pd.contacts : null;
        };
        const stored = rig.gaits ? (rig.gaits[kind] || Object.values(rig.gaits).find((g) => g.view === view)) : undefined;
        const rest = rigPose(rig, view, {});
        let feet: FootDef[] | null = null;
        let quad = false;
        if (BIPED_LEGS.every((l) => bones[l.upper] && bones[l.lower] && bones[l.lower].parent === l.upper && contactsOf(l.lower))) {
            feet = BIPED_LEGS.map((l) => ({ ...l, contacts: contactsOf(l.lower) as Pt[] }));
        } else if (stored) {
            // an animal (or any rig with feet): its own stored leg curves, its feet the pieces with ground contacts
            const fs = v.bones.filter((b) => b.parent && contactsOf(b.id) && stored.bones[b.id] && stored.bones[b.parent]);
            if (fs.length >= 2) { feet = fs.map((b) => ({ upper: b.parent as string, lower: b.id, plant: 0, contacts: contactsOf(b.id) as Pt[] })); quad = fs.length > 2; }
        }
        if (feet) {
            let ground = -Infinity, L = 0;
            const soleOf = (f: FootDef) => Math.max(...f.contacts.map((cp) => applyAffine(rest[f.lower].image, cp[0], cp[1])[1]));
            for (const f of feet) {
                for (const cp of f.contacts) ground = Math.max(ground, applyAffine(rest[f.lower].image, cp[0], cp[1])[1]);
                const hip = rest[f.upper].frame;
                L += Math.max(...f.contacts.map((cp) => { const q = applyAffine(rest[f.lower].image, cp[0], cp[1]); return Math.hypot(q[0] - hip[4], q[1] - hip[5]); }));
            }
            // the hips gathered under the middle (a person seen 3/4 has its hips side by side: each foot would land on its
            // own line, one step long and the next short — a limp)
            const gather: Record<string, Pt> = {};
            const tilt: Record<string, number> = {};
            if (!quad && feet.length === 2 && v.faces === 'side') {
                // by the heels (a step lands heel first), so legs drawn a little differently still land on one line
                const footX = (f: FootDef) => applyAffine(rest[f.lower].image, f.contacts[0][0], f.contacts[0][1])[0];
                const mx = (footX(feet[0]) + footX(feet[1])) / 2;
                for (const f of feet) {
                    const bd = bones[f.upper];
                    const par = bd.parent ? rest[bd.parent].frame : null;
                    const dxAll = (mx - footX(f)) * HIP_GATHER;
                    // 12 Dec 2026 (Vince): moving the hip joints themselves together narrowed the hips to one thigh's width
                    // under a wide shirt (a pinched waist): only HIP_GATHER_SHIFT of the way is a shift, the rest a turn of
                    // the thigh (the hips stay as wide as they are, the legs meet at the feet, as a person's do)
                    const dx = dxAll * HIP_GATHER_SHIFT;
                    const hipF = rest[f.upper].frame, kneeF = rest[f.lower].frame;
                    const thighLen = Math.hypot(kneeF[4] - hipF[4], kneeF[5] - hipF[5]);
                    if (thighLen > 1) {
                        const s0 = Math.max(-0.5, Math.min(0.5, (dxAll - dx) / thighLen));
                        tilt[f.upper] = (-Math.asin(s0) * 180) / Math.PI;
                    }
                    if (!par) { gather[f.upper] = [dx, 0]; continue; }
                    // world (dx, 0) in the parent's frame: the inverse of its turn and scale
                    const det = par[0] * par[3] - par[2] * par[1];
                    gather[f.upper] = [(par[3] * dx) / det, (-par[1] * dx) / det];
                }
            }
            let top = Infinity;
            for (const b of v.bones) { const pd = rest[b.id] && rig.pieces[rest[b.id].piece]; if (pd) top = Math.min(top, pieceBox(rig, rest[b.id])[1]); }
            if (!quad) {
                for (const f of feet) f.level = ground - soleOf(f);
                // the walk stands on one sole for both feet (heel to toe, their average): a 3/4 drawing makes the far
                // foot a little longer, and its toe would push off later every other step
                if (feet.length === 2 && feet.every((f) => f.contacts.length >= 2)) {
                    const w = (f: FootDef, cp: Pt) => applyAffine(rest[f.lower].image, cp[0], cp[1]);
                    const vec = feet.map((f) => { const h = w(f, f.contacts[0]), t = w(f, f.contacts[f.contacts.length - 1]); return [t[0] - h[0], t[1] - h[1]] as Pt; });
                    const avg: Pt = [(vec[0][0] + vec[1][0]) / 2, (vec[0][1] + vec[1][1]) / 2];
                    feet.forEach((f) => {
                        const im = rest[f.lower].image, det = im[0] * im[3] - im[2] * im[1];
                        const h = w(f, f.contacts[0]);
                        const tw: Pt = [h[0] + avg[0], h[1] + avg[1]];
                        const dx = tw[0] - im[4], dy = tw[1] - im[5];
                        const toe: Pt = [(im[3] * dx - im[2] * dy) / det, (-im[1] * dx + im[0] * dy) / det];
                        f.contacts = [...f.contacts.slice(0, -1), toe];
                    });
                    for (const f of feet) f.level = ground - soleOf(f);
                }
            }
            out = { quad, feet, ground, L: L / feet.length, stored, gather, tilt, height: Number.isFinite(top) ? ground - top : 2.2 * L / feet.length };
        }
    }
    byRig.set(key, out);
    return out;
};

/** Hub batch 5: a figure's height in a view (rig units): its ground to the top of its highest piece. */
export const figureHeightOf = (rig: CutoutRig, view: string): number => {
    const set = gaitSetup(rig, view, 'walk');
    return set ? set.height : 0;
};

/** Can this rig walk and run the natural way (in the view its stored gait uses)? */
export const hasNaturalGait = (rig: CutoutRig, view: string): boolean => !!gaitSetup(rig, view, 'walk');

/** A smooth per-cycle variation: 1 ± amt, a new value each cycle, eased between them. */
const vary = (key: string, u: number, amt: number) => {
    const i = Math.floor(u), t = smooth01(u - i);
    const a = rand(`${key}-${i}`), b = rand(`${key}-${i + 1}`);
    return 1 + amt * 2 * (a + (b - a) * t - 0.5);
};
const clampN = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));

type GaitCtx = { rig: CutoutRig; view: string; kind: Gait; p: GaitParams; set: GaitSetup; seed: number };
type BodyOpts = { W: number; Warm: number; elbowEnv: number; anticipation?: number; settle?: number };

/** The legs' angles at phase `ph` (0 = the left foot lands, 0.5 = the right), `amp` 0-1 (into and out of the stride). */
const legAngles = (c: GaitCtx, ph: number, amp: number, gain: number, add: (b: string, v: number) => void) => {
    const { set, p } = c;
    if (!set.quad && set.feet.length === 2 && set.feet[0].upper === 'thigh_r') {
        const K = LEG_KEYS[c.kind];
        for (const f of set.feet) {
            const psi = ph - f.plant;
            // the stride gain bends the whole leg's motion (thigh and the foot's roll), so the travel follows it
            const thigh = gain * p.stride * curveAt(K.thigh, psi);
            const shin = gain * curveAt(K.shin, psi);
            add(f.upper, amp * thigh);
            // the knee: the shin's turn less the thigh's, more bend for a bouncier character (never past straight)
            const knee = shin - thigh;
            add(f.lower, amp * Math.max(-2, knee * (knee > 0 ? p.knee : 1)));
        }
        return;
    }
    // an animal: its stored curves (stride gain on the upper legs); the stored cycle's 0 is our 0.5
    const g = set.stored as RigGaitDef;
    for (const f of set.feet) for (const b of [f.upper, f.lower]) {
        const e = g.bones[b];
        if (!e) continue;
        add(b, amp * (b === f.upper ? gain * p.stride : 1) * (e.length > 2 ? (e[2] as number) : 1) * curveAt(g.curves[e[0]], ph - 0.5 + e[1]));
    }
};

/** Everything above the legs at phase `ph`: hips and chest, head, arms (a person); back, head, tail, ears (an animal). */
const bodyAngles = (c: GaitCtx, ph: number, o: BodyOpts, add: (b: string, v: number) => void) => {
    const { p } = c;
    const TAU = Math.PI * 2;
    const { W, Warm } = o;
    const sd = c.seed;
    const va = vary(`gait-arm-${sd}`, ph, p.vary * 1.3), vh = vary(`gait-head-${sd}`, ph, p.vary * 2);
    const st = o.settle, a = o.anticipation;
    if (!p.quad) {
        // hub batch 5: once per STEP (the same for both steps), never once per stride: a hip that tips one way on the
        // left step and the other way on the right reads as a limp in a 3/4 view
        const pelvis = Math.min(SWAY_MAX, p.pelvis) * Math.sin(TAU * (2 * ph - 0.1));
        const tOsc = Math.min(SWAY_MAX, p.leanOsc) * Math.cos(TAU * (2 * ph - 0.15));
        add('pelvis', W * pelvis);
        add('torso', W * (p.lean + tOsc));
        // the head keeps level: it turns against the chest, a moment later (lag), and nods with the steps
        const lagU = ph - 0.04;
        const bodyTurn = W * Math.min(SWAY_MAX, p.leanOsc) * Math.cos(TAU * (2 * lagU - 0.15));
        add('head', -p.steady * bodyTurn - 0.55 * W * p.lean + W * p.nod * vh * Math.cos(TAU * (2 * ph - 0.3)));
        // arms: opposite the legs, later (follow-through); elbows bend more forward, a little back; hands trail
        for (const [side, landsAt] of [['r', 0.5], ['l', 0]] as Array<[string, number]>) {
            const q = ph - landsAt - p.lag;
            const amp = (st !== undefined ? 0.35 * (1 - smooth01(st)) : Warm) * p.arm * va;
            add(`upper_arm_${side}`, amp * Math.cos(TAU * q) + W * p.armBias);
            const bend = p.elbow[0] + p.elbow[1] * 0.5 * (1 - Math.cos(TAU * (q - p.lag)));
            add(`forearm_${side}`, -o.elbowEnv * bend);
            add(`hand_${side}`, (amp / Math.max(1e-6, p.arm)) * p.hand * Math.sin(TAU * (q - 2 * p.lag)));
        }
    } else {
        // an animal: the back pitches a little with the steps, the head stays level, the tail and ears follow through
        add('torso', W * p.leanOsc * Math.sin(TAU * (2 * ph - 0.1)));
        add('head', -p.steady * W * p.leanOsc * Math.sin(TAU * (2 * (ph - 0.03) - 0.1)) + W * p.nod * vh * Math.cos(TAU * (2 * ph - 0.3)));
        for (const [i, b] of ['tail_1', 'tail_2', 'tail_3'].entries()) add(b, (st !== undefined ? 1 - smooth01(st) : Warm) * (4 + 2.5 * i) * va * Math.sin(TAU * (ph - 0.12 * (i + 1))));
        for (const b of ['ear_r', 'ear_l', 'ear_near', 'ear_far']) add(b, W * 2.2 * Math.cos(TAU * (2 * ph - 0.45)));
    }
    // bones the stored gait moves that ours does not (a skirt, a coat's panels): their own curves, in step
    const g = c.set.stored;
    if (g && !p.quad) {
        const own = new Set(['pelvis', 'torso', 'head', ...c.set.feet.flatMap((f) => [f.upper, f.lower]), ...['r', 'l'].flatMap((s) => [`upper_arm_${s}`, `forearm_${s}`, `hand_${s}`])]);
        const env = st !== undefined ? 0.35 * (1 - smooth01(st)) : Warm;
        for (const [b, e] of Object.entries(g.bones)) if (!own.has(b) && g.curves[e[0]]) add(b, env * (e.length > 2 ? (e[2] as number) : 1) * curveAt(g.curves[e[0]], ph - 0.5 + e[1]));
    }
    // anticipation: the weight shifts back, then the body tips into the first step; settle: it tips on and back
    if (a !== undefined) {
        const back = Math.sin(Math.PI * Math.min(1, a * 1.4)) * (1 - a);
        if (p.quad) add('head', -3 * back); else add('torso', -3.2 * back);
        if (!p.quad) {
            add('head', 1.6 * Math.sin(Math.PI * clampN(a - 0.15, 0, 1)));
            for (const s of ['r', 'l']) { add(`upper_arm_${s}`, 4 * back); add(`forearm_${s}`, -5 * Math.sin(Math.PI * a)); }
        }
    }
    if (st !== undefined) {
        const tip = (p.quad ? 1.2 : 2.2 + 0.25 * p.lean) * Math.sin(Math.PI * Math.min(1, st * 1.6)) * Math.exp(-2.2 * st);
        add(p.quad ? 'head' : 'torso', tip);
        if (!p.quad) add('head', -0.7 * (2.2 + 0.25 * p.lean) * Math.sin(Math.PI * Math.min(1, Math.max(0, st - 0.08) * 1.6)) * Math.exp(-2.2 * st));
    }
};

/** Is a foot planted at this phase (a person: by its stance; an animal: the lowest feet decide, so always a candidate)? */
const inStance = (c: GaitCtx, f: FootDef, ph: number, amp: number) => {
    if (amp <= 0) return true;
    if (c.set.quad || c.set.feet.length !== 2 || c.set.feet[0].upper !== 'thigh_r') {
        // an animal's paw is down while its leg sweeps back (its upper bone's curve rising)
        const g = c.set.stored as RigGaitDef;
        const e = g.bones[f.upper];
        if (!e) return true;
        const k = g.curves[e[0]];
        const at = (x: number) => curveAt(k, x - 0.5 + e[1]);
        return at(ph + 0.01) - at(ph - 0.01) > 0;
    }
    // (rounded: on the exact toe-off frame both legs must agree, or every other step gets a frame more of push)
    const psi = Math.round(((((ph - f.plant) % 1) + 1) % 1) * 1e9) / 1e9 % 1;
    return psi < c.p.duty;
};

type Posed = { angles: Record<string, number>; contacts: Pt[][]; stance: boolean[]; nudge?: Record<string, Pt>; grow?: Record<string, Pt> };
/** The hips' gather at a stride's amplitude (0 standing, 1 in the stride). */
const nudgeOf = (c: GaitCtx, amp: number): Record<string, Pt> | undefined => {
    const g = c.set.gather;
    const ks = Object.keys(g);
    if (!ks.length || amp <= 0) return undefined;
    return Object.fromEntries(ks.map((k) => [k, [g[k][0] * amp, g[k][1] * amp] as Pt]));
};
const poseAt = (c: GaitCtx, ph: number, amp: number, gain: number, o: BodyOpts): Posed => {
    const angles: Record<string, number> = {};
    const add = (b: string, v: number) => { angles[b] = (angles[b] || 0) + v; };
    legAngles(c, ph, amp, gain, add);
    bodyAngles(c, ph, o, add);
    for (const f of c.set.feet) {
        const t = c.set.tilt ? c.set.tilt[f.upper] : 0;
        if (t && amp > 0) { add(f.upper, t * amp); add(f.lower, -t * amp); }    // the shin turned back: the shoe stays level
    }
    const nudge = nudgeOf(c, amp);
    const placed = rigPose(c.rig, c.view, { angles, nudge });
    const contacts = c.set.feet.map((f) => f.contacts.map((cp) => { const q = applyAffine(placed[f.lower].image, cp[0], cp[1]); return [q[0], q[1] + (f.level || 0)] as Pt; }));
    return { angles, contacts, stance: c.set.feet.map((f) => inStance(c, f, ph, amp)), nudge };
};

/** The lowest contact of the planted feet: [foot, contact] (null in the air). */
const lowest = (c: GaitCtx, q: Posed): [number, number] | null => {
    let best: [number, number] | null = null;
    q.contacts.forEach((cs, i) => {
        if (!q.stance[i]) return;
        cs.forEach((pt, k) => { if (!best || pt[1] > q.contacts[best[0]][best[1]][1]) best = [i, k]; });
    });
    return best;
};

/** Where a leg's contacts are after turning its hip by dU and its knee by dL (rig units, body coordinates). */
const turnLeg = (placed: Record<string, PlacedBone>, f: FootDef, dU: number, dL: number): Pt[] => {
    const u = placed[f.upper].frame, lo = placed[f.lower].frame, img = placed[f.lower].image;
    const R = Math.PI / 180;
    const rot = (o: Pt, q: Pt, a: number): Pt => { const c0 = Math.cos(a * R), s0 = Math.sin(a * R), x = q[0] - o[0], y = q[1] - o[1]; return [o[0] + x * c0 - y * s0, o[1] + x * s0 + y * c0]; };
    const knee = rot([u[4], u[5]], [lo[4], lo[5]], dU);
    return f.contacts.map((cp) => { const q = rot(knee, rot([u[4], u[5]], applyAffine(img, cp[0], cp[1]), dU), dL); return [q[0], q[1] + (f.level || 0)] as Pt; });
};

/** Hub batch 5: a planted leg's THIGH may squash this much along its length (1 = as drawn) to meet the floor (the shin
 *  carries the foot: it keeps its exact shape, so the heel and the toe never move against each other).
 *  Hub batch 6: never stretched (it was up to 1.12: legs longer than at rest under a thin waist); a foot that cannot
 *  reach the floor lowers the body instead. */
export const LEG_GIVE: [number, number] = [0.78, 1];
type SimPose = Posed & { ph: number; u: number; amp: number };
type Sim = { poses: SimPose[]; xs: number[]; dys: number[]; locks: Array<[number, number] | null>; Fg: number };
/** A walk's frames with an eased bob and its planted legs fitted to the floor (see naturalGaitTrack). */
const easeWalk = (c: GaitCtx, sim: Sim, per: number): Sim => {
    const { set } = c;
    const F = sim.Fg;
    const raw = sim.dys.map((d) => (Number.isFinite(d) ? d : 0));
    // the body's level follows the walk slowly (a Gaussian over about a step); the bob rides on it: a cosine twice a cycle,
    // lowest just after each heel lands (the left at phase 0, the right at 0.5), highest at passing — WALK_BOB of the height
    const sig = Math.max(1, per * 0.25), R0 = Math.ceil(3 * sig);
    const base = raw.map((_, f) => {
        let a = 0, w = 0;
        for (let k = -R0; k <= R0; k++) { const j = Math.min(F, Math.max(0, f + k)); const g = Math.exp(-(k * k) / (2 * sig * sig)); a += g * raw[j]; w += g; }
        return a / w;
    });
    // (as the walk eases in and out of its stride, the height eases back to the legs' own: standing is untouched)
    const target = base.map((d, f) => {
        const a = sim.poses[f].amp;
        // hub batch 6: the bob hangs BELOW standing height (passing = standing, contact = a bob lower): its top half used
        // to lift the body above standing, which only a stretched leg could reach
        return raw[f] + (d - raw[f]) * a + 0.5 * WALK_BOB * set.height * a * (1 + Math.cos(4 * Math.PI * (sim.poses[f].ph - BOB_LOW)));
    });
    // each leg's lowest contact (body frame) with its thigh and shin scaled by k
    const legPts = (q: SimPose, i: number, k: number): Pt[] => {
        const f = set.feet[i];
        const pl = rigPose(c.rig, c.view, { angles: q.angles, nudge: q.nudge, grow: { [f.upper]: [1, k] } });
        return f.contacts.map((cp) => { const p0 = applyAffine(pl[f.lower].image, cp[0], cp[1]); return [p0[0], p0[1] + (f.level || 0)] as Pt; });
    };
    const lowY = (pts: Pt[]) => Math.max(...pts.map((p0) => p0[1]));
    const kFor = (q: SimPose, i: number, floorY: number) => {
        const g = (k: number) => lowY(legPts(q, i, k)) - floorY;
        let k0 = 1, k1 = 0.97, g0 = g(k0), g1 = g(k1);
        for (let it = 0; it < 8 && Math.abs(g1) > 0.01; it++) {
            const k2 = Math.abs(g1 - g0) < 1e-9 ? k1 : k1 - (g1 * (k1 - k0)) / (g1 - g0);
            k0 = k1; g0 = g1; k1 = Math.min(1.4, Math.max(0.4, k2)); g1 = g(k1);
        }
        return k1;
    };
    const out: SimPose[] = [], dys: number[] = [];
    for (let f = 0; f <= F; f++) {
        const q0 = sim.poses[f];
        let dy = target[f];
        const ks = set.feet.map(() => 1);
        // the planted legs meet the floor (within LEG_GIVE); the body goes lower when a planted foot cannot reach, higher
        // when one cannot squash that far; a swinging foot only lifts when it would scrape
        // the foot carrying the weight meets the floor exactly; any other foot only squashes when it would go into it
        const wf = weightFoot(c, q0);
        for (let pass = 0; pass < 3; pass++) {
            set.feet.forEach((_, i) => {
                const floorY = set.ground - dy;
                const free = lowY(legPts(q0, i, 1));
                if (i !== wf || !q0.stance[i]) {
                    // (a hair above the floor: the trailing toe leaves as the other heel takes the weight, never sliding on it)
                    ks[i] = free > floorY - TOE_CLEAR ? Math.max(0.6, Math.min(1, kFor(q0, i, floorY - TOE_CLEAR))) : 1;
                    return;
                }
                const k = kFor(q0, i, floorY);
                ks[i] = Math.min(LEG_GIVE[1], Math.max(LEG_GIVE[0], k));
                if (Math.abs(k - ks[i]) > 1e-6) dy = set.ground - lowY(legPts(q0, i, ks[i]));
            });
        }
        // never a foot in the floor
        const contacts = set.feet.map((_, i) => legPts(q0, i, ks[i]));
        dy = Math.min(dy, ...contacts.map((pts) => set.ground - lowY(pts)));
        const grow = { ...(q0.grow || {}) };
        set.feet.forEach((ft, i) => { if (Math.abs(ks[i] - 1) > 1e-6) grow[ft.upper] = [1, ks[i]]; });
        out.push({ ...q0, contacts, grow: Object.keys(grow).length ? grow : undefined });
        dys.push(dy);
    }
    // the body moves exactly as far as the foot it stands on moved back: the foot it stood on while that one stays down
    const onFloor = (f: number, i: number) => out[f].stance[i] && lowY(out[f].contacts[i]) >= set.ground - dys[f] - 0.3;
    const lowest0 = (f: number): [number, number] | null => {
        let best: [number, number] | null = null;
        out[f].contacts.forEach((cs, i) => { if (!onFloor(f, i)) return; cs.forEach((p0, k) => { if (!best || p0[1] > out[f].contacts[best[0]][best[1]][1]) best = [i, k]; }); });
        return best;
    };
    const locks: Array<[number, number] | null> = [lowest0(0)];
    const xs = [0];
    let speed = 0;
    for (let f = 1; f <= F; f++) {
        const prev = locks[f - 1];
        const wf = weightFoot(c, out[f]);
        const keep = onFloor(f, wf) ? wf : prev && onFloor(f, prev[0]) && onFloor(f - 1, prev[0]) ? prev[0] : null;
        const cs = keep !== null ? out[f].contacts[keep] : null;
        const lk: [number, number] | null = keep !== null && cs ? [keep, cs.reduce((bi, p0, k) => (p0[1] > cs[bi][1] ? k : bi), 0)] : lowest0(f);
        locks.push(lk);
        let adv: number;
        if (lk && onFloor(f - 1, lk[0])) {
            // the same contact point in both frames (a heel that rolls onto its toe: the toe it rolls onto)
            const k = lk[1];
            adv = out[f - 1].contacts[lk[0]][k][0] - out[f].contacts[lk[0]][k][0];
            speed = adv;
        } else adv = speed;
        xs.push(xs[f - 1] + adv);
    }
    return { poses: out, xs, dys, locks, Fg: F };
};
/** The foot carrying the weight: the one whose heel landed last (once it has landed), else the other planted one. */
const weightFoot = (c: GaitCtx, q: SimPose): number => {
    // the landing foot takes the weight the moment its stance begins (its heel is put on the floor then)
    const ages = c.set.feet.map((f, i) => (q.stance[i] ? ((((q.ph - f.plant) % 1) + 1) % 1) : Infinity));
    return ages[0] <= ages[1] ? 0 : 1;
};
/** Hub batch 5: the walk's bob is lowest this far (in cycles) after each heel lands. */
const BOB_LOW = 0.03;
/** A foot that is not carrying the weight is kept this far (rig units) above the floor rather than pushed into it. */
const TOE_CLEAR = 0.6;

const TRACKS = new WeakMap<CutoutRig, Map<string, GaitTrack>>();

/**
 * A whole walk or run over `distance` rig units, one entry per video frame: from standing to standing, or `enter`
 * (already walking, from off screen) / `exit` (walking off). null when the rig has no feet to walk on (then its
 * stored cycle plays).
 */
export const naturalGaitTrack = (rig: CutoutRig, view: string, kind: Gait, opts: {
    distance: number; fps?: number; style?: GaitStyle | null; enter?: boolean; exit?: boolean;
}): GaitTrack | null => {
    const fps = opts.fps || 30;
    const style = gaitStyleOf(rig, opts.style);
    const D = Math.max(0, opts.distance);
    const key = `${view}|${kind}|${D.toFixed(3)}|${fps}|${style.weight ?? ''}|${style.energy ?? ''}|${!!opts.enter}|${!!opts.exit}`;
    let byRig = TRACKS.get(rig);
    if (!byRig) { byRig = new Map(); TRACKS.set(rig, byRig); }
    const hit = byRig.get(key);
    if (hit) return hit;
    const set = gaitSetup(rig, view, kind);
    if (!set) return null;
    // the variation is keyed by the walk, never by a figure's seed: every copy of a plan moves the figure the same way
    const c: GaitCtx = { rig, view, kind, p: gaitParams(kind, style, set.quad), set, seed: 7 };
    const p = c.p;
    const per = (p.frames * fps) / 30;
    const PH0 = 0.3;                        // a passing position: the left foot under the body, the right one in the air
    const enter = !!opts.enter, exit = !!opts.exit;

    // one walk of N cycles at stride gain `gain`: the poses frame by frame, then the body moved by its planted foot
    const simulate = (N: number, gain: number, gAll = 1) => {
        const Q = Math.max(1, Math.round(N * 4));
        const qd = Array.from({ length: Q }, (_, j) => (per / 4) * (1 + p.vary * 0.9 * (rand(`gait-time-${kind}-${j}`) - 0.5)));
        const sum = qd.reduce((a, b) => a + b, 0);
        const Fg = Math.max(2, Math.round(sum));
        const cum = [0];
        for (const d of qd) cum.push(cum[cum.length - 1] + (d * Fg) / sum);
        const uOf = (f: number) => {
            let j = 0;
            while (j < Q - 1 && cum[j + 1] <= f) j++;
            return Math.min(N, ((j + (f - cum[j]) / (cum[j + 1] - cum[j])) / Q) * N);
        };
        const poses: Array<Posed & { ph: number; u: number; amp: number }> = [];
        for (let f = 0; f <= Fg; f++) {
            const u = uOf(f);
            const rampIn = enter ? 1 : smooth01(u / 0.5), rampOut = exit ? 1 : smooth01((N - u) / 0.5);
            const amp = Math.min(rampIn, rampOut);
            // the distance is fitted in the first and last strides only: the steady middle keeps its own stride
            const win = enter || exit ? 1.5 : 0.75;
            const wIn = enter ? 0 : clampN(1 - u / win, 0, 1), wOut = exit ? 0 : clampN(1 - (N - u) / win, 0, 1);
            const w = enter && exit ? 1 : Math.max(wIn, wOut);
            const gEff = gAll * (1 + (gain - 1) * w);
            const o: BodyOpts = { W: amp, Warm: Math.min(rampIn, 0.35 + 0.65 * rampOut), elbowEnv: Math.min(rampIn, 0.5 + 0.5 * rampOut) };
            poses.push({ ...poseAt(c, PH0 + u, amp, gEff, o), ph: PH0 + u, u, amp });
        }
        // x: the body moves as far as the planted contact moved back; dy: that contact on the floor; in the air the
        // body keeps its speed and flies an arc between the last push and the next landing
        const xs = [0], dys: number[] = [], locks: Array<[number, number] | null> = [];
        for (let f = 0; f <= Fg; f++) {
            const lw = lowest(c, poses[f]);
            locks.push(lw);
            dys.push(lw ? set.ground - poses[f].contacts[lw[0]][lw[1]][1] : NaN);
        }
        let speed = 0, since = 0;
        for (let f = 1; f <= Fg; f++) {
            const lk = locks[f - 1] && poses[f].stance[locks[f - 1]![0]] ? locks[f - 1] : locks[f];
            let adv: number;
            if (lk && poses[f - 1].stance[lk[0]]) {
                adv = poses[f - 1].contacts[lk[0]][lk[1]][0] - poses[f].contacts[lk[0]][lk[1]][0];
                // hub batch 5: in the air the body keeps the speed of its last stance (its average), not of one frame
                speed = f - 1 > since ? (xs[f - 1] + adv - xs[since]) / (f - since) : adv;
            } else { adv = speed; since = f; }
            xs.push(xs[f - 1] + adv);          // as it stops the body may rock back a hair: the foot never slides
        }
        // the flights: between the last frame on the ground and the next, an arc
        for (let f = 0; f <= Fg; f++) {
            if (!Number.isNaN(dys[f])) continue;
            let a0 = f - 1; while (a0 >= 0 && Number.isNaN(dys[a0])) a0--;
            let b0 = f + 1; while (b0 <= Fg && Number.isNaN(dys[b0])) b0++;
            const ya = a0 >= 0 ? dys[a0] : 0, yb = b0 <= Fg ? dys[b0] : ya;
            const t = (f - a0) / Math.max(1, b0 - a0);
            dys[f] = ya + (yb - ya) * t - 4 * p.flight * set.L * t * (1 - t);
        }
        // a swinging foot that would scrape the floor lifts just enough: its hip and knee turn the way that raises its
        // lowest point fastest (a smooth correction, found by bisection along that way)
        for (let f = 0; f <= Fg; f++) {
            const q = poses[f];
            const floorY = set.ground - dys[f];
            let placed: Record<string, PlacedBone> | null = null;
            set.feet.forEach((ft, i) => {
                if (q.stance[i]) return;
                placed = placed || rigPose(c.rig, c.view, { angles: q.angles, nudge: q.nudge, grow: q.grow });
                const pl = placed as Record<string, PlacedBone>;
                const low = (a: number, b: number) => Math.max(...turnLeg(pl, ft, a, b).map((pt) => pt[1]));
                if (low(0, 0) - floorY <= 0.05) return;
                // the way that raises it fastest (of a soft maximum of its contacts, so the way changes smoothly)
                const soft = (a: number, b: number) => { const ys = turnLeg(pl, ft, a, b).map((pt) => pt[1]); const m = Math.max(...ys); return m + 3 * Math.log(ys.reduce((z, y) => z + Math.exp((y - m) / 3), 0)); };
                const e = 0.5;
                let gx = (soft(e, 0) - soft(-e, 0)) / (2 * e), gy = (soft(0, e) - soft(0, -e)) / (2 * e);
                // the thigh may come forward to lift the foot, never swing back (the back leg stays near the body): the way
                // that raises it fastest without that, else the knee and the thigh forward together, else the thigh
                // forward alone — the least lift that clears the floor
                const kneeWay = gy === 0 ? -1 : Math.sign(gy);
                const ways: Array<[number, number]> = [[Math.max(gx, 0), gy], [0.7, 0.7 * kneeWay], [1, 0]];
                let pick: { gx: number; gy: number; t: number; pen: number } | null = null;
                for (const [wx, wy] of ways) {
                    const n0 = Math.hypot(wx, wy);
                    if (n0 < 1e-6) continue;
                    const ux = wx / n0, uy = wy / n0;
                    let a0 = 0, a1 = 45;
                    for (let it = 0; it < 16; it++) { const mm = (a0 + a1) / 2; if (low(-ux * mm, -uy * mm) - floorY > 0.05) a0 = mm; else a1 = mm; }
                    const pen = low(-ux * a1, -uy * a1) - floorY;
                    const better = !pick || (pen <= 0.05 && (pick.pen > 0.05 || a1 < pick.t)) || (pick.pen > 0.05 && pen < pick.pen);
                    if (better) pick = { gx: ux, gy: uy, t: a1, pen };
                }
                gx = (pick as { gx: number }).gx; gy = (pick as { gy: number }).gy;
                const t1 = (pick as { t: number }).t;
                const dU = -gx * t1, dL = -gy * t1;
                q.angles[ft.upper] = (q.angles[ft.upper] || 0) + dU;
                q.angles[ft.lower] = (q.angles[ft.lower] || 0) + dL;
                q.contacts[i] = turnLeg(pl, ft, dU, dL);
            });
        }
        return { poses, xs, dys, locks, Fg };
    };

    // the stride fits the distance: a whole number of steps, the stride gain found by bisection
    // the natural stride: the body's travel over the steady middle cycle of a 3-cycle walk (not its start and stop)
    const steady = simulate(3, 1);
    const at = (u: number) => { const i = steady.poses.findIndex((q) => q.u >= u); return steady.xs[i < 0 ? steady.xs.length - 1 : i]; };
    const strideNom = Math.max(1e-6, at(2) - at(1));
    // the number of steps whose natural length is nearest the distance; the first and last strides take up the rest
    // (the steady middle keeps its own stride); when they cannot, the whole stride bends by at most 20 % (the walk
    // keeps its proportions), trying the nearest step counts in turn; only a walk none of that fits is scaled wider
    const total = (x: { xs: number[] }) => x.xs[x.xs.length - 1];
    const N0 = Math.max(0.5, Math.round((2 * D) / strideNom) / 2);
    let N = N0, sim = steady, gFit = 1;
    // the run that made `sim` and its gain (hub batch 5: refined once more after the walk's bob is eased)
    let lastRun: ((g: number) => typeof steady) | null = null, lastG = 1;
    if (D > 1e-6) {
        const fit = (lo: number, hi: number, run: (g: number) => typeof steady) => {
            let g0 = lo, g1 = hi, out = run((lo + hi) / 2), g = 1;
            for (let it = 0; it < 24; it++) {
                g = (g0 + g1) / 2;
                out = run(g);
                if (total(out) < D) g0 = g; else g1 = g;
            }
            return { out, g };
        };
        const close = (x: typeof steady) => Math.abs(total(x) - D) <= 0.002 * D;
        const tries = [N0, N0 - 0.5, N0 + 0.5, N0 - 1, N0 + 1].filter((n) => n >= 0.5)
            .map((n) => ({ n, err: Math.abs(total(simulate(n, 1)) - D) })).sort((a, b) => a.err - b.err).map((t) => t.n);
        let done = false;
        // first the whole stride, within 20 % (every step keeps its proportions)
        for (const n of tries) {
            const all = fit(0.8, 1.2, (g) => simulate(n, 1, g));
            if (close(all.out)) { N = n; sim = all.out; gFit = all.g; done = true; lastRun = (g) => simulate(n, 1, g); lastG = all.g; break; }
        }
        // then the first and last strides a little longer or shorter on top
        for (const n of done ? [] : tries) {
            const all = fit(0.8, 1.2, (g) => simulate(n, 1, g));
            const ends = fit(0.4, 1.6, (g) => simulate(n, g, all.g));
            if (close(ends.out)) { N = n; sim = ends.out; gFit = all.g * ends.g; done = true; lastRun = (g) => simulate(n, g, all.g); lastG = ends.g; break; }
        }
        if (!done) {
            N = tries[0];
            const ends = fit(0.2, 2.2, (g) => simulate(N, g));
            const all = fit(0.2, 2.5, (g) => simulate(N, ends.g, g));
            sim = all.out; gFit = ends.g * all.g;
            const eg = ends.g;
            lastRun = (g) => simulate(N, eg, g); lastG = all.g;
        }
    }
    // hub batch 5: a person's walk gets an eased bob (smoothed, WALK_BOB of the height: lowest at contact, highest at
    // passing), and each planted leg squashes or stretches a few % along its length so its sole sits exactly on the floor
    // at that height — the feet stay locked, nothing sinks, no heel hovers, and the weight changes feet without a drop
    if (!set.quad && kind === 'walk' && set.feet.length === 2) {
        sim = easeWalk(c, sim, per);
        // easing moves the feet a little, so the walk would end a hair off its mark: a few secant steps on the same gain
        // put it back (instead of stretching every frame, which would slide the planted foot)
        if (lastRun && D > 1e-6) {
            const run = lastRun;
            let g0 = lastG, t0 = total(sim);
            let g1 = lastG * (D / Math.max(1e-6, t0)), s1 = easeWalk(c, run(g1), per), t1 = total(s1);
            for (let it = 0; it < 4 && Math.abs(t1 - D) > 0.0005 * D; it++) {
                const g2 = Math.abs(t1 - t0) < 1e-9 ? g1 : g1 + ((D - t1) * (g1 - g0)) / (t1 - t0);
                g0 = g1; t0 = t1; g1 = g2; s1 = easeWalk(c, run(g1), per); t1 = total(s1);
            }
            if (Math.abs(t1 - D) < Math.abs(total(sim) - D)) { sim = s1; gFit *= g1 / lastG; }
        }
    }
    // a tiny remainder (a very short move) is spread evenly: a fraction of a pixel per frame
    const T = total(sim);
    const scaleX = T > 1e-6 ? D / T : 0;
    const Fa = enter ? 0 : Math.round(p.antic * fps);
    const Fs = exit ? 0 : Math.round(p.settle * fps);
    const frames: GaitTrackFrame[] = [];
    const feetOf = (q: Posed, x: number, dy: number): GaitFoot[] => set.feet.map((f, i) => ({
        leg: f.upper, planted: q.stance[i],
        heel: [q.contacts[i][0][0] + x, q.contacts[i][0][1] + dy], toe: [q.contacts[i][q.contacts[i].length - 1][0] + x, q.contacts[i][q.contacts[i].length - 1][1] + dy],
    }));
    const still = (o: BodyOpts, ph: number, x: number) => {
        const q = poseAt(c, ph, 0, 1, o);
        const lw = lowest(c, q);
        const dy = lw ? set.ground - q.contacts[lw[0]][lw[1]][1] : 0;
        frames.push({ view, angles: q.angles, dy, x, feet: feetOf(q, x, dy), locked: lw ? set.feet[lw[0]].upper : null, ...(q.nudge ? { nudge: q.nudge } : {}), ...(q.grow ? { grow: q.grow } : {}) });
    };
    for (let f = 0; f < Fa; f++) still({ W: 0, Warm: 0, elbowEnv: 0, anticipation: f / Fa }, PH0, 0);
    for (let f = 0; f <= sim.Fg; f++) {
        const q = sim.poses[f], x = sim.xs[f] * scaleX, dy = sim.dys[f];
        const lk = sim.locks[f];
        frames.push({ view, angles: q.angles, dy, x, feet: feetOf(q, x, dy), locked: lk ? set.feet[lk[0]].upper : null, ...(q.nudge ? { nudge: q.nudge } : {}), ...(q.grow ? { grow: q.grow } : {}) });
    }
    const phEnd = PH0 + N;
    for (let f = 1; f <= Fs; f++) still({ W: 0, Warm: 0, elbowEnv: (exit ? 0 : 0.5) * (1 - smooth01(f / Fs)), settle: f / Fs }, phEnd + (f / Fs) * ((p.settle * 30) / p.frames), D);
    const track: GaitTrack = {
        kind, frames, distance: D, legLength: set.L, ground: set.ground, stride: D / Math.max(0.5, N), cycle: per, antic: Fa, settle: Fs,
        gain: gFit, params: p,
    };
    if (byRig.size > 64) byRig.clear();
    byRig.set(key, track);
    return track;
};

const CYCLES = new WeakMap<CutoutRig, Map<string, GaitPose | null>>();
/** The steady cycle in place (a preview, a walk held on the spot): the pose `step` frames (30 fps) into it. */
export const naturalGaitCycle = (rig: CutoutRig, view: string, kind: Gait, step: number, style?: GaitStyle | null, seed = 1): GaitPose | null => {
    const st = gaitStyleOf(rig, style);
    const set = gaitSetup(rig, view, kind);
    if (!set) return null;
    const c: GaitCtx = { rig, view, kind, p: gaitParams(kind, st, set.quad), set, seed };
    const n = Math.max(2, Math.round(c.p.frames));
    const k = ((Math.round(step) % n) + n) % n;
    let byRig = CYCLES.get(rig);
    if (!byRig) { byRig = new Map(); CYCLES.set(rig, byRig); }
    const key = `${view}|${kind}|${k}|${st.weight ?? ''}|${st.energy ?? ''}|${seed}`;
    if (byRig.has(key)) return byRig.get(key) || null;
    const q = poseAt(c, k / n, 1, 1, { W: 1, Warm: 1, elbowEnv: 1 });
    const lw = lowest(c, q) || (() => {
        let b: [number, number] = [0, 0];
        q.contacts.forEach((cs, i) => cs.forEach((pt, j) => { if (pt[1] > q.contacts[b[0]][b[1]][1]) b = [i, j]; }));
        return b;
    })();
    const pose: GaitPose = { view, angles: q.angles, dy: set.ground - q.contacts[lw[0]][lw[1]][1], ...(q.nudge ? { nudge: q.nudge } : {}), ...(q.grow ? { grow: q.grow } : {}) };
    if (byRig.size > 512) byRig.clear();
    byRig.set(key, pose);
    return pose;
};

const FRONT = new WeakMap<CutoutRig, Map<string, GaitPose | null>>();
/**
 * Hub batch 5: a walk (or run) seen from the front — stepping toward the camera, in place — `step` frames (30 fps) into
 * its cycle. Both steps identical: the swing leg lifts (its thigh comes toward us, drawn shorter), the stance leg gives a
 * little after the heel lands (the body is lowest at contact, highest at passing: WALK_BOB of the height), the hips tip
 * at most SWAY_MAX either way, the arms swing opposite the legs a little later (the forward one drawn shorter, a small
 * turn), the head steady. The planted foot stays on the floor (the body sits on it, as in every walk).
 */
export const frontGaitPose = (rig: CutoutRig, view: string, kind: Gait, step: number, style?: GaitStyle | null): GaitPose | null => {
    const set = gaitSetup(rig, view, kind);
    if (!set || set.quad || set.feet.length !== 2 || set.feet[0].upper !== 'thigh_r') return null;
    const st = gaitStyleOf(rig, style);
    const p = gaitParams(kind, st, false);
    const n = Math.max(2, Math.round(p.frames));
    const k = ((Math.round(step) % n) + n) % n;
    let byRig = FRONT.get(rig);
    if (!byRig) { byRig = new Map(); FRONT.set(rig, byRig); }
    const key = `${view}|${kind}|${k}|${st.weight ?? ''}|${st.energy ?? ''}`;
    if (byRig.has(key)) return byRig.get(key) || null;
    const ph = k / n, TAU = Math.PI * 2;
    const run = kind === 'run';
    const rest = rigPose(rig, view, {});
    const len1 = (f: FootDef) => {
        const hip = rest[f.upper].frame, knee = rest[f.lower].frame;
        const sole = Math.max(...f.contacts.map((cp) => applyAffine(rest[f.lower].image, cp[0], cp[1])[1]));
        return { thigh: Math.hypot(knee[4] - hip[4], knee[5] - hip[5]), leg: sole - hip[5] };
    };
    // both legs move by the same numbers (their average), so the two steps mirror each other exactly
    const ls = set.feet.map(len1);
    const avg = { thigh: (ls[0].thigh + ls[1].thigh) / 2, leg: (ls[0].leg + ls[1].leg) / 2 };
    const len = (_f: FootDef) => avg;
    const bob = (run ? 1.3 : 1) * WALK_BOB * set.height;
    // the body's drop: most at contact (each foot lands at its plant phase), none at passing
    const drop = bob * (0.5 + 0.5 * Math.cos(TAU * 2 * ph));
    const angles: Record<string, number> = {}, grow: Record<string, Pt> = {};
    for (const f of set.feet) {
        const L = len(f);
        const psi = (((ph - f.plant) % 1) + 1) % 1;
        const duty = run ? p.duty : p.duty;
        const lift = psi >= duty ? Math.sin((Math.PI * (psi - duty)) / (1 - duty)) : 0;
        // the stance leg is shorter by the drop (its knee gives); the swing leg also lifts its foot
        const liftPx = lift * (run ? 0.34 : 0.22) * L.thigh * 1.6;
        const want = Math.max(0.5, (L.leg - drop - liftPx) / Math.max(1e-6, L.leg));
        const thighK = 1 - (1 - want) * (lift > 0 ? 1.6 : 1) * 0.6;
        grow[f.upper] = [1, Math.max(0.55, thighK)];
        const thighLoss = (1 - grow[f.upper][1]) * L.thigh;
        const shinLen = Math.max(1e-6, L.leg - L.thigh);
        grow[f.lower] = [1, Math.max(0.6, Math.min(1, (L.leg - drop - liftPx - (L.thigh - thighLoss)) / shinLen))];
    }
    // hips tip (the swing side drops a little), the chest against them, the head level
    const hip = SWAY_MAX * Math.sin(TAU * ph);
    angles.pelvis = hip;
    angles.torso = -0.6 * hip;
    angles.head = -0.3 * hip;
    // arms: the right arm forward when the left leg is (the left lands at 0), a little later; forward = drawn shorter
    for (const [side, fwdAt] of [['r', 0], ['l', 0.5]] as Array<[string, number]>) {
        const q = Math.cos(TAU * (ph - fwdAt - p.lag));
        const outSign = side === 'r' ? 1 : -1;
        angles[`upper_arm_${side}`] = outSign * (run ? 4 : 2.5) * Math.max(0, q);
        angles[`forearm_${side}`] = -outSign * (run ? 30 : 6) * (0.5 + 0.5 * q);
        grow[`forearm_${side}`] = [1, 1 - (run ? 0.3 : 0.12) * Math.max(0, q)];
    }
    // the body sits on the lowest planted foot
    const placed = rigPose(rig, view, { angles, grow });
    let low = -Infinity;
    for (const f of set.feet) for (const cp of f.contacts) low = Math.max(low, applyAffine(placed[f.lower].image, cp[0], cp[1])[1] + (f.level || 0));
    const pose: GaitPose = { view, angles, dy: set.ground - low, grow };
    if (byRig.size > 512) byRig.clear();
    byRig.set(key, pose);
    return pose;
};

/**
 * Hub batch 5 (Maya, Debtland: "angry" drew a toothy smile; "worried" and "tired" looked the same): what these
 * expressions must look like on EVERY rig character, whatever its rig stored (rigs built before this too). Per slot,
 * the states in order of preference — the first one the rig has wins; `never` = states it may never show; `brows` =
 * how far the brows move [toward each other, down] (eye widths, eye heights).
 *   angry   = lowered, pinched brows + angry eyes + a frown or tight closed mouth (never a smile, a grin or teeth)
 *   worried = raised inner brows + wider eyes + a small tense mouth
 *   tired   = half-closed lids + flat brows + a relaxed mouth
 */
export const SMILE_MOUTHS = ['smile', 'grin', 'b', 'd', 'ee', 'wide', 'ah', 'shout', 'happy'];
export const EXPRESSION_RULES: Record<string, { eye: string[]; brow: string[]; mouth: string[]; never?: string[]; brows: Pt }> = {
    // 2 Dec 2026: the standard set every character can show (tools/rig_library.py STANDARD_EXPRESSIONS)
    neutral: { eye: ['open', 'neutral'], brow: ['neutral'], mouth: ['x', 'rest', 'mbp'], brows: [0, 0] },
    happy: { eye: ['happy', 'closed', 'open'], brow: ['happy', 'raised', 'neutral'], mouth: ['smile', 'b', 'grin'], brows: [0, -0.03] },
    smile: { eye: ['happy', 'open'], brow: ['happy', 'neutral'], mouth: ['smile', 'b'], brows: [0, -0.02] },
    sad: { eye: ['sad', 'half'], brow: ['worried', 'sad'], mouth: ['frown', 'sad', 'a'], never: SMILE_MOUTHS, brows: [0.03, -0.04] },
    scared: { eye: ['wide', 'open'], brow: ['worried', 'surprised', 'raised'], mouth: ['shout', 'e', 'tense', 'a'], never: ['smile', 'grin', 'b'], brows: [0.05, -0.09] },
    surprised: { eye: ['wide', 'open'], brow: ['surprised', 'raised'], mouth: ['shout', 'e', 'o', 'a'], never: ['smile', 'grin'], brows: [0, -0.1] },
    shocked: { eye: ['wide', 'open'], brow: ['surprised', 'raised'], mouth: ['shout', 'e', 'o'], never: ['smile', 'grin'], brows: [0, -0.12] },
    determined: { eye: ['narrow', 'open', 'half'], brow: ['angry', 'neutral'], mouth: ['tight', 'mbp', 'x'], never: SMILE_MOUTHS, brows: [0.06, 0.05] },
    scheming: { eye: ['half', 'narrow'], brow: ['angry', 'raised'], mouth: ['smile', 'b'], brows: [0.05, 0.04] },
    suspicious: { eye: ['half', 'narrow'], brow: ['angry', 'raised'], mouth: ['frown', 'tight', 'a'], never: SMILE_MOUTHS, brows: [0.05, 0.03] },
    angry: { eye: ['angry', 'narrow', 'half'], brow: ['angry'], mouth: ['tight', 'frown', 'mbp', 'a', 'rest', 'x'], never: SMILE_MOUTHS, brows: [0.1, 0.08] },
    worried: { eye: ['wide', 'open', 'neutral'], brow: ['worried'], mouth: ['tense', 'sad', 'frown', 'mbp', 'a'], never: SMILE_MOUTHS, brows: [0.04, -0.06] },
    tired: { eye: ['half', 'narrow'], brow: ['neutral'], mouth: ['x', 'rest'], never: SMILE_MOUTHS, brows: [0, 0.08] },
};
export const ENFORCED_EXPRESSIONS = ['angry', 'worried', 'tired'];
/** The standard expressions every rig character with eyes and a mouth can show (tools/rig_library.py STANDARD_EXPRESSIONS). */
export const STANDARD_EXPRESSIONS = ['neutral', 'happy', 'sad', 'angry', 'scared', 'surprised', 'shocked', 'worried', 'tired', 'suspicious', 'determined', 'scheming'];
/** The face slot states an expression shows on this rig (its stored states, then EXPRESSION_RULES on top). */
export const expressionStates = (rig: CutoutRig, exprId: string): Record<string, string> => {
    const face = rig.face;
    const stored = face && face.expressions[exprId];
    const out: Record<string, string> = { ...(stored || {}) };
    const rule = EXPRESSION_RULES[exprId];
    // angry, worried and tired always follow their rule (hub batch 5); the rest of the standard set only fills an
    // expression the rig did not store (a stored one keeps its own look)
    if (!rule || (stored && !ENFORCED_EXPRESSIONS.includes(exprId))) return out;
    for (const slot of ['eye', 'brow', 'mouth'] as const) {
        const sl = rig.slots[slot];
        if (!sl) continue;
        const pick = rule[slot].find((st) => sl.states.includes(st));
        if (pick) {
            out[slot] = pick;
            for (const k of Object.keys(out)) if (k !== slot && k.startsWith(`${slot}_`)) delete out[k];    // per-side keys give way
        } else if (rule.never && out[slot] && rule.never.includes(out[slot])) out[slot] = sl.default;
    }
    return out;
};

/** What a rig character does at a frame: its view, bone angles, slot states, draw order and body offset. */
export const rigFrameState = (m: RigManifest, opts: {
    parts: Record<string, string>; frame: number; view?: string; action?: string; actionFrame?: number; actionStep?: number; actionEnd?: number;
    expression?: string; blink?: boolean; speech?: Speech; lipSync?: Viseme[]; talking?: boolean; sway?: number; seed?: number; fps?: number;
    gaitPose?: GaitPose; gaitStyle?: GaitStyle;
    /** Hub batch 3: a hold on top of the body (the arms only) and the held props' sizes (0-1 of the figure's height). */
    hold?: HoldState | null; propSize?: (prop: string) => Pt | null; propKind?: (prop: string) => PropKind | null;
    propGrip?: (prop: string) => Pt | null;
    /** 4 Dec 2026: -1..1, see RigFigureProps.lookAt. */
    lookAt?: number | null;
    /** 4 Dec 2026: see Puppet. */
    puppet?: Puppet | null;
}) => {
    const { rig } = rigOf(m, opts.parts);
    const { frame, sway = 1, seed = 1, fps = 30 } = opts;
    let view = rigViewOf(rig, opts.parts, opts.view);
    const angles: Record<string, number> = {};
    const states: Record<string, string> = {};
    const mirror: Record<string, boolean> = {};
    const grow: Record<string, Pt> = {};
    let front: string[] = [];
    let reach: RigReach | null = null;
    let dy = 0;
    let dx = 0;
    let show: string[] = [];
    let nudge: Record<string, Pt> | undefined;
    const pup = opts.puppet || null;
    const add = (b: string, v: number) => { angles[b] = (angles[b] || 0) + v; };
    const act = opts.action && m.actions ? m.actions[opts.action] : undefined;
    const gait = act && act.gait && rig.gaits ? rig.gaits[act.gait] : undefined;
    const ph = rand(`rig-sway-${seed}`) * Math.PI * 2;
    if (gait && opts.gaitPose) {
        // batch 2: a planned walk or run (planMoves' track): its feet stay where they landed
        view = opts.gaitPose.view;
        for (const [b, v] of Object.entries(opts.gaitPose.angles)) add(b, v);
        dy = opts.gaitPose.dy;
        nudge = opts.gaitPose.nudge;
        Object.assign(grow, opts.gaitPose.grow || {});
        if (act && act.gait === 'run' && rig.slots.hand && rig.slots.hand.states.includes('fist')) { states.hand_r = 'fist'; states.hand_l = 'fist'; }
    } else if (gait) {
        const i = opts.actionStep !== undefined ? opts.actionStep : Math.floor(((opts.actionFrame ?? frame) * 30) / fps);
        // the legs ease into the stride and out of it (a few frames), so starting and stopping never pop
        const af = opts.actionFrame;
        const w = af === undefined ? 1 : Math.min(smooth01((af + 1) / GAIT_EASE),
            opts.actionEnd !== undefined ? smooth01((opts.actionEnd - af) / GAIT_EASE) : 1);     // as planMoves weighs the steps
        // batch 2: the natural cycle in place (a preview, a walk held on the spot); the stored curves only for a rig it cannot drive
        // hub batch 5: facing the camera, a walk steps toward us in the front view (frontGaitPose)
        const facingUs = rig.views[view] && rig.views[view].faces === 'camera';
        const nat = facingUs ? frontGaitPose(rig, view, act && act.gait === 'run' ? 'run' : 'walk', i, opts.gaitStyle)
            : naturalGaitCycle(rig, gait.view, act && act.gait === 'run' ? 'run' : 'walk', i, opts.gaitStyle, seed);
        if (nat) {
            view = nat.view;
            for (const [b, v] of Object.entries(nat.angles)) add(b, v * w);
            // 4 Dec 2026: a runner's hands are fists (an open hand at the end of a bent arm reads as reaching for something)
            if (act && act.gait === 'run' && w > 0.5 && rig.slots.hand && rig.slots.hand.states.includes('fist')) { states.hand_r = 'fist'; states.hand_l = 'fist'; }
            dy = nat.dy * w;
            if (nat.nudge) nudge = Object.fromEntries(Object.entries(nat.nudge).map(([k, v]) => [k, [v[0] * w, v[1] * w] as Pt]));
            for (const [k, v] of Object.entries(nat.grow || {})) grow[k] = [1 + (v[0] - 1) * w, 1 + (v[1] - 1) * w];
        } else {
            view = gait.view;
            const n = gait.frames;
            const k = ((i % n) + n) % n;
            for (const [b, v] of Object.entries(gaitAngles(gait, k / n))) add(b, v * w);
            dy = (gait.drop[k] || 0) * w;
        }
    } else {
        // idle: breathing from the torso, a slow sway; arms and coat follow a little later
        const idle = rig.idle || {};
        const br = idle.breathe || {};
        const lively = idle.lively !== false && sway > 0 && !(pup && pup.still);
        if (br.torso) grow.torso = [1, 1 + sway * br.torso * (lively ? LIVELY.breathe : 1) * Math.sin((2 * Math.PI * frame) / (br.period || 120) + ph)];
        // how far a gesture has taken each bone (its idle rest bend and sway give way to it)
        const posed: Record<string, number> = {};
        const away = !!(rig.views[view] && rig.views[view].away);
        const forView = (pv: RigPoseView): RigPoseView => (!away ? pv : {
            ...pv, angles: sidesOf(pv.angles, true), wiggle: sidesOf(pv.wiggle, true), spin: sidesOf(pv.spin, true),
            slots: sidesOf(pv.slots, true), mirror: sidesOf(pv.mirror, true), front_of: (pv.front_of || []).map((b) => sideOf(b, true)),
        });
        const applyPose = (pv0: RigPoseView, w: number, af: number, strong: boolean) => {
            const pv = forView(pv0);
            for (const [b, v] of Object.entries(pv.angles || {})) { add(b, v * w); posed[b] = Math.max(posed[b] || 0, Math.min(1, w)); }
            for (const [b, [amp, period]] of Object.entries(pv.wiggle || {})) add(b, amp * Math.sin((2 * Math.PI * af) / period) * Math.min(1, w));
            if (pv.drop) dy += pv.drop * w;
            for (const [b, rate] of Object.entries(pv.spin || {})) add(b, rate * af);
            if (pv.bob) dy += pv.bob[0] * Math.sin((2 * Math.PI * af) / Math.max(2, pv.bob[1])) * Math.min(1, w);
            if (pv.show && w > 0.02) show = pv.show;
            if (strong) {
                Object.assign(states, pv.slots || {});
                Object.assign(mirror, pv.mirror || {});
                front = [...front.filter((b) => !(pv.front_of || []).includes(b)), ...(pv.front_of || [])];
                reach = pv.reach || reach;
            }
        };
        if (act && act.pose && rig.poses && rig.poses[act.pose]) {
            const pv = rig.poses[act.pose].views[view] || Object.values(rig.poses[act.pose].views)[0];
            const af = opts.actionFrame ?? 0;
            const win = settleIn((af + 1) / GESTURE_IN);
            const wout = opts.actionEnd !== undefined ? smooth01((opts.actionEnd - af) / GESTURE_OUT) : 1;
            const w = Math.min(win, wout);
            applyPose(pv, w, af, Math.min(win, wout) > 0.5);
        } else if (lively && !opts.hold && !pup) {
            // 4 Dec 2026: while talking, the hands talk too (talkGestures: a gesture per beat of 1.4-3.2 s, led a little
            // ahead of the words, crossfaded, with a small beat on stressed syllables); a plan's own action wins
            const tp = talkPlan(fps, opts.lipSync, opts.speech, !!opts.talking);
            for (const g of talkGestures(rig, view, tp, fps, seed)) {
                if (frame < g.from || frame > g.to) continue;
                const pv = rig.poses![g.pose].views[view] || Object.values(rig.poses![g.pose].views)[0];
                const win = settleIn((frame - g.from + 1) / LIVELY.gestureIn);
                const wout = smooth01((g.to - frame) / LIVELY.gestureOut);
                const w = Math.min(win, wout) * g.amount;
                applyPose(pv, w, frame - g.from, Math.min(win, wout) > 0.5);
                // a beat on a stressed syllable: the gesturing forearm dips and comes back (a raised cosine)
                const s = tp.stress.find((f) => frame >= f && frame < f + LIVELY.beatFrames);
                if (s !== undefined) {
                    const fa = Object.keys(pv.angles || {}).find((b) => b.startsWith('forearm'));
                    if (fa) add(fa, Math.sign((pv.angles || {})[fa] || -1) * LIVELY.beat * w * (1 - Math.cos((2 * Math.PI * (frame - s)) / LIVELY.beatFrames)) / 2);
                }
            }
        }
        if (lively) {
            const vb = rig.views[view];
            const has = new Set((vb ? vb.bones : []).map((b) => b.id));
            const camera = !!vb && vb.faces === 'camera';
            const free = (b: string) => 1 - (posed[b] || 0);
            // relaxed: the elbows a little bent, the arms off the body (a straight-armed stance reads as a robot)
            if (!pup) for (const [b0, v] of Object.entries(camera ? LIVELY.restFront : LIVELY.restSide)) { const b = sideOf(b0, !!vb && !!vb.away); if (has.has(b)) add(b, v * free(b)); }
            // a layered sway (two slow waves per bone, each its own phase): never a metronome; the forearms and hands
            // follow their upper arm a beat later
            const wave = (key: string, lag: number) => {
                const p1 = rand(`rig-wave1-${seed}-${key}`) * Math.PI * 2, p2 = rand(`rig-wave2-${seed}-${key}`) * Math.PI * 2;
                return 0.62 * Math.sin(frame / 34 + p1 - lag) + 0.38 * Math.sin(frame / 57 + p2 - lag);
            };
            for (const [b, amp] of Object.entries(idle.sway || {})) {
                const lag = b === 'skirt' || b === 'coat' ? 0.5 : b.startsWith('upper_arm') ? 0.25 : 0;
                const k = b === 'head' ? LIVELY.head : b.startsWith('upper_arm') ? LIVELY.arm : LIVELY.body;
                add(b, sway * amp * k * wave(b.startsWith('upper_arm') ? 'arms' : b, lag) * free(b));
                if (b.startsWith('upper_arm')) {
                    const side = b.slice('upper_arm'.length);
                    if (has.has(`forearm${side}`)) add(`forearm${side}`, sway * amp * LIVELY.follow * wave('arms', lag + 0.6) * free(`forearm${side}`));
                }
            }
            // a weight shift every few seconds: the hips tilt onto one leg (the legs stay straight down), the chest
            // and the head answer the other way
            const s = sway * weightShift(frame, fps, seed);
            const ws = LIVELY.shift;
            if (has.has('pelvis') && !pup) {
                add('pelvis', ws.pelvis * s);
                for (const t of ['thigh_r', 'thigh_l']) if (has.has(t)) add(t, -ws.pelvis * s);
                if (has.has('torso')) add('torso', ws.torso * s * free('torso'));
                if (has.has('head')) add('head', ws.head * s);
            }
        } else if (!(pup && pup.still)) {
            for (const [b, amp] of Object.entries(idle.sway || {})) {
                const lag = b === 'skirt' ? 0.5 : b.startsWith('upper_arm') ? 0.25 : 0;
                add(b, sway * amp * Math.sin(frame / 34 + ph - lag));
            }
        }
    }
    // 4 Dec 2026: the video's own pose (Puppet): angles, the whole body turned and moved, then the hands and feet on
    // their points (two-bone IK from the shoulder or the hip, after everything above has moved)
    if (pup && rig.views[view] && (pup.weight ?? 1) > 0) {
        const vb = rig.views[view];
        const rootId = (vb.bones.find((b) => !b.parent) || vb.bones[0]).id;
        const pw = Math.min(1, Math.max(0, pup.weight ?? 1));
        if (pup.body && pup.body.turn) add(rootId, pup.body.turn * pw);
        for (const [b, v] of Object.entries(pup.angles || {})) add(b, v * pw);
        if (pup.body) { dx += (pup.body.dx || 0) * pw; dy += (pup.body.dy || 0) * pw; }
        if (pup.front && pup.front.length && pw > 0.5) front = [...front.filter((b) => !pup.front!.includes(b)), ...pup.front];
        if (pup.states && pw > 0.5) Object.assign(states, pup.states);
        for (const r of pup.reach || []) {
            const side = r.end.slice(-1);
            const hand = r.end.startsWith('hand');
            const bones: [string, string] = hand ? [`upper_arm_${side}`, `forearm_${side}`] : [`thigh_${side}`, `shin_${side}`];
            const endBone = hand ? `hand_${side}` : `shin_${side}`;
            const eb = vb.bones.find((b) => b.id === endBone);
            if (!eb || !vb.bones.some((b) => b.id === bones[0]) || !vb.bones.some((b) => b.id === bones[1])) continue;
            const pd = rig.pieces[rigPieceOf(rig, eb, states)];
            if (!pd) continue;
            // a hand lands on its palm (the piece's middle); a foot on the ball of the foot (low in the shin piece, toward the toe)
            const pv = eb.pivot || pd.pivot || [pd.size[0] / 2, 0];
            const tip: Pt = r.tip || (hand ? [pd.size[0] / 2, pd.size[1] * 0.55] : [pv[0] + (pd.size[0] - pv[0]) * 0.35, pd.size[1] * 0.9]);
            const solve = (bend?: 1 | -1) => solveReach(rig, view, angles, { bones, end: endBone, tip, to: rootId, at: [0, 0], bend } as RigReach,
                { states, mirror, grow, target: r.at, offset: [dx, vb.shift + dy] });
            let solved = r.bend ? solve(r.bend) : null;
            if (!solved) {
                // which way the knee or the elbow goes (4 Dec 2026: the nearest-solution pick bent a cyclist's knees backward):
                // side-on, a knee points the way the character faces and an elbow the other way (down and back);
                // facing us, an elbow points out from the body and a knee stays the nearest solution
                const pick = (cand: Record<string, number>) => {
                    const P = rigPose(rig, view, { angles: cand, states, mirror, grow, offset: [dx, vb.shift + dy] });
                    const S = [P[bones[0]].frame[4], P[bones[0]].frame[5]], J = [P[bones[1]].frame[4], P[bones[1]].frame[5]];
                    const cross = (r.at[0] - S[0]) * (J[1] - S[1]) - (r.at[1] - S[1]) * (J[0] - S[0]);
                    const face = m.facing === 'left' ? -1 : 1;
                    if (vb.faces === 'side') return hand ? cross * face > 0 : cross * face < 0;
                    if (hand) { const mid = P[rootId] ? P[rootId].frame[4] : 0; return Math.sign(J[0] - mid) === Math.sign(S[0] - mid); }
                    return true;
                };
                const a1 = solve(1), a2 = solve(-1);
                const near = solve();
                solved = pick(near) ? near : pick(a1) ? a1 : pick(a2) ? a2 : near;
            }
            // eased in and out: from the pose it had toward the solved one
            angles[bones[0]] = (angles[bones[0]] ?? 0) + (solved[bones[0]] - (angles[bones[0]] ?? 0)) * pw;
            angles[bones[1]] = (angles[bones[1]] ?? 0) + (solved[bones[1]] - (angles[bones[1]] ?? 0)) * pw;
        }
    }
    // a reach (two-bone IK): the pen tip stays on the clipboard, a hand rests on the hip, whatever the rest does
    if (reach) {
        const solved = solveReach(rig, view, angles, reach, { states, mirror, grow, t: opts.actionFrame ?? 0 });
        for (const b of reach.bones) angles[b] = solved[b];
    }
    // hub batch 3: a hold — the arms carry, hold, take out, put down or phone; the legs and the walk stay as they are
    let held: HeldPlacement[] = [];
    if (opts.hold) {
        const fam = m.families[Object.keys(m.families)[0]];
        const hp = holdPose(rig, view, angles, opts.hold, {
            states, mirror, grow, offset: [0, rig.views[view].shift + dy], facing: m.facing, ground: fam.ground, figureHeight: fam.view[3],
            propSize: opts.propSize, propKind: opts.propKind, propGrip: opts.propGrip,
        });
        for (const [b, v] of Object.entries(hp.angles)) angles[b] = v;
        Object.assign(states, hp.states);
        Object.assign(grow, hp.grow);
        held = hp.placements;
        if (hp.front.length) front = [...front.filter((b) => !hp.front.includes(b)), ...hp.front];
    }
    // 12 Dec 2026: props fixed to a bone by a pose (attach): placed on the bone as the pose left it
    if (pup && pup.attach && pup.attach.length && (pup.weight ?? 1) > 0.5 && rig.views[view]) {
        const vbA = rig.views[view];
        // 13 Dec 2026: a hand that has a prop fixed to it closes on it (its grip hand, else its fist), unless the
        // pose names that hand's state itself
        for (const a of pup.attach) {
            if (!a.bone.startsWith('hand') || (pup.states && pup.states[a.bone])) continue;
            const bd = vbA.bones.find((b) => b.id === a.bone);
            const sl = bd && bd.slot ? rig.slots[bd.slot] : undefined;
            if (sl && sl.states.includes('grip')) states[a.bone] = 'grip';
            else if (sl && sl.states.includes('fist')) states[a.bone] = 'fist';
        }
        const PA = rigPose(rig, view, { angles, states, mirror, grow, offset: [dx, vbA.shift + dy] });
        const fam = m.families[Object.keys(m.families)[0]];
        for (const a of pup.attach) {
            const pb = PA[a.bone];
            const bone = vbA.bones.find((b) => b.id === a.bone);
            const pd = bone ? rig.pieces[rigPieceOf(rig, bone, states)] : undefined;
            if (!pb || !pd) continue;
            const loc: Pt = a.at || [0.5, a.bone.startsWith('hand') ? 0.55 : 0.5];
            const at = applyAffine(pb.image, loc[0] * pd.size[0], loc[1] * pd.size[1]);
            const angle = (Math.atan2(pb.frame[1], pb.frame[0]) * 180) / Math.PI + (a.angle || 0);
            const own = rig.props && rig.props[a.prop];
            const size: Pt = a.size || (opts.propSize && opts.propSize(a.prop))
                || (own ? [own.size[0] / fam.view[3], own.size[1] / fam.view[3]] : [0.12, 0.12]);
            const grip: Pt = a.grip || (opts.propGrip && opts.propGrip(a.prop)) || (own && own.grip) || (inHand0(a.bone) ? [ONE_HAND_GRIP_X, 0.55] : [0.5, 0.5]);
            // 13 Dec 2026: a prop fixed to a HAND sits in it, the fingers in front (drawn just under the hand); a
            // prop on another bone (a hat, a sword on the back) is drawn over it unless `behind`
            const inHand = a.bone.startsWith('hand');
            held.push({ prop: a.prop, at, angle, opacity: 1, under: a.behind || inHand ? [a.bone] : [], size, grip,
                ...(a.behind || inHand ? {} : { after: a.bone }), released: false });
        }
    }
    // the face: the expression's eyes, brows and mouth; a blink; the mouth while speaking
    const face = rig.face;
    const exprId = opts.expression && face && (face.expressions[opts.expression] || EXPRESSION_RULES[opts.expression]) ? opts.expression : 'neutral';
    const expr = expressionStates(rig, exprId);
    for (const [slot, st] of Object.entries(expr)) states[slot] = st;
    // hub batch 5: the brows move with the expression (angry: lowered and pinched; worried: up; tired: flat and low)
    const rule = face && face.expressions[exprId] && !ENFORCED_EXPRESSIONS.includes(exprId) ? undefined : EXPRESSION_RULES[exprId];
    const vb = rig.views[view];
    if (rule && vb && (rule.brows[0] || rule.brows[1])) {
        const bones = Object.fromEntries(vb.bones.map((b) => [b.id, b]));
        const br = bones.brow_r, bl = bones.brow_l;
        const ep = bones.eye_r ? rig.pieces[rigPieceOf(rig, bones.eye_r, {})] : undefined;
        if (br && bl && br.at && bl.at && ep) {
            const sc = pair(ep.scale ?? (rig.slots.eye && rig.slots.eye.scale));
            const ew = ep.size[0] * sc[0], eh = ep.size[1] * sc[1];
            // (toward each other only facing us: side-on the two brows are close together and would run into each other)
            const inward = vb.faces === 'camera' ? Math.sign(bl.at[0] - br.at[0]) || 1 : 0;
            nudge = { ...(nudge || {}),
                brow_r: [inward * rule.brows[0] * ew, rule.brows[1] * eh], brow_l: [-inward * rule.brows[0] * ew, rule.brows[1] * eh] };
        }
    }
    const mouthSlot = Object.keys(rig.slots).find((s) => face && Object.values(face.visemes).includes(rig.slots[s].default)) || 'mouth';
    const eyeSlot = Object.keys(rig.slots).find((s) => face && face.blink.length && rig.slots[s].states.includes(face.blink[0])) || 'eye';
    if (opts.blink !== false && face && face.blink.length) {
        const bl = blinkIndex(frame, seed);
        if (bl.i >= 0) {
            const seq = bl.len === 3 ? [face.blink[0], face.blink[1], face.blink[face.blink.length - 1]] : face.blink;
            states[eyeSlot] = seq[Math.min(seq.length - 1, bl.i)];
        }
    }
    const own = states[mouthSlot] || rig.slots[mouthSlot]?.default || '';
    if (rig.slots[mouthSlot]) states[mouthSlot] = rigMouthAt(rig, frame, own, opts.lipSync, opts.speech, !!opts.talking, seed);
    // hub batch 6: the head moves with the phrase (talkHead: slow nods and tilt, still in silence), never per frame
    if (!gait) {
        const tp = talkPlan(fps, opts.lipSync, opts.speech, !!opts.talking);
        const th = talkHead(frame, fps, seed, tp);
        if (th.angle) add('head', th.angle);
        // 4 Dec 2026: listening — the eyes, then the head, go to whoever is talking (eased: lookAt is per frame)
        const talkingNow = tp.phrases.some(([a, b]) => frame >= a && frame <= b);
        if (opts.lookAt && !talkingNow && vb) {
            const L = Math.max(-1, Math.min(1, opts.lookAt));
            const eb = vb.bones.find((b) => b.id === 'eye_r');
            const ep = eb ? rig.pieces[rigPieceOf(rig, eb, {})] : undefined;
            if (ep) {
                const ew = ep.size[0] * pair(ep.scale ?? (rig.slots.eye && rig.slots.eye.scale))[0];
                const facing = vb.faces === 'side' ? (m.facing === 'left' ? -1 : 1) : 1;
                for (const e of ['eye_r', 'eye_l']) if (vb.bones.some((b) => b.id === e)) {
                    const cur = (nudge && nudge[e]) || [0, 0];
                    nudge = { ...(nudge || {}), [e]: [cur[0] + L * LIVELY.lookEyes * ew * facing, cur[1]] };
                }
            }
            add('head', L * LIVELY.lookHead * (vb.faces === 'side' ? -1 : 1));
        }
    }
    if (pup && pup.states) Object.assign(states, pup.states);       // a puppet's eyes and hands win over the face
    // `held` only when a hold is given: a figure that holds nothing is exactly what it was before
    return { view, angles, states, mirror, grow, front, dy, dx, show, gait: !!gait, ...(opts.hold || held.length ? { held } : {}), ...(nudge ? { nudge } : {}) } as {
        view: string; angles: Record<string, number>; states: Record<string, string>; mirror: Record<string, boolean>; grow: Record<string, Pt>;
        front: string[]; dy: number; dx: number; show: string[]; gait: boolean; held?: HeldPlacement[]; nudge?: Record<string, Pt>;
    };
};

// ---------------------------------------------------------------- holding things (hub batch 3, phase 3)

/**
 * What the hands do with an object, on top of whatever the body does (a walk, a run, standing, a gesture):
 *   carry      both hands on the sides of a box in front of the belly; no arm swing while walking
 *   hold       one hand holds it in front of the chest (a cup, a file, a watch)
 *   take_out   the hand goes to the pocket (or to what the other hand holds: an envelope) and brings it up to hold
 *   put_down   the hand sets it on a surface (`surface`: its height, 0-1 of the figure's height) and lets go: it stays
 *   phone_ear  a mobile phone against the near ear (while talking): its top at eye level, its bottom near the jaw, the
 *              hand cupping it from behind, the elbow down (hub batch 5)
 *   phone_look looking at a phone: one hand holds it at chest height, the screen toward the face, the other arm relaxed
 *   phone_dial as phone_look, with the other hand's finger on the screen
 *   phone_handset a landline handset: the earpiece on the ear, the mouthpiece near the mouth, tilted along the jaw
 *   none       the hands go back to what the body does (a held prop goes back into the pocket)
 * No prop ever covers the eyes or the mouth (hub batch 5: `propFaceOverlap`; a phone is moved off them). A phone
 * prop (`HeldProp.kind`, else its name) always holds like a phone: a plan's `hold`/`carry` of a phone is phone_look,
 * a `phone_ear` of a handset (landline, receiver, telephone) is phone_handset.
 * The legs, the planted feet and the walk are never touched: only the arm bones (upper arm, forearm, hand), solved
 * with two-bone IK so the hands land where the object is, for any rig's proportions. The prop is drawn at the hand
 * (two hands: between them) and moves with it, frame by frame.
 */
export type HoldKind = 'carry' | 'hold' | 'take_out' | 'put_down' | 'phone_ear' | 'phone_dial' | 'phone_look' | 'phone_handset' | 'none';
export const HOLD_KINDS: HoldKind[] = ['carry', 'hold', 'take_out', 'put_down', 'phone_ear', 'phone_dial', 'phone_look', 'phone_handset', 'none'];
/** How long a change of hold takes when the plan does not say (frames at 30 fps). */
export const HOLD_LEN: Record<HoldKind, number> = {
    carry: 12, hold: 10, take_out: 36, put_down: 30, phone_ear: 14, phone_dial: 12, phone_look: 12, phone_handset: 14, none: 12,
};
export type Hand = 'left' | 'right';
/** put_down: the hand reaches the surface and lets go at this share of the move, then comes back. */
export const PUT_RELEASE = 0.6;
/** A hold at a frame: what, which hand, frames since it began and how long the change takes, and what came before. */
export type HoldState = {
    kind: HoldKind; prop?: string; hand: Hand; frame: number; len: number;
    /** put_down: the surface's height, 0-1 of the figure's height above the floor (a table: about 0.42), and where on
     *  it (rig units across; RigActor turns the plan's stage x into this). The hand lets go at PUT_RELEASE of the move
     *  and comes back to the body. */
    surface?: number; atX?: number;
    /** take_out: from the pocket (default) or from what the other hand holds (a watch out of an envelope). */
    from?: 'pocket' | 'other_hand';
    /** The other hand's prop while it holds one (take_out from an envelope; phone_dial's phone is the main prop). */
    other?: string;
    prev?: { kind: HoldKind; prop?: string; hand: Hand; surface?: number; other?: string } | null;
};
/** A prop drawn at the hand: the picture (any React node), its size (0-1 of the figure's height) and where the hand
 *  grips it (0-1 of its own box; default its middle). `upright` keeps it level (a cup) instead of turning with the hand. */
export type HeldProp = { node: React.ReactNode; size: Pt; grip?: Pt; upright?: boolean;
    /** Hub batch 5: a phone holds like one (default: from the prop's name: phone, mobile, cell → mobile; handset,
     *  landline, receiver, telephone → handset). */
    kind?: PropKind };
/** What a held prop is, for how the hands hold it (hub batch 5). */
export type PropKind = 'mobile' | 'handset' | 'other';
/** A prop's kind from its name (a plan's prop key: "phone", "grave_handset", "desk_telephone"). */
export const propKindOf = (name: string | undefined, given?: PropKind | null): PropKind => {
    if (given) return given;
    const t = ` ${(name || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ')} `;
    if (/ (handset|landline|receiver|telephone|rotary|payphone|desk ?phone) /.test(t)) return 'handset';
    if (/ (phone|phones|mobile|cell|cellphone|smartphone|iphone) /.test(t)) return 'mobile';
    return 'other';
};
/** The hold a prop really gets: a phone held or carried is looked at; a handset at the ear is a handset (hub batch 5). */
export const holdKindFor = (kind: HoldKind, prop: PropKind): HoldKind => {
    if (prop === 'handset' && (kind === 'phone_ear' || kind === 'hold' || kind === 'carry')) return 'phone_handset';
    if (prop === 'mobile' && (kind === 'hold' || kind === 'carry')) return 'phone_look';
    if (prop === 'mobile' && kind === 'phone_handset') return 'phone_ear';
    return kind;
};
/** Facing us, an arm raised to the head is drawn this much shorter at most (it comes toward the camera). */
export const FORESHORTEN = 0.4;
/** Facing us, the forearm of a hand holding a phone up to look at it is drawn this much shorter (it points at us). */
export const FORESHORTEN_LOOK = 0.5;
/** 13 Dec 2026: where a hand holds a prop that names no grip (0-1 across it): near its edge, so most of it shows. */
export const ONE_HAND_GRIP_X = 0.22;
const inHand0 = (bone: string): boolean => bone.startsWith('hand');
const PHONE_KINDS = new Set<HoldKind>(['phone_ear', 'phone_dial', 'phone_look', 'phone_handset']);
const AT_HEAD = new Set<HoldKind>(['phone_ear', 'phone_handset']);
/** Where a held prop is this frame (rig units), its turn (degrees), how visible (0-1) and which bones it is drawn under. */
export type HeldPlacement = {
    prop: string; at: Pt; angle: number; opacity: number; under: string[]; size: Pt; grip: Pt;
    /** One hand: drawn right after this hand's bone (over the fingers; a far hand's prop stays behind the body). */
    after?: string;
    /** put_down: let go this frame (the prop stays where it was put). */
    released: boolean;
};

const ARM = { right: ['upper_arm_r', 'forearm_r', 'hand_r'], left: ['upper_arm_l', 'forearm_l', 'hand_l'] } as const;
const otherHand = (h: Hand): Hand => (h === 'right' ? 'left' : 'right');
const lerp2 = (a: Pt, b: Pt, t: number): Pt => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
const pieceCenter = (rig: CutoutRig, pb: PlacedBone): Pt => {
    const pd = rig.pieces[pb.piece];
    return pd ? applyAffine(pb.image, pd.size[0] / 2, pd.size[1] / 2) : [pb.frame[4], pb.frame[5]];
};
/** The box a placed piece covers (rig units). */
const pieceBox = (rig: CutoutRig, pb: PlacedBone): Box => {
    const pd = rig.pieces[pb.piece];
    if (!pd) return [pb.frame[4], pb.frame[5], pb.frame[4], pb.frame[5]];
    const cs = [[0, 0], [pd.size[0], 0], [0, pd.size[1]], [pd.size[0], pd.size[1]]].map(([x, y]) => applyAffine(pb.image, x, y));
    return [Math.min(...cs.map((c) => c[0])), Math.min(...cs.map((c) => c[1])), Math.max(...cs.map((c) => c[0])), Math.max(...cs.map((c) => c[1]))];
};
/** A rig that can hold things: both arms with a hand. */
export const canHold = (rig: CutoutRig, view: string): boolean => {
    const ids = new Set((rig.views[view]?.bones || []).map((b) => b.id));
    return [...ARM.right, ...ARM.left].every((b) => ids.has(b));
};

/** Two-bone IK of one arm: the hand's middle lands on `target` (rig units); the hand keeps its angle to the forearm. */
export const solveArm = (rig: CutoutRig, view: string, angles: Record<string, number>, hand: Hand, target: Pt, opts: {
    states?: Record<string, string>; mirror?: Record<string, boolean>; grow?: Record<string, Pt>; offset?: Pt; bend?: 1 | -1;
    /** Which elbow side wins (higher = better): outward when facing the camera, down when side-on. Always the same
     *  rule, so the elbow never flips from one frame to the next. */
    prefer?: (elbow: Pt) => number;
} = {}): Record<string, number> => {
    const [b1, b2, h] = ARM[hand];
    const placed = rigPose(rig, view, { angles, states: opts.states, mirror: opts.mirror, grow: opts.grow, offset: opts.offset });
    const pd = rig.pieces[placed[h].piece];
    const tip: Pt = pd ? [pd.size[0] / 2, pd.size[1] / 2] : [0, 0];
    // solveReach wants the target on a piece: hand it a 1x1 "piece" at the target through the root bone's frame
    const u = placed[b1].frame, f = placed[b2].frame;
    const [sx, sy] = [u[4], u[5]];
    const [ex, ey] = [f[4], f[5]];
    const tp = applyAffine(placed[h].image, tip[0], tip[1]);
    const thU = deg(u), thF = deg(f);
    const l1 = Math.hypot(ex - sx, ey - sy);
    const phi1 = (Math.atan2(ey - sy, ex - sx) * 180) / Math.PI - thU;
    const l2 = Math.hypot(tp[0] - ex, tp[1] - ey);
    const phi2 = (Math.atan2(tp[1] - ey, tp[0] - ex) * 180) / Math.PI - thF;
    let d = Math.hypot(target[0] - sx, target[1] - sy);
    d = Math.min(Math.max(d, Math.abs(l1 - l2) + 1e-6), l1 + l2 - 1e-6);
    const psi = (Math.atan2(target[1] - sy, target[0] - sx) * 180) / Math.PI;
    const beta = (Math.acos(Math.max(-1, Math.min(1, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)))) * 180) / Math.PI;
    let best: [number, number, number] | null = null;
    for (const sgn of opts.bend ? [opts.bend] : [1, -1]) {
        const dir1 = psi + sgn * beta;
        const ex2 = sx + l1 * Math.cos((dir1 * Math.PI) / 180), ey2 = sy + l1 * Math.sin((dir1 * Math.PI) / 180);
        const dir2 = (Math.atan2(target[1] - ey2, target[0] - ex2) * 180) / Math.PI;
        const d1 = wrap180(dir1 - phi1 - thU);
        const d2 = wrap180(dir2 - phi2 - (dir1 - phi1) - (thF - thU));
        const cost = opts.prefer ? -opts.prefer([ex2, ey2]) : Math.abs(d1) + Math.abs(d2);
        if (!best || cost < best[0]) best = [cost, d1, d2];
    }
    const out = { ...angles };
    out[b1] = (out[b1] || 0) + (best as [number, number, number])[1];
    out[b2] = (out[b2] || 0) + (best as [number, number, number])[2];
    return out;
};

/** The body's measures this frame (rig units): shoulders, arm length, the middle, the head's box, the hips. */
const bodyOf = (rig: CutoutRig, placed: Record<string, PlacedBone>) => {
    const S = { right: [placed.upper_arm_r.frame[4], placed.upper_arm_r.frame[5]] as Pt, left: [placed.upper_arm_l.frame[4], placed.upper_arm_l.frame[5]] as Pt };
    const len = (h: Hand) => {
        const [b1, b2, hd] = ARM[h];
        const e: Pt = [placed[b2].frame[4], placed[b2].frame[5]];
        return Math.hypot(e[0] - placed[b1].frame[4], e[1] - placed[b1].frame[5]) + Math.hypot(...(pieceCenter(rig, placed[hd]).map((v, i) => v - e[i]) as [number, number]));
    };
    const L = (len('right') + len('left')) / 2;
    const mid = lerp2(S.right, S.left, 0.5);
    const head = placed.head ? pieceBox(rig, placed.head) : ([mid[0] - L * 0.2, mid[1] - L * 0.6, mid[0] + L * 0.2, mid[1] - L * 0.1] as Box);
    const hip = (h: Hand): Pt => {
        const t = placed[h === 'right' ? 'thigh_r' : 'thigh_l'];
        return t ? [t.frame[4], t.frame[5]] : [S[h][0], S[h][1] + L * 0.9];
    };
    return { S, L, mid, head, hip };
};

/** Where each hand goes for a hold (rig units), and where the prop is gripped. `fwd` = the way the figure faces in rig
 *  units (+1 / -1) in a side view, 0 when it faces the camera. */
/** A spot on a surface the hand can really reach from its shoulder: the same height, moved toward the body until it is
 *  within 0.97 of the arm's length (a figure does not bend: walk it to the table first). */
export const withinReach = (shoulder: Pt, p: Pt, L: number): Pt => {
    const R = 0.97 * L;
    const dx = p[0] - shoulder[0], dy = p[1] - shoulder[1];
    if (Math.hypot(dx, dy) <= R) return p;
    if (Math.abs(dy) >= R) return [shoulder[0] + Math.sign(dx) * R * 0.15, p[1]];
    return [shoulder[0] + Math.sign(dx || 1) * Math.sqrt(R * R - dy * dy), p[1]];
};

// ---- hub batch 5: phones at the ear, in the hand, and a landline handset; never over the eyes or the mouth

/** The face this frame (rig units): each eye's box, the mouth's box, the eye line, the mouth's middle, the jaw and the
 *  head's box — from the face bones (a box is the piece's, trimmed of the margin it was cut with), else guessed from
 *  the head. */
export type FaceMeasure = { eyes: Box[]; mouth: Box; head: Box; eyeY: number; eyeTop: number; mouthY: number; jawY: number; eyeW: number; eyeH: number; mouthW: number };
/** Pieces are cut with a margin around the drawing: a face piece's drawn part is its box less this share each side. */
export const FACE_TRIM = 0.12;
const trimBox = (bx: Box, t = FACE_TRIM): Box => {
    const w = bx[2] - bx[0], h = bx[3] - bx[1];
    return [bx[0] + t * w, bx[1] + t * h, bx[2] - t * w, bx[3] - t * h];
};
export const faceMeasure = (rig: CutoutRig, placed: Record<string, PlacedBone>): FaceMeasure => {
    const has = (b: string) => !!(placed[b] && rig.pieces[placed[b].piece]);
    const head: Box = has('head') ? pieceBox(rig, placed.head) : (() => {
        const S = [placed.upper_arm_r.frame, placed.upper_arm_l.frame];
        const mx = (S[0][4] + S[1][4]) / 2, my = (S[0][5] + S[1][5]) / 2, w = Math.abs(S[0][4] - S[1][4]) || 40;
        return [mx - 0.45 * w, my - 1.1 * w, mx + 0.45 * w, my - 0.15 * w] as Box;
    })();
    const hw = head[2] - head[0], hh = head[3] - head[1], hx = (head[0] + head[2]) / 2;
    let eyes = ['eye_r', 'eye_l'].filter(has).map((b) => trimBox(pieceBox(rig, placed[b])));
    if (!eyes.length) eyes = [-1, 1].map((sg) => [hx + sg * 0.18 * hw - 0.07 * hw, head[1] + 0.42 * hh, hx + sg * 0.18 * hw + 0.07 * hw, head[1] + 0.52 * hh] as Box);
    const mouth: Box = has('mouth') ? trimBox(pieceBox(rig, placed.mouth)) : [hx - 0.12 * hw, head[1] + 0.68 * hh, hx + 0.12 * hw, head[1] + 0.76 * hh];
    const eyeY = eyes.reduce((a, e) => a + (e[1] + e[3]) / 2, 0) / eyes.length;
    const eyeTop = Math.min(...eyes.map((e) => e[1]));
    const eyeW = eyes.reduce((a, e) => a + e[2] - e[0], 0) / eyes.length;
    const eyeH = eyes.reduce((a, e) => a + e[3] - e[1], 0) / eyes.length;
    const mouthY = (mouth[1] + mouth[3]) / 2;
    const span = Math.max(1e-6, mouthY - eyeY);
    const jawY = Math.max(mouth[3] + 0.08 * span, Math.min(mouthY + 0.95 * span, head[3]));
    return { eyes, mouth, head, eyeY, eyeTop, mouthY, jawY, eyeW, eyeH, mouthW: mouth[2] - mouth[0] };
};

const rotPt = (v: Pt, deg0: number): Pt => {
    const r = (deg0 * Math.PI) / 180, c = Math.cos(r), s0 = Math.sin(r);
    return [v[0] * c - v[1] * s0, v[0] * s0 + v[1] * c];
};
const addPt = (a: Pt, b: Pt): Pt => [a[0] + b[0], a[1] + b[1]];
/** The four corners of a turned rectangle: its middle, width, height (rig units) and turn (degrees, + = clockwise). */
export const rectCorners = (c: Pt, w: number, h: number, angle: number): Pt[] =>
    ([[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]] as Pt[]).map((v) => addPt(c, rotPt(v, angle)));
/** Does a turned rectangle overlap a box? (separating axes) */
export const rectHitsBox = (corners: Pt[], bx: Box): boolean => {
    const boxPts: Pt[] = [[bx[0], bx[1]], [bx[2], bx[1]], [bx[2], bx[3]], [bx[0], bx[3]]];
    const axes: Pt[] = [[1, 0], [0, 1], [corners[1][0] - corners[0][0], corners[1][1] - corners[0][1]], [corners[3][0] - corners[0][0], corners[3][1] - corners[0][1]]];
    for (const ax of axes) {
        const pr = (ps: Pt[]) => ps.map((q) => q[0] * ax[0] + q[1] * ax[1]);
        const a = pr(corners), b = pr(boxPts);
        if (Math.max(...a) <= Math.min(...b) || Math.max(...b) <= Math.min(...a)) return false;
    }
    return true;
};
/** A held prop's corners (rig units), from its placement and the figure's height in rig units. */
export const heldCorners = (hp: HeldPlacement, H: number): Pt[] => {
    const w = hp.size[0] * H, h = hp.size[1] * H;
    // `at` is the grip point; the middle is that far from it, turned with the prop
    const mid = addPt(hp.at, rotPt([(0.5 - hp.grip[0]) * w, (0.5 - hp.grip[1]) * h], hp.angle));
    return rectCorners(mid, w, h, hp.angle);
};
/** Which face parts a held prop covers ('eye_r', 'eye_l', 'mouth'): always none (hub batch 5's rule). */
export const propFaceOverlap = (hp: HeldPlacement, face: FaceMeasure, H: number): string[] => {
    const cs = heldCorners(hp, H);
    const out: string[] = [];
    face.eyes.forEach((e, i) => { if (rectHitsBox(cs, e)) out.push(i === 0 ? 'eye_r' : 'eye_l'); });
    if (rectHitsBox(cs, face.mouth)) out.push('mouth');
    return out;
};

/** Where a phone is held and where the hand is (rig units): its middle, turn, size and the hand's (and the other
 *  hand's) target. `fwd` = which way a side view faces (+1 / -1), 0 facing the camera; `o` = the hand's outside. */
type PhoneGeo = { center: Pt; angle: number; size: Pt; hand: Pt; other?: Pt };
const phoneGeo = (kind: HoldKind, hand: Hand, b: ReturnType<typeof bodyOf>, f: FaceMeasure, fwd: number, o: number, aspect: number, length: number): PhoneGeo => {
    const { S, L, mid } = b;
    const head = f.head, headW = head[2] - head[0];
    const margin = 0.3 * f.eyeW;
    if (kind === 'phone_ear' || kind === 'phone_handset') {
        // the mobile: its top at eye level, its bottom at the jaw, against the ear (beside the face facing us, behind
        // the eyes side-on); the hand cups it from behind and below
        const Lp = Math.max(f.jawY - f.eyeTop, 0.3 * (head[3] - head[1]));
        const Wp = Lp * Math.min(0.6, Math.max(0.3, aspect));
        let earX: number, clear: (x: number, w: number) => number;
        if (fwd === 0) {
            const eyeEdge = o > 0 ? Math.max(...f.eyes.map((e) => e[2])) : Math.min(...f.eyes.map((e) => e[0]));
            const headEdge = o > 0 ? head[2] : head[0];
            earX = eyeEdge + (headEdge - eyeEdge) * 0.8 + o * 0.1 * Wp;
            clear = (x, w) => (o > 0 ? Math.max(x, eyeEdge + w / 2 + margin) : Math.min(x, eyeEdge - w / 2 - margin));
        } else {
            const rear = fwd > 0 ? Math.min(...f.eyes.map((e) => e[0])) : Math.max(...f.eyes.map((e) => e[2]));
            earX = (head[0] + head[2]) / 2 - fwd * 0.1 * headW;
            earX = fwd > 0 ? Math.max(earX, head[0] + 0.3 * Wp) : Math.min(earX, head[2] - 0.3 * Wp);
            clear = (x, w) => (fwd > 0 ? Math.min(x, rear - w / 2 - margin) : Math.max(x, rear + w / 2 + margin));
        }
        const back = fwd === 0 ? o : -fwd;                    // away from the face
        if (kind === 'phone_ear') {
            const angle = fwd === 0 ? o * 8 : -fwd * 12;       // its top leans back a little
            const center: Pt = [clear(earX, Wp * 1.15), f.eyeTop + Lp / 2];
            return { center, angle, size: [Wp, Lp], hand: addPt(center, rotPt([back * 0.32 * Wp, 0.2 * Lp], angle)) };
        }
        // the handset: earpiece on the ear (a little under the eye line), mouthpiece near the mouth along the jaw,
        // just under and behind its corner (never over it)
        const E: Pt = [clear(earX, Wp * 1.3), f.eyeY + 0.35 * (f.mouthY - f.eyeY)];
        const mx = fwd === 0 ? (o > 0 ? f.mouth[2] : f.mouth[0]) + o * 0.1 * f.mouthW : (f.mouth[0] + f.mouth[2]) / 2 - fwd * 0.2 * f.mouthW;
        const Mp: Pt = [mx, f.mouth[3] + 0.45 * Math.max(0, f.jawY - f.mouth[3]) + 0.1 * (f.jawY - f.eyeY)];
        const d: Pt = [Mp[0] - E[0], Mp[1] - E[1]];
        const len = Math.hypot(d[0], d[1]) || 1;
        const Lh = len * 1.55, Wh = Lh * Math.min(0.42, Math.max(0.24, aspect));
        const angle = (Math.atan2(-d[0], d[1]) * 180) / Math.PI;        // its top (the earpiece) toward the ear
        const center: Pt = [(E[0] + Mp[0]) / 2, (E[1] + Mp[1]) / 2];
        return { center, angle, size: [Wh, Lh], hand: addPt(center, rotPt([back * 0.55 * Wh, 0.06 * Lh], angle)) };
    }
    // phone_look / phone_dial: one hand at chest height, the screen toward the face; the other arm relaxed (or its
    // finger on the screen)
    const Lp = length, Wp = Lp * Math.min(0.6, Math.max(0.3, aspect));
    let handAt: Pt, angle: number;
    if (fwd === 0) {
        handAt = [S[hand][0] + (mid[0] - S[hand][0]) * 0.55, mid[1] + L * 0.4];
        angle = -o * 6;
    } else {
        const sh = lerp2(S.right, S.left, 0.5);
        handAt = [sh[0] + fwd * L * 0.42, sh[1] + L * 0.36];
        angle = fwd * 35;                                   // its top tips away, the screen up toward the eyes
    }
    const center = addPt(handAt, rotPt([0, -0.22 * Lp], angle));
    const geo: PhoneGeo = { center, angle, size: [Wp, Lp], hand: handAt };
    if (kind === 'phone_dial') {
        const oo = fwd === 0 ? -o : fwd;
        geo.other = addPt(center, rotPt([oo * 0.32 * Wp, 0.08 * Lp], angle));
    }
    return geo;
};

/** A phone (or handset) moved off the eyes and mouth: pushed away from the face a little at a time until it is clear. */
const clearOfFace = (g: PhoneGeo, kind: HoldKind, f: FaceMeasure, fwd: number, o: number): PhoneGeo => {
    const away: Pt = fwd === 0 ? [o, kind === 'phone_handset' ? 0.6 : 0.15] : [-fwd, kind === 'phone_handset' ? 0.6 : 0.15];
    const n = Math.hypot(away[0], away[1]);
    const step = 0.05 * g.size[1];
    let out = g;
    for (let i = 0; i < 30; i++) {
        const cs = rectCorners(out.center, out.size[0], out.size[1], out.angle);
        if (!f.eyes.some((e) => rectHitsBox(cs, e)) && !rectHitsBox(cs, f.mouth)) break;
        const dv: Pt = [(away[0] / n) * step, (away[1] / n) * step];
        out = { ...out, center: addPt(out.center, dv), hand: addPt(out.hand, dv), other: out.other ? addPt(out.other, dv) : undefined };
    }
    return out;
};

const holdTargets = (kind: HoldKind, hand: Hand, b: ReturnType<typeof bodyOf>, fwd: number, opts: {
    propW?: number; surfaceY?: number; atX?: number; base: Record<Hand, Pt>; face?: FaceMeasure; aspect?: number; length?: number;
}): { hands: Partial<Record<Hand, Pt>>; grip: Pt | null; phone?: PhoneGeo } => {
    const { S, L, mid } = b;
    const out = (h: Hand) => Math.sign(S[h][0] - mid[0]) || (h === 'right' ? -1 : 1);       // which way is "outside" for that hand
    if (kind === 'none') return { hands: { right: opts.base.right, left: opts.base.left }, grip: null };
    if (PHONE_KINDS.has(kind) && opts.face) {
        const g = clearOfFace(phoneGeo(kind, hand, b, opts.face, fwd, out(hand), opts.aspect ?? 0.5, opts.length ?? 0.08 * L), kind, opts.face, fwd, out(hand));
        const hands: Partial<Record<Hand, Pt>> = { [hand]: g.hand };
        if (g.other) hands[otherHand(hand)] = g.other;
        return { hands, grip: g.center, phone: g };
    }
    if (fwd === 0) {
        // facing the camera: "forward" reads as up and toward the middle
        if (kind === 'carry') {
            const sw = Math.abs(S.right[0] - S.left[0]);
            const half = Math.max(sw * 0.5, (opts.propW || 0) / 2);
            const y = mid[1] + L * 0.66;
            return { hands: { right: [mid[0] + out('right') * half, y], left: [mid[0] + out('left') * half, y] }, grip: [mid[0], y] };
        }
        const chest: Pt = [S[hand][0] + (mid[0] - S[hand][0]) * 0.45, mid[1] + L * 0.5];
        if (kind === 'put_down') {
            const p = withinReach(S[hand], [opts.atX ?? S[hand][0] + (mid[0] - S[hand][0]) * 0.3, opts.surfaceY ?? mid[1] + L * 0.9], L);
            return { hands: { [hand]: p }, grip: p };
        }
        return { hands: { [hand]: chest }, grip: chest };                      // hold, take_out's end
    }
    // a side view: forward is fwd; both shoulders are almost one point
    const sh = lerp2(S.right, S.left, 0.5);
    if (kind === 'carry') {
        const c: Pt = [sh[0] + fwd * L * 0.5, sh[1] + L * 0.58];
        return { hands: { right: [c[0] + fwd * L * 0.04, c[1]], left: [c[0] - fwd * L * 0.04, c[1]] }, grip: c };
    }
    const chest: Pt = [sh[0] + fwd * L * 0.45, sh[1] + L * 0.42];
    if (kind === 'put_down') {
        const p = withinReach(S[hand], [opts.atX ?? sh[0] + fwd * L * 0.7, opts.surfaceY ?? sh[1] + L * 0.85], L);
        return { hands: { [hand]: p }, grip: p };
    }
    return { hands: { [hand]: chest }, grip: chest };
};

const holdsProp = (k: HoldKind) => k !== 'none';

/**
 * The arms of a hold (hub batch 3): new angles for the arm bones on top of `angles` (the walk, the idle, a gesture),
 * and where the props are. Pure, so tests and previews compute exactly what is drawn.
 */
export const holdPose = (rig: CutoutRig, view: string, angles: Record<string, number>, hold0: HoldState, opts: {
    states?: Record<string, string>; mirror?: Record<string, boolean>; grow?: Record<string, Pt>; offset?: Pt;
    facing?: 'front' | 'left' | 'right'; ground: number; figureHeight: number; propSize?: (prop: string) => Pt | null;
    /** Hub batch 5: what a prop is (a phone holds like one); default from its name. */
    propKind?: (prop: string) => PropKind | null;
    /** Hub batch 5: where the hand grips a prop (0-1 of its box; a lantern by its handle); default its middle. */
    propGrip?: (prop: string) => Pt | null;
}): { angles: Record<string, number>; placements: HeldPlacement[]; front: string[]; states: Record<string, string>; grow: Record<string, Pt> } => {
    if (!canHold(rig, view)) return { angles, placements: [], front: [], states: {}, grow: {} };
    const pk = (p?: string) => propKindOf(p, p && opts.propKind ? opts.propKind(p) : null);
    const fwd = rig.views[view].faces === 'camera' ? 0 : (opts.facing === 'left' ? -1 : 1);
    const draw = rig.views[view].draw;
    const torsoAt = draw.indexOf('torso');
    // hub batch 5: a phone holds like a phone; side-on, a phone at the head or looked at is in the near hand
    const nearHand = (h: Hand): Hand => {
        if (fwd === 0) return h;
        const near = (x: Hand) => draw.indexOf(ARM[x][2]) > torsoAt;
        return !near(h) && near(otherHand(h)) ? otherHand(h) : h;
    };
    const fix = <T extends { kind: HoldKind; prop?: string; hand: Hand }>(x: T): T => {
        const kind = holdKindFor(x.kind, pk(x.prop));
        return { ...x, kind, hand: AT_HEAD.has(kind) || kind === 'phone_look' || kind === 'phone_dial' ? nearHand(x.hand) : x.hand };
    };
    const hold = fix(hold0);
    // the hand that holds something grips it (the rig's grip hand, else its fist, for a phone)
    const handSlot = (h: Hand) => {
        const bd = rig.views[view].bones.find((x) => x.id === ARM[h][2]);
        return bd && bd.slot ? rig.slots[bd.slot] : undefined;
    };
    const gripState = (h: Hand, kind: HoldKind): string | null => {
        const sl = handSlot(h);
        if (!sl || kind === 'none' || kind === 'put_down') return null;
        if (sl.states.includes('grip')) return 'grip';
        // 13 Dec 2026: a cup, a torch, a book held in one hand closes the hand too (an open palm under a cup read as
        // the cup floating over the hand); only a carried box keeps the hands open, flat under it
        return (PHONE_KINDS.has(kind) || kind === 'hold' || kind === 'take_out') && sl.states.includes('fist') ? 'fist' : null;
    };
    const handStates: Record<string, string> = {};
    const u = Math.min(1, Math.max(0, (hold.frame + 1) / Math.max(1, hold.len)));
    const prev0 = hold.prev && hold.prev.kind !== 'put_down' ? fix(hold.prev) : null;
    // the hand closes on the prop halfway through the move; a hand that already held something keeps its grip until
    // then, and keeps it while the prop goes back into the pocket
    if (prev0 && holdsProp(prev0.kind) && (hold.kind === 'none' ? u < 0.7 : u <= 0.5 || prev0.hand !== hold.hand)) {
        const g = gripState(prev0.hand, prev0.kind);
        if (g && (hold.kind === 'none' || u <= 0.5)) handStates[ARM[prev0.hand][2]] = g;
    }
    if (holdsProp(hold.kind) && u > 0.5) {
        const g = gripState(hold.hand, hold.kind);
        if (g) handStates[ARM[hold.hand][2]] = g;
    }
    const states = { ...(opts.states || {}), ...handStates };
    const po = { states, mirror: opts.mirror, grow: opts.grow, offset: opts.offset };
    const base = rigPose(rig, view, { angles, ...po });
    const b = bodyOf(rig, base);
    const face = faceMeasure(rig, base);
    const baseHands: Record<Hand, Pt> = { right: pieceCenter(rig, base.hand_r), left: pieceCenter(rig, base.hand_l) };
    const H = opts.figureHeight;
    const size = (p?: string): Pt => (p && opts.propSize && opts.propSize(p)) || (pk(p) === 'handset' ? [0.035, 0.11] : [0.12, 0.08]);
    const surfaceY = hold.surface !== undefined ? opts.ground - hold.surface * H : undefined;
    // a finished put_down left the prop behind: the hands start from the body
    const prev = hold.prev && hold.prev.kind !== 'put_down' ? fix(hold.prev) : { kind: 'none' as HoldKind, hand: hold.hand, other: hold.prev?.other };
    const targets = (k: HoldKind, hand: Hand, prop?: string, other?: string) => {
        const sz = size(prop);
        const t = holdTargets(k, hand, b, fwd, { propW: sz[0] * H * 0.92, surfaceY, atX: hold.atX, base: baseHands, face, aspect: sz[0] / Math.max(1e-6, sz[1]), length: sz[1] * H });
        // the other hand keeps holding its own prop (an envelope while the watch comes out of it)
        if (other && k !== 'carry' && k !== 'phone_dial' && k !== 'none') {
            const oh = otherHand(hand);
            t.hands[oh] = holdTargets('hold', oh, b, fwd, { base: baseHands }).hands[oh];
        }
        return t;
    };
    const from = targets(prev.kind, prev.hand, prev.prop, prev.other);
    const to = targets(hold.kind, hold.hand, hold.prop, hold.other);
    const e = smooth01(u);
    let out = { ...angles };
    // facing us, an arm raised to the head or holding a phone up comes toward the camera: its upper arm is drawn shorter
    // (foreshortened), so the elbow hangs DOWN in front of the body instead of jutting out at the shoulder
    const raised = (k: HoldKind) => AT_HEAD.has(k) || k === 'phone_look' || k === 'phone_dial';
    const growAt = (ev: number): Record<string, Pt> => {
        const g: Record<string, Pt> = {};
        if (fwd !== 0) return g;
        // each bone's weight: the hold it is coming to (eased in) plus the hold it is leaving (eased out)
        const uses = (k: HoldKind, hh: Hand, h: Hand) => raised(k) && (hh === h || (k === 'phone_dial' && otherHand(hh) === h));
        const weight = (h: Hand, atHead: boolean) => {
            const is = (k: HoldKind) => (atHead ? AT_HEAD.has(k) : k === 'phone_look' || k === 'phone_dial');
            const now0 = uses(hold.kind, hold.hand, h) && is(hold.kind), was = uses(prev.kind, prev.hand, h) && is(prev.kind);
            return now0 && was ? 1 : (now0 ? ev : 0) + (was ? 1 - ev : 0);
        };
        for (const h of ['right', 'left'] as Hand[]) {
            // at the head the upper arm comes toward us; holding a phone up to look at it, the forearm does
            for (const [bone, w0, amt] of [[ARM[h][0], weight(h, true), FORESHORTEN], [ARM[h][1], weight(h, false), FORESHORTEN_LOOK]] as Array<[string, number, number]>) {
                if (w0 <= 0) continue;
                const g0 = (opts.grow && opts.grow[bone]) || [1, 1];
                g[bone] = [g0[0], g0[1] * (1 - amt * w0)];
            }
        }
        return g;
    };
    // facing us, an arm raised to the head or holding a phone up comes toward the camera: its upper arm (or forearm) is
    // drawn shorter (foreshortened), so the elbow hangs DOWN in front of the body instead of jutting out at the shoulder
    const growArm = growAt(e);
    const withGrow = (g: Record<string, Pt>) => (Object.keys(g).length ? { ...po, grow: { ...(opts.grow || {}), ...g } } : po);
    // a move between two phone holds blends the two end poses' joint angles (each solved exactly), so an
    // elbow never flips on the way
    const phoneMove = PHONE_KINDS.has(hold.kind) && PHONE_KINDS.has(prev.kind);
    const poA = withGrow(growArm);
    for (const h of ['right', 'left'] as Hand[]) {
        const a = from.hands[h], z = to.hands[h];
        if (!a && !z) continue;                                        // this hand just does what the body does
        let p = lerp2(a || baseHands[h], z || baseHands[h], e);
        if (hold.kind === 'take_out' && h === hold.hand && u < 1) {
            // to the pocket (or to what the other hand holds), then up to hold it
            const src: Pt = hold.from === 'other_hand' && to.hands[otherHand(h)] ? to.hands[otherHand(h)] as Pt
                : [b.hip(h)[0] + Math.sign(b.S[h][0] - b.mid[0] || 1) * b.L * 0.12, b.hip(h)[1] + b.L * 0.12];
            p = u < 0.45 ? lerp2(a || baseHands[h], src, smooth01(u / 0.45)) : lerp2(src, z || baseHands[h], smooth01((u - 0.45) / 0.55));
        }
        const outward = Math.sign(b.S[h][0] - b.mid[0]) || (h === 'right' ? -1 : 1);
        const toHead = AT_HEAD.has(hold.kind) && h === hold.hand && !AT_HEAD.has(prev.kind);
        const fromHead = AT_HEAD.has(prev.kind) && h === prev.hand && !AT_HEAD.has(hold.kind);
        // at the head (a phone, a handset) the elbow stays DOWN, a little out; else outward facing us, down side-on
        const atHead = (AT_HEAD.has(hold.kind) && h === hold.hand) || (AT_HEAD.has(prev.kind) && h === prev.hand && hold.kind === 'none');
        const up = atHead || hold.kind === 'phone_look' || hold.kind === 'phone_dial';
        const prefer = up ? (el: Pt) => el[1] + (fwd === 0 ? 0.15 * outward * (el[0] - b.S[h][0]) : -0.3 * fwd * el[0])
            : fwd === 0 ? (el: Pt) => outward * (el[0] - b.S[h][0]) + 0.25 * el[1] : (el: Pt) => el[1] - 0.3 * fwd * el[0];
        let w = z ? 1 : 1 - e;
        if (hold.kind === 'put_down' && h === hold.hand) {
            // reach, let go, come back: from PUT_RELEASE the hand hands over to the body's own arm again
            const r = smooth01(Math.min(1, u / PUT_RELEASE));
            p = lerp2(a || baseHands[h], z || baseHands[h], r);
            if (u > PUT_RELEASE) w = 1 - smooth01((u - PUT_RELEASE) / (1 - PUT_RELEASE));
        }
        if ((toHead || fromHead) && !phoneMove && hold.kind !== 'take_out' && hold.kind !== 'put_down' && hold.kind !== 'carry') {
            // up to the head and back down: the two end poses' angles blended (each exact), the forearm turning the way
            // that takes the hand OUT, away from the face (a straight path passes the shoulder, where the folded arm
            // would whip round)
            const sa = a ? solveArm(rig, view, out, h, a, { ...withGrow(growAt(0)), prefer }) : angles;
            const sz = z ? solveArm(rig, view, out, h, z, { ...withGrow(growAt(1)), prefer }) : angles;
            const [ub, fb] = [ARM[h][0], ARM[h][1]];
            const du = wrap180((sz[ub] || 0) - (sa[ub] || 0));
            const dShort = wrap180((sz[fb] || 0) - (sa[fb] || 0));
            const dLong = dShort > 0 ? dShort - 360 : dShort + 360;
            const handOut = (df: number) => {
                const t = { ...out, [ub]: (sa[ub] || 0) + du * 0.5, [fb]: (sa[fb] || 0) + df * 0.5 };
                const pl = rigPose(rig, view, { angles: t, ...withGrow(growAt(0.5)) });
                const hc = pieceCenter(rig, pl[ARM[h][2]]);
                return fwd === 0 ? outward * (hc[0] - b.S[h][0]) : -fwd * (hc[0] - b.S[h][0]);
            };
            const df = handOut(dLong) > handOut(dShort) + 1e-6 ? dLong : dShort;
            out[ub] = (sa[ub] || 0) + du * e;
            out[fb] = (sa[fb] || 0) + df * e;
            continue;
        }
        if (phoneMove && hold.kind !== 'take_out' && hold.kind !== 'put_down') {
            const end = (q: Pt | undefined, g: Record<string, Pt>) => (q ? solveArm(rig, view, out, h, q, { ...withGrow(g), prefer }) : angles);
            const sa = end(a, growAt(0)), sz = end(z, growAt(1));
            for (const bone of ARM[h].slice(0, 2)) {
                const x0 = sa[bone] || 0, x1 = sz[bone] || 0;
                out[bone] = x0 + wrap180(x1 - x0) * e;
            }
            continue;
        }
        const solved = solveArm(rig, view, out, h, p, { ...poA, prefer });
        // a hand going back to the body hands over to the body's own arm (its swing comes back) as it arrives
        for (const bone of ARM[h].slice(0, 2)) out[bone] = (angles[bone] || 0) + ((solved[bone] || 0) - (angles[bone] || 0)) * w;
    }
    // looking at a phone side-on: the head tips down toward it
    const looks = (k: HoldKind) => k === 'phone_look' || k === 'phone_dial';
    if (fwd !== 0 && (looks(hold.kind) || looks(prev.kind))) {
        const wl = looks(hold.kind) ? (looks(prev.kind) ? 1 : e) : 1 - e;
        out.head = (out.head || 0) + fwd * 7 * wl;
    }
    // the props: at the grip hand (two hands: between them), level; drawn under the hands that are in front of the body
    const placed = rigPose(rig, view, { angles: out, ...poA });
    const now: Record<Hand, Pt> = { right: pieceCenter(rig, placed.hand_r), left: pieceCenter(rig, placed.hand_l) };
    const frontHands = (['hand_r', 'hand_l'] as const).filter((x) => draw.indexOf(x) > torsoAt);
    const placements: HeldPlacement[] = [];
    const after = (h: Hand) => ARM[h][2];
    const active = holdsProp(hold.kind);
    // a prop the last hold had in that hand and this one does not: back into the pocket (a fade, never a pop)
    if (prev.prop && holdsProp(prev.kind) && active && prev.prop !== hold.prop && prev.prop !== hold.other && u < 0.35) {
        placements.push({ prop: prev.prop, at: now[prev.hand], angle: 0, opacity: 1 - smooth01(u / 0.35), size: size(prev.prop), grip: [0.5, 0.6],
            under: [], after: after(prev.hand), released: false });
    }
    const kind = active ? hold.kind : prev.kind;
    const hand = active ? hold.hand : prev.hand;
    const prop = active ? hold.prop : prev.prop;
    const geo = (active ? to : from).phone;
    if (prop && holdsProp(kind) && PHONE_KINDS.has(kind) && geo) {
        // hub batch 5: the phone sits where its geometry says, carried by the hand (it moves with it on the way)
        // the phone stays in the hand: its offset from the hand, in its own frame, blended from the last phone hold
        const local = (g: PhoneGeo): Pt => rotPt([g.center[0] - g.hand[0], g.center[1] - g.hand[1]], -g.angle);
        const fromGeo = active && PHONE_KINDS.has(prev.kind) && from.phone && prev.prop === hold.prop ? from.phone : null;
        const angle = fromGeo ? fromGeo.angle + (geo.angle - fromGeo.angle) * e : geo.angle * (active ? e : 1 - e);
        const loc = fromGeo ? lerp2(local(fromGeo), local(geo), e) : local(geo);
        let opacity = 1;
        if (hold.kind === 'take_out') opacity = smooth01((u - 0.42) / 0.12);
        if (hold.kind === 'none') opacity = 1 - smooth01((u - 0.7) / 0.3);
        const gs = fromGeo ? lerp2(fromGeo.size, geo.size, e) : geo.size;
        const sz: Pt = [gs[0] / H, gs[1] / H];
        const at: Pt = addPt(now[hand], rotPt(loc, angle));
        // at the head the hand cups it from behind: drawn just under the hand; in front of the chest it lies in the hand
        placements.push({
            prop, at, angle, opacity, size: sz, grip: [0.5, 0.5], under: AT_HEAD.has(kind) ? [after(hand)] : [],
            after: AT_HEAD.has(kind) ? undefined : after(hand), released: false,
        });
    } else if (prop && holdsProp(kind)) {
        const two = kind === 'carry';
        let opacity = 1;
        if (hold.kind === 'take_out') opacity = smooth01((u - 0.42) / 0.12);      // it leaves the pocket: never a pop
        if (hold.kind === 'none') opacity = 1 - smooth01((u - 0.7) / 0.3);         // back into the pocket
        const angle = two && fwd === 0 ? (Math.atan2(now.left[1] - now.right[1], Math.abs(now.left[0] - now.right[0]) || 1e-6) * 180) / Math.PI : 0;
        let at = two ? lerp2(now.right, now.left, 0.5) : now[hand];
        if (hold.kind === 'put_down') {
            // it comes to rest ON the surface where the plan puts it (never let go in mid-air): the last part of the
            // reach eases it from the hand to that spot
            const rest = to.hands[hand] as Pt;
            at = u >= PUT_RELEASE ? rest : lerp2(at, rest, smooth01((u - PUT_RELEASE * 0.6) / (PUT_RELEASE * 0.4)));
        }
        placements.push({
            prop, at, angle, opacity, size: size(prop),
            // 13 Dec 2026: with no grip of its own, a prop in one hand is held near its edge (a mug by its side, a torch
            // by its end), so the fist covers a part of it and the rest shows, never the fist over its middle
            grip: two ? [0.5, 0.5] : hold.kind === 'put_down' ? [0.5, 1] : (opts.propGrip && opts.propGrip(prop)) || [ONE_HAND_GRIP_X, 0.55],
            // 13 Dec 2026 (Horror sample 4: the dad's tea cup sat on top of his hand): one hand holds a prop with its
            // fingers in FRONT of it: the prop is drawn just under the hand (over the forearm), so the hand wraps it
            under: two ? frontHands.slice() : [after(hand)],
            after: undefined, released: hold.kind === 'put_down' && u >= PUT_RELEASE,
        });
    }
    const other0 = active ? hold.other : prev.other;
    if (other0 && kind !== 'carry') {
        const oh = otherHand(hand);
        placements.push({ prop: other0, at: now[oh], angle: 0, opacity: hold.kind === 'none' ? 1 - smooth01((u - 0.7) / 0.3) : 1, size: size(other0),
            grip: [0.5, 0.6], under: [], after: after(oh), released: false });
    }
    // no prop ever covers the eyes or the mouth (on its way too): the least push away from the face's middle that
    // clears them (found by bisection, so it changes smoothly from frame to frame)
    const faceNow = faceMeasure(rig, placed);
    const fc: Pt = [(faceNow.eyes.reduce((a, x) => a + x[0] + x[2], 0) / (2 * faceNow.eyes.length) + (faceNow.mouth[0] + faceNow.mouth[2]) / 2) / 2,
        (faceNow.eyeY + faceNow.mouthY) / 2];
    for (const hp of placements) {
        if (hp.released || !propFaceOverlap(hp, faceNow, H).length) continue;
        const mid = heldCorners(hp, H).reduce((a, c) => [a[0] + c[0] / 4, a[1] + c[1] / 4] as Pt, [0, 0] as Pt);
        let dx = mid[0] - fc[0], dy = mid[1] - fc[1];
        if (Math.hypot(dx, dy) < 1e-6) { dx = fwd === 0 ? -1 : -fwd; dy = 0.3; }
        const n = Math.hypot(dx, dy);
        const at0 = hp.at, reach = (faceNow.head[2] - faceNow.head[0]) * 1.5;
        let lo = 0, hi = reach;
        const moved = (t: number): HeldPlacement => ({ ...hp, at: [at0[0] + (dx / n) * t, at0[1] + (dy / n) * t] });
        for (let it = 0; it < 18; it++) { const mm = (lo + hi) / 2; if (propFaceOverlap(moved(mm), faceNow, H).length) lo = mm; else hi = mm; }
        hp.at = moved(hi).at;
    }
    return { angles: out, placements, front: placements.some((p) => p.under.length && kind === 'carry') ? frontHands.slice() : [], states: handStates, grow: growArm };
};

/** Every file a rig character draws (to preload pictures in a browser). */
export const rigFiles = (m: RigManifest, character: string): string[] => {
    const c = m.parts[m.types[0].id] && m.parts[m.types[0].id][character];
    return c && c.rig ? Array.from(new Set(Object.values(c.rig.pieces).map((p) => p.file))) : [];
};

/** A held prop's box in the figure's px: its grip point on the hand, its size (0-1 of the figure's height) and its turn. */
export const heldPropBox = (hp: HeldPlacement, K: Affine, figureHeightPx: number, mirrored: boolean) => {
    const [gx, gy] = applyAffine(K, hp.at[0], hp.at[1]);
    const w = hp.size[0] * figureHeightPx, h = hp.size[1] * figureHeightPx;
    const grip: Pt = mirrored ? [1 - hp.grip[0], hp.grip[1]] : hp.grip;
    return { left: gx - grip[0] * w, top: gy - grip[1] * h, width: w, height: h, gx, gy, angle: mirrored ? -hp.angle : hp.angle, origin: grip };
};
const HeldPropView = ({ p, def, K, heightPx, mirrored }: { p: HeldPlacement; def: HeldProp; K: Affine; heightPx: number; mirrored: boolean }): React.ReactElement => {
    const bx = heldPropBox(p, K, heightPx, mirrored);
    return (
        <div data-held={p.prop} style={{
            position: 'absolute', left: bx.left, top: bx.top, width: bx.width, height: bx.height, opacity: p.opacity,
            transform: `rotate(${bx.angle}deg)`, transformOrigin: `${bx.origin[0] * 100}% ${bx.origin[1] * 100}%`,
        }}>{def.node}</div>
    );
};

/** Hub batch 5: a character's own prop's size as a HeldProp's (0-1 of the figure's height), or null. */
export const ownPropSize = (m: RigManifest, rig: CutoutRig, prop: string): Pt | null => {
    const pr = rig.props && rig.props[prop];
    if (!pr) return null;
    const H = m.families[Object.keys(m.families)[0]].view[3];
    return [pr.size[0] / H, pr.size[1] / H];
};

/** A rig character: its pieces drawn as pictures, each placed by the rig's forward kinematics, in draw order. */
const RigCutoutFigure = (props: RigFigureProps): React.ReactElement => {
    const {
        manifest: m, frame, parts, flip = false, tint, seed = 1, height = 900, style, silhouette, debug = false, uid: rawUid,
        assetUrl, Img = PlainImg,
    } = props;
    if (!assetUrl) throw new RigError(`${m.library}: a rig library needs assetUrl (LibraryRig passes the bundled files; the Hub passes its copies)`);
    const uid = 'rig' + rawUid.replace(/[^a-zA-Z0-9]/g, '');
    const { rig } = rigOf(m, parts);
    const st = rigFrameState(m, {
        parts, frame, view: props.view, action: props.action, actionFrame: props.actionFrame, actionStep: props.actionStep,
        actionEnd: props.actionEnd, expression: props.expression, blink: props.blink, speech: props.speech, lipSync: props.lipSync,
        talking: props.talking, sway: props.sway, seed, fps: props.fps, gaitPose: props.gaitPose, gaitStyle: props.gaitStyle, lookAt: props.lookAt, puppet: props.puppet,
        hold: props.hold, propSize: (p) => (props.heldProps && props.heldProps[p] ? props.heldProps[p].size : ownPropSize(m, rig, p)),
        propKind: (p) => (props.heldProps && props.heldProps[p] ? props.heldProps[p].kind || null : null),
        propGrip: (p) => (props.heldProps && props.heldProps[p] ? props.heldProps[p].grip || null : (rig.props && rig.props[p] && rig.props[p].grip) || null),
    });
    const view = rig.views[st.view];
    const fam = m.families[Object.keys(m.families)[0]];
    const [vx, vy, vw, vh] = fam.view;
    const k = height / vh;
    const w = vw * k;
    // a camera-facing view is never mirrored (its badge stays on its side)
    const mirrored = flip && view.faces === 'side';
    const K: Affine = mirrored ? [-k, 0, 0, k, w + vx * k, -vy * k] : [k, 0, 0, k, -vx * k, -vy * k];
    const placed = rigPose(rig, st.view, { angles: st.angles, states: st.states, mirror: st.mirror, grow: st.grow, offset: [st.dx || 0, view.shift + st.dy], nudge: st.nudge });
    const fid = `${uid}-f`;
    let filter: React.ReactNode = null;
    // the filter region is the whole stage around the figure box, not the default box + 10 %: a gesture
    // (a clipboard held out, a pointing arm) reaches past the box and would be cut off by the tint
    const region = { x: '-100%', y: '-25%', width: '300%', height: '150%' };
    if (silhouette) {
        filter = (
            <filter id={fid} colorInterpolationFilters="sRGB" {...region}>
                <feFlood floodColor={silhouette} result="c" />
                <feComposite in="c" in2="SourceAlpha" operator="in" />
            </filter>
        );
    } else if (tint && m.tint) {
        const s = m.tint.strength ?? 0.3;
        filter = (
            <filter id={fid} colorInterpolationFilters="sRGB" {...region}>
                <feFlood floodColor={tint} result="c" />
                <feComposite in="c" in2="SourceAlpha" operator="in" result="m" />
                <feBlend in="m" in2="SourceGraphic" mode="multiply" result="b" />
                <feComposite in="b" in2="SourceGraphic" operator="arithmetic" k1={0} k2={s} k3={1 - s} k4={0} result="x" />
                <feComposite in="x" in2="SourceAlpha" operator="in" />
            </filter>
        );
    }
    // a prop bone (a scooter, a stove) is drawn only while a pose shows it
    const propBones = new Set(view.bones.filter((x) => x.prop).map((x) => x.id));
    const shown = new Set(st.show || []);
    const pieces = rigDrawOrder(view.draw, st.front).filter((bid) => !propBones.has(bid) || shown.has(bid)).map((bid) => {
        const b = placed[bid];
        const pd = rig.pieces[b.piece];
        if (!pd) throw new RigError(`${m.library}: no piece "${b.piece}" (bone ${bid})`);
        const M = mulAffine(K, b.image);
        const [pw, ph] = pd.size;
        const c = b.clip;
        const clip = !c ? undefined : typeof c[0] === 'number'
            ? `inset(${(c as Box)[1]}px ${pw - (c as Box)[2]}px ${ph - (c as Box)[3]}px ${(c as Box)[0]}px)`
            : `polygon(${(c as Pt[]).map(([x, y]) => `${x}px ${y}px`).join(', ')})`;
        // (hub batch 6: a tapered polygon clip fades too, to its fadeTo)
        const fadeEnd = c && typeof c[0] === 'number' ? (c as Box)[3] : b.fadeTo;
        const fade = b.fade && c && fadeEnd !== undefined
            ? `linear-gradient(to bottom, #000 ${fadeEnd - b.fade}px, transparent ${fadeEnd}px)` : undefined;
        const img = (
            <Img key={bid} src={assetUrl(pd.file)} alt="" style={{
                position: 'absolute', left: 0, top: 0, width: pw, height: ph, maxWidth: 'none', transformOrigin: '0 0',
                transform: `matrix(${M.map((v) => +v.toFixed(5)).join(',')})`, clipPath: clip,
                maskImage: fade, WebkitMaskImage: fade, maskSize: fade ? `${pw}px ${ph}px` : undefined, maskRepeat: fade ? 'no-repeat' : undefined,
            }} />
        );
        if (!b.ink || !b.ink.length) return img;
        // 12 Dec 2026: the cut sides inked in the drawing's line colour, in the piece's space, shown only where the piece
        // is drawn (masked by its own picture), so the line follows the cut and never hangs in the air
        const url = assetUrl(pd.file);
        return (
            <React.Fragment key={bid}>
                {img}
                <svg width={pw} height={ph} viewBox={`0 0 ${pw} ${ph}`} aria-hidden style={{
                    position: 'absolute', left: 0, top: 0, overflow: 'visible', transformOrigin: '0 0',
                    transform: `matrix(${M.map((v) => +v.toFixed(5)).join(',')})`,
                    maskImage: `url("${url}")`, WebkitMaskImage: `url("${url}")`, maskSize: `${pw}px ${ph}px`, WebkitMaskSize: `${pw}px ${ph}px`,
                    maskRepeat: 'no-repeat', WebkitMaskRepeat: 'no-repeat' }}>
                    {b.ink.map(([a, z], i) => <line key={i} x1={a[0]} y1={a[1]} x2={z[0]} y2={z[1]} stroke={INK_LINE} strokeWidth={b.inkWidth || 3} strokeLinecap="round" />)}
                </svg>
            </React.Fragment>
        );
    });
    // hub batch 3: a held prop at the hand, drawn under the hands in front of the body (a carried box) or over the hand
    for (const hp of st.held || []) {
        // the video's prop, else the character's own (hub batch 5: a lantern cut from its parts sheet)
        const own = rig.props && rig.props[hp.prop] && rig.pieces[rig.props[hp.prop].piece];
        const def = (props.heldProps && props.heldProps[hp.prop]) || (own ? {
            node: <Img src={assetUrl(own.file)} alt="" style={{ display: 'block', width: '100%', height: '100%' }} />,
            size: ownPropSize(m, rig, hp.prop) as Pt, grip: (rig.props as NonNullable<CutoutRig['props']>)[hp.prop].grip,
        } : undefined);
        if (!def || hp.released || hp.opacity <= 0.001) continue;
        const el = <React.Fragment key={`held-${hp.prop}`}><HeldPropView p={hp} def={def} K={K} heightPx={height} mirrored={mirrored} /></React.Fragment>;
        const at = hp.under.length ? pieces.findIndex((x) => hp.under.includes(String(x.key))) : -1;
        const af = hp.after ? pieces.findIndex((x) => String(x.key) === hp.after) : -1;
        if (at >= 0) pieces.splice(at, 0, el); else if (af >= 0) pieces.splice(af + 1, 0, el); else pieces.push(el);
    }
    return (
        <div style={{ position: 'relative', width: w, height, overflow: 'visible', ...style }} data-view={st.view} data-action={props.action || undefined}
            data-hold={props.hold ? props.hold.kind : undefined}>
            {filter ? <svg width={0} height={0} style={{ position: 'absolute' }} aria-hidden>{filter}</svg> : null}
            <div style={{ position: 'absolute', left: 0, top: 0, width: w, height, filter: filter ? `url(#${fid})` : undefined }}>{pieces}</div>
            {debug ? <div style={{ position: 'absolute', left: 0, right: 0, top: (fam.ground - vy) * k - 1, height: 2, background: '#E5484D' }} /> : null}
        </div>
    );
};

export const RigFigure = (props: RigFigureProps): React.ReactElement => {
    if (isFrames(props.manifest)) return <FramesFigure {...props} />;
    if (isRig(props.manifest)) return <RigCutoutFigure {...props} />;
    const {
        manifest: m, frame, parts, timeline, expression, talking = false, speech, blink = true, sway = 1, flip = false,
        tint, poseChange = 'fade', seed = 1, height = 900, style, silhouette, debug = false, uid: rawUid,
    } = props;
    const uid = 'rig' + rawUid.replace(/[^a-zA-Z0-9]/g, '');
    const L = m.library;
    const msway = m.sway || { pivot: '', cut: false, upper: [] as string[] };
    const root = rootType(m);
    const typeOf: Record<string, RigType> = Object.fromEntries(m.types.map((t) => [t.id, t]));
    const { cur, prev, since, next } = partsAt(parts, timeline, frame);
    const curRoot = need(m.parts[root.id], cur[root.id], root.id, L);
    const fam = need(m.families, curRoot.family || '', 'pose family', L);
    const [vx, vy, vw, vh] = fam.view;
    const clamp = (v: number) => Math.max(0, Math.min(1, v));

    // the face: blink swaps only the eyes; talking swaps only the mouth
    const faceId = faceFor(m, cur, expression);
    const blinking = blink && canBlink(m, faceId) && isBlinking(frame, seed);
    const mouth = faceId ? mouthAt(m, frame, faceId, speech, talking, seed, props.lipSync) : null;

    // paint: silhouette > tint > the art's own color
    const tintFills: Record<string, number> = (m.tint && m.tint.fills) || {};
    const paint: Paint = (fill) => {
        if (!fill || fill === 'none') return fill;
        if (silhouette) return silhouette;
        const f = fill.toUpperCase();
        if (tint && tintFills[f] !== undefined) return shade(tint.toUpperCase(), tintFills[f]);
        return fill;
    };

    // idle sway: the upper body leans and breathes about the hip; the tilting part tilts against it
    const ph = rand(`rig-sway-${seed}`) * Math.PI * 2;
    const lean = sway * fam.lean * Math.sin(frame / 34 + ph);
    const breathe = 1 + sway * 0.006 * Math.sin(frame / 21 + ph * 1.7);
    const tilt = -sway * 1.6 * Math.sin(frame / 41 + ph + 1.1);
    const leaning = new Set(msway.cut ? m.types.filter((t) => !t.root).map((t) => t.id) : (msway.upper || []));

    // pose change: squash at the hip, or fade the new pose in over the old
    let squash = 1;
    if (poseChange === 'squash' && prev && since < 2) squash = since === 0 ? 0.95 : 0.98;
    if (poseChange === 'squash' && next !== null && next - frame <= 2) squash = next - frame === 1 ? 0.95 : 0.98;
    const fading = poseChange === 'fade' && prev !== null && since < FADE;
    const inOpacity = fading ? clamp((since + 1) / 2) : 1;
    const outOpacity = fading ? 1 - clamp((since - 1) / (FADE - 2)) : 0;

    // a pose drawn shorter stands lower: the new pose starts at the old one's height and settles
    const dropOf = (ps: Record<string, string>) => need(m.parts[root.id], ps[root.id], root.id, L).drop || 0;
    let drop = dropOf(cur);
    if (prev !== null && since < SETTLE) {
        const t = clamp(since / SETTLE);
        drop = dropOf(prev) + (drop - dropOf(prev)) * (1 - (1 - t) ** 3);
    }

    const drawPart = (tid: string, pid: string, id: string): React.ReactNode => {
        const t = typeOf[tid];
        if (m.face && tid === m.face.type) {
            const own = need(m.parts[tid], pid, 'face', L);
            const eyes = blinking ? need(m.parts[tid], m.face.blink.face, 'face', L).eyes : own.eyes;
            const mouthD = own.mouth ? (need(m.parts[tid], mouth || pid, 'face', L).mouth || own.mouth) : '';
            // one path, as in the source: overlapping regions keep the even-odd fill of the original
            const d = [own.brows, eyes, own.nose, mouthD].filter(Boolean).join(' ');
            return <path d={d} fill={silhouette || own.fill} fillRule="evenodd" />;
        }
        const p = need(m.parts[tid], pid, t.label.toLowerCase(), L);
        return <Layers layers={p.layers || []} paint={paint} uid={id} />;
    };

    // one figure: its poseable parts at `poseOpacity`; the rest only on the current figure
    // (opaque, so a fade never shows two heads)
    const figure = (ps: Record<string, string>, key: string, poseOpacity: number, withFixed: boolean, dropY: number) => {
        const rp = need(m.parts[root.id], ps[root.id], root.id, L);
        const f = need(m.families, rp.family || '', 'pose family', L);
        const [hx, hy] = f.anchors[msway.pivot];
        const id = `${uid}-${key}`;
        const leanT = `rotate(${lean} ${hx} ${hy}) translate(0 ${hy}) scale(1 ${breathe}) translate(0 ${-hy})`;
        const [bx, by, bw, bh] = f.view;
        const big = Math.max(bw, bh);
        const items: React.ReactNode[] = [];
        for (const tid of m.draw_order) {
            const t = typeOf[tid];
            const pid = ps[tid];
            if (!pid) continue;
            if (!t.poseable && !withFixed) continue;
            const op = t.poseable ? poseOpacity : 1;
            const [ox, oy] = t.offset[rp.family || ''] || [0, 0];
            let tiltT = '';
            if (t.tilt_by) {
                const tt = typeOf[t.tilt_by];
                const [tx, ty] = tt.offset[rp.family || ''] || [0, 0];
                tiltT = `rotate(${tilt} ${tx + (tt.tilt ? tt.tilt.pivot[0] : 0)} ${ty + (tt.tilt ? tt.tilt.pivot[1] : 0)}) `;
            }
            const place = `translate(${ox} ${oy})`;
            if (t.root && msway.cut && f.anchors[msway.pivot]) {
                // the cut at the hip: the legs are clipped below it; the upper body is MASKED above it
                // (a mask cuts the finished group, so its fill and ink never blend into a seam) and
                // overlaps the legs by 18 units
                items.push(
                    <defs key={`${tid}-defs`}>
                        <mask id={`${id}-up`} maskUnits="userSpaceOnUse" x={bx - big} y={by - big} width={bw + 2 * big} height={hy + 18 - by + big}>
                            <rect x={bx - big} y={by - big} width={bw + 2 * big} height={hy + 18 - by + big} fill="#fff" />
                        </mask>
                        <clipPath id={`${id}-low`}><rect x={bx - big} y={hy} width={bw + 2 * big} height={by + bh + big - hy} /></clipPath>
                    </defs>,
                );
                // legs only when the pivot sits above the family's ground line (a bust is cut at its hip)
                if (hy < f.ground - 1) {
                    items.push(<g key={`${tid}-low`} clipPath={`url(#${id}-low)`} opacity={op}><g transform={place}>{drawPart(tid, pid, `${id}-${tid}-l`)}</g></g>);
                    items.push(<g key={`${tid}-up`} transform={leanT}><g mask={`url(#${id}-up)`} opacity={op}><g transform={place}>{drawPart(tid, pid, `${id}-${tid}-u`)}</g></g></g>);
                } else {
                    items.push(<g key={tid} transform={leanT} opacity={op}><g transform={place}>{drawPart(tid, pid, `${id}-${tid}`)}</g></g>);
                }
                continue;
            }
            const transform = `${leaning.has(tid) ? leanT + ' ' : ''}${tiltT}${place}`;
            items.push(<g key={tid} transform={transform} opacity={op === 1 ? undefined : op}>{drawPart(tid, pid, `${id}-${tid}`)}</g>);
        }
        return (
            <g key={key} transform={dropY ? `translate(0 ${dropY})` : undefined}>
                <g transform={`translate(0 ${hy}) scale(${2 - squash} ${squash}) translate(0 ${-hy})`}>{items}</g>
                {debug ? Object.entries(f.anchors).map(([n, [ax, ay]]) => <circle key={n} cx={ax} cy={ay} r={Math.max(bw, bh) / 160} fill={n === msway.pivot ? '#0090FF' : '#E5484D'} />) : null}
            </g>
        );
    };

    const w = (height * vw) / vh;
    return (
        <svg viewBox={`${vx} ${vy} ${vw} ${vh}`} width={w} height={height} style={{ overflow: 'visible', ...style }}>
            <g transform={flip ? `translate(${2 * vx + vw} 0) scale(-1 1)` : undefined}>
                {fading && prev ? figure(prev, 'old', outOpacity, false, dropOf(prev)) : null}
                {figure(cur, 'cur', inOpacity, true, drop)}
            </g>
        </svg>
    );
};

/** A character as the Hub stores it (ytch_characters; tools/characters.py writes these). */
export type CharacterSpec = {
    library: string; parts: Record<string, string>; poses?: Record<string, string[]>;
    expression?: string | null; tint?: string | null; seed?: number; flip?: boolean; sway?: number;
};

/** Check a character against its library: every required part, exact ids, poses in one outfit. Returns the problems. */
export const characterProblems = (m: RigManifest, c: CharacterSpec): string[] => {
    const out: string[] = [];
    for (const t of m.types) {
        const pid = c.parts[t.id];
        if (!pid) { if (!t.optional) out.push(`${t.label} is missing`); continue; }
        if (!m.parts[t.id][pid]) out.push(`${t.label}: "${pid}" is not in ${m.name}`);
    }
    for (const k of Object.keys(c.parts)) if (!m.types.some((t) => t.id === k)) out.push(`${m.name} has no part type "${k}"`);
    if (isRig(m)) {
        const ch = m.parts[m.types[0].id][c.parts[m.types[0].id]];
        if (ch && ch.rig && c.parts.view && !ch.rig.views[c.parts.view]) out.push(`${ch.name} has no view "${c.parts.view}"`);
        if (c.expression && !(ch && (ch.expressions || []).includes(c.expression))) out.push(`unknown expression "${c.expression}"`);
    } else if (c.expression && (!m.face || !m.face.expressions[c.expression])) out.push(`unknown expression "${c.expression}"`);
    if (c.tint && !/^#[0-9a-fA-F]{6}$/.test(c.tint)) out.push('the tint must be a #RRGGBB color');
    const root = rootType(m);
    const fams = new Set<string>();
    for (const t of m.types.filter((x) => x.poseable)) {
        const ids = Array.from(new Set([c.parts[t.id], ...((c.poses && c.poses[t.id]) || [])].filter(Boolean)));
        const outfits = new Set(ids.map((p) => m.parts[t.id][p] && m.parts[t.id][p].outfit));
        if (outfits.size > 1) out.push(`${t.label}: the poses wear different outfits (a character changes pose, never clothes)`);
        if (t.id === root.id) ids.forEach((p) => { const f = m.parts[t.id][p] && m.parts[t.id][p].family; if (f) fams.add(f); });
    }
    if (fams.size > 1 && !m.mix_families) out.push(`${m.name}: one family per character (${Array.from(fams).join(', ')})`);
    return out;
};

/** The part ids in the same outfit group as `pid` (the poses a character wearing it may change to). */
export const outfitMates = (m: RigManifest, typeId: string, pid: string): string[] => {
    const table = m.parts[typeId] || {};
    const group = table[pid] && table[pid].outfit;
    if (!group) return [pid];
    return Object.keys(table).filter((k) => table[k].outfit === group);
};

// ---------------------------------------------------------------- moving (every library)

export type Side = 'left' | 'right';
export type Gait = 'walk' | 'run';
/**
 * One move, `at` = the frame it should start (it waits for the move before it to finish).
 * `x` = where on the stage the figure's feet stand, 0 = left edge, 1 = right edge.
 */
export type Move =
    | { at: number; do: 'place'; x: number; face?: Side }
    | { at: number; do: 'enter'; from: Side; x: number; gait?: Gait }
    | { at: number; do: 'exit'; to: Side; gait?: Gait }
    | { at: number; do: 'walk_to' | 'run_to'; x: number }
    | { at: number; do: 'face'; dir: Side | 'front' }
    | { at: number; do: 'action'; action: string; frames?: number; x?: number }
    | { at: number; do: 'expression'; expression: string }
    /** Hub batch 3: what the hands hold from now on (no time of its own: the next move starts with it; `frames` = how
     *  long the change takes). */
    | { at: number; do: 'hold'; hold: HoldKind; prop?: string; hand?: Hand; frames?: number; surface?: number; from?: 'pocket' | 'other_hand'; other?: string;
        /** put_down: where on the stage it is set down (0-1; default in front of the figure). */
        x?: number }
    /** 4 Dec 2026 (rig libraries): a puppet pose from PUPPET_RECIPES (aim_gun, shoot_gun, drive, ride_bike, sit, sleep)
     *  for `frames`, its props drawn with it; `x` = where a ride ends (driving or cycling across); `puppet` adds to it. */
    | { at: number; do: 'puppet'; recipe: string; frames?: number; x?: number; puppet?: Puppet }
    /** 12 Dec 2026 (rig libraries): a FREE pose: keys Claude writes for this shot (FreePoseKey), eased into each other and
     *  in and out of what the figure did before; `x` = where it has travelled to by the end; `view` side | front | … */
    | { at: number; do: 'pose'; keys: FreePoseKey[]; frames?: number; x?: number; view?: string; props?: SceneProp[] };
export const MOVE_KINDS = ['place', 'enter', 'exit', 'walk_to', 'run_to', 'face', 'action', 'expression', 'hold', 'puppet', 'pose'] as const;

/** A turn: the figure flips through its middle over this many frames (never a one-frame pop). */
export const TURN_FRAMES = 6;
/** Parts libraries glide (no walk cycle): speed and step length in rendered heights, the step bob (heights) and the lean (degrees). */
export const GLIDE: Record<Gait, { speed: number; step: number; bob: number; lean: number }> = {
    walk: { speed: 0.8, step: 0.42, bob: 0.012, lean: 2.5 },
    run: { speed: 2.2, step: 0.75, bob: 0.028, lean: 7 },
};
const HOP_FRAMES = 21;
const HOP_HEIGHT = 0.22;
const HOLD_FRAMES = 45;
const RAMP = 6;

export type MotionContext = {
    manifest: RigManifest; parts: Record<string, string>; fps: number;
    /** Stage width and the figure's rendered height, in px. */
    stageWidth: number; height: number;
    /** Where it stands before its first move (0-1) and which way it faces. */
    startX?: number; face?: Side;
    /** The poses this character may change to (parts libraries: its own list, one outfit). */
    poses?: Record<string, string[]>;
    /** Rig libraries: the view it starts in (default: its parts' view). */
    view?: string;
    /** Rig libraries (batch 2): the character's weight and energy (default: its rig's own `motion`). */
    gaitStyle?: GaitStyle;
};

type SegBase = { start: number; end: number; move: number };
export type MotionSeg =
    | (SegBase & { kind: 'turn'; x: number; from: Side; to: Side; fromView?: string; toView?: string; via?: string })
    | (SegBase & { kind: 'gait'; gait: Gait; x0: number; x1: number; dir: 1 | -1; face: Side; steps: number[] | null; stepFps: number; enter: boolean; exit: boolean;
        /** Rig libraries (batch 2): the natural walk or run, a frame per video frame, and px per rig unit. */
        track?: GaitTrack; scale?: number })
    | (SegBase & { kind: 'action'; x: number; face: Side; action: string; hop: boolean; pose: Record<string, string> | null; x1?: number })
    | (SegBase & { kind: 'place'; x: number; face: Side; visible: boolean })
    | (SegBase & { kind: 'expression'; expression: string })
    | (SegBase & { kind: 'hold'; hold: HoldKind; prop?: string; hand: Hand; len: number; surface?: number; from?: 'pocket' | 'other_hand'; other?: string;
        /** put_down: where (stage px). */ putX?: number })
    | (SegBase & { kind: 'puppet'; x: number; face: Side; recipe: string; puppet?: Puppet; x1?: number; view?: string; keys?: FreePoseKey[]; props?: SceneProp[] });
export type MotionPlan = {
    segs: MotionSeg[]; startX: number; startFace: Side; visibleAtStart: boolean;
    /** Rig libraries: the view at the start. */
    startView?: string;
    /** Moves that start later than asked, because the move before them was still going. */
    delays: Array<{ move: number; by: number }>;
    native: Side; figureWidth: number; groundOffset: number; fps: number;
};

const other = (s: Side): Side => (s === 'left' ? 'right' : 'left');
export const nativeFacing = (m: RigManifest): Side => (m.facing === 'left' ? 'left' : 'right');

/** The figure's rendered width and its ground line from the top, in px, at `height`. */
export const figureBox = (m: RigManifest, parts: Record<string, string>, height: number) => {
    const root = rootType(m);
    const fam = need(m.families, need(m.parts[root.id], parts[root.id], root.id, m.library).family || '', 'pose family', m.library);
    const [, vy, vw, vh] = fam.view;
    return { width: (height * vw) / vh, groundOffset: ((fam.ground - vy) / vh) * height, scale: height / vh };
};

/** The actions a character can do: {id: how} (frames: its sequence; parts: one of its own poses; hop: a jump). */
export const characterActions = (m: RigManifest, parts: Record<string, string>, poses?: Record<string, string[]>):
    Record<string, { frames?: string[]; pose?: Record<string, string>; hop?: boolean }> => {
    const acts = m.actions || { jump: { label: 'Jump', hop: true } };
    const out: Record<string, { frames?: string[]; pose?: Record<string, string>; hop?: boolean }> = {};
    if (isFrames(m)) {
        for (const [id, a] of Object.entries(acts)) out[id] = { frames: a.frames, hop: !!a.hop };
        return out;
    }
    if (isRig(m)) {
        const ch = m.parts[m.types[0].id][parts[m.types[0].id]];
        const rig = ch && ch.rig;
        for (const [id, a] of Object.entries(acts)) {
            if (a.hop) out[id] = { hop: true };
            else if (a.pose && rig && rig.poses && rig.poses[a.pose]) out[id] = {};
            else if (a.gait && rig && rig.gaits && rig.gaits[a.gait]) out[id] = {};
            else if (!a.pose && !a.gait) out[id] = {};
        }
        return out;
    }
    const root = rootType(m);
    const own = (tid: string) => Array.from(new Set([parts[tid], ...((poses && poses[tid]) || [])].filter(Boolean)));
    for (const [id, a] of Object.entries(acts)) {
        if (a.hop && !a.poses && !a.family) { out[id] = { hop: true }; continue; }
        let pose: Record<string, string> | null = null;
        for (const [tid, ids] of Object.entries(a.poses || {})) {
            const have = own(tid).filter((p) => ids.includes(p));
            if (have.length) { pose = { [tid]: have[0] }; break; }
        }
        if (!pose && a.family) {
            const have = own(root.id).filter((p) => m.parts[root.id][p] && m.parts[root.id][p].family === a.family);
            if (have.length) pose = { [root.id]: have[0] };
        }
        if (pose) out[id] = { pose };
    }
    return out;
};

/** A trapezoid velocity profile: 0..1 distance at 0..1 time, `r` of the time spent speeding up (and slowing down). */
const ramped = (u: number, r: number): number => {
    if (r <= 0) return u;
    const v = 1 / (1 - r);
    if (u < r) return (v * u * u) / (2 * r);
    if (u > 1 - r) return 1 - (v * (1 - u) * (1 - u)) / (2 * r);
    return v * (u - r / 2);
};

/** Moves -> a schedule of turns, walks and runs, actions and placements (each move waits for the one before). */
export const planMoves = (moves: Move[], ctx: MotionContext): MotionPlan => {
    const m = ctx.manifest;
    const { width: fw, groundOffset, scale } = figureBox(m, ctx.parts, ctx.height);
    const W = ctx.stageWidth;
    const native = nativeFacing(m);
    const offX = (s: Side) => (s === 'left' ? -fw / 2 - W * 0.02 : W + fw / 2 + W * 0.02);
    const sorted = moves.map((mv, i) => ({ mv, i })).sort((a, b) => a.mv.at - b.mv.at || a.i - b.i);
    const first = sorted[0] && sorted[0].mv;
    let x = W * (ctx.startX ?? 0.5);
    let face: Side = ctx.face ?? native;
    let visible = !(first && first.do === 'enter');
    const visibleAtStart = visible;
    const startFace = first && first.do === 'enter' ? (first.from === 'left' ? 'right' : 'left') : face;
    if (first && first.do === 'enter') { x = offX(first.from); face = startFace; }
    const startX = x;
    let t = 0;
    const segs: MotionSeg[] = [];
    const delays: Array<{ move: number; by: number }> = [];
    const acts = characterActions(m, ctx.parts, ctx.poses);
    const roles = m.roles || {};
    // frames and rig libraries step by the measured advance of their walk and run
    const c = isFrames(m) || isRig(m) ? need(m.parts[m.types[0].id], ctx.parts[m.types[0].id], 'character', m.library) : null;
    const rig = isRig(m) && c ? c.rig || null : null;
    let view: string | undefined = rig ? rigViewOf(rig, ctx.parts, ctx.view) : undefined;
    const startView = view;
    const sideView = rig ? rigViewFacing(rig, 'side') : null;
    const camView = rig ? rigViewFacing(rig, 'camera') : null;
    const gaitView = (g: Gait): string | undefined => {
        if (!rig) return undefined;
        const a = roles[g] && m.actions ? m.actions[roles[g] as string] : undefined;
        const gd = a && a.gait && rig.gaits ? rig.gaits[a.gait] : undefined;
        return gd ? gd.view : sideView || view;
    };

    const turn = (move: number, to: Side, toView?: string) => {
        const tv = toView ?? view;
        if (to === face && tv === view) return;
        // a rig turning from one side to the other turns through its camera view
        const via = rig && camView && view === sideView && tv === sideView && to !== face ? camView : undefined;
        const len = via ? TURN_FRAMES + 3 : TURN_FRAMES;
        segs.push({ kind: 'turn', start: t, end: t + len, move, x, from: face, to, fromView: view, toView: tv, via });
        t += len; face = to; view = tv;
    };
    const gait = (move: number, g: Gait, x1: number, enter: boolean, exit: boolean) => {
        const d = Math.abs(x1 - x);
        if (d < 0.5) { x = x1; return; }
        const dir: 1 | -1 = x1 > x ? 1 : -1;
        if (!enter) turn(move, dir > 0 ? 'right' : 'left', gaitView(g));
        else { face = dir > 0 ? 'right' : 'left'; if (rig) view = gaitView(g); }
        let steps: number[] | null = null;
        let stepFps = 0;
        let len: number;
        // batch 2: a rig that has legs walks the natural way: footsteps planned on the floor, legs solved to them
        const gv = gaitView(g);
        const track = rig && gv ? naturalGaitTrack(rig, gv, g, { distance: d / scale, fps: ctx.fps, style: ctx.gaitStyle, enter, exit }) : null;
        if (track) {
            len = track.frames.length;
            segs.push({ kind: 'gait', start: t, end: t + len, move, gait: g, x0: x, x1, dir, face, steps: null, stepFps: 0, enter, exit, track, scale });
            t += len; x = x1;
            return;
        }
        if (c) {
            const role = roles[g];
            const a = role ? need(m.actions, role, 'action', m.library) : null;
            // a rig library measures each gait under its gait id (an animal's "trot" action is its "run" gait)
            const measured = role && c.actions ? c.actions[role] || (a && a.gait ? c.actions[a.gait] : undefined) : undefined;
            const adv = measured && measured.advance;
            if (!a || !adv || !adv.length) throw new RigError(`${m.library}: no measured ${g} cycle (rebuild with tools/rig_library.py build)`);
            stepFps = a.fps || 10;
            steps = [];
            if (rig) {
                // a rig eases its legs into the stride and out of it (GAIT_EASE frames, one step a frame); the
                // body moves by the same weights, so the planted foot holds through the start and the stop too
                const wOf = (i: number, n: number) => Math.min(smooth01((i + 1) / GAIT_EASE), smooth01((n - i) / GAIT_EASE));
                const full: number[] = [];
                let n = 0, total = 0, head = 0;      // head = the weighted steps before the last GAIT_EASE (their weight no longer changes)
                for (;;) {
                    full.push(adv[n % adv.length] * scale);
                    n++;
                    const tail = Math.max(0, n - GAIT_EASE);
                    if (tail > 0) head += full[tail - 1] * smooth01(tail / GAIT_EASE);
                    total = head;
                    for (let i = tail; i < n; i++) total += full[i] * wOf(i, n);
                    if (total >= d || n > 20000) break;
                }
                let cum = 0;
                for (let i = 0; i < n; i++) { cum += (full[i] * wOf(i, n) * d) / total; steps.push(Math.min(cum, d)); }
            } else {
                let cum = 0;
                for (let i = 0; cum < d; i++) { cum += adv[i % adv.length] * scale; steps.push(Math.min(cum, d)); }
            }
            len = Math.ceil((steps.length * ctx.fps) / stepFps);
        } else {
            len = Math.ceil((d / (GLIDE[g].speed * ctx.height)) * ctx.fps) + RAMP;
        }
        segs.push({ kind: 'gait', start: t, end: t + len, move, gait: g, x0: x, x1, dir, face, steps, stepFps, enter, exit });
        t += len; x = x1;
    };

    for (const { mv, i } of sorted) {
        if (mv.at > t) t = mv.at;
        else if (mv.at < t - 1 && segs.length) delays.push({ move: i, by: t - mv.at });
        switch (mv.do) {
            case 'place':
                if (visible && segs.length) throw new RigError(`move ${i + 1}: place jumps the figure on screen; use walk_to or run_to (or place it before anything else)`);
                x = W * mv.x; face = mv.face ?? face; visible = true;
                segs.push({ kind: 'place', start: t, end: t, move: i, x, face, visible: true });
                break;
            case 'enter':
                if (visible && segs.length) throw new RigError(`move ${i + 1}: enter, but the figure is already on the stage (exit first)`);
                x = offX(mv.from); visible = true;
                gait(i, mv.gait || 'walk', W * mv.x, true, false);
                break;
            case 'exit':
                gait(i, mv.gait || 'walk', offX(mv.to), false, true);
                visible = false;
                break;
            case 'walk_to':
            case 'run_to':
                gait(i, mv.do === 'walk_to' ? 'walk' : 'run', W * mv.x, false, false);
                break;
            case 'face':
                if (mv.dir === 'front') {
                    if (!camView) throw new RigError(`move ${i + 1}: ${m.name} has no view that faces the camera (face left or right)`);
                    turn(i, face, camView);
                } else turn(i, mv.dir, rig && view === camView && sideView ? sideView : undefined);
                break;
            case 'expression': {
                const have = rig ? (c && c.expressions) || [] : m.face ? Object.keys(m.face.expressions) : [];
                if (!have.includes(mv.expression)) throw new RigError(`move ${i + 1}: ${m.name} has no expression "${mv.expression}" (its expressions: ${have.join(', ') || 'none'})`);
                segs.push({ kind: 'expression', start: t, end: t, move: i, expression: mv.expression });
                break;
            }
            case 'hold': {
                if (!HOLD_KINDS.includes(mv.hold)) throw new RigError(`move ${i + 1}: "${mv.hold}" is not a hold (one of ${HOLD_KINDS.join(', ')})`);
                if (mv.hold !== 'none' && mv.hold !== 'phone_dial' && !mv.prop) throw new RigError(`move ${i + 1}: ${mv.hold} needs the prop it holds`);
                if (mv.hold === 'put_down' && (typeof mv.surface !== 'number' || mv.surface < 0 || mv.surface > 1)) {
                    throw new RigError(`move ${i + 1}: put_down needs surface (the table's height, 0-1 of the figure's height)`);
                }
                const len = Math.max(1, Math.round(mv.frames ?? (HOLD_LEN[mv.hold] * ctx.fps) / 30));
                segs.push({ kind: 'hold', start: t, end: t, move: i, hold: mv.hold, prop: mv.prop, hand: mv.hand || 'right', len, surface: mv.surface,
                    from: mv.from, other: mv.other, ...(typeof mv.x === 'number' ? { putX: W * Math.min(1, Math.max(0, mv.x)) } : {}) });
                // a put down and a take out happen where the figure stands: the next move waits for the hand
                if (mv.hold === 'put_down' || mv.hold === 'take_out') t += len;
                break;
            }
            case 'action': {
                const a = acts[mv.action];
                if (!a) throw new RigError(`${m.name} cannot "${mv.action}" (it can: ${Object.keys(acts).join(', ') || 'nothing'})`);
                const def = m.actions && m.actions[mv.action];
                const seqLen = def && def.frames && def.frames.length > 1 && !def.loop ? Math.ceil((def.frames.length * ctx.fps) / (def.fps || ctx.fps)) + 8 : 0;
                const len = Math.max(1, Math.round(mv.frames ?? (a.hop ? HOP_FRAMES : seqLen || HOLD_FRAMES)));
                // hub batch 1: an action may travel while it holds (x: where it ends, 0-1 of the stage; riding a scooter across)
                const x1 = typeof mv.x === 'number' ? W * Math.min(1, Math.max(0, mv.x)) : x;
                if (x1 !== x) face = x1 > x ? 'right' : 'left';
                segs.push({ kind: 'action', start: t, end: t + len, move: i, x, face, action: mv.action, hop: !!a.hop, pose: a.pose || null,
                    ...(x1 !== x ? { x1 } : {}) });
                x = x1;
                t += len;
                break;
            }
            case 'puppet': {
                const rec = PUPPET_RECIPES[mv.recipe];
                if (!rig) throw new RigError(`move ${i + 1}: only a rig character takes a puppet pose (${m.name} is not a rig)`);
                if (!rec) throw new RigError(`move ${i + 1}: no puppet recipe "${mv.recipe}" (one of ${Object.keys(PUPPET_RECIPES).join(', ')})`);
                const len = Math.max(PUPPET_EASE * 2, Math.round(mv.frames ?? (PUPPET_DEFAULT_S * ctx.fps)));
                const x1 = rec.travel && typeof mv.x === 'number' ? W * Math.min(1, Math.max(0, mv.x)) : x;
                if (x1 !== x) face = x1 > x ? 'right' : 'left';
                segs.push({ kind: 'puppet', start: t, end: t + len, move: i, x, face, recipe: mv.recipe, ...(mv.puppet ? { puppet: mv.puppet } : {}),
                    ...(x1 !== x ? { x1 } : {}), ...(rec.side && sideView ? { view: sideView } : {}) });
                x = x1;
                t += len;
                break;
            }
            case 'pose': {
                if (!rig) throw new RigError(`move ${i + 1}: only a rig character takes a free pose (${m.name} is not a rig)`);
                if (!Array.isArray(mv.keys) || !mv.keys.length) throw new RigError(`move ${i + 1}: a pose needs keys`);
                const last = Math.max(...mv.keys.map((k) => k.t));
                const len = Math.max(PUPPET_EASE * 2, Math.round(mv.frames ?? last + PUPPET_EASE));
                const x1 = typeof mv.x === 'number' ? W * Math.min(1, Math.max(0, mv.x)) : x;
                if (x1 !== x) face = x1 > x ? 'right' : 'left';
                const vw = mv.view === 'side' ? sideView : mv.view && rigOf(m, ctx.parts).rig.views[mv.view] ? mv.view : undefined;
                segs.push({ kind: 'puppet', start: t, end: t + len, move: i, x, face, recipe: '', keys: mv.keys, ...(mv.props ? { props: mv.props } : {}),
                    ...(x1 !== x ? { x1 } : {}), ...(vw ? { view: vw } : {}) });
                x = x1;
                t += len;
                break;
            }
            default:
                throw new RigError(`move ${i + 1}: unknown move "${(mv as { do: string }).do}" (one of ${MOVE_KINDS.join(', ')})`);
        }
    }
    return { segs, startX, startFace, visibleAtStart, delays, native, figureWidth: fw, groundOffset, fps: ctx.fps, startView };
};

export type ActorState = {
    visible: boolean; x: number; face: Side;
    /** The turn's horizontal squeeze (1 = not turning). */
    turn: number;
    gait: Gait | null; step: number; action: string | null; actionFrame: number;
    /** The action's (or gait's) length in frames. */
    actionLen: number;
    pose: Record<string, string> | null;
    /** Rig libraries: the view, and the expression an `expression` move set (null = its own). */
    view?: string; expression: string | null;
    /** Up from the ground (px), the lean (degrees, + = clockwise) and the vertical squash (1 = none). */
    lift: number; lean: number; squash: number;
    /** Rig libraries (batch 2): the planned walk's or run's pose this frame. */
    gaitPose?: GaitPose;
    /** Hub batch 3: what the hands hold (null: nothing). */
    hold: HoldState | null;
    /** 4 Dec 2026: a puppet recipe this frame (its frame in the move, the move's length, how much of it: eased in and out). */
    puppet?: { recipe: string; frame: number; len: number; weight: number; extra?: Puppet; keys?: FreePoseKey[]; props?: SceneProp[] } | null;
};

/** Where the figure is and what it does at a frame. */
export const actorAt = (plan: MotionPlan, frame: number, height: number): ActorState => {
    const st: ActorState = {
        visible: plan.visibleAtStart, x: plan.startX, face: plan.startFace, turn: 1, gait: null, step: 0, action: null, actionFrame: 0, actionLen: 0,
        pose: null, lift: 0, lean: 0, squash: 1, view: plan.startView, expression: null, hold: null,
    };
    for (const s of plan.segs) {
        if (frame < s.start) break;
        const done = frame >= s.end;
        const f = frame - s.start;
        const len = Math.max(1, s.end - s.start);
        st.turn = 1; st.gait = null; st.action = null; st.pose = null; st.lift = 0; st.lean = 0; st.squash = 1; st.gaitPose = undefined; st.puppet = null;
        if (s.kind === 'place') { st.x = s.x; st.face = s.face; st.visible = s.visible; continue; }
        if (s.kind === 'puppet') {
            // 4 Dec 2026: a puppet recipe, eased in and out (PUPPET_EASE frames each way); a ride travels to x1
            st.face = s.face;
            if (done) { st.x = s.x1 ?? s.x; continue; }
            const p = len > 1 ? f / (len - 1) : 1;
            st.x = s.x1 !== undefined ? s.x + (s.x1 - s.x) * smooth01(Math.min(1, Math.max(0, (f - PUPPET_EASE) / Math.max(1, len - 2 * PUPPET_EASE)))) : s.x;
            if (s.view) st.view = s.view;
            const w = Math.min(smooth01(Math.min(1, (f + 1) / PUPPET_EASE)), smooth01(Math.min(1, (len - f) / PUPPET_EASE)));
            st.puppet = { recipe: s.recipe, frame: f, len, weight: p >= 0 ? w : 0, ...(s.puppet ? { extra: s.puppet } : {}), ...(s.keys ? { keys: s.keys } : {}), ...(s.props ? { props: s.props } : {}) };
            continue;
        }
        if (s.kind === 'expression') { st.expression = s.expression; continue; }
        if (s.kind === 'hold') {
            const prev = st.hold ? { kind: st.hold.kind, prop: st.hold.prop, hand: st.hold.hand, surface: st.hold.surface, other: st.hold.other } : null;
            // the other hand keeps what it holds until a hold says otherwise ("none" puts everything away)
            const other = s.other ?? (s.hold !== 'none' && s.hold !== 'carry' ? prev?.other : undefined) ?? (s.hold === 'none' ? prev?.other : undefined);
            st.hold = { kind: s.hold, prop: s.prop, hand: s.hand, frame: f, len: s.len, surface: s.surface, from: s.from, other, prev,
                ...(s.putX !== undefined ? { atX: s.putX } : {}) };
            continue;
        }
        if (s.kind === 'turn') {
            st.x = s.x;
            if (done) { st.face = s.to; if (s.toView) st.view = s.toView; continue; }
            const p = (f + 0.5) / len;
            st.face = p < 0.5 ? s.from : s.to;
            if (s.via) {
                // side -> camera -> other side: two quick turns, a slight squeeze at each change
                st.view = p < 1 / 3 ? s.fromView : p < 2 / 3 ? s.via : s.toView;
                st.turn = 1 - 0.12 * Math.abs(Math.sin(3 * Math.PI * p));
            } else if (s.fromView !== s.toView) {
                // a view change (a rig): the new view replaces the old at the middle of a slight squeeze
                st.view = p < 0.5 ? s.fromView : s.toView;
                st.turn = 1 - 0.16 * Math.sin(Math.PI * p);
            } else st.turn = Math.max(0.06, Math.abs(Math.cos(Math.PI * p)));
            continue;
        }
        if (s.kind === 'gait') {
            st.visible = true; st.face = s.face;
            if (done) { st.x = s.x1; if (s.exit) st.visible = false; continue; }
            st.gait = s.gait; st.actionFrame = f; st.actionLen = len;
            if (s.track) {
                // batch 2: the planned walk: the body exactly where its planted feet put it
                const fr = s.track.frames[Math.min(f, s.track.frames.length - 1)];
                st.x = s.x0 + s.dir * fr.x * (s.scale || 1);
                st.gaitPose = { view: fr.view, angles: fr.angles, dy: fr.dy };
                st.step = f;
                continue;
            }
            const d = Math.abs(s.x1 - s.x0);
            let dist: number;
            if (s.steps) {
                // a frames library: move only when the picture changes, by exactly what the planted foot moved
                const k = Math.min(s.steps.length, Math.floor((f * s.stepFps) / plan.fps));
                dist = k > 0 ? s.steps[k - 1] : 0;
                st.step = k;
            } else {
                const r = Math.min(0.45, RAMP / len);
                dist = d * ramped((f + 1) / len, r);
                const g = GLIDE[s.gait];
                const phase = dist / (g.step * height);
                st.lift = Math.abs(Math.sin(Math.PI * phase)) * g.bob * height;
                const u = (f + 1) / len;
                const ease = Math.min(1, u / r, (1 - u) / r);
                st.lean = s.dir * g.lean * Math.max(0, ease);
                st.step = Math.floor(phase);
            }
            st.x = s.x0 + s.dir * dist;
            continue;
        }
        // an action (one that travels moves from x to x1, easing in and out like a walk)
        st.face = s.face;
        st.x = s.x1 !== undefined ? s.x + (s.x1 - s.x) * (done ? 1 : ramped((f + 1) / len, Math.min(0.3, RAMP / len))) : s.x;
        if (done) continue;
        st.action = s.action; st.actionFrame = f; st.actionLen = len; st.pose = s.pose;
        if (s.hop) {
            const p = (f + 0.5) / len;
            if (p < 0.2) st.squash = 1 - 0.08 * Math.sin((Math.PI * p) / 0.2);
            else if (p > 0.8) st.squash = 1 - 0.06 * Math.sin((Math.PI * (p - 0.8)) / 0.2);
            else st.lift = HOP_HEIGHT * height * Math.sin((Math.PI * (p - 0.2)) / 0.6);
        }
    }
    return st;
};

// ---------------------------------------------------------------- puppet recipes (4 Dec 2026)
//
// What a story needs a rig character to DO with things: aim or shoot a pistol, drive a car, ride a bicycle, sit on a
// chair, sleep in a bed. Each recipe is a Puppet pose (angles, hands and feet put on the prop's grips by two-bone IK,
// the body moved or laid down) plus the prop itself, drawn in code in the figure's own units (an SVG with the figure's
// viewBox, behind and in front of it). The props were drawn once around a template figure (Snowy Studio's Victor:
// 816 units tall) and every rig gets them fitted to its own body: what the body sits on or lies in is scaled by its
// height (about the hips and the ground), what the hands and feet touch is placed from its own shoulder and hips by
// its own arm and leg (so a short-armed character still reaches the wheel). A plan names one in a puppet move.

export type PuppetLandmarks = { ground: number; top: number; H: number; hip: Pt; shoulder: Pt; arm: number; leg: number; s: number };
export type PuppetShot = { puppet: Puppet; back?: React.ReactNode; front?: React.ReactNode };
export type PuppetRecipe = { label: string; side: boolean; travel: boolean; make: (L: PuppetLandmarks, f: number, fps: number) => PuppetShot };
export const PUPPET_EASE = 8;
export const PUPPET_DEFAULT_S = 3;
const TPL = { hip: [0, 603.2] as Pt, shoulder: [-58, 426.8] as Pt, ground: 1000.4, H: 815.8, arm: 179.2, leg: 397.2 };
const dist = (a: Pt, b: Pt) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const ptAdd = (a: Pt, b: Pt): Pt => [a[0] + b[0], a[1] + b[1]];
const ptRot = (p: Pt, c: Pt, deg: number): Pt => {
    const a = (deg * Math.PI) / 180, dx = p[0] - c[0], dy = p[1] - c[1];
    return [c[0] + dx * Math.cos(a) - dy * Math.sin(a), c[1] + dx * Math.sin(a) + dy * Math.cos(a)];
};

/** A rig's body in its own units, for the recipes: the ground, its height, the hips, the near shoulder, arm and leg length. */
export const puppetLandmarks = (m: RigManifest, parts: Record<string, string>, viewId?: string): PuppetLandmarks => {
    const { rig } = rigOf(m, parts);
    const view = viewId && rig.views[viewId] ? viewId : rigViewOf(rig, parts);
    const vb = rig.views[view];
    const P = rigPose(rig, view, { offset: [0, vb.shift || 0] });
    const at = (b: string): Pt | null => (P[b] ? [P[b].frame[4], P[b].frame[5]] : null);
    const fam = m.families[Object.keys(m.families)[0]];
    const ground = fam.ground;
    const top = fam.drawn ? fam.drawn[1] : fam.view[1];
    const H = Math.max(1, ground - top);
    const hip = at('pelvis') || [0, ground - 0.48 * H];
    const sh = at('upper_arm_r') || [hip[0], hip[1] - 0.22 * H];
    const el = at('forearm_r'), wr = at('hand_r');
    const th = at('thigh_r') || hip, kn = at('shin_r');
    const arm = el && wr ? dist(sh, el) + dist(el, wr) : 0.22 * H;
    const leg = kn ? dist(th, kn) + Math.max(0, ground - kn[1]) : ground - hip[1];
    return { ground, top, H, hip, shoulder: sh, arm, leg, s: H / TPL.H };
};

/** The template's points on this body: T = what it sits on (scaled by height about the hips and the ground),
 *  A = what the hands touch (from the shoulder, by the arm), G = what the feet touch (from the hips, by the leg). */
const fitter = (L: PuppetLandmarks) => ({
    T: (p: Pt): Pt => [L.hip[0] + L.s * (p[0] - TPL.hip[0]), L.ground - L.s * (TPL.ground - p[1])],
    A: (p: Pt, lift = 0): Pt => [L.shoulder[0] + (p[0] - TPL.shoulder[0]) * (L.arm / TPL.arm), L.shoulder[1] + lift + (p[1] - TPL.shoulder[1]) * (L.arm / TPL.arm)],
    G: (p: Pt, lift = 0): Pt => [L.hip[0] + (p[0] - TPL.hip[0]) * (L.leg / TPL.leg), L.hip[1] + lift + (p[1] - TPL.hip[1]) * (L.leg / TPL.leg)],
    k: L.s,
});
const pathOf = (pts: Pt[]) => 'M' + pts.map((p) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(' L') + ' Z';

/** A pistol held in both hands at the grip; `kick` (0-1) its recoil, `flash` (0-1, or -1) the muzzle flash. */
const pistol = (L: PuppetLandmarks, f: number, shots: number[], fps: number): PuppetShot => {
    const F = fitter(L);
    let since = 1e9;
    for (const t of shots) if (f >= t) since = f - t;
    const kick = since < 2 ? since / 2 : since < 12 ? 1 - smooth01((since - 2) / 10) : 0;
    const raise = smooth01(f / 18);
    const G = ptAdd(F.A([150 - 30 * (1 - raise), 452 + 120 * (1 - raise)]), [-12 * kick * F.k, -6 * kick * F.k]);
    const gp = (p: Pt): Pt => ptRot(ptAdd([p[0] * F.k, p[1] * F.k], G), G, -14 * kick);
    const muzzle = gp([112, -34]);
    const stroke = 4 * F.k;
    const back = (
        <g>
            <path d={pathOf([[-14, -48], [112, -48], [112, -22], [-14, -22]].map((p) => gp(p as Pt)))} fill="#2B2D33" stroke="#111" strokeWidth={stroke} />
            <path d={pathOf([[-6, -22], [18, -22], [10, 30], [-16, 28]].map((p) => gp(p as Pt)))} fill="#3A3027" stroke="#111" strokeWidth={stroke} />
            <path d={pathOf([[0, -46], [100, -46], [100, -42], [0, -42]].map((p) => gp(p as Pt)))} fill="#5A5E68" />
        </g>
    );
    const front = since < 2 ? (
        <polygon points={[0, 1, 2, 3, 4, 5, 6, 7].map((i) => { const r = (i % 2 ? 14 : 46 - since * 10) * F.k; const a = (i / 8) * 2 * Math.PI;
            return `${muzzle[0] + 22 * F.k + r * Math.cos(a)},${muzzle[1] + r * Math.sin(a) * 0.7}`; }).join(' ')} fill="#FFD34D" stroke="#FF8A1F" strokeWidth={stroke} />
    ) : undefined;
    void fps;
    return {
        puppet: { angles: { torso: 4 * raise - 2 * kick, head: 2 * raise - 3 * kick }, states: { hand_r: 'fist', hand_l: 'fist' },
            reach: [{ end: 'hand_r', at: G }, { end: 'hand_l', at: ptAdd(G, [10 * F.k, 14 * F.k]) }], still: true },
        back, front,
    };
};

export const PUPPET_RECIPES: Record<string, PuppetRecipe> = {
    aim_gun: { label: 'Aims a pistol with both hands', side: true, travel: false, make: (L, f, fps) => pistol(L, f, [], fps) },
    shoot_gun: { label: 'Fires a pistol (a shot every second: recoil and a flash)', side: true, travel: false,
        make: (L, f, fps) => pistol(L, f, Array.from({ length: 30 }, (_, i) => Math.round(fps * (1.1 + i))), fps) },
    drive: { label: 'Drives a car (seen from its side), both hands on the wheel; with x it drives across', side: true, travel: true, make: (L, f) => {
        const F = fitter(L);
        const steer = 10 * Math.sin(f / 22) + 6 * Math.sin(f / 9);
        const bump = 3 * Math.sin(f / 4.3) * Math.sin(f / 13) * F.k;
        const dy = 45 * F.k + bump;
        const W = F.A([172, 470], dy - 45 * (L.arm / TPL.arm));
        const onRim = (deg: number): Pt => { const a = ((deg + steer) * Math.PI) / 180; return ptAdd(ptRot([10 * F.k * Math.cos(a), 62 * F.k * Math.sin(a)], [0, 0], -22), W); };
        const T = (x: number, y: number) => F.T([x, y + bump / F.k]);
        const P = (pts: Array<[number, number]>) => pts.map(([x, y]) => T(x, y).map((v) => v.toFixed(1)).join(' '));
        const body = `M ${P([[-430, 660]])} Q ${P([[-440, 560], [-380, 520]]).join(' ')} L ${P([[-260, 510]])} Q ${P([[-190, 250], [-40, 236]]).join(' ')} L ${P([[250, 236]])}
            Q ${P([[330, 240], [380, 500]]).join(' ')} L ${P([[520, 520]])} Q ${P([[570, 540], [566, 660]]).join(' ')} L ${P([[566, 900]])} L ${P([[-430, 900]])} Z
            M ${P([[-190, 510]])} Q ${P([[-150, 300], [-30, 280]]).join(' ')} L ${P([[240, 280]])} Q ${P([[300, 290], [330, 505]]).join(' ')} Z`;
        const wheel = (cx: number) => { const c = T(cx, 915); return (
            <g transform={`rotate(${f * 14} ${c[0]} ${c[1]})`}>
                <circle cx={c[0]} cy={c[1]} r={82 * F.k} fill="#1c1c20" /><circle cx={c[0]} cy={c[1]} r={40 * F.k} fill="#9aa0aa" />
                {[0, 1, 2, 3, 4].map((i) => <line key={i} x1={c[0]} y1={c[1]} x2={c[0] + 38 * F.k * Math.cos((i * 2 * Math.PI) / 5)} y2={c[1] + 38 * F.k * Math.sin((i * 2 * Math.PI) / 5)} stroke="#555" strokeWidth={8 * F.k} />)}
            </g>); };
        const seat = T(-150, 675), seatTop = T(-120, 405);
        return {
            puppet: { angles: { thigh_r: -84, thigh_l: -84, shin_r: 78, shin_l: 78, torso: -7, head: 5 + steer * 0.15 },
                states: { hand_r: 'fist', hand_l: 'fist' }, reach: [{ end: 'hand_r', at: onRim(-70) }, { end: 'hand_l', at: onRim(-120) }],
                body: { dy }, still: true },
            back: (
                <g>
                    <path d={`M ${seat[0]} ${seat[1] + 10 * F.k} L ${seatTop[0]} ${seatTop[1]} L ${seatTop[0] + 36 * F.k} ${seatTop[1] - 8 * F.k} L ${seatTop[0] + 50 * F.k} ${seat[1] + 18 * F.k} Z`}
                        fill="#5b3a2a" stroke="#2a1a12" strokeWidth={5 * F.k} />
                    <rect x={seat[0]} y={seat[1]} width={230 * F.k} height={50 * F.k} rx={14 * F.k} fill="#5b3a2a" stroke="#2a1a12" strokeWidth={5 * F.k} />
                    <line x1={W[0] + 10 * F.k} y1={W[1] + 10 * F.k} x2={W[0] + 90 * F.k} y2={W[1] + 60 * F.k} stroke="#222" strokeWidth={14 * F.k} />
                    <ellipse cx={W[0]} cy={W[1]} rx={12 * F.k} ry={64 * F.k} transform={`rotate(-22 ${W[0]} ${W[1]})`} fill="none" stroke="#1d1d22" strokeWidth={14 * F.k} />
                </g>
            ),
            front: (
                <g>
                    <path d={body} fill="#c0392b" fillRule="evenodd" stroke="#4a1410" strokeWidth={6 * F.k} />
                    {wheel(-270)}{wheel(390)}
                </g>
            ),
        };
    } },
    ride_bike: { label: 'Rides a bicycle, hands on the bar, feet on turning pedals; with x it rides across', side: true, travel: true, make: (L, f, fps) => {
        const F = fitter(L);
        const th = (f / fps) * 2 * Math.PI * 1.1;
        const C = F.G([52, 872]), R = 46 * (L.leg / TPL.leg);
        const pedal = (k: number): Pt => [C[0] + R * Math.cos(th + k * Math.PI), C[1] + R * Math.sin(th + k * Math.PI)];
        const Hb = F.A([176, 512]);
        const wheelR = Math.max(40 * F.k, C[1] < L.ground ? L.ground - C[1] : 128 * F.k);
        const rear: Pt = [C[0] - 302 * F.k, L.ground - wheelR], frontW: Pt = [C[0] + 278 * F.k, L.ground - wheelR];
        const seat: Pt = [L.hip[0] - 10 * F.k, L.hip[1] + 30 * F.k];
        const wheel = (c: Pt) => (
            <g>
                <circle cx={c[0]} cy={c[1]} r={wheelR} fill="none" stroke="#1d1d22" strokeWidth={14 * F.k} />
                <g transform={`rotate(${(f * 18) % 360} ${c[0]} ${c[1]})`}>
                    {Array.from({ length: 12 }, (_, i) => <line key={i} x1={c[0]} y1={c[1]} x2={c[0] + wheelR * 0.95 * Math.cos((i * Math.PI) / 6)} y2={c[1] + wheelR * 0.95 * Math.sin((i * Math.PI) / 6)} stroke="#9aa0aa" strokeWidth={3 * F.k} />)}
                </g>
            </g>
        );
        const frameCol = '#1f7a5c', sw = 16 * F.k;
        return {
            puppet: { angles: { torso: 22, head: -14 }, states: { hand_r: 'fist', hand_l: 'fist' },
                reach: [{ end: 'hand_r', at: Hb }, { end: 'hand_l', at: ptAdd(Hb, [8 * F.k, 4 * F.k]) }, { end: 'foot_r', at: pedal(0) }, { end: 'foot_l', at: pedal(1) }],
                body: { dy: 4 * Math.sin(2 * th) * F.k * 0.3 }, still: true },
            back: (
                <g>
                    {wheel(rear)}{wheel(frontW)}
                    <path d={`M ${rear[0]} ${rear[1]} L ${C[0]} ${C[1]} L ${Hb[0] + 60 * F.k} ${Hb[1] + 120 * F.k} L ${seat[0]} ${seat[1] + 40 * F.k} Z M ${seat[0]} ${seat[1] + 40 * F.k} L ${rear[0]} ${rear[1]}`}
                        fill="none" stroke={frameCol} strokeWidth={sw} strokeLinejoin="round" />
                    <path d={`M ${Hb[0] + 60 * F.k} ${Hb[1] + 120 * F.k} L ${frontW[0]} ${frontW[1]} M ${Hb[0] + 60 * F.k} ${Hb[1] + 120 * F.k} L ${Hb[0] + 50 * F.k} ${Hb[1] + 40 * F.k} L ${Hb[0]} ${Hb[1] + 20 * F.k}`}
                        fill="none" stroke={frameCol} strokeWidth={sw} strokeLinecap="round" />
                    <path d={`M ${seat[0] - 56 * F.k} ${seat[1]} Q ${seat[0]} ${seat[1] - 16 * F.k} ${seat[0] + 54 * F.k} ${seat[1] + 2 * F.k} L ${seat[0] + 50 * F.k} ${seat[1] + 18 * F.k} Q ${seat[0]} ${seat[1] + 10 * F.k} ${seat[0] - 52 * F.k} ${seat[1] + 18 * F.k} Z`} fill="#2a2a2a" />
                    <line x1={C[0]} y1={C[1]} x2={pedal(1)[0]} y2={pedal(1)[1]} stroke="#666" strokeWidth={10 * F.k} />
                    <rect x={pedal(1)[0] - 20 * F.k} y={pedal(1)[1] - 5 * F.k} width={40 * F.k} height={10 * F.k} rx={3 * F.k} fill="#444" />
                </g>
            ),
            front: (
                <g>
                    <circle cx={C[0]} cy={C[1]} r={22 * F.k} fill="#777" stroke="#333" strokeWidth={4 * F.k} />
                    <line x1={C[0]} y1={C[1]} x2={pedal(0)[0]} y2={pedal(0)[1]} stroke="#888" strokeWidth={12 * F.k} strokeLinecap="round" />
                    <rect x={pedal(0)[0] - 22 * F.k} y={pedal(0)[1] - 6 * F.k} width={44 * F.k} height={12 * F.k} rx={3 * F.k} fill="#555" />
                </g>
            ),
        };
    } },
    sit: { label: 'Sits on a chair (side view)', side: true, travel: false, make: (L) => {
        const F = fitter(L);
        const dy = 45 * F.k;
        const seatY = L.hip[1] + dy + 0.06 * L.H, x0 = L.hip[0] - 0.16 * L.H, x1 = L.hip[0] + 0.2 * L.H;
        const leg = (x: number) => <rect x={x} y={seatY} width={0.022 * L.H} height={L.ground - seatY} fill="#7a5233" stroke="#3b2616" strokeWidth={3 * F.k} />;
        return {
            puppet: { angles: { thigh_r: -84, thigh_l: -84, shin_r: 82, shin_l: 82, torso: -3 }, body: { dy } },
            back: (
                <g>
                    <rect x={x0 - 0.02 * L.H} y={seatY - 0.42 * L.H} width={0.03 * L.H} height={0.42 * L.H + (L.ground - seatY)} rx={4 * F.k} fill="#8b5e3c" stroke="#3b2616" strokeWidth={4 * F.k} />
                    {leg(x1 - 0.022 * L.H)}
                    <rect x={x0} y={seatY} width={x1 - x0} height={0.035 * L.H} rx={6 * F.k} fill="#a06d45" stroke="#3b2616" strokeWidth={4 * F.k} />
                </g>
            ),
            front: <g>{leg(x0 + 0.02 * L.H)}</g>,
        };
    } },
    sleep: { label: 'Asleep in bed, lying on the back, eyes shut, slow breathing', side: true, travel: false, make: (L, f, fps) => {
        const F = fitter(L);
        const br = Math.sin(((f / fps) * 2 * Math.PI) / 4.2);
        const T = (x: number, y: number) => F.T([x, y]);
        const [hx, hy] = T(-640, 430), [mx, my] = T(-620, 700), [px, py] = T(-560, 628);
        const zs = [0, 1, 2].map((i) => { const t = ((f / fps + i * 1.1) % 3.3) / 3.3; return { p: T(-330 + 60 * t + 18 * i, 520 - 170 * t), s: 0.6 + 0.8 * t, o: t < 0.1 ? t * 10 : 1 - t }; });
        const blanket = `M ${T(-250, 700).join(' ')} Q ${T(-246, 556 - 6 * br).join(' ')} ${T(-150, 548 - 8 * br).join(' ')} Q ${T(60, 540 - 4 * br).join(' ')} ${T(260, 562).join(' ')}
            Q ${T(360, 548).join(' ')} ${T(420, 520).join(' ')} Q ${T(470, 505).join(' ')} ${T(490, 560).join(' ')} L ${T(510, 800).join(' ')} L ${T(-250, 800).join(' ')} Z`;
        return {
            puppet: { body: { turn: -90, dy: 62 * F.k }, angles: { head: -8, torso: 0.6 * br }, states: { eye: 'closed', mouth: 'x' }, still: true },
            back: (
                <g>
                    <rect x={hx} y={hy} width={40 * F.k} height={420 * F.k} rx={10 * F.k} fill="#6b4a33" />
                    <rect x={mx} y={my} width={1120 * F.k} height={90 * F.k} rx={16 * F.k} fill="#f3efe6" stroke="#b9ad97" strokeWidth={5 * F.k} />
                    <rect x={mx} y={my + 90 * F.k} width={1120 * F.k} height={40 * F.k} fill="#6b4a33" />
                    <path d={`M ${px} ${py + 74 * F.k} Q ${px - 20 * F.k} ${py + 12 * F.k} ${px + 60 * F.k} ${py} L ${px + 230 * F.k} ${py} Q ${px + 290 * F.k} ${py + 12 * F.k} ${px + 270 * F.k} ${py + 74 * F.k} Z`}
                        fill="#ffffff" stroke="#c9c2b4" strokeWidth={5 * F.k} />
                </g>
            ),
            front: (
                <g>
                    <path d={blanket} fill="#3f6fb5" stroke="#23406b" strokeWidth={6 * F.k} />
                    {zs.map((z, i) => <text key={i} x={z.p[0]} y={z.p[1]} fontSize={46 * z.s * F.k} fontWeight={800} fill="#ffffff" opacity={Math.max(0, z.o)} fontFamily="system-ui">z</text>)}
                </g>
            ),
        };
    } },
};

/** A puppet move this frame -> the figure's puppet (with its ease) and its props, or null. */
export const puppetShot = (m: RigManifest, parts: Record<string, string>, st: Pick<ActorState, 'puppet' | 'view'>, fps: number): PuppetShot | null => {
    if (!st.puppet || !isRig(m)) return null;
    // 12 Dec 2026: a free pose (no recipe): Claude's own keys, no props of its own (the scene draws them)
    if (!st.puppet.recipe && st.puppet.keys) {
        const L = puppetLandmarks(m, parts, st.view), fwd = m.facing === 'left' ? -1 : 1;
        const [back, front] = scenePropsAt(st.puppet.props, st.puppet.frame, L, fwd);
        return { puppet: { ...freePoseAt(st.puppet.keys, st.puppet.frame, L, fwd), weight: st.puppet.weight },
            ...(back ? { back } : {}), ...(front ? { front } : {}) };
    }
    const rec = PUPPET_RECIPES[st.puppet.recipe];
    if (!rec) return null;
    const shot = rec.make(puppetLandmarks(m, parts, st.view), st.puppet.frame, fps);
    const extra = st.puppet.extra;
    const puppet: Puppet = {
        ...shot.puppet, ...(extra || {}),
        angles: { ...(shot.puppet.angles || {}), ...((extra && extra.angles) || {}) },
        states: { ...(shot.puppet.states || {}), ...((extra && extra.states) || {}) },
        reach: [...(shot.puppet.reach || []), ...((extra && extra.reach) || [])],
        weight: st.puppet.weight,
    };
    return { ...shot, puppet };
};

export type RigActorProps = Omit<RigFigureProps, 'height' | 'style' | 'action' | 'actionFrame' | 'actionStep'> & {
    /** The moves in frames (movesFromPlan turns a plan's seconds into these). */
    moves?: Move[];
    /** The stage's width in px, and the floor's y in px (the feet stand on it). */
    stageWidth: number; floorY: number;
    /** The figure's rendered height in px. */
    height: number;
    /** Where it stands before its first move (0-1) and which way it faces; default the middle, its library's way. */
    startX?: number; face?: Side;
    /** The poses this character may change to (parts libraries; its own list). */
    poses?: Record<string, string[]>;
    /** A schedule made once (planMoves) instead of on every frame. */
    plan?: MotionPlan;
    style?: React.CSSProperties;
};

/** The pose keys a parts figure needs for a schedule's pose actions (on top of its own timeline). */
export const poseTimelineOf = (plan: MotionPlan, parts: Record<string, string>, timeline?: PoseKey[]): PoseKey[] | undefined => {
    const keys: PoseKey[] = [...(timeline || [])];
    for (const s of plan.segs) {
        if (s.kind !== 'action' || !s.pose) continue;
        keys.push({ from: s.start, parts: s.pose });
        keys.push({ from: s.end, parts: Object.fromEntries(Object.keys(s.pose).map((k) => [k, parts[k]])) });
    }
    return keys.length ? keys.sort((a, b) => a.from - b.from) : undefined;
};

/** A character that moves on a stage: absolutely placed, its feet on `floorY`, any library. */
export const RigActor = (props: RigActorProps): React.ReactElement | null => {
    const { moves = [], stageWidth, floorY, height, startX, face, poses, plan: given, style, timeline, fps = 30, flip = false, ...fig } = props;
    const m = fig.manifest;
    const native = nativeFacing(m);
    const plan = given || planMoves(moves, { manifest: m, parts: fig.parts, fps, stageWidth, height, startX, face: face ?? (flip ? other(native) : native), poses, gaitStyle: fig.gaitStyle });
    const st = actorAt(plan, fig.frame, height);
    const w = plan.figureWidth;
    const go = plan.groundOffset;
    // hub batch 3: a prop that was put down stays where the hand left it (stage px), whatever the figure does next
    const left = putDownProps(plan, fig, fig.frame, height, floorY, native);
    if (!st.visible) return left.length ? <>{left}</> : null;
    const roles = m.roles || {};
    const frames = isFrames(m);
    const rigged = isRig(m);
    const stepped = frames || rigged;
    const transform = `translateY(${-st.lift}px) rotate(${st.lean}deg) scale(${st.turn}, ${st.squash})`;
    // 4 Dec 2026: a puppet move: the recipe's pose and its props (in the figure's own units, mirrored with it)
    const shot = rigged ? puppetShot(m, fig.parts, st, fps) : null;
    let layer: ((n: React.ReactNode, key: string) => React.ReactNode) | null = null;
    if (shot) {
        const fam = m.families[Object.keys(m.families)[0]];
        const [vx, vy, vw, vh] = fam.view;
        const { rig } = rigOf(m, fig.parts);
        const sideways = rig.views[rigViewOf(rig, fig.parts, st.view)]?.faces === 'side';
        const mirrored = st.face !== native && sideways;
        const op = Math.min(1, (st.puppet?.weight ?? 1) * 2);
        layer = (n, key) => (
            <svg key={key} style={{ position: 'absolute', left: 0, top: 0, width: w, height, overflow: 'visible', opacity: op }} viewBox={`${vx} ${vy} ${vw} ${vh}`} data-puppet={st.puppet?.recipe}>
                <g transform={mirrored ? `translate(${2 * vx + vw} 0) scale(-1 1)` : undefined}>{n}</g>
            </svg>
        );
    }
    // 13 Dec 2026: data-moving says this frame's travel is the body's own (a walk or run, or a pose or puppet move that
    // carries it); LibraryRig's trace reports it, so a person slid across the floor by the video's code is caught
    const body = (
        <div style={{ position: 'absolute', left: st.x - w / 2, top: floorY - go, width: w, height, transform, transformOrigin: `${w / 2}px ${go}px`, ...style }}
            data-gait={st.gait || undefined} data-action={st.action || undefined} data-rig-actor=""
            data-moving={st.gait ? 'gait' : st.puppet ? 'puppet' : undefined}>
            {shot && shot.back && layer && layer(shot.back, 'puppet-back')}
            <RigFigure {...fig} fps={fps} height={height} flip={st.face !== native} puppet={shot ? shot.puppet : fig.puppet}
                timeline={stepped ? timeline : poseTimelineOf(plan, fig.parts, timeline)}
                action={stepped ? (st.gait ? roles[st.gait] : st.action || undefined) : undefined}
                actionStep={stepped && st.gait ? st.step : undefined}
                actionFrame={(frames && st.action) || (rigged && (st.action || st.gait)) ? st.actionFrame : undefined}
                actionEnd={rigged && (st.action || st.gait) ? st.actionLen : undefined}
                view={rigged ? st.view : undefined}
                gaitPose={rigged ? st.gaitPose : undefined}
                expression={st.expression ?? fig.expression}
                hold={rigged ? holdForFigure(m, fig.parts, st, plan, height, native) : undefined}
                sway={st.gait ? 0 : fig.sway} />
            {shot && shot.front && layer && layer(shot.front, 'puppet-front')}
        </div>
    );
    return left.length ? <>{left}{body}</> : body;
};

/** A hold as the figure needs it: a put_down's stage x (px) turned into the figure's rig units at where it stands. */
export const holdForFigure = (m: RigManifest, parts: Record<string, string>, st: ActorState, plan: MotionPlan, height: number, native: Side): HoldState | null => {
    if (!st.hold || st.hold.atX === undefined || !isRig(m)) return st.hold;
    const fam = m.families[Object.keys(m.families)[0]];
    const [vx, , vw, vh] = fam.view;
    const k = height / vh;
    const { rig } = rigOf(m, parts);
    const view = rig.views[rigViewOf(rig, parts, st.view)];
    const mirrored = st.face !== native && view.faces === 'side';
    const px = st.hold.atX - (st.x - plan.figureWidth / 2);          // stage px -> the figure's own px
    const rx = mirrored ? (vw * k + vx * k - px) / k : (px + vx * k) / k;
    return { ...st.hold, atX: rx };
};

/** The frame a put_down lets go of its prop. */
export const putReleaseFrame = (s: { start: number; len: number }): number => s.start + Math.max(0, Math.ceil(PUT_RELEASE * s.len) - 1);

/** Every prop a put_down has let go of by `frame`, drawn on the stage where the hand left it. */
const putDownProps = (plan: MotionPlan, fig: Omit<RigActorProps, 'stageWidth' | 'floorY' | 'height'>, frame: number, height: number, floorY: number,
    native: Side): React.ReactElement[] => {
    const m = fig.manifest;
    if (!isRig(m) || !fig.heldProps) return [];
    const out: React.ReactElement[] = [];
    for (const s of plan.segs) {
        if (s.kind !== 'hold' || s.hold !== 'put_down' || !s.prop) continue;
        const rel = putReleaseFrame(s);
        if (frame < rel) continue;
        const def = fig.heldProps[s.prop];
        if (!def) continue;
        const a = actorAt(plan, rel, height);
        const fs0 = rigFrameState(m, { parts: fig.parts, frame: rel, view: a.view, gaitPose: a.gaitPose, hold: holdForFigure(m, fig.parts, a, plan, height, native),
            gaitStyle: fig.gaitStyle,
            propSize: (p) => (fig.heldProps && fig.heldProps[p] ? fig.heldProps[p].size : null) });
        const fs = { ...fs0, held: fs0.held || [] };
        const hp = fs.held.find((x) => x.prop === s.prop);
        if (!hp) continue;
        const fam = m.families[Object.keys(m.families)[0]];
        const [vx, vy, vw, vh] = fam.view;
        const k = height / vh;
        const mirrored = a.face !== native && m.parts[m.types[0].id][fig.parts[m.types[0].id]]?.rig?.views[fs.view]?.faces === 'side';
        const wpx = vw * k;
        const K: Affine = mirrored ? [-k, 0, 0, k, wpx + vx * k, -vy * k] : [k, 0, 0, k, -vx * k, -vy * k];
        const bx = heldPropBox({ ...hp, opacity: 1 }, K, height, mirrored);
        const ox = a.x - plan.figureWidth / 2, oy = floorY - plan.groundOffset;
        out.push(
            <div key={`put-${s.move}`} data-put-down={s.prop} style={{ position: 'absolute', left: ox + bx.left, top: oy + bx.top, width: bx.width, height: bx.height }}>
                {def.node}
            </div>,
        );
    }
    return out;
};

/** A plan's moves (seconds from the start of the video, as in scenes[].characters[].motion) -> Move[] in frames, from `offsetSeconds`. */
export type PlanMove = {
    at_s: number; do: Move['do']; x?: number; from?: Side | 'pocket' | 'other_hand'; to?: Side; dir?: Side | 'front'; face?: Side; gait?: Gait; action?: string; for_s?: number;
    expression?: string;
    /** Hub batch 3: a hold move. */
    hold?: HoldKind; prop?: string; hand?: Hand; surface?: number; other?: string;
    /** 4 Dec 2026: a puppet move (a recipe from PUPPET_RECIPES, and anything to add to its pose). */
    recipe?: string; puppet?: Puppet;
    /** 12 Dec 2026: a free pose's keys, each at `t_s` seconds from the start of the move (FreePoseKey otherwise). */
    keys?: Array<Omit<FreePoseKey, 't'> & { t_s: number }>; view?: string;
    /** 12 Dec 2026: a pose's scene props (a horse, a boat, a blanket), their keys in seconds (t_s), loop_s */
    props?: Array<Omit<SceneProp, 'keys' | 'pieces' | 'loop'> & { keys?: Array<Omit<ScenePropKey, 't'> & { t_s: number }>; loop_s?: number;
        pieces: Array<Omit<ScenePropPiece, 'keys' | 'loop'> & { keys?: Array<Omit<ScenePropKey, 't'> & { t_s: number }>; loop_s?: number }> }>;
};
export const movesFromPlan = (motion: PlanMove[], fps: number, offsetSeconds = 0): Move[] => motion.map((p) => {
    const at = Math.max(0, Math.round((p.at_s - offsetSeconds) * fps));
    switch (p.do) {
        case 'place': return { at, do: 'place', x: p.x ?? 0.5, face: p.face };
        case 'enter': return { at, do: 'enter', from: p.from === 'right' ? 'right' : 'left', x: p.x ?? 0.5, gait: p.gait };
        case 'exit': return { at, do: 'exit', to: p.to || 'right', gait: p.gait };
        case 'walk_to': case 'run_to': return { at, do: p.do, x: p.x ?? 0.5 };
        case 'face': return { at, do: 'face', dir: p.dir || 'left' };
        case 'action': return { at, do: 'action', action: p.action || '', frames: p.for_s !== undefined ? Math.round(p.for_s * fps) : undefined,
            ...(typeof p.x === 'number' ? { x: p.x } : {}) };
        case 'expression': return { at, do: 'expression', expression: p.expression || '' };
        case 'hold': return { at, do: 'hold', hold: p.hold || 'none', prop: p.prop, hand: p.hand, surface: p.surface, other: p.other,
            ...(typeof p.x === 'number' ? { x: p.x } : {}),
            from: p.from === 'other_hand' ? 'other_hand' : p.from === 'pocket' ? 'pocket' : undefined,
            frames: p.for_s !== undefined ? Math.round(p.for_s * fps) : undefined };
        case 'puppet': return { at, do: 'puppet', recipe: p.recipe || '', frames: p.for_s !== undefined ? Math.round(p.for_s * fps) : undefined,
            ...(typeof p.x === 'number' ? { x: p.x } : {}), ...(p.puppet ? { puppet: p.puppet } : {}) };
        case 'pose': {
            const pk = (ks?: Array<Omit<ScenePropKey, 't'> & { t_s: number }>) => ks && ks.map(({ t_s, ...k }) => ({ ...k, t: Math.round(t_s * fps) }));
            const props: SceneProp[] | undefined = p.props && p.props.map(({ keys, loop_s, pieces, ...pr }) => ({ ...pr,
                ...(keys ? { keys: pk(keys) } : {}), ...(loop_s ? { loop: Math.max(1, Math.round(loop_s * fps)) } : {}),
                pieces: (pieces || []).map(({ keys: kk, loop_s: ls, ...pc }) => ({ ...pc, ...(kk ? { keys: pk(kk) } : {}),
                    ...(ls ? { loop: Math.max(1, Math.round(ls * fps)) } : {}) })) }));
            return { at, do: 'pose', keys: (p.keys || []).map(({ t_s, ...k }) => ({ ...k, t: Math.round(t_s * fps) })),
                frames: p.for_s !== undefined ? Math.round(p.for_s * fps) : undefined, ...(typeof p.x === 'number' ? { x: p.x } : {}),
                ...(p.view ? { view: p.view } : {}), ...(props ? { props } : {}) };
        }
        default: throw new RigError(`unknown move "${(p as { do: string }).do}"`);
    }
});
