#!/usr/bin/env python3
"""Build a new character from any source and preview it as a still sheet (contract 28).

Every source ends the same way: a one-character rig library (kits/libraries' format: library.json,
<character>/rig.json, pieces, thumbs, and the built parts.json) and a STILL preview sheet (front,
three-quarter, poses, the nine Rhubarb mouths, expressions, a blink; never a video). A person then
approves it (it joins the channel's Guide Cast, locked for every later video) or regenerates it.

    python3 tools/character_build.py upload <sheet.png> --key desmond --name Desmond --out <dir> [--fixes fixes.json] [--parts <dir>] [--torso torsos.png]
    python3 tools/character_build.py library <library> [--parts '{…}'] --out <dir>   # an installed library character: the preview only
    python3 tools/character_build.py preview <built dir> [--title …] [--subtitle …]      # the still sheet + thumbnails (Remotion stills)
    python3 tools/character_build.py strip <built dir | library id> --clip clip.json --out strip.png [--seconds 10]
    python3 tools/character_build.py reel <built dir> [--out reel.mp4]           # a short motion reel (walk in, its actions, run off)
    python3 tools/character_build.py job <build_id> [--design design.json] [--changes changes.json]
                                       # a Hub build (tasks/character-build.md): claim, build, upload, save; --changes =
                                       # what Claude decided from the person's note (tools/build_notes.py), applied and reported

Sources: **upload** — a parts sheet a person made in ChatGPT (tools/parts_sheet.py prompt) is cut into
parts, the joints and the face are found (tools/autorig.py) and the rig is built; **openai** — the
same, from the sheet the Hub made with the OpenAI API (the Hub holds the key; the worker never
calls OpenAI); **library** — a character of an installed library (only the preview). Freestyle (Claude building
a rig from its own design) was removed on 3 Dec 2026: Claude never builds a rig; a person builds every rig. `fixes` = a person's "Fix this
part": {"joints": {part: {joint: [x, y]}}, "face-front": {"eyes": …}} and new pictures of single
parts (--parts: <dir>/<part>.png, cut with parts_sheet.cut_single).

Every built rig with a neck drawn on the torso is checked in every view and every pose the sheet shows (rest,
the gestures, walk and run): the chin overlaps the neck's flat top and the head hides all of it
(autorig.secure_drawn_neck lowers the head when it would not; neck_check measures the posed rig). Every piece
carries its own edge colors under its transparent pixels (autorig.bleed), so no renderer can add a rim. A Hub
build's files go to a new folder per claim (ytch/characters/<build>-<claim>/), so a browser or the CDN never
mixes an older attempt's files with the new ones.
"""
import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import autorig  # noqa: E402
import build_notes  # noqa: E402
import parts_sheet as ps  # noqa: E402
import png_io  # noqa: E402
import quadruped  # noqa: E402
import rig_library as rl  # noqa: E402
import rig_version  # noqa: E402

SCHEMA = "caparison.character_build/1"
SOURCES = ("library", "upload", "openai", "action", "location")
SOURCE_WORDS = {"upload": "Upload rig · cut from a parts sheet", "openai": "OpenAI · cut from a generated parts sheet",
                "library": "Library character"}
PREVIEW_DIR = os.path.join(rl.LIBS, "preview")
LICENSE = """# {name}: license

{name} was made in the Caparison Hub ({source}) for Caparison's channels. Caparison may use the
character in any video, thumbnail or promotion. Parts made with the OpenAI API follow OpenAI's terms
(the output belongs to the account that made it).
"""
KEY = re.compile(r"\A[a-z][a-z0-9-]{0,39}\Z")


class BuildError(ValueError):
    """A build that cannot finish (plain words for the person; the suggestion says what to do)."""

    def __init__(self, error, suggestion="Try again, or pick another source."):
        super().__init__(error)
        self.error, self.suggestion = error, suggestion


def slug(s, n=26):
    v = re.sub(r"[^a-z0-9]+", "-", str(s or "").lower()).strip("-")[:n].strip("-")
    return v if v and v[0].isalpha() else ("c-" + v if v else "character")


def library_id(key, build_id=None):
    """A built character's library id: built-<key>-<6 hex of the build> (unique per design)."""
    tag = hashlib.sha256(str(build_id or key).encode()).hexdigest()[:6]
    return f"built-{slug(key, 26)}-{tag}"


def _library_json(lid, cid, name, source, body="biped"):
    if body == quadruped.BODY:
        q = quadruped.library_extras()
        return {
            "schema": rl.SCHEMA, "kind": "rig", "id": lid, "name": f"{name} (built)"[:60], "body": quadruped.BODY,
            "license": {"name": "Caparison's own character (made in the Hub)", "url": "https://caparisonstudio.com/",
                        "file": "LICENSE.md", "commercial_use": True, "attribution_required": False},
            "credit": "Characters: Caparison's own",
            "art_style": f"{SOURCE_WORDS.get(source, source)}: an animal on four legs, a cut-out rig with side and three-quarter "
                         "views, a walk and a trot, sit, lie down, jump, stretch, tail and ears, blinks, expressions and Rhubarb's nine mouths.",
            "source": f"Built by tools/character_build.py ({source}, quadruped) in the Hub's character builder (hub batch 1).",
            "views": q["views"], "facing": "right",
            "characters": {cid: {"label": name[:40], "rig": f"{cid}/rig.json", "default_view": q["default_view"],
                                 "thumbs": {"side": f"{cid}/thumbs/side.png", "three-quarter": f"{cid}/thumbs/three-quarter.png"}}},
            "actions": q["actions"], "roles": q["roles"],
            "tint": {"label": "Color wash", "mode": "wash", "strength": 0.25, "presets": ["#7FB2E5", "#F2C46D", "#E58F7F", "#8FD19E"]},
            "defaults": {"character": cid, "view": q["default_view"]},
            "silhouette": {"character": cid, "view": q["default_view"]},
        }
    return {
        "schema": rl.SCHEMA, "kind": "rig", "id": lid, "name": f"{name} (built)"[:60],
        "license": {"name": "Caparison's own character (made in the Hub)", "url": "https://caparisonstudio.com/",
                    "file": "LICENSE.md", "commercial_use": True, "attribution_required": False},
        "credit": "Characters: Caparison's own",
        "art_style": f"{SOURCE_WORDS.get(source, source)}: a cut-out rig with front and three-quarter views, gestures, a walk and a run, "
                     "blinks, expressions and Rhubarb's nine mouth shapes.",
        "source": f"Built by tools/character_build.py ({source}) in the Hub's character builder (contract 28).",
        "views": ["front"], "facing": "right",
        "characters": {cid: {"label": name[:40], "rig": f"{cid}/rig.json", "default_view": "three-quarter",
                             "thumbs": {"front": f"{cid}/thumbs/front.png", "three-quarter": f"{cid}/thumbs/three-quarter.png"}}},
        "actions": {
            "idle": {"label": "Idle"}, "walk": {"label": "Walk", "gait": "walk"}, "run": {"label": "Run", "gait": "run"},
            "point": {"label": "Point", "pose": "point"}, "open_palm": {"label": "Open palm", "pose": "open_palm"},
            "fist": {"label": "Fist", "pose": "fist"}, "wave": {"label": "Wave", "pose": "wave", "loop": True},
            "hand_on_hip": {"label": "Hand on hip", "pose": "hand_on_hip"},
            # 4 Dec 2026: the talk gestures (autorig.TALK_POSES; rig-core also picks them by itself while a line is said)
            **{k: {"label": v["label"], "pose": k} for k, v in autorig.TALK_POSES.items()},
        },
        "roles": {"idle": "idle", "walk": "walk", "run": "run"},
        "tint": {"label": "Color wash", "mode": "wash", "strength": 0.25, "presets": ["#7FB2E5", "#F2C46D", "#E58F7F", "#8FD19E"]},
        "defaults": {"character": cid, "view": "three-quarter"},
        "silhouette": {"character": cid, "view": "three-quarter"},
    }


def _placeholder_thumb(path):
    import numpy as np
    png_io.write_png(path, np.zeros((4, 4, 4), np.uint8))


def apply_layer_fixes(rig, fixes):
    """Rig Studio's layer fixes on a built rig, in place: `order` {view: [bone ids, back to front]} (Hub 039: the bones
    named take their places in the person's order) and `hide` {view: [bone ids]} (Hub 064, 7 Dec 2026: not drawn in
    that view, e.g. a stray scrap; the bone stays, so its children still hang on it). -> rig."""
    for v, ids in (((fixes or {}).get("order")) or {}).items():
        draw = rig["views"].get(v, {}).get("draw")
        if not draw or not isinstance(ids, list):
            continue
        ids = [i for i in ids if i in draw]
        slots = sorted(draw.index(i) for i in ids)
        for at, i in zip(slots, ids):
            draw[at] = i
    for v, ids in (((fixes or {}).get("hide")) or {}).items():
        draw = rig["views"].get(v, {}).get("draw")
        if not draw or not isinstance(ids, list):
            continue
        gone = {i for i in ids if isinstance(i, str)}
        rig["views"][v]["draw"] = [i for i in draw if i not in gone]
    return rig


def apply_rot_fixes(rig, rot):
    """Rig Studio (16 Dec 2026): a part turned by hand in ONE view {view: {bone: degrees}}, added to the bone's own turn
    (the Hub shows exactly this live). A view or bone the rig does not have is skipped. -> rig (in place)."""
    for v, bones in ((rot or {}).items() if isinstance(rot, dict) else []):
        if v not in rig.get("views", {}) or not isinstance(bones, dict):
            continue
        for b in rig["views"][v].get("bones") or []:
            d = bones.get(b.get("id"))
            if isinstance(d, (int, float)) and not isinstance(d, bool) and -90 <= d <= 90 and d:
                b["rot"] = round(float(b.get("rot") or 0) + float(d), 3)
    return rig


