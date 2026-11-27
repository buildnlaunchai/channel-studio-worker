// Hub batch 3, phase 4: the layout gate. Reads a video's shot layouts (work/<ep>/layout-*.json, the same numbers the
// composition draws from) and fails what a person saw in QC: text out of its box, a building sign at or under the
// ground, a character cut by the frame's edge, a head cropped at the top, a wall clock right behind a head, a
// background edge that shows, a door already open before anyone opens it, a named prop drawn two different ways.
//
//   deno run --no-check --allow-read --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/layout-check.ts work/ep/layout-1.json [...]
//   (tools/visual_gates.py layout runs it and prints the report; exit 1 = a gate failed)
//
// layout.json:
// { "width": 1920, "height": 1080, "fps": 30, "shots": [{
//     "id": "S4", "from": 0, "to": 180,                      // frames of the composition
//     "camera": {"keys": [{at, x, y, zoom}]} | {"location": {"horizon": 0.55, "reach": 300, "follow": "gus" | "shift": [...]}} | null,
//     "actors": [{"key": "gus", "library": "caparison-rigs", "manifest": "path/parts.json"?, "parts": {...}, "moves": [...],
//                 "stageWidth": 1920, "floorY": 900, "height": 620, "crop": "full" | "close_up", "depth": 1}],
//     "texts": [{"id": "folder", "text": "CASE 7: THE LOST HOUR", "box": [x, y, w, h], "font": "mono", "max": 64, "min": 22, "padding": 0.08, "upper": true}],
//     "signs": [{"id": "archive", "box": [x, y, w, h], "entrance": [x, y, w, h], "ground": 1000, "facade": [x, y, w, h]?}],
//     "props": [{"key": "wall_clock", "box": [x, y, w, h], "depth": 1, "design": "WallClock"}],
//     "layers": [{"id": "skyline", "depth": 0.3, "box": [x, y, w, h]}],          // code-drawn layers under a keys camera
//     "doors": [{"id": "office", "at": 45, "cue": 44}]                             // opens at `at`; `cue` = the plan's action frame
// }]}
import { actorAt, figureBox, isRig, planMoves, rigFrameState, rigOf, rigPose, type Move, type RigManifest } from './rig-core.tsx';
import { followShift, plateTransform } from './location-core.tsx';
import { coverGap, fitText, signProblems, visibleRect, type Box, type FontKind } from '../../pipeline/motion/src/layout.ts';

type B4 = [number, number, number, number];
const box = (b: B4): Box => ({ x: b[0], y: b[1], w: b[2], h: b[3] });
export type Problem = { shot: string; gate: string; at_s?: number; problem: string };

type Cam = { keys?: Array<{ at: number; x?: number; y?: number; zoom?: number }>; location?: { horizon: number; reach?: number; follow?: string; shift?: number[] } } | null;
type Actor = { key: string; library: string; manifest?: string; parts: Record<string, string>; moves?: Move[]; stageWidth: number; floorY: number; height: number; crop?: 'full' | 'close_up'; depth?: number };
export type Shot = {
    id: string; from: number; to: number; camera?: Cam; actors?: Actor[];
    texts?: Array<{ id: string; text: string; box: B4; font?: FontKind; max?: number; min?: number; padding?: number; upper?: boolean; lineHeight?: number; tracking?: number }>;
    signs?: Array<{ id: string; box: B4; entrance: B4; ground: number; facade?: B4 }>;
    props?: Array<{ key: string; box: B4; depth?: number; design?: string; behind?: boolean }>;
    layers?: Array<{ id: string; depth: number; box: B4 }>;
    doors?: Array<{ id: string; at: number; cue?: number }>;
};
export type Layout = { width: number; height: number; fps: number; shots: Shot[] };

