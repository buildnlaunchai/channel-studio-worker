// A channel's cast as <LibraryRig> props. The cast comes from the Hub
// (bin/hub channel_characters → tools/characters.py fetch → characters.json
// in the video's work folder), never from a file in a kit: a cast member
// always gets the same parts, and may only change to its own poses (same
// outfit). Someone who is not in the cast is a silhouette (or off screen).
//
// Moving: castActor(cast, key, moves) gives <LibraryActor> props for a cast
// member (its parts, its own poses, its tint and seed); the moves come from
// the plan's scenes[].characters[].motion (movesFromPlan) and may only use
// the member's own actions (memberActions).
//
// Look figures: a Guide cast member with no Character is in `figures`
// (tools/look_figures.py, written once per video by tools/characters.py
// fetch --guide), drawn in code from its Look. castFigure / figureActor give
// <FigureRig> / <FigureActor> props; person / personActor pick for a key:
// the Character when there is one (it always wins), else the figure.
import type { FigureActorProps, FigureRigProps, LibraryActorProps, LibraryRigProps } from './LibraryRig';
import { getLibrary, libraryIds, registerCast } from './LibraryRig';
import { RigError, characterActions, characterProblems, gaitStyleFromText, isFrames, isRig, rand, type GaitStyle, type HeldProp, type Move, type PoseKey, type RigManifest } from './rig-core';
import { FIGURE_POSES, figureManifest, figurePoses, type FigureSpec } from './look-figure';

export type CastCharacter = {
    id?: string; key: string; name: string; role?: string | null;
    library: string; parts: Record<string, string>; poses?: Record<string, string[]>;
    expression?: string | null; tint?: string | null; seed?: number; flip?: boolean; sway?: number;
    voice?: { voice_id: string; name?: string } | null; credit?: string;
    /** contract 28: a built character's files, and whether a person still has to approve it ("Draft - approve?"). */
    rig?: { source: string; files_base: string; manifest_url?: string; build_id?: string | null } | null; draft?: boolean;
    /** Batch 2: how this character walks and runs (weight and energy 0-1); default: guessed from its name and role. */
    motion?: GaitStyle | null;
};
export type Cast = {
    channel_id?: string; characters: CastCharacter[]; credits?: string[];
    /** Guide cast members with no Character, drawn from their Look (tools/characters.py fetch --guide). */
    figures?: FigureSpec[];
    /** contract 28: characters made in the Hub (built-<key>-<tag>): their manifest and files under the kit's public/. */
    built?: Record<string, { manifest: RigManifest; base: string }>;
    /** Hub batch 6: cast members with no drawable character (tools/characters.py load_cast): never drawn from another
     *  character's library; the planner flags anyone who names them. */
    missing?: Array<{ key: string; name: string; role?: string | null; library?: string; why: string; text: string }>;
};

export const castKeys = (cast: Cast): string[] => cast.characters.map((c) => c.key);

const member = (cast: Cast, key: string): CastCharacter => {
    registerCast(cast);
    const c = cast.characters.find((x) => x.key === key);
    const gone = !c && (cast.missing || []).find((x) => x.key === key);
    if (gone) throw new RigError(`cast: ${gone.text} (${gone.why}). Give them appearance: new, a silhouette or off screen.`);
    if (!c) throw new RigError(`cast: no cast member "${key}" (cast: ${castKeys(cast).join(', ') || 'none'}). Someone not in the cast is a silhouette or off screen.`);
    return c;
};

/** A cast member's poses per poseable part type (its own part first). */
export const memberPoses = (cast: Cast, key: string): Record<string, string[]> => {
    const c = member(cast, key);
    const m = getLibrary(c.library);
    const out: Record<string, string[]> = {};
    for (const t of m.types.filter((x) => x.poseable)) {
        out[t.id] = Array.from(new Set([c.parts[t.id], ...((c.poses && c.poses[t.id]) || [])]));
    }
    return out;
};

/**
 * <LibraryRig> props for a cast member. `timeline` changes only its poses:
 * a string is a pose of a library with one pose part type,
 * or [{from, parts: {type: id}}] for any library.
 */