def apply_view_joints(rig, parts, face, view_joints, name="Character", feature_scale=None):
    """Rig Studio (13 Dec 2026): joints placed in ONE view {view: {part: {joint: [x, y]}}}. A limb's picture is shared
    by the views (the same upper arm in front, three-quarter and back), so a joint moved in Front used to move the
    others too. Each view named is built again with its own joints and only its bones are taken (its draw order and
    every other view stay). A part or joint the rig does not have is skipped. -> rig (in place)."""
    for v, vj in ((view_joints or {}).items() if isinstance(view_joints, dict) else []):
        if v not in rig.get("views", {}) or not isinstance(vj, dict) or not vj:
            continue
        pv = copy.deepcopy(parts)
        for p, js in vj.items():
            if p not in pv or not isinstance(js, dict):
                continue
            for j, pt in js.items():
                q = autorig.fix_point(pt)
                if j in pv[p]["joints"] and q is not None and autorig.fix_point(pv[p]["joints"][j]) is not None:
                    pv[p]["joints"][j] = q
        rv = autorig.build_rig(pv, face, name=name, feature_scale=feature_scale)
        if v in rv.get("views", {}):
            rig["views"][v]["bones"] = rv["views"][v]["bones"]
    return rig


def assemble(out_root, key, name, source, parts, face, write_piece, build_id=None, feature_scale=None, extra=None, body="biped",
             under=None):
    """Write the one-character rig library: <out_root>/<lib>/library.json, <cid>/rig.json, pieces (write_piece(dir)),
    thumbs (placeholders until `preview`), LICENSE.md, parts.json (the built manifest), build.json. -> the library folder."""
    lid = library_id(key, build_id)
    cid = slug(key, 40)
    folder = os.path.join(out_root, lid)
    cdir = os.path.join(folder, cid)
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    os.makedirs(os.path.join(cdir, "pieces"))
    os.makedirs(os.path.join(cdir, "thumbs"))
    write_piece(os.path.join(cdir, "pieces"))
    if body == quadruped.BODY:      # an animal on four legs: its own bones, then its poses solved on the floor
        rig = quadruped.build_rig(parts, face, name=name, feature_scale=feature_scale)
        rig = quadruped.solve_poses(rig, rl.piece_sizes(os.path.join(cdir, "pieces")), under or {})
    else:
        rig = autorig.build_rig(parts, face, name=name, feature_scale=feature_scale)
        apply_view_joints(rig, parts, face, ((extra or {}).get("fixes") or {}).get("view_joints"), name, feature_scale)
        if (extra or {}).get("face_off"):                 # Snowy Studio: a mask or helmet hides some face parts
            rig = autorig.without_face_parts(rig, extra["face_off"])
    apply_layer_fixes(rig, (extra or {}).get("fixes"))
    apply_rot_fixes(rig, ((extra or {}).get("fixes") or {}).get("rot"))
    with open(os.path.join(cdir, "rig.json"), "w", encoding="utf-8") as fh:
        json.dump(rig, fh, indent=1)
    for v in rig["views"]:
        _placeholder_thumb(os.path.join(cdir, "thumbs", f"{v}.png"))
    lib = _library_json(lid, cid, name, source, body)
    with open(os.path.join(folder, "library.json"), "w", encoding="utf-8") as fh:
        json.dump(lib, fh, indent=1)
    with open(os.path.join(folder, "LICENSE.md"), "w", encoding="utf-8") as fh:
        fh.write(LICENSE.format(name=name, source=SOURCE_WORDS.get(source, source)))
    manifest = build_manifest(folder)
    with open(os.path.join(folder, "build.json"), "w", encoding="utf-8") as fh:
        # hub batch 6: the rig-core its still sheet is drawn with (the Hub's previews draw live with the current one)
        json.dump({"schema": SCHEMA, "source": source, "body": body, "key": key, "name": name, "library": lid, "character": cid,
                   "build_id": build_id, "parts": parts, "face": face, "warnings": manifest.get("warnings", []),
                   "rig_core": rig_version.current(), "worker": _worker_version(), **(extra or {})}, fh, indent=1)
    return folder