const lerpKeys = (keys: NonNullable<Cam>['keys'], f: number, prop: 'x' | 'y' | 'zoom', dflt: number) => {
    const ks = (keys || []).filter((k) => k[prop] !== undefined).sort((a, b) => a.at - b.at);
    if (!ks.length) return dflt;
    if (f <= ks[0].at) return ks[0][prop] as number;
    for (let i = 1; i < ks.length; i++) {
        if (f <= ks[i].at) {
            const t = (f - ks[i - 1].at) / Math.max(1, ks[i].at - ks[i - 1].at);
            return (ks[i - 1][prop] as number) + ((ks[i][prop] as number) - (ks[i - 1][prop] as number)) * t;
        }
    }
    return ks[ks.length - 1][prop] as number;
};

/** A world point (px of a layer at `depth`) on screen through the shot's camera at frame f. */
const screenOf = (L: Layout, cam: Cam | undefined, f: number, depth: number, shiftAt: (f: number) => number) => {
    if (cam && cam.keys) {
        const c = { x: lerpKeys(cam.keys, f, 'x', L.width / 2), y: lerpKeys(cam.keys, f, 'y', L.height / 2), zoom: lerpKeys(cam.keys, f, 'zoom', 1) };
        const cx = L.width / 2 + (c.x - L.width / 2) * depth, cy = L.height / 2 + (c.y - L.height / 2) * depth;
        const z = 1 + (c.zoom - 1) * depth;
        return (p: [number, number]): [number, number] => [L.width / 2 + (p[0] - cx) * z, L.height / 2 + (p[1] - cy) * z];
    }
    if (cam && cam.location) {
        const t = plateTransform(depth, { shift: shiftAt(f), reach: cam.location.reach ?? 0 }, L.width);
        const hz = cam.location.horizon * L.height;
        return (p: [number, number]): [number, number] => [L.width / 2 + (p[0] - L.width / 2) * t.scale + t.x, hz + (p[1] - hz) * t.scale];
    }
    return (p: [number, number]): [number, number] => p;
};
const mapBox = (fn: (p: [number, number]) => [number, number], b: Box): Box => {
    const a = fn([b.x, b.y]), z = fn([b.x + b.w, b.y + b.h]);
    return { x: a[0], y: a[1], w: z[0] - a[0], h: z[1] - a[1] };
};
const overlap = (a: Box, b: Box) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));

const manifests = new Map<string, RigManifest>();
const manifestOf = (a: Actor): RigManifest => {
    const id = a.manifest || a.library;
    if (!manifests.has(id)) {
        const path = a.manifest || new URL(`./${a.library}/parts.json`, import.meta.url);
        let m: unknown;
        try { m = JSON.parse(Deno.readTextFileSync(path)); } catch {
            throw new Error(`layout: no library "${a.library}" (give "manifest": the built character's parts.json)`);
        }
        manifests.set(id, m as RigManifest);
    }
    return manifests.get(id)!;
};