export const castMember = (cast: Cast, key: string, timeline?: string | PoseKey[]): LibraryRigProps => {
    const c = member(cast, key);
    const m = getLibrary(c.library);
    const problems = characterProblems(m, c);
    if (problems.length) throw new RigError(`cast: ${key}: ${problems.join('; ')}`);
    const allowed = memberPoses(cast, key);
    const poseTypes = Object.keys(allowed);
    let keys: PoseKey[] | undefined;
    let parts = { ...c.parts };
    if (typeof timeline === 'string' && isFrames(m)) {
        // a frames library has no pose parts: the string is one of its actions
        if (!m.actions || !m.actions[timeline]) throw new RigError(`cast: ${key}: ${m.name} has no action "${timeline}" (its actions: ${Object.keys(m.actions || {}).join(', ')})`);
        return { library: c.library, parts, action: timeline, tint: c.tint || undefined, seed: c.seed ?? 1, flip: c.flip ?? false, sway: c.sway ?? 1 };
    }
    if (typeof timeline === 'string') {
        if (poseTypes.length !== 1) throw new RigError(`cast: ${key}: ${m.name} has ${poseTypes.length} pose parts (${poseTypes.join(', ')}); give {from, parts} keys`);
        parts = { ...parts, [poseTypes[0]]: timeline };
    } else if (timeline) keys = timeline;
    const used: Array<[string, string]> = [];
    for (const [t, p] of Object.entries(parts)) if (allowed[t]) used.push([t, p]);
    for (const k of keys || []) for (const [t, p] of Object.entries(k.parts)) used.push([t, p]);
    for (const [t, p] of used) {
        if (!allowed[t]) throw new RigError(`cast: ${key}: ${t} is not a pose part of ${m.name}`);
        if (!allowed[t].includes(p)) throw new RigError(`cast: ${key} cannot take ${t} "${p}" (its outfit's poses: ${allowed[t].join(', ')})`);
    }
    return {
        library: c.library, parts, timeline: keys, expression: c.expression || undefined, tint: c.tint || undefined,
        seed: c.seed ?? 1, flip: c.flip ?? false, sway: c.sway ?? 1,
    };
};

/** The actions a cast member can do in a plan's motion (its library's, through its own poses for a parts library). */
export const memberActions = (cast: Cast, key: string): string[] => {
    const c = member(cast, key);
    return Object.keys(characterActions(getLibrary(c.library), c.parts, memberPoses(cast, key)));
};

/** <LibraryActor> props (without the stage) for a cast member that moves; refuses an action it cannot do. */
export const castActor = (cast: Cast, key: string, moves: Move[], heldProps?: Record<string, HeldProp>): Omit<LibraryActorProps, 'stageWidth' | 'floorY' | 'height'> => {
    const base = castMember(cast, key);
    const can = memberActions(cast, key);
    for (const mv of moves) {
        if (mv.do === 'action' && !can.includes(mv.action)) throw new RigError(`cast: ${key} cannot "${mv.action}" (it can: ${can.join(', ') || 'nothing'})`);
        // hub batch 3: a hold puts the video's own prop (one design per named prop) in the hands of a rig character
        if (mv.do === 'hold') {
            if (!isRig(getLibrary(member(cast, key).library))) throw new RigError(`cast: ${key} is not a rig character: it cannot hold the ${mv.prop || 'prop'} (draw it in the set)`);
            for (const p of [mv.prop, mv.other]) {
                // (hub batch 5: or one of the character's own props, cut from its parts sheet: rig.props)
                const mem = member(cast, key), lib = getLibrary(mem.library);
                const own = ((lib.parts[lib.types[0].id][mem.parts[lib.types[0].id]] || {}).rig?.props || {})[p || ''];
                if (p && !(heldProps && heldProps[p]) && !own) throw new RigError(`cast: ${key} holds "${p}", which is not one of the video's props (pass its HeldProp in heldProps) or the character's own`);
            }
        }
    }
    return { ...base, moves, poses: memberPoses(cast, key), gaitStyle: memberGait(cast, key), ...(heldProps ? { heldProps } : {}) };
};

/**
 * Batch 2: a cast member's weight and energy for its natural walk and run: its own `motion`, else its rig's, else
 * guessed from its name and role (Nonna Vee walks slower and heavier, a delivery kid bounces). Pass the same style
 * to planMoves when a scene needs where the character is (a light, a shadow).
 */
export const memberGait = (cast: Cast, key: string): GaitStyle | undefined => {
    const c = member(cast, key);
    if (c.motion) return c.motion;
    const m = getLibrary(c.library);
    const ch = m.parts[m.types[0].id] && m.parts[m.types[0].id][c.parts[m.types[0].id]];
    if (ch && ch.rig && ch.rig.motion) return ch.rig.motion;
    const guess = gaitStyleFromText(`${c.name} ${c.role || ''}`);
    return Object.keys(guess).length ? guess : undefined;
};