def build_manifest(folder):
    """library.json + rig + pieces -> parts.json (rig_library's compiled rig: views on one ground line, gaits measured)."""
    try:
        lib = rl.load_library(folder)
        manifest = rl.build_rig_library(folder, lib)
    except rl.RigError as e:
        raise BuildError(f"The rig could not be built: {e}", "Fix the part it names (Fix this part), or make the sheet again.")
    with open(os.path.join(folder, "parts.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, separators=(",", ":"))
    return manifest


# ---------------------------------------------------------------- sources

def _worker_version():
    """The worker's commit (12 Dec 2026: so a build shows which cutter made it)."""
    try:
        import subprocess
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=os.path.dirname(os.path.abspath(__file__)),
                              capture_output=True, text=True, timeout=5).stdout.strip() or None
    except Exception:
        return None


def from_sheet(sheet_path, out_root, key, name, source="upload", build_id=None, fixes=None, parts_dir=None, log=print,
               torso_path=None, changes=None, body="biped", face_input=None, extras_path=None):
    """A parts sheet (uploaded, or made by the Hub with OpenAI) -> the built library folder. `torso_path` (optional):
    a picture of the two torsos WITH their necks as the artist drew them (front, three-quarter); they replace the
    sheet's row-1 torsos, scaled to them, and the head goes on top of that neck. `changes`: what Claude decided
    from the person's note (tools/build_notes.py, checked); build.json "note" says what changed and what did not."""
    if body == quadruped.BODY:
        return from_quadruped_sheet(sheet_path, out_root, key, name, source, build_id, fixes, parts_dir, log, changes)
    note = build_notes.check(changes) if changes else None
    ch = (note or {}).get("changes") or {}
    done, not_done = [], list((note or {}).get("not_done") or [])
    try:
        rgb = ps.read_sheet(sheet_path)
        pieces, report = ps.cut_sheet(rgb)
    except (ps.SheetError, png_io.ImageError) as e:
        raise BuildError(str(e), "Make the parts sheet again in the same chat (ChatGPT or Gemini), then replace Parts sheet A (the other pictures stay).")
    pieces, nosed = autorig.give_back_nose(pieces)          # 13 Dec: a faceless head that came without its nose
    if nosed:
        log("the nose of the head with its face was copied onto: " + ", ".join(nosed))
    pieces, eyes_cut = autorig.drop_eye_skin(pieces)        # 13 Dec: eyes drawn on an oval patch of skin
    if eyes_cut:
        log(f"the skin patch around {len(eyes_cut)} eyes was taken off")
    pieces, browed = autorig.drop_browed_eyes(pieces, eyes_cut)
    if browed:
        log("a brow was drawn on " + ", ".join(browed) + ": made from the half-closed eye instead")
    pieces, hand_props = autorig.drop_hand_props(pieces)
    if hand_props:
        report.setdefault("dropped_extras", []).extend(hand_props)
        log("left out " + ", ".join(hand_props) + ": a hand, not an object (the grip comes from the side grip or the fist)")
    if ps.COAT_PART in pieces and ps.long_torso(pieces):
        # 13 Dec 2026 (Dr. Fatima, Gemini): the torsos were drawn with the whole long coat AND its lower part again in
        # the extras row: the coat hung twice. The torso keeps the coat; the extra piece is left out.
        pieces.pop(ps.COAT_PART, None)
        report.setdefault("dropped_extras", []).append(ps.COAT_PART)
        log("the coat's lower part was left out: the torsos already wear the whole long coat")
    pieces, cut_hand = autorig.drop_drawn_hand(pieces)      # 13 Dec: a hand drawn on the forearm (two hands at the wrist)
    if cut_hand:
        log(f"the hand drawn at the end of the forearm was cut off ({round(100 * cut_hand['forearm'])} % of it): the rig puts its own hand there")
    if ps.COAT_PART in pieces and not ps.wears_coat(" ".join(str(x) for x in (name, (face_input or {}).get("look"), (face_input or {}).get("description")) if x)):
        # 9 Dec 2026: image tools often draw something in the optional extras row; a "coat" the character does not wear
        # hung from every waist. Kept only when the character's look says a long coat, skirt, dress, robe or cloak.
        pieces.pop(ps.COAT_PART, None)
        report.setdefault("dropped_extras", []).append(ps.COAT_PART)
        log("the extras row's coat piece was left out: this character's look has no long coat, skirt, dress or robe")
    if torso_path:
        try:
            torsos, trep = ps.cut_torsos(ps.read_sheet(torso_path), like={p: pieces[p] for p in ("torso-front", "torso-side")})
        except (ps.SheetError, png_io.ImageError) as e:
            raise BuildError(f"The torso picture: {e}", "Upload a picture with the two torsos (front, three-quarter), each with its neck, on white.")
        pieces.update(torsos)
        report["torso_image"] = trep
        log(f"torsos from the torso picture (with their necks), scaled x{trep['scales'].get('torso-front')}")
    if extras_path:
        # 4 Dec 2026: parts sheet B (the pack's extras: the back view, more hands, a seated thigh), drawn in the same chat
        # with the model sheet and sheet A attached; it must match sheet A (the same scale and colors) or it is not used
        try:
            extras, xrep = ps.cut_extras(ps.read_sheet(extras_path))
        except (ps.SheetError, png_io.ImageError) as e:
            raise BuildError(f"Parts sheet B: {e}", "Make sheet B again with its prompt, in the same chat as the model sheet and sheet A.")
        extras, k = ps.pack_fit(pieces, extras)       # drawn bigger or smaller all over: brought to sheet A's scale
        if k != 1.0:
            log(f"sheet B was drawn at {round(100 * k)} % of sheet A's scale: scaled to match")
            xrep["scaled_from"] = k
        # 8 Dec 2026: a part that does not match sheet A is left out (with a note), never a failed build
        extras, left_out = ps.pack_usable(pieces, extras)
        for p, why in sorted(left_out.items()):
            log(f"sheet B: {p} left out: {why}")
        pieces.update(extras)
        if "shin-back" in pieces:                              # 13 Dec: the back's shoe drawn turned to one side
            pieces["shin-back"], heeled = autorig.heel_only(pieces["shin-back"])
            if heeled:
                log("the shoe of the back view pointed in: turned so its toe points out (the shoe kept whole)")
        pieces, grips = autorig.clear_grip_hole(pieces)        # 13 Dec: the grip's hole drawn white
        if grips:
            log("the hole of " + ", ".join(grips) + " was made see-through")
        report["extras_sheet"] = {"parts": sorted(extras), "rows": xrep.get("rows"), "scaled_from": xrep.get("scaled_from", 1.0),
                                  "left_out": left_out}
        log(f"sheet B: {len(extras)} parts (back view, {sum(1 for p in extras if p.startswith('hand-'))} hands, seated thigh)")
    replaced = []
    for part in sorted(os.listdir(parts_dir)) if parts_dir and os.path.isdir(parts_dir) else []:
        p = part.rsplit(".", 1)[0]
        if p in ps.ALL_PARTS:
            try:
                pieces[p] = ps.cut_single(ps.read_sheet(os.path.join(parts_dir, part)), p)
                replaced.append(p)
            except (ps.SheetError, png_io.ImageError) as e:
                raise BuildError(f"The new picture of {p}: {e}", "Upload a picture of that one part on a white background.")
    log(f"cut {len(pieces)} parts" + (f" (new pictures: {', '.join(replaced)})" if replaced else ""))
    # 4 Dec 2026: every hand piece is the right hand; a palm drawn as a left hand (ChatGPT's open hand) is mirrored
    pieces, mirrored = autorig.right_hands(pieces)
    if mirrored:
        log("palm hands drawn as a left hand, mirrored to the right hand: " + ", ".join(mirrored))
    report["hands_mirrored"] = mirrored
    try:
        # ChatGPT draws each row at its own scale: the limbs and hands are brought to the body's (a sheet
        # drawn in proportion is left as it is); the joints are then measured on the scaled parts
        pieces, proportions = autorig.normalise(pieces)
        sc = proportions["scales"]
        if any(v != 1.0 for v in sc.values()):
            log(f"proportions: arms x{sc['arm']}, hands x{sc['hand']}, legs x{sc['leg']} (to the body's scale)")
        # the eyes, brows and expression mouths an older sheet did not draw, made from its own face parts
        pieces, made = autorig.face_extras(pieces)
        if made:
            log(f"face parts made from the sheet's own: {', '.join(made)}")
        for what, k in (ch.get("scale") or {}).items():          # the note: a group or a part, bigger or smaller
            hit = [p for p in build_notes.parts_of(what) if p in pieces]
            for p in hit:
                pieces[p] = autorig.resize_rgba(pieces[p], k)
            if hit:
                done.append(f"Made the {what} {build_notes.pct(k)} {'smaller' if k < 1 else 'bigger'}.")
            else:
                not_done.append(f"There is no {what} on this character to resize.")
        for p, k in ((fixes or {}).get("scale") or {}).items():     # Rig Studio: a part's size (Hub 038)
            if p in pieces and 0.5 <= float(k) <= 1.6 and abs(float(k) - 1.0) > 1e-4:
                pieces[p] = autorig.resize_rgba(pieces[p], float(k))
        parts = autorig.measure(pieces, drawn_neck=bool(torso_path), neck_show=ch.get("neck_show"))
        front = autorig.find_face(pieces["face-front"], pieces["head-front"], pieces["eye-open"], pieces["brow-neutral"],
                                  pieces["mouth-x"], "front")
        # the three-quarter face is searched where the front one was found (same height, same size)
        face = {"front": front,
                "side": autorig.find_face(pieces["face-side"], pieces["head-side"], pieces["eye-open"], pieces["brow-neutral"],
                                          pieces["mouth-x"], "side", near=front.get("ref") if front.get("found") else None)}
        if front.get("mouth_scale"):
            # mouths drawn as the lower face with the beard: they fade at their edges into the head's own beard
            pieces = autorig.feather_mouths(pieces)
            log(f"the mouths were drawn as the lower face (x{front['mouth_scale']} the eyes' size): their edges fade into the head")
        # the brows just above the eyes, whatever the hair, a bald scalp, glasses or a moustache (a person's fix still wins)
        fsize = {p: autorig.drawn_size(pieces[p]) for p in ("eye-open", "brow-neutral")}
        brows_moved = {}
        for v in ("front", "side"):
            face[v], mv = autorig.seat_brows(face[v], fsize)
            if mv:
                brows_moved[v] = mv
        if brows_moved:
            log("brows put just above the eyes: " + "; ".join(f"{v} {', '.join(m)}" for v, m in brows_moved.items()))
        parts, face = autorig.apply_fixes(parts, face, (fixes or {}).get("joints"))
        parts, face = autorig.apply_fixes(parts, face, {k: v for k, v in (fixes or {}).items() if k.startswith("face-")})
        if ch.get("joints"):
            parts, face = autorig.apply_fixes(parts, face, ch["joints"])
            done.append("Moved " + ", ".join(f"the {j} of {p}" for p, js in ch["joints"].items() for j in js) + ".")
        before = {}
        if "neck_show" in ch or ch.get("head_offset"):         # the head as the build without the note placed it
            base = autorig.measure(pieces, drawn_neck=bool(torso_path))
            base, _ = autorig.apply_fixes(base, copy.deepcopy(face), (fixes or {}).get("joints"))
            before = autorig.secure_drawn_neck(base, pieces)[1]
        if ch.get("head_offset"):
            dx, dy = ch["head_offset"]
            for t, hd in autorig.NECK_PAIRS:
                hh = parts[hd]["size"][1]
                nj = parts[t]["joints"]["neck"]
                parts[t]["joints"]["neck"] = [nj[0] + dx * hh, nj[1] + dy * hh]
        # the rule for a drawn neck, after every fix and note: the chin overlaps its flat top, none of it shows
        parts, neck = autorig.secure_drawn_neck(parts, pieces)
    except (autorig.RigBuildError, build_notes.NoteError) as e:
        raise BuildError(f"The rig could not be built: {e}", "Fix that part (Fix this part), or make the sheet again.")
    if neck:
        log("drawn neck: " + "; ".join(f"{v} chin {r['overlap']} px over its top, {round(100 * r['covered'])} % hidden"
                                       + (f" (head lowered {r['lowered']} px)" if r["lowered"] else "") for v, r in neck.items()))
    if note is not None:
        done, not_done = _note_neck_words(ch, neck, before, done, not_done)
    pieces, tinted = autorig.match_neck_skin(pieces)       # 12 Dec: the drawn neck in the face's own skin
    if tinted:
        log("neck skin matched to the face: " + ", ".join(tinted))
    pieces, plain = autorig.plain_joints(pieces)          # 4 Dec: no grey ball joints (the sheet's mannequin discs)
    if plain:
        log("grey ball joints painted in the limb's colour: " + ", ".join(plain))
    pieces = autorig.round_joints(pieces, parts)          # round, overlapping ends at the shoulders, elbows, hips and knees
    if face["front"].get("scale") and not face["side"].get("scale"):
        # Snowy Studio: a three-quarter face with no size of its own takes the front one's (heads drawn at one scale)
        face["side"]["scale"] = round(face["front"]["scale"] * parts["head-side"]["size"][1] / max(1, parts["head-front"]["size"][1]), 4)
    fsc = face["front"].get("scale")
    if not fsc:
        hw = parts["head-front"]["size"][0]
        fsc = round(0.2 * hw / max(1, parts["eye-open"]["size"][0]), 4)
        face["front"]["scale"] = face["side"]["scale"] = fsc
    log(f"face found on the reference heads: front {face['front']['found']}, three-quarter {face['side']['found']}")

    def write(pdir):
        for p, rgba in pieces.items():
            if not p.startswith("face-"):
                png_io.write_png(os.path.join(pdir, f"{p}.png"), autorig.bleed(rgba))   # its own colors under its edges

    extra = {"cut": report, "proportions": proportions, "face_parts_made": made, "replaced": replaced, "fixes": fixes or {},
             "neck": neck, "brows_moved": brows_moved, "face_off": autorig.face_off_of(face_input, ch)}
    if note is not None:
        extra["note"] = {"note": note["note"], "changes": ch, "changed": done + note["said"], "not_done": not_done}
    folder = assemble(out_root, key, name, source, {p: v for p, v in parts.items() if not p.startswith("face-")}, face, write,
                      build_id, extra=extra)
    os.makedirs(os.path.join(folder, "source"), exist_ok=True)
    shutil.copyfile(sheet_path, os.path.join(folder, "source", "sheet" + os.path.splitext(sheet_path)[1].lower()))
    posed = neck_check(folder)
    if posed:
        _update_build(folder, neck_poses=posed, warnings=[f"{p['view']}, {p['pose']}: the neck's top shows above the chin"
                                                          for p in posed.get("bad", [])])
    # 12 Dec 2026: what sheet B gave is said where a person looks (Claude's check), never only in the log: a back view
    # that was left out showed as a Back tab that silently was not there
    xs = report.get("extras_sheet")
    if extras_path and xs is not None:
        _update_build(folder, warnings=sheet_b_warnings(xs.get("left_out") or {}))
    return folder


def _face_of_rig(rig):
    """A built rig's face as find_face gives it (the eyes, brows and mouth where they sit on each head, the features'
    scale), read back from its front and three-quarter views: a rebuild keeps the face exactly where it was."""
    ff = float(rig["pieces"].get("eye-open", {}).get("scale") or 1.0)
    face = {}
    for v, fv in (("front", "front"), ("three-quarter", "side")):
        b = {x["id"]: x for x in rig["views"][v]["bones"]}
        if not all(k in b for k in ("eye_r", "eye_l", "brow_r", "brow_l", "mouth")):
            raise BuildError("This character has no face to keep (a mask or a helmet): rebuild it from its sheet.",
                             "Build it again from its parts sheet.")
        k = float((b["eye_r"].get("scale") or [1, 1])[1]) if fv == "side" else 1.0
        face[fv] = {"found": True, "eyes": [b["eye_r"]["at"], b["eye_l"]["at"]], "brows": [b["brow_r"]["at"], b["brow_l"]["at"]],
                    "mouth": b["mouth"]["at"], "scale": round(ff * k, 4)}
    return face


def rebuild(src, out_root, build_id=None, log=print):
    """4 Dec 2026: a character built before today's rules -> built again from its own pieces (no sheet needed): the
    neck drawn on the torso found even inside a hood or a high collar, the legs a little apart facing us, the hands
    at the body's size and every palm the right hand. `src`: the built library folder (or its parts.json). The face
    stays where it was. -> the new library folder (the old one is never touched)."""
    folder = os.path.dirname(src) if src.endswith(".json") else src
    man = json.load(open(os.path.join(folder, "parts.json"), encoding="utf-8"))
    (cid, ch), = man["parts"]["character"].items()
    rig = ch["rig"]
    pdir = os.path.join(folder, cid, "pieces")
    pieces = {f[:-4]: png_io.read_rgba(os.path.join(pdir, f)) for f in sorted(os.listdir(pdir)) if f.endswith(".png")}
    pieces = {p: np.asarray(v, dtype=np.float64) / (255.0 if np.asarray(v).dtype == np.uint8 else 1.0) for p, v in pieces.items()}
    pieces, mirrored = autorig.right_hands(pieces)
    if mirrored:
        log("palm hands drawn as a left hand, mirrored to the right hand: " + ", ".join(mirrored))
    try:
        pieces, proportions = autorig.normalise(pieces)
        sc = proportions["scales"]
        log(f"proportions: arms x{sc['arm']}, hands x{sc['hand']}, legs x{sc['leg']} (to the body's scale)")
        parts = autorig.measure(pieces)
        parts, neck = autorig.secure_drawn_neck(parts, pieces)
    except autorig.RigBuildError as e:
        raise BuildError(f"The rig could not be built: {e}", "Build it again from its parts sheet.")
    log("neck: " + ("drawn on the torso, the head on top" if neck else "part of the head (no neck drawn on the torso)"))
    face = _face_of_rig(rig)
    name = ch.get("name") or cid

    def write(pd):
        for p, rgba in pieces.items():
            png_io.write_png(os.path.join(pd, f"{p}.png"), autorig.bleed(rgba))

    extra = {"rebuilt_from": man.get("library"), "proportions": proportions, "neck": neck, "hands_mirrored": mirrored}
    return assemble(out_root, cid, name, "upload", parts, face, write, build_id or f"{man.get('library')}-rebuilt", extra=extra)


def from_quadruped_sheet(sheet_path, out_root, key, name, source="upload", build_id=None, fixes=None, parts_dir=None, log=print,
                         changes=None):
    """An animal's parts sheet (tools/quadruped.py's prompt) -> the built library folder: the same cutter, the
    animal's own joints and bones, its poses solved on the floor. Fix this part and a note work as for a person
    (joints moved, a part redrawn, a group made bigger or smaller)."""
    note = build_notes.check(changes) if changes else None
    ch = (note or {}).get("changes") or {}
    done, not_done = [], list((note or {}).get("not_done") or [])
    try:
        rgb = ps.read_sheet(sheet_path)
        pieces, report = ps.cut_sheet(rgb, quadruped.LAYOUT, quadruped.ROW_WORDS)
    except (ps.SheetError, png_io.ImageError) as e:
        raise BuildError(str(e), "Make the sheet again with the animal prompt (Copy prompt), or upload a clearer picture.")
    replaced = []
    for part in sorted(os.listdir(parts_dir)) if parts_dir and os.path.isdir(parts_dir) else []:
        p = part.rsplit(".", 1)[0]
        if p in quadruped.PARTS:
            try:
                pieces[p] = ps.cut_single(ps.read_sheet(os.path.join(parts_dir, part)), p)
                replaced.append(p)
            except (ps.SheetError, png_io.ImageError) as e:
                raise BuildError(f"The new picture of {p}: {e}", "Upload a picture of that one part on a white background.")
    log(f"cut {len(pieces)} animal parts" + (f" (new pictures: {', '.join(replaced)})" if replaced else ""))
    try:
        pieces, made = autorig.face_extras(pieces)
        for what, k in (ch.get("scale") or {}).items():
            hit = [p for p in quadruped.PARTS if p in pieces and (p == what or p.startswith(what.rstrip("s")))]
            for p in hit:
                pieces[p] = autorig.resize_rgba(pieces[p], k)
            (done if hit else not_done).append(f"Made the {what} {build_notes.pct(k)} {'smaller' if k < 1 else 'bigger'}."
                                               if hit else f"There is no {what} on this animal to resize.")
        for p, k in ((fixes or {}).get("scale") or {}).items():     # Rig Studio: a part's size (Hub 038)
            if p in pieces and 0.5 <= float(k) <= 1.6 and abs(float(k) - 1.0) > 1e-4:
                pieces[p] = autorig.resize_rgba(pieces[p], float(k))
        parts = quadruped.measure(pieces)
        front = autorig.find_face(pieces["face-front"], pieces["head-front"], pieces["eye-open"], pieces["brow-neutral"],
                                  pieces["mouth-x"], "front")
        face = {"front": front,
                "side": autorig.find_face(pieces["face-side"], pieces["head-side"], pieces["eye-open"], pieces["brow-neutral"],
                                          pieces["mouth-x"], "side", near=front.get("ref") if front.get("found") else None)}
        parts, face = autorig.apply_fixes(parts, face, (fixes or {}).get("joints"))
        parts, face = autorig.apply_fixes(parts, face, {k: v for k, v in (fixes or {}).items() if k.startswith("face-")})
        if ch.get("joints"):
            parts, face = autorig.apply_fixes(parts, face, ch["joints"])
            done.append("Moved " + ", ".join(f"the {j} of {p}" for p, js in ch["joints"].items() for j in js) + ".")
    except (autorig.RigBuildError, build_notes.NoteError) as e:
        raise BuildError(f"The rig could not be built: {e}", "Fix that part (Fix this part), or make the sheet again.")
    if face["front"].get("scale") and not face["side"].get("scale"):
        # Snowy Studio: a three-quarter face with no size of its own takes the front one's (heads drawn at one scale)
        face["side"]["scale"] = round(face["front"]["scale"] * parts["head-side"]["size"][1] / max(1, parts["head-front"]["size"][1]), 4)
    fsc = face["front"].get("scale")
    if not fsc:
        fsc = round(0.16 * parts["head-front"]["size"][0] / max(1, parts["eye-open"]["size"][0]), 4)
        face["front"]["scale"] = face["side"]["scale"] = fsc
    log(f"face found on the reference heads: front {face['front']['found']}, side {face['side']['found']}")
    under = {p: quadruped.body_bottom(autorig._mask(np.asarray(pieces[p]))) for p in ("body-side", "body-3q")}

    def write(pdir):
        for p, rgba in pieces.items():
            if not p.startswith("face-"):
                png_io.write_png(os.path.join(pdir, f"{p}.png"), autorig.bleed(rgba))

    extra = {"cut": report, "face_parts_made": made, "replaced": replaced, "fixes": fixes or {}}
    if note is not None:
        extra["note"] = {"note": note["note"], "changes": ch, "changed": done + note["said"], "not_done": not_done}
    try:
        folder = assemble(out_root, key, name, source, {p: v for p, v in parts.items() if not p.startswith("face-")}, face, write,
                          build_id, extra=extra, body=quadruped.BODY, under=under)
    except (autorig.RigBuildError, rl.RigError) as e:
        raise BuildError(f"The rig could not be built: {e}", "Fix that part (Fix this part), or make the sheet again.")
    os.makedirs(os.path.join(folder, "source"), exist_ok=True)
    shutil.copyfile(sheet_path, os.path.join(folder, "source", "sheet" + os.path.splitext(sheet_path)[1].lower()))
    return folder


def _note_neck_words(ch, neck, before, done, not_done):
    """The note's neck and head changes, in words, from the rig measured before and after (never guessed)."""
    if "neck_show" in ch or ch.get("head_offset"):
        if not neck:
            not_done.append("This character's neck is not drawn on its torso, so the head was placed by its own neck.")
        for v, r in neck.items():
            b = before.get(v)
            if b and abs(r["overlap"] - b["overlap"]) >= 0.5:
                done.append(f"{v.capitalize()}: the head moved {'down' if r['overlap'] > b['overlap'] else 'up'} "
                            f"{abs(round(r['overlap'] - b['overlap'], 1))} px; the chin now overlaps the neck by {r['overlap']} px "
                            f"(was {b['overlap']} px), {round(100 * r['covered'])} % of its top hidden.")
            elif b:
                not_done.append(f"{v.capitalize()}: the head stayed where it was (the chin already overlaps the neck by {r['overlap']} px).")
        if ch.get("head_offset") and ch["head_offset"][1] < 0 and any(r["lowered"] for r in neck.values()):
            not_done.append("The head was not raised further: the chin always stays on the neck (no gap).")
    return done, not_done


BACK_PARTS = ("head-back", "torso-back", "hips-back", "shin-back")


def sheet_b_warnings(left_out):
    """Parts sheet B's parts that were not used, in a person's words (the back view first: it needs all four)."""
    out = []
    back = {p: w for p, w in left_out.items() if p in BACK_PARTS}
    if back:
        why = next(iter(sorted(back.items())))[1].replace("the back view is left out (", "").rstrip(")")
        out.append(f"No Back view: sheet B's back parts did not match sheet A ({why}). Make parts sheet B again in the same "
                   "chat (every part at its sheet A size), then Back: pictures, replace sheet B and build again.")
    rest = sorted(p for p in left_out if p not in BACK_PARTS)
    if rest:
        out.append(f"Left out from sheet B: {', '.join(rest)} (not the size of sheet A's parts). The character works without them.")
    return out


def _update_build(folder, warnings=(), **fields):
    path = os.path.join(folder, "build.json")
    with open(path, encoding="utf-8") as fh:
        b = json.load(fh)
    b.update(fields)
    b["warnings"] = list(b.get("warnings") or []) + [w for w in warnings if w not in (b.get("warnings") or [])]
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(b, fh, indent=1)


NECK_CHECK = "drawn-gaits"     # hub batch 7: the walk and run posed as rig-core draws them (result.checks.neck)


NECK_EDGE_PX = 1   # the flat top's outermost columns each side are its anti-aliased edge, under the head's own soft edge


def neck_check(folder, phases=8):
    """A built rig whose torsos carry a drawn neck, posed as the still sheet and the videos pose it (rest, every
    gesture, walk and run): in each, the head must hide the neck's flat top (its first three rows, across its
    width). -> {"checked": n, "worst": share hidden, "bad": [{view, pose, covered}]}, or None (no drawn neck)."""
    import numpy as np
    with open(os.path.join(folder, "build.json"), encoding="utf-8") as fh:
        b = json.load(fh)
    P = b["parts"]
    if not all(P.get(t, {}).get("neck_top") for t, _ in autorig.NECK_PAIRS):
        return None
    import rig_cutout as rc
    cdir = os.path.join(folder, b["character"])
    with open(os.path.join(cdir, "rig.json"), encoding="utf-8") as fh:
        rig = json.load(fh)
    sizes = rc.piece_sizes(cdir)
    masks = {p: png_io.read_rgba(os.path.join(cdir, "pieces", f"{p}.png"))[..., 3] > 127
             for t, hd in autorig.NECK_PAIRS for p in (t, hd)}
    views = {"front": "torso-front", "three-quarter": "torso-side"}
    jobs = [(v, "rest", None, None) for v in views]
    for pid, pose in (rig.get("poses") or {}).items():
        for v, pv in (pose.get("views") or {}).items():
            if v in views:
                ang = dict(pv.get("angles") or {})
                if pv.get("reach"):
                    try:
                        ang, _ = rl.solve_reach(rig, v, sizes, ang, pv["reach"], states=pv.get("slots"))
                    except Exception:  # noqa: BLE001 — a reach that cannot be solved is checked as written
                        pass
                jobs.append((v, pid, ang, pv.get("slots")))
    # the walk and the run as they are DRAWN: rig-core's natural cycle for a rig with legs (the chest and the head
    # against it; at each phase the most turned head of the weights and energies rig-core may give this character),
    # the stored curves only for a rig rig-core cannot walk that way. Posing the stored run (head 7-8 degrees against
    # the chest all cycle, never drawn) warned "the neck's top shows above the chin" on short-necked children (Leo).
    styles = [rig["motion"]] if isinstance(rig.get("motion"), dict) else rl.GUESSED_GAIT_STYLES
    for gid, g in (rig.get("gaits") or {}).items():
        v = g.get("view")
        if v not in views:
            continue
        if gid in ("walk", "run") and rl.has_natural_gait(rig, v):
            for k in range(phases):
                ang = min((rl.natural_body_angles(gid, k / phases, s) for s in styles), key=lambda a: -abs(a["head"]))
                jobs.append((v, f"{gid} {k}/{phases}", ang, None))
        else:
            jobs += [(v, f"{gid} {k}/{phases}", rl.gait_angles(g, k / phases), None) for k in range(phases)]
    bad, worst = [], 1.0
    for v, pose, ang, slots in jobs:
        t = views[v]
        P_ = rl.rig_pose(rig, v, sizes, ang, slots)
        tb = next((x for x in P_.values() if x.get("piece") == t), None)
        hb = next((x for x in P_.values() if x.get("piece") in ("head-front", "head-side")), None)
        if not tb or not hb or not tb.get("image") or not hb.get("image"):
            continue
        hm = masks["head-front" if t == "torso-front" else "head-side"]
        tm = masks[t]
        a, bb, c, d, e, f = hb["image"]
        det = a * d - bb * c
        inv = (d / det, -bb / det, -c / det, a / det, (c * f - d * e) / det, (bb * e - a * f) / det)
        top, half = P[t]["neck_top"], P[t]["neck_drawn"] / 2.0
        hits = n = 0
        cols = [c_ for c_ in range(int(np.floor(top[0] - half + 1)), int(np.ceil(top[0] + half - 1)) + 1)
                if 0 <= c_ < tm.shape[1] and tm[:, c_].any()]
        for i_, col in enumerate(cols):
            if i_ < NECK_EDGE_PX or i_ >= len(cols) - NECK_EDGE_PX:
                continue                     # 13 Dec 2026 (Reyes, shrug): the soft outermost px are under the head's soft edge
            y = int(np.argmax(tm[:, col]))
            n += 1
            ok = True
            for r in (y, y + 1, y + 2):
                wx, wy = rl.apply_affine(tb["image"], col + 0.5, r + 0.5)
                hx, hy = rl.apply_affine(inv, wx, wy)
                ix, iy = int(np.floor(hx)), int(np.floor(hy))
                if not (0 <= iy < hm.shape[0] and 0 <= ix < hm.shape[1] and hm[iy, ix]):
                    ok = False
                    break
            hits += ok
        cov = hits / max(1, n)
        worst = min(worst, cov)
        if cov < autorig.NECK_COVER_MIN:
            bad.append({"view": v, "pose": pose, "covered": round(cov, 3)})
    return {"checked": len(jobs), "worst": round(worst, 3), "bad": bad}


# ---------------------------------------------------------------- stills (Remotion)

def render_stills(stills, scale=1, run=subprocess.run):
    """[{id, props, out, files?, base?}] -> rendered PNGs (kits/libraries/preview/render-character.mjs)."""
    if not os.path.isdir(os.path.join(PREVIEW_DIR, "node_modules")):
        r = run(["npm", "install", "--no-audit", "--no-fund", "--loglevel=error"], cwd=PREVIEW_DIR, capture_output=True, text=True)
        if r.returncode != 0:
            raise BuildError("The preview renderer could not be installed (npm install).", "Run the build again.")
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump({"stills": stills, "scale": scale}, fh)
        jobs = fh.name
    try:
        r = run(["node", "render-character.mjs", jobs], cwd=PREVIEW_DIR, capture_output=True, text=True, timeout=900)
    finally:
        os.unlink(jobs)
    if r.returncode != 0:
        last = ((r.stderr or r.stdout or "").strip().splitlines() or ["no output"])[-1][:300]
        raise BuildError(f"The still preview could not be drawn: {last}", "Run the build again; if it repeats, Regenerate.")
    return [json.loads(x) for x in (r.stdout or "").splitlines() if x.startswith("{")]


def _manifest(folder):
    with open(os.path.join(folder, "parts.json"), encoding="utf-8") as fh:
        return json.load(fh)


def preview(folder, title=None, subtitle=None, note=None, run=subprocess.run):
    """The still sheet (sheet.png) and the two thumbnails of a built character; parts.json rebuilt after."""
    m = _manifest(folder)
    with open(os.path.join(folder, "build.json"), encoding="utf-8") as fh:
        b = json.load(fh)
    cid = b["character"]
    tag = os.path.basename(folder)
    with open(os.path.join(folder, cid, "rig.json"), encoding="utf-8") as fh:
        views = list(json.load(fh)["views"])
    stills = [{"id": "CharacterThumb", "props": {"manifest": m, "parts": {"character": cid, "view": v}, "view": v, "height": 512},
               "files": folder, "base": tag, "out": os.path.join(folder, cid, "thumbs", f"{v}.png")} for v in views]
    stills.append({"id": "CharacterSheet", "files": folder, "base": tag, "out": os.path.join(folder, "sheet.png"),
                   "props": {"manifest": m, "title": title or b["name"], "subtitle": subtitle or SOURCE_WORDS.get(b["source"], b["source"]),
                             "note": note or ""}})
    out = render_stills(stills, run=run)
    build_manifest(folder)
    return {"sheet": os.path.join(folder, "sheet.png"), "renders": out}


def action_still(folder, action, out=None, title=None, run=subprocess.run):
    """A custom action's still (three moments) -> action-<id>.png in the folder."""
    out = out or os.path.join(folder, f"action-{action}.png")
    props = {"manifest": _manifest(folder), "action": action, **({"title": title} if title else {})}
    render_stills([{"id": "ActionStill", "props": props, "files": folder, "base": os.path.basename(folder), "out": out}], run=run)
    return out


def reel(folder, out=None, title=None, moves=None, run=subprocess.run):
    """A short motion reel of a built character (walk in, its actions, face the camera, run off) -> reel.mp4."""
    with open(os.path.join(folder, "build.json"), encoding="utf-8") as fh:
        b = json.load(fh)
    out = out or os.path.join(folder, "reel.mp4")
    props = {"manifest": _manifest(folder), "title": title or b["name"], **({"moves": moves} if moves else {})}
    return render_stills([{"id": "CharacterReel", "video": True, "props": props, "files": folder, "base": os.path.basename(folder),
                           "out": out}], run=run)


def library_preview(library, parts, out_dir, title=None, run=subprocess.run):
    """An installed library's character: only its still sheet (the Library source)."""
    try:
        m = rl.load_manifest(library)
        r = rl.resolve_character(m, {"parts": parts} if parts else {"parts": dict(m["defaults"])})
    except rl.RigError as e:
        raise BuildError(str(e), "Pick the character's parts again.")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "sheet.png")
    render_stills([{"id": "CharacterSheet", "out": out, "props": {"library": library, "parts": r["parts"], "title": title or "",
                                                                  "subtitle": f"{SOURCE_WORDS['library']}: {m['name']}"}}], run=run)
    return {"sheet": out, "parts": r["parts"]}