/** The actor's body and head boxes (stage px, camera at rest) at frame f, and whether it is on its way in or out. */
const plans = new WeakMap<Actor, ReturnType<typeof planMoves>>();
export const actorBoxes = (a: Actor, f: number, fps: number) => {
    const m = manifestOf(a);
    if (!plans.has(a)) plans.set(a, planMoves(a.moves || [], { manifest: m, parts: a.parts, fps, stageWidth: a.stageWidth, height: a.height }));
    const plan = plans.get(a)!;
    const st = actorAt(plan, f, a.height);
    const seg = plan.segs.find((s) => s.kind === 'gait' && f >= s.start && f < s.end) as { enter?: boolean; exit?: boolean } | undefined;
    const moving = !!(seg && (seg.enter || seg.exit));
    const fb = figureBox(m, a.parts, a.height);
    const left = st.x - fb.width / 2, top = a.floorY - fb.groundOffset;
    if (!isRig(m)) {
        const body = { x: left + fb.width * 0.15, y: top, w: fb.width * 0.7, h: a.height };
        return { visible: st.visible, moving, body, head: { x: body.x + body.w * 0.25, y: top, w: body.w * 0.5, h: a.height * 0.16 } };
    }
    const { rig } = rigOf(m, a.parts);
    const fs = rigFrameState(m, { parts: a.parts, frame: f, view: st.view, gaitPose: st.gaitPose, action: st.gait ? (m.roles || {})[st.gait] : st.action || undefined,
        actionFrame: st.gait || st.action ? st.actionFrame : undefined, actionEnd: st.gait || st.action ? st.actionLen : undefined, sway: 0 });
    const view = rig.views[fs.view];
    const placed = rigPose(rig, fs.view, { angles: fs.angles, states: fs.states, mirror: fs.mirror, grow: fs.grow, offset: [0, view.shift + fs.dy], nudge: fs.nudge });
    const fam = m.families[Object.keys(m.families)[0]];
    const [vx, vy, vw] = fam.view;
    const k = fb.scale;
    const flip = st.face !== (m.facing === 'left' ? 'left' : 'right') && view.faces === 'side';
    const toPx = (x: number, y: number): [number, number] => [left + (flip ? vw * k - (x - vx) * k : (x - vx) * k), top + (y - vy) * k];
    const bbox = (ids: string[]) => {
        let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
        for (const id of ids) {
            const pb = placed[id];
            const pd = pb && rig.pieces[pb.piece];
            if (!pd) continue;
            for (const [px, py] of [[0, 0], [pd.size[0], 0], [0, pd.size[1]], [pd.size[0], pd.size[1]]]) {
                const [x, y] = toPx(pb.image[0] * px + pb.image[2] * py + pb.image[4], pb.image[1] * px + pb.image[3] * py + pb.image[5]);
                x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y);
            }
        }
        return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
    };
    const ids = view.draw.filter((b) => !view.bones.find((x) => x.id === b)?.prop);
    const headIds = view.bones.filter((b) => b.id === 'head' || b.parent === 'head').map((b) => b.id);
    return { visible: st.visible, moving, body: bbox(ids), head: bbox(headIds.length ? headIds : ids.slice(0, 1)) };
};