/** Someone who is not in the cast: the library's silhouette parts in one flat color, no face. */
export const silhouette = (library: string, color = '#2B2B33', seed = 7): LibraryRigProps => {
    const m = getLibrary(library);
    return { library, parts: { ...m.silhouette }, silhouette: color, blink: false, seed };
};

// ---------------------------------------------------------------- Look figures (no Character)

const norm = (s: string | null | undefined) => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();

/** The Guide cast keys drawn as figures. */
export const figureKeys = (cast: Cast): string[] => (cast.figures || []).map((f) => f.key);

/** A Character for this key or name? (a Guide key "old_rosa" matches a Character key "old-rosa"). Rigs always win. */
const rigFor = (cast: Cast, key: string): CastCharacter | undefined =>
    cast.characters.find((c) => c.key === key) || cast.characters.find((c) => norm(c.key) === norm(key) || norm(c.name) === norm(key));

const figure = (cast: Cast, key: string): FigureSpec => {
    const f = (cast.figures || []).find((x) => x.key === key) || (cast.figures || []).find((x) => norm(x.key) === norm(key) || norm(x.name) === norm(key));
    if (!f) {
        throw new RigError(`cast: no figure "${key}" (figures: ${figureKeys(cast).join(', ') || 'none'}; Characters: ${castKeys(cast).join(', ') || 'none'}). `
            + 'A Guide cast member is a figure only when it has no Character and its Look is not "voice only".');
    }
    return f;
};

/** <FigureRig> props for a Guide cast member drawn from its Look. `pose` = one of its poses, or [{from, parts: {body: pose}}]. */
export const castFigure = (cast: Cast, key: string, pose?: string | PoseKey[]): FigureRigProps => {
    const f = figure(cast, key);
    if (rigFor(cast, f.key) || rigFor(cast, f.name)) throw new RigError(`cast: ${key} has a Character (${(rigFor(cast, f.key) || rigFor(cast, f.name))!.key}): draw it with castMember, never as a figure`);
    const poses = figurePoses(f);
    const m = figureManifest(f);
    let timeline: PoseKey[] | undefined;
    let parts = { ...m.defaults };
    if (typeof pose === 'string') {
        if (!poses.includes(pose)) throw new RigError(`cast: ${key} has no pose "${pose}" (its poses: ${poses.join(', ')})`);
        parts = { ...parts, body: pose };
    } else if (pose) {
        for (const k of pose) for (const [t, p] of Object.entries(k.parts)) {
            if (t !== 'body') throw new RigError(`cast: ${key}: only the body changes pose (got ${t})`);
            if (!poses.includes(p)) throw new RigError(`cast: ${key} has no pose "${p}" (its poses: ${poses.join(', ')})`);
        }
        timeline = pose;
    }
    return { spec: f, parts, timeline, seed: f.seed, sway: 1 };
};

/** The actions a figure can do in a plan's motion (its poses, and jump). */
export const figureActions = (cast: Cast, key: string): string[] => Object.keys(figureManifest(figure(cast, key)).actions || {});

/** <FigureActor> props (without the stage) for a figure that moves; refuses an action it cannot do. */
export const figureActor = (cast: Cast, key: string, moves: Move[]): Omit<FigureActorProps, 'stageWidth' | 'floorY' | 'height'> => {
    const base = castFigure(cast, key);
    const can = figureActions(cast, key);
    for (const mv of moves) {
        if (mv.do === 'action' && !can.includes(mv.action)) throw new RigError(`cast: ${key} cannot "${mv.action}" (it can: ${can.join(', ')})`);
    }
    return { ...base, moves, poses: { body: figurePoses(base.spec) } };
};

/**
 * Anyone in the cast by key (or name): the Character when there is one — it always wins — else the
 * Guide cast member's figure. Draw `kind: 'rig'` with <LibraryRig {...props}/>, `kind: 'figure'` with <FigureRig {...props}/>.
 * `pose` for a figure is one of FIGURE_POSES; for a Character, castMember's timeline.
 */