def strip(target, clip, out, seconds=10, step=0.2, title=None, run=subprocess.run):
    """A lip-sync still strip: a line's mouth over `seconds`, one tile every `step` seconds."""
    props = {"mouth": clip.get("mouth"), "words": clip.get("words") or [], "seconds": seconds, "step": step,
             "title": title or "Lip sync", "line": clip.get("text") or ""}
    still = {"id": "LipSyncStrip", "out": out, "props": props}
    if os.path.isdir(target):
        props["manifest"] = _manifest(target)
        still.update(files=target, base=os.path.basename(target))
    else:
        props["library"] = target
    return render_stills([still], run=run)


# ---------------------------------------------------------------- the Hub job (tasks/character-build.md)

def hub(tool, args):
    import sfx
    return sfx.hub(tool, args)


def _download(url, path):
    r = subprocess.run(["curl", "-sfL", "--max-time", "300", "-o", path, url], capture_output=True, text=True)
    if r.returncode != 0 or not os.path.isfile(path):
        raise BuildError("A picture of this build could not be downloaded.", "Upload it again.")
    return path


def upload_folder(folder, build_id, channel_id, hub_fn=None, tag=None):
    """Every file of a built character (parts.json, pieces, thumbs, sheet) -> R2. -> {files_base, manifest_url, sheet_url, files}.
    `tag` (a Hub build: its claim): the files go to <build>-<tag>/, a new folder each time the build is made
    (Regenerate, Fix this part, a note), so the Hub never shows an older attempt's sheet or pieces from a cache."""
    hub_fn = hub_fn or hub
    if tag:
        build_id = f"{build_id}-{tag}"
    files, base = {}, None
    for root, _dirs, names in os.walk(folder):
        for n in sorted(names):
            p = os.path.join(root, n)
            rel = os.path.relpath(p, folder).replace(os.sep, "/")
            if not rel.endswith((".png", ".svg", ".json")):      # the Hub keeps pictures and JSON only (ytch/characters/<build>/…)
                continue
            url, key, _ct = _upload_rel(p, rel, build_id, channel_id, hub_fn)
            files[rel] = url
            if rel == "parts.json":
                base = url[: -len("parts.json")]
    return {"files_base": base, "manifest_url": files.get("parts.json"), "sheet_url": files.get("sheet.png"), "files": files}