export const checkLayout = (L: Layout): { ok: boolean; problems: Problem[]; checked: Record<string, number> } => {
    const P: Problem[] = [];
    const n = { texts: 0, signs: 0, actor_frames: 0, props: 0, layers: 0, doors: 0 };
    const W = L.width, H = L.height, fps = L.fps || 30;
    const designs = new Map<string, { design: string; shot: string }>();
    const sec = (f: number) => Math.round((f / fps) * 100) / 100;
    for (const s of L.shots) {
        for (const t of s.texts || []) {
            n.texts++;
            const b = box(t.box);
            const fit = fitText(t.text, b, { font: t.font, max: t.max, min: t.min, padding: t.padding, upper: t.upper, lineHeight: t.lineHeight, tracking: t.tracking });
            if (!fit.fits) P.push({ shot: s.id, gate: 'text_fits', problem: `"${t.text.slice(0, 60)}" (${t.id}) does not fit its ${b.w}x${b.h} box even at ${fit.size}px: ${fit.overflow}px over (make the box bigger or the text shorter)` });
            if (b.x < 0 || b.y < 0 || b.x + b.w > W || b.y + b.h > H) P.push({ shot: s.id, gate: 'text_in_frame', problem: `the ${t.id} text box runs off the frame` });
        }
        for (const g of s.signs || []) {
            n.signs++;
            for (const pr of signProblems(box(g.box), box(g.entrance), g.ground, g.facade ? box(g.facade) : undefined)) P.push({ shot: s.id, gate: 'sign_place', problem: `${g.id}: ${pr}` });
        }
        for (const p of s.props || []) {
            if (!p.design) continue;
            const was = designs.get(p.key);
            if (was && was.design !== p.design) P.push({ shot: s.id, gate: 'prop_continuity', problem: `"${p.key}" is drawn as ${p.design} here but as ${was.design} in ${was.shot}: one design per named prop, in every shot` });
            if (!was) designs.set(p.key, { design: p.design, shot: s.id });
        }
        for (const d of s.doors || []) {
            n.doors++;
            if (d.cue !== undefined && Math.abs(d.at - d.cue) > 0.35 * fps) P.push({ shot: s.id, gate: 'door_on_action', at_s: sec(d.at), problem: `door ${d.id} opens at ${sec(d.at)} s but the action is at ${sec(d.cue)} s` });
            if (d.at <= s.from) P.push({ shot: s.id, gate: 'door_on_action', at_s: sec(d.at), problem: `door ${d.id} is already open when the shot starts (it must start shut and open on the action)` });
        }
        // the camera: the walker it follows (a location camera), every frame's shift
        const followed = s.camera?.location?.follow ? (s.actors || []).find((a) => a.key === s.camera!.location!.follow) : undefined;
        const xAt = followed ? (f: number) => actorBoxes(followed, f, fps).body.x + actorBoxes(followed, f, fps).body.w / 2 : null;
        const shiftAt = (f: number) => s.camera?.location?.shift ? (s.camera.location.shift[f - s.from] ?? 0)
            : xAt ? followShift(xAt, f, { width: W, from: s.from, reach: s.camera!.location!.reach }) : 0;
        for (let f = s.from; f < s.to; f += 2) {
            for (const l of s.layers || []) {
                if (!s.camera?.keys) continue;
                n.layers++;
                const c = { x: lerpKeys(s.camera.keys, f, 'x', W / 2), y: lerpKeys(s.camera.keys, f, 'y', H / 2), zoom: lerpKeys(s.camera.keys, f, 'zoom', 1) };
                const gap = coverGap(box(l.box), visibleRect(c, l.depth, W, H, 0));
                if (gap > 0.5) { P.push({ shot: s.id, gate: 'background_cover', at_s: sec(f), problem: `the ${l.id} layer's edge shows (${gap.toFixed(0)} px short): draw it bigger or keep the camera inside it` }); break; }
            }
            for (const a of s.actors || []) {
                const ab = actorBoxes(a, f, fps);
                if (!ab.visible || ab.moving) continue;
                n.actor_frames++;
                const to = screenOf(L, s.camera, f, a.depth ?? 1, shiftAt);
                const body = mapBox(to, ab.body), head = mapBox(to, ab.head);
                const tol = 2;
                if (a.crop !== 'close_up' && (body.x < -tol || body.x + body.w > W + tol || body.y + body.h > H + tol)) {
                    P.push({ shot: s.id, gate: 'framing_cut', at_s: sec(f), problem: `${a.key} is cut by the frame's edge (${body.x < -tol ? 'left' : body.x + body.w > W + tol ? 'right' : 'bottom'}): move them in, or frame a close-up (crop: close_up)` });
                    break;
                }
                if (head.y < H * 0.015 || head.x < -tol || head.x + head.w > W + tol) {
                    P.push({ shot: s.id, gate: 'framing_head', at_s: sec(f), problem: `${a.key}'s head is cropped at the ${head.y < H * 0.015 ? 'top' : 'side'} of the frame: keep a little air above the head` });
                    break;
                }
                for (const p of s.props || []) {
                    if (p.behind === false) continue;
                    const pb = mapBox(screenOf(L, s.camera, f, p.depth ?? 1, shiftAt), box(p.box));
                    if (overlap(pb, head) > 0.15 * head.w * head.h) {
                        n.props++;
                        P.push({ shot: s.id, gate: 'framing_behind_head', at_s: sec(f), problem: `the ${p.key} is right behind ${a.key}'s head: move the prop or the character` });
                        break;
                    }
                }
            }
        }
    }
    // one report line per shot and gate (the first moment it happens)
    const seen = new Set<string>();
    const problems = P.filter((p) => { const k = `${p.shot}|${p.gate}|${p.problem.split(':')[0]}`; if (seen.has(k)) return false; seen.add(k); return true; });
    return { ok: problems.length === 0, problems, checked: n };
};

if (import.meta.main) {
    // every chapter's layouts as one video: a named prop keeps one design across all of them
    const all = Deno.args.map((p) => JSON.parse(Deno.readTextFileSync(p)) as Layout);
    if (!all.length) { console.log(JSON.stringify({ ok: false, problems: [{ shot: '-', gate: 'layout', problem: 'no layout files' }] })); Deno.exit(2); }
    const r = checkLayout({ ...all[0], shots: all.flatMap((l) => l.shots) });
    console.log(JSON.stringify(r, null, 1));
    Deno.exit(r.ok ? 0 : 1);
}