export const person = (cast: Cast, key: string, pose?: string | PoseKey[]):
    { kind: 'rig'; key: string; props: LibraryRigProps } | { kind: 'figure'; key: string; props: FigureRigProps } => {
    const rig = rigFor(cast, key);
    if (rig) return { kind: 'rig', key: rig.key, props: castMember(cast, rig.key, pose) };
    const f = figure(cast, key);
    return { kind: 'figure', key: f.key, props: castFigure(cast, f.key, pose) };
};

/** As person(), for someone who moves: <LibraryActor> or <FigureActor> props. */
export const personActor = (cast: Cast, key: string, moves: Move[]):
    { kind: 'rig'; key: string; props: ReturnType<typeof castActor> } | { kind: 'figure'; key: string; props: ReturnType<typeof figureActor> } => {
    const rig = rigFor(cast, key);
    if (rig) return { kind: 'rig', key: rig.key, props: castActor(cast, rig.key, moves) };
    const f = figure(cast, key);
    return { kind: 'figure', key: f.key, props: figureActor(cast, f.key, moves) };
};

export { FIGURE_POSES };

// ---- hub batch 5: the shared Extras (generic background people; tools/extras.py) ----

/** The Extras library a video uses: the channel-style one tools/extras.py channel built (registered like a built
 *  character, `built-extras-<style>`), else the shared neutral one — found by the library's `extras` flag, never by
 *  name (libraries are data). */
export const extrasLibrary = (): string => {
    const ids = libraryIds().filter((id) => getLibrary(id).extras === true);
    const built = ids.find((id) => id.startsWith('built-'));
    if (built) return built;
    if (!ids.length) throw new RigError('extras: no Extras library is installed (python3 tools/extras.py library)');
    return ids[0];
};

/** <LibraryActor> props for one Extra (a crowd, a passer-by; never a cast member, never speaks). */
export const extrasActor = (library: string, key: string, moves: Move[]): Omit<LibraryActorProps, 'stageWidth' | 'floorY' | 'height'> => {
    const m = getLibrary(library);
    const id = m.types[0].id;
    if (!m.parts[id] || !m.parts[id][key]) throw new RigError(`extras: no "${key}" in ${library} (it has: ${Object.keys(m.parts[id] || {}).join(', ')})`);
    let seed = 1;
    for (const ch of key) seed = (seed * 31 + ch.charCodeAt(0)) % 9973;
    return { library, parts: { [id]: key, view: 'three-quarter' }, moves, seed };
};

/** `count` Extras for a crowd, all different while there are enough, the same for the same seed. */
export const extrasCrowd = (library: string, count: number, seed = 0): string[] => {
    const m = getLibrary(library);
    const keys = Object.keys(m.parts[m.types[0].id] || {}).sort((a, b) => rand(`${seed}:${a}`) - rand(`${seed}:${b}`));
    return Array.from({ length: Math.max(0, count) }, (_, i) => keys[i % keys.length]);
};

// ---- ERP v44: the shared Repertory (tools/repertory.py fetch → repertory.json) ----

/** What a video reads of the Repertory (tools/repertory.py fetch): the switch, the restyle, the characters and their
 *  built files (registered like built cast members), and (tools/repertory.py channel) their channel-style copies. */
export type RepertoryData = {
    supporting_repertory?: boolean; repertory_restyle?: 'channel' | 'original';
    repertory?: Array<{ character_id: string; name: string; library: string; parts: Record<string, string>; seed?: number; roles?: string[] }>;
    built?: Record<string, { manifest: RigManifest; base: string }>;
    /** Repertory library id -> its channel-style copy's library id (registered in `built` too). */
    restyled?: Record<string, string>;
};

/** <LibraryActor> props for a Repertory character playing a supporting role (tools/repertory.py plan said who): in the
 *  channel's own style when its copy was made (repertory_restyle "channel"), else as drawn. Never a cast member. */
export const repertoryActor = (rep: RepertoryData, characterId: string, moves: Move[]): Omit<LibraryActorProps, 'stageWidth' | 'floorY' | 'height'> => {
    registerCast({ characters: [], built: rep.built });
    if (!rep.supporting_repertory) throw new RigError('repertory: this channel does not use the Repertory (its Guide switch is off)');
    const r = (rep.repertory || []).find((x) => x.character_id === characterId);
    if (!r) throw new RigError(`repertory: no Repertory character ${characterId} for this channel`);
    const lib = (rep.repertory_restyle !== 'original' && rep.restyled && rep.restyled[r.library]) || r.library;
    return { library: lib, parts: { ...r.parts, view: 'three-quarter' }, moves, seed: r.seed ?? 3 };
};