def _upload_rel(path, rel, build_id, channel_id, hub_fn):
    up = hub_fn("upload_url", {"file_name": f"{build_id}/{rel}", "kind": "character", "channel_id": channel_id})
    r = subprocess.run(["curl", "-sf", "-X", "PUT", "-H", f"Content-Type: {up['contentType']}", "--upload-file", path, up["signedUrl"]],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise BuildError("The built character could not be uploaded.", "Run the build again.")
    return up["publicUrl"], up.get("key"), up["contentType"]


def claim_tag(claim_id):
    """A claim -> a short folder tag (hex), new for every claim of a build."""
    t = re.sub(r"[^0-9a-f]", "", str(claim_id or "").lower())[:8]
    return t if len(t) >= 2 else hashlib.sha1(f"{claim_id}{time.time()}".encode()).hexdigest()[:8]


def diagnostics(folder=None):
    """What made this build (the Hub keeps it with the result): the worker's commit, Python and its libraries, the
    browser the stills were drawn with, and the drawn neck's measurements."""
    import numpy as np
    out = {"python": sys.version.split()[0], "numpy": np.__version__}
    try:
        import scipy
        out["scipy"] = scipy.__version__
    except ImportError:
        pass
    try:
        import PIL
        out["pillow"] = PIL.__version__
    except ImportError:
        out["pillow"] = None
    try:
        r = subprocess.run(["git", "-C", rl.ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=10)
        out["worker"] = r.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        out["worker"] = None
    out["chrome"] = "/usr/bin/google-chrome" if os.path.exists("/usr/bin/google-chrome") else "remotion"
    if folder:
        try:
            with open(os.path.join(folder, "build.json"), encoding="utf-8") as fh:
                b = json.load(fh)
            out["neck"] = b.get("neck") or None
            out["neck_poses"] = b.get("neck_poses") or None
            out["torso_scales"] = ((b.get("cut") or {}).get("torso_image") or {}).get("scales")
            out["layout"] = (b.get("cut") or {}).get("layout")
        except (OSError, ValueError):
            pass
    return out


def color_check(folder):
    """The rendered thumbnails against the pieces they were drawn from: pixels in a hue no piece has (a cyan or
    purple rim a renderer added) and faint pixels detached from the outlines (a halo). -> {"foreign", "halo",
    "of": figure pixels, "share"}."""
    import numpy as np
    with open(os.path.join(folder, "build.json"), encoding="utf-8") as fh:
        cid = json.load(fh)["character"]
    pdir, tdir = os.path.join(folder, cid, "pieces"), os.path.join(folder, cid, "thumbs")
    hues = []
    for f in sorted(os.listdir(pdir)):
        if f.endswith(".png"):
            a = png_io.read_rgba(os.path.join(pdir, f)).astype(np.float64) / 255.0
            h, s_, v = autorig._hue_sat(a[..., :3])
            hues.append(h[(a[..., 3] >= 0.99) & (s_ >= 0.25) & (v >= autorig.PALETTE_MIN_V)])
    pal = autorig.palette_hues(np.concatenate(hues) if hues else [], share=0.0005)
    foreign = halo = total = 0
    for f in ("front.png", "three-quarter.png"):
        p = os.path.join(tdir, f)
        if os.path.isfile(p):
            a = png_io.read_rgba(p)
            if a.shape[0] > 8:
                foreign += autorig.foreign_colors(a, pal)
                halo += autorig.halo_pixels(a)
                total += int((a[..., 3] > 5).sum())
    return {"foreign": foreign, "halo": halo, "of": total, "share": round((foreign + halo) / max(1, total), 5)}


COLOR_SHARE_MAX = 0.001      # more of the figure than this in a color no piece has = an added rim (warned)


def fetch_character(ch, out_root, key, name, log=print):
    """The character an action is added to, as a built library folder in out_root: a built character's files from
    R2 (its parts.json names them), or a library rig character (Mira) copied from kits/libraries/ into a new
    built library. -> the folder."""
    import urllib.parse
    import urllib.request
    base, murl = (ch.get("files_base") or ""), (ch.get("manifest_url") or "")
    if base and murl:
        def get(rel):
            with open_url(base + "/".join(urllib.parse.quote(x) for x in rel.split("/")), timeout=120) as r:
                return r.read()
        from fetch_url import open_url  # a browser-like User-Agent: Cloudflare refuses urllib's own with 403
        with open_url(murl, timeout=120) as r:
            m = json.loads(r.read())
        lid = m["library"]
        cid = next(iter(m["parts"]["character"]))
        folder = os.path.join(out_root, lid)
        if os.path.isdir(folder):
            shutil.rmtree(folder)
        rig_json = json.loads(get(f"{cid}/rig.json"))
        ext = {os.path.splitext(f)[0]: os.path.splitext(f)[1] for f in (m.get("files") or [])}
        pieces = {f"{cid}/pieces/{pid}{ext.get(f'{cid}/pieces/{pid}', '.svg' if b0.get('svg') else '.png')}"
                  for pid, b0 in (rig_json.get("pieces") or {}).items()}       # every piece rig.json names (some are unused)
        rels = sorted(set(m.get("files") or []) | pieces | {"library.json", "build.json", f"{cid}/rig.json"})
        for rel in rels:
            dst = os.path.join(folder, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            try:
                data = get(rel)
            except Exception as e:  # noqa: BLE001
                raise BuildError(f"The character's file {rel} could not be downloaded ({e}).", "Try again in a minute.")
            with open(dst, "wb") as fh:
                fh.write(data)
        with open(os.path.join(folder, "parts.json"), "w", encoding="utf-8") as fh:
            json.dump(m, fh, separators=(",", ":"))
        log(f"fetched {len(rels)} files of {lid}")
        return folder
    lib_id, cid = ch.get("library") or "", (ch.get("parts") or {}).get("character") or ""
    src = os.path.join(rl.LIBS, lib_id)
    if not (lib_id and cid and os.path.isfile(os.path.join(src, cid, "rig.json"))):
        raise BuildError("Add an action works on rig characters: one built in the Hub (Upload rig, OpenAI) or a rig library's "
                         "character (Caparison Rigs).", "Pick a rig character.")
    with open(os.path.join(src, "library.json"), encoding="utf-8") as fh:
        srclib = json.load(fh)
    lid = library_id(key, f"{lib_id}/{cid}/actions")
    folder = os.path.join(out_root, lid)
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    os.makedirs(folder)
    shutil.copytree(os.path.join(src, cid), os.path.join(folder, cid), ignore=shutil.ignore_patterns("source"))
    lib = _library_json(lid, cid, name, "library")
    sc = srclib["characters"][cid]
    lib.update({"actions": srclib["actions"], "roles": srclib["roles"], "tint": srclib.get("tint") or lib["tint"],
                "views": srclib.get("views", lib["views"])})
    lib["characters"][cid].update({"default_view": sc.get("default_view", "three-quarter"), "thumbs": sc["thumbs"]})
    with open(os.path.join(folder, "library.json"), "w", encoding="utf-8") as fh:
        json.dump(lib, fh, indent=1)
    with open(os.path.join(folder, "LICENSE.md"), "w", encoding="utf-8") as fh:
        fh.write(LICENSE.format(name=name, source=f"{lib_id} (with its own actions added)"))
    with open(os.path.join(folder, "build.json"), "w", encoding="utf-8") as fh:
        json.dump({"schema": SCHEMA, "source": "library", "key": key, "name": name, "library": lid, "character": cid, "from": lib_id}, fh, indent=1)
    build_manifest(folder)
    log(f"copied {lib_id}/{cid} into {lid}")
    return folder


def reapply_actions(folder, actions, work, name, log=print):
    """v34, an edit (a new version of an approved character): the character is built again from its sheet or design,
    so the custom actions it had (its approved action builds, oldest first: `build.edit.actions`) are added again
    onto the new version from their own props sheets, with their own ids. "Use this version" then never drops one.
    An action that cannot be added again is a warning (the person adds it again with Add an action), never a failure.
    -> {"kept": [action ids], "warnings": [plain words]}"""
    import custom_action as ca
    kept, warnings = [], []
    for i, a in enumerate(actions or []):
        plan_ = dict(a.get("action") or {})
        label = plan_.get("label") or a.get("id") or plan_.get("id") or "an action"
        try:
            check = ca.plan(plan_.get("words", ""), name, body=plan_.get("body", "biped"),
                            reuse=tuple(p.get("key") for p in a.get("reuse_props") or []))
            if [r["parts"] for r in check["rows"]] != [r.get("parts") for r in plan_.get("rows") or []]:
                # the Hub's plan is data: the worker's own rules decide the sheet's rows; the action keeps its id
                plan_ = {**check, "id": plan_.get("id") or a.get("id") or check["id"], "label": plan_.get("label") or check["label"]}
            sheet = None
            if a.get("sheet_url"):
                sheet = _download(a["sheet_url"], os.path.join(work, f"action-{i}-props" + os.path.splitext(a["sheet_url"].split("?")[0])[1]))
            pdir = None
            if a.get("reuse_props"):
                pdir = os.path.join(work, f"action-{i}-reuse")
                os.makedirs(pdir, exist_ok=True)
                for p in a["reuse_props"]:
                    _download(p["url"], os.path.join(pdir, f"{p['key']}.png"))
            ca.build(folder, plan_, sheet, None, pdir, log=log)
            kept.append(plan_["id"])
            log(f"action {plan_['id']} added again")
        except (ca.ActionError, autorig.RigBuildError, rl.RigError, BuildError, KeyError, OSError) as e:
            warnings.append(f"The action {label} could not be added to this version ({getattr(e, 'error', None) or e}). "
                            "Add it again with Add an action after you use this version.")
    return {"kept": kept, "warnings": warnings}


def action_job(b, build_id, claim_id, tag, work, hub_fn, step, log, t0, design_path=None):
    """An action build: the character's files, the props sheet cut, the action designed and built (Claude's design
    from --design, else the default), its still, uploaded and saved."""
    import custom_action as ca
    inp = b.get("input") or {}
    ch = inp.get("character") or {}
    plan_ = inp.get("action") or {}
    name = b.get("name") or ch.get("name") or "Character"
    try:
        check = ca.plan(plan_.get("words", ""), name, body=plan_.get("body", "biped"),
                        reuse=tuple(p.get("key") for p in inp.get("reuse_props") or []))
    except ca.ActionError as e:
        raise BuildError(str(e), "Write the action again in plain words.")
    if [r["parts"] for r in check["rows"]] != [r.get("parts") for r in plan_.get("rows") or []]:
        plan_ = check          # the Hub's plan is data: the worker's own rules decide the sheet's rows
    step("getting the character", 10)
    folder = fetch_character(ch, os.path.join(work, "built"), b.get("key") or slug(name), name, log)
    sheet = None
    if inp.get("sheet_url"):
        sheet = _download(inp["sheet_url"], os.path.join(work, "props" + os.path.splitext(inp["sheet_url"].split("?")[0])[1]))
    pdir = None
    if inp.get("reuse_props"):
        pdir = os.path.join(work, "reuse")
        os.makedirs(pdir, exist_ok=True)
        for p in inp["reuse_props"]:
            _download(p["url"], os.path.join(pdir, f"{p['key']}.png"))
    design = None
    if design_path:                       # Claude's own design (after looking at the default one's still)
        with open(design_path, encoding="utf-8") as fh:
            design = json.load(fh)
    step("building the action", 35)
    try:
        res = ca.build(folder, plan_, sheet, design, pdir, log=log)
    except (ca.ActionError, autorig.RigBuildError, rl.RigError) as e:
        raise BuildError(f"The action could not be built: {e}", "Make the props sheet again with the prompt, or Tell Claude what's wrong.")
    step("drawing the still", 60)
    still = action_still(folder, plan_["id"], title=name)
    step("uploading", 85)
    up = upload_folder(folder, build_id, b["channel_id"], hub_fn, tag=tag)
    with open(os.path.join(folder, "build.json"), encoding="utf-8") as fh:
        built = json.load(fh)
    cid = built["character"]
    props = []
    for p in res["props"]:
        url = up["files"].get(f"{cid}/pieces/{p['key']}.png")
        if url:
            props.append({**p, "url": url})
    view = "side" if built.get("body") == quadruped.BODY else "three-quarter"
    result = {"library": built["library"], "parts": {"character": cid, "view": view}, "body": built.get("body") or "biped",
              "rig": {"source": ch.get("source") if ch.get("source") in ("upload", "freestyle", "openai") else "upload",
                      "files_base": up["files_base"], "manifest_url": up["manifest_url"], "build_id": build_id},
              "action": res["action"], "props": props, "design": res["design"],
              "warnings": [], "diagnostics": diagnostics(folder)}
    preview = up["files"].get(os.path.basename(still)) or up["sheet_url"]
    hub_fn("character_build_save", {"build_id": build_id, "claim_id": claim_id, "preview_url": preview, "result": result,
                                    "seconds": round(time.monotonic() - t0, 1)})
    return {"status": "preview", "still": still, "result": result}


def location_job(b, build_id, claim_id, tag, work, hub_fn, step, log, t0):
    """A background build: the four layer pictures -> a location (tools/backgrounds.py), its still, uploaded, saved."""
    import backgrounds as bg
    inp = b.get("input") or {}
    loc_in = inp.get("location") or {}
    layers = inp.get("layers") or {}
    key = b.get("key") or bg.key_of(loc_in.get("words") or b.get("name"))
    name = loc_in.get("name") or b.get("name") or key
    step("getting the pictures", 10)
    paths = {}
    for lid in bg.LAYER_IDS:
        url = layers.get(lid) or ""
        if not url:                        # (the Hub checks they are https links)
            raise BuildError(f"The {lid} picture is missing.", "Upload all four pictures again.")
        os.makedirs(os.path.join(work, "layers"), exist_ok=True)
        paths[lid] = _download(url, os.path.join(work, "layers", lid + (os.path.splitext(url.split("?")[0])[1] or ".png")))
    step("building the background", 35)
    try:
        folder, loc, warnings = bg.build(os.path.join(work, "built"), key, name, paths, loc_in.get("words") or "", log=log)
    except bg.LocationError as e:
        raise BuildError(str(e), "Make that picture again with the prompt (same scene, same horizon), then Regenerate.")
    step("drawing the still", 60)
    bg.still(folder, title=name)
    step("uploading", 85)
    files = {}
    for n in sorted(os.listdir(folder)):
        if n.endswith((".png", ".json")):
            files[n] = _upload_rel(os.path.join(folder, n), f"{key}/{n}", f"{build_id}-{tag}", b["channel_id"], hub_fn)[0]
    loc_url = files["location.json"]
    result = {"location": {"key": key, "name": name, "words": loc_in.get("words") or "", "files_base": loc_url[: -len("location.json")],
                           "location_url": loc_url, "location": loc},
              "warnings": warnings, "diagnostics": diagnostics()}
    hub_fn("character_build_save", {"build_id": build_id, "claim_id": claim_id, "preview_url": files.get("still.png") or files["sky.png"],
                                    "result": result, "seconds": round(time.monotonic() - t0, 1)})
    return {"status": "preview", "still": os.path.join(folder, "still.png"), "result": result}


def reuse_claim(work, build_id):
    """6 Dec 2026: the task claims the build first (work/character-<id>/claim.json) and a second claim is refused
    ("claimed twice"): the job reuses that claim instead of claiming again."""
    try:
        with open(os.path.join(work, "claim.json"), encoding="utf-8") as fh:
            c = json.load(fh)
    except (OSError, ValueError):
        return None
    if isinstance(c, dict) and c.get("claim_id") and str((c.get("build") or {}).get("id") or build_id) == str(build_id):
        return c
    return None


def job(build_id, design_path=None, work=None, hub_fn=None, log=print, changes_path=None):
    """One Hub build: claim it, build from its source, render the still preview, upload, save (or fail with a reason).
    `changes_path`: what Claude decided from the person's note (build.fixes.note; tools/build_notes.py)."""
    hub_fn = hub_fn or hub
    work = work or os.path.join(rl.ROOT, "work", f"character-{build_id}")
    os.makedirs(work, exist_ok=True)
    claim = reuse_claim(work, build_id)
    if claim is None:
        claim = hub_fn("character_build_claim", {"build_id": build_id})
        try:
            with open(os.path.join(work, "claim.json"), "w", encoding="utf-8") as fh:
                json.dump(claim, fh)
        except OSError:
            pass
    b, claim_id = claim["build"], claim["claim_id"]
    tag = claim_tag(claim_id)
    t0 = time.monotonic()

    def step(name, pct):
        ans = hub_fn("character_build_progress", {"build_id": build_id, "claim_id": claim_id, "step": name, "percent": pct})
        if isinstance(ans, dict) and ans.get("stop"):
            raise BuildError("stopped", "")

    try:
        note = str(((b.get("fixes") or {}).get("note")) or "").strip()
        changes = None
        if changes_path:
            with open(changes_path, encoding="utf-8") as fh:
                changes = json.load(fh)
        elif note:
            changes = build_notes.advise(note)               # Claude did not pass its own: the common wording only
        if changes is not None:
            changes = build_notes.check(changes)
            changes["note"] = note or changes["note"]
        src = b["source"]
        name = b.get("name") or (b.get("cast") or {}).get("name") or "Character"
        key = b.get("key") or slug(name)
        out_root = os.path.join(work, "built")
        if src == "freestyle":           # 3 Dec 2026: removed; Claude never builds a rig
            raise BuildError("Freestyle characters were removed: Claude no longer builds rigs.",
                             "Build the character with Upload rig (a parts sheet from ChatGPT).")
        if src == "action":              # hub batch 1: a custom action added to an existing character
            return action_job(b, build_id, claim_id, tag, work, hub_fn, step, log, t0, design_path)
        if src == "location":            # hub batch 1: a background (four layer pictures) for Studio › Backgrounds
            return location_job(b, build_id, claim_id, tag, work, hub_fn, step, log, t0)
        if src in ("upload", "openai"):
            step("cutting", 10)
            sheet = _download(b["input"]["sheet_url"], os.path.join(work, "sheet" + os.path.splitext(b["input"]["sheet_url"].split("?")[0])[1]))
            pdir = None
            if (b.get("fixes") or {}).get("parts"):
                pdir = os.path.join(work, "parts")
                os.makedirs(pdir, exist_ok=True)
                for part, url in b["fixes"]["parts"].items():
                    _download(url, os.path.join(pdir, part + os.path.splitext(url.split("?")[0])[1]))
            torso = None
            if b["input"].get("torso_url"):              # Upload rig's optional "torso with neck" picture
                tu = b["input"]["torso_url"]
                torso = _download(tu, os.path.join(work, "torso" + os.path.splitext(tu.split("?")[0])[1]))
            body = quadruped.BODY if (b.get("input") or {}).get("body") == quadruped.BODY else "biped"
            extras = None
            if b["input"].get("extras_url"):             # 4 Dec 2026: the pack's parts sheet B
                xu = b["input"]["extras_url"]
                extras = _download(xu, os.path.join(work, "extras" + os.path.splitext(xu.split("?")[0])[1]))
            folder = from_sheet(sheet, out_root, key, name, src, build_id, b.get("fixes"), pdir, log, torso_path=torso, changes=changes,
                                body=body, face_input=b.get("input"), extras_path=extras)
        elif src == "library":
            step("drawing the preview", 40)
            res = library_preview(b["input"]["library"], b["input"].get("parts"), os.path.join(work, "library"), name)
            url = _upload_rel(res["sheet"], "sheet.png", f"{build_id}-{tag}", b["channel_id"], hub_fn)[0]
            hub_fn("character_build_save", {"build_id": build_id, "claim_id": claim_id, "preview_url": url,
                                            "result": {"library": b["input"]["library"], "parts": res["parts"]},
                                            "seconds": round(time.monotonic() - t0, 1)})
            return {"status": "preview", "sheet": res["sheet"]}
        else:
            raise BuildError(f"Unknown source {src!r}.", "Pick a source again.")
        edit = b.get("edit") or {}
        actions = None
        if edit.get("actions"):              # v34: an edit — the character's custom actions, added again onto this version
            step("adding its actions again", 50)
            actions = reapply_actions(folder, edit["actions"], work, name, log)
            if actions["warnings"]:
                _update_build(folder, warnings=actions["warnings"])
        step("drawing the preview", 60)
        preview(folder, name)
        try:
            colors = color_check(folder)
        except (OSError, ValueError, KeyError):
            colors = None
        if colors and colors["share"] > COLOR_SHARE_MAX:
            _update_build(folder, warnings=[f"The preview shows a rim around the outlines that no part has "
                                            f"({colors['foreign']} pixels in other colors, {colors['halo']} faint ones)."])
        step("uploading", 85)
        up = upload_folder(folder, build_id, b["channel_id"], hub_fn, tag=tag)
        with open(os.path.join(folder, "build.json"), encoding="utf-8") as fh:
            built = json.load(fh)
        result = {"library": built["library"], "parts": {"character": built["character"],
                                                         "view": "side" if built.get("body") == quadruped.BODY else "three-quarter"},
                  "body": built.get("body") or "biped",
                  "rig": {"source": src, "files_base": up["files_base"], "manifest_url": up["manifest_url"], "build_id": build_id},
                  "joints": {p: v["joints"] for p, v in built["parts"].items()}, "face": built["face"],
                  "look": built.get("look"), "warnings": built.get("warnings", []),
                  # hub batch 7: the neck was checked on the walk and run as DRAWN (the Hub marks a neck warning
                  # of an older build, checked on the stored run, as "checked with the old rule")
                  "checks": {"neck": NECK_CHECK} if built.get("neck_poses") else {},
                  "diagnostics": {**diagnostics(folder), "colors": colors}}
        if edit:
            result["edit"] = {"character_id": edit.get("character_id"), "from_version": edit.get("version"),
                              "actions": (actions or {}).get("kept", [])}
        if changes is not None:
            nr = built.get("note") or {"note": changes["note"], "changed": list(changes.get("said") or []),
                                       "not_done": list(changes.get("not_done") or [])}
            if not nr["changed"] and not nr["not_done"]:
                nr["not_done"] = ["Nothing in the note could be changed by the build; use Fix this part, or Regenerate."]
            result["note_reply"] = {"note": nr["note"], "changed": nr["changed"], "not_done": nr["not_done"],
                                    "changes": nr.get("changes") or changes.get("changes") or {}}
        hub_fn("character_build_save", {"build_id": build_id, "claim_id": claim_id, "preview_url": up["sheet_url"], "result": result,
                                        "seconds": round(time.monotonic() - t0, 1)})
        return {"status": "preview", "sheet": os.path.join(folder, "sheet.png"), "result": result}
    except BuildError as e:
        if e.error == "stopped":
            return {"status": "stopped"}
        hub_fn("character_build_fail", {"build_id": build_id, "claim_id": claim_id, "error": e.error, "suggestion": e.suggestion})
        return {"status": "failed", "error": e.error}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("upload")
    u.add_argument("sheet")
    u.add_argument("--key", required=True)
    u.add_argument("--name", required=True)
    u.add_argument("--out", required=True)
    u.add_argument("--source", default="upload", choices=("upload", "openai"))
    u.add_argument("--fixes")
    u.add_argument("--parts")
    u.add_argument("--torso", help="a picture of the two torsos with their necks (front, three-quarter), optional")
    u.add_argument("--extras", help="the pack's parts sheet B (the back view, more hands, a seated thigh), optional")
    u.add_argument("--body", choices=("biped", quadruped.BODY), default="biped", help="quadruped: an animal on four legs (tools/quadruped.py)")
    u.add_argument("--build-id", dest="build_id")
    u.add_argument("--no-preview", dest="preview", action="store_false")
    lb = sub.add_parser("library")
    lb.add_argument("library")
    lb.add_argument("--parts")
    lb.add_argument("--title")
    lb.add_argument("--out", required=True)
    pv = sub.add_parser("preview")
    pv.add_argument("folder")
    pv.add_argument("--title")
    pv.add_argument("--subtitle")
    rv = sub.add_parser("reel")
    rv.add_argument("folder")
    rv.add_argument("--out")
    rv.add_argument("--title")
    rv.add_argument("--moves", help="a JSON file of moves (rig-core Move[]), else walk in, its actions, run off")
    st = sub.add_parser("strip")
    st.add_argument("target")
    st.add_argument("--clip", required=True)
    st.add_argument("--out", required=True)
    st.add_argument("--seconds", type=float, default=10)
    st.add_argument("--step", type=float, default=0.2)
    st.add_argument("--title")
    rb = sub.add_parser("rebuild", help="a character built before today's rules, built again from its own pieces")
    rb.add_argument("folder")
    rb.add_argument("--out", required=True)
    rb.add_argument("--no-preview", dest="preview", action="store_false")
    jb = sub.add_parser("job")
    jb.add_argument("build_id")
    jb.add_argument("--design")
    jb.add_argument("--changes", help="what Claude decided from the person's note (tools/build_notes.py)")
    a = ap.parse_args(argv)
    if getattr(a, "out", None):
        a.out = os.path.abspath(a.out)       # the preview renderer runs from its own folder: a relative --out would not be found
    if getattr(a, "folder", None):
        a.folder = os.path.abspath(a.folder)

    def load_json(p):
        return json.load(open(p, encoding="utf-8")) if p else None

    try:
        if a.cmd == "upload":
            folder = from_sheet(a.sheet, a.out, a.key, a.name, a.source, a.build_id, load_json(a.fixes), a.parts,
                                torso_path=a.torso, body=a.body, extras_path=a.extras)
            res = {"folder": folder}
            if a.preview:
                res.update(preview(folder))
        elif a.cmd == "rebuild":
            folder = rebuild(a.folder, a.out)
            res = {"folder": folder}
            if a.preview:
                res.update(preview(folder))
        elif a.cmd == "library":
            res = library_preview(a.library, json.loads(a.parts) if a.parts else None, a.out, a.title)
        elif a.cmd == "preview":
            res = preview(a.folder, a.title, a.subtitle)
        elif a.cmd == "reel":
            res = {"renders": reel(os.path.abspath(a.folder), a.out and os.path.abspath(a.out), a.title, load_json(a.moves))}
        elif a.cmd == "strip":
            res = {"renders": strip(a.target, load_json(a.clip), a.out, a.seconds, a.step, a.title)}
        else:
            res = job(a.build_id, a.design, changes_path=a.changes)
        print(json.dumps(res, indent=1, default=str))
        return 0 if res.get("status") not in ("failed",) else 1
    except BuildError as e:
        print(json.dumps({"error": e.error, "suggestion": e.suggestion}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
