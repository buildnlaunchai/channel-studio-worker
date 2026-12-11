#!/usr/bin/env python3
"""A channel's characters (contract 25): the cast every on-screen person comes from.

    python3 tools/characters.py fetch <channel_id> [--guide $W/claim.json] --out $W/characters.json
                                       # bin/hub channel_characters -> checked cast (+ credits); with the Guide
                                       # (a sample's claim, a Reference-mode get_episode): its cast members with no
                                       # Character -> `figures`, drawn from their Look (tools/look_figures.py)
    python3 tools/characters.py check $W/characters.json                       # every character resolves in its library, no twins
    python3 tools/characters.py people $W/plan.json --cast $W/characters.json [--out $W/people.json]
                                       # every person in the plan is a cast member, a silhouette or off screen; repeated roles -> proposals

Characters are built in the Hub (Studio › Characters) from any installed
library (kits/libraries/, tools/rig_library.py) and assigned to channels;
a run never reads a cast from a file in a kit and never draws a person in
code. On screen, a person is either:
  - a cast member (`cast: <key>` in the plan, or the cast member's name), drawn with <LibraryRig>;
  - someone who is not in the cast: `appearance: silhouette` (the library's silhouette
    parts in one flat color), `off_screen` (heard, not seen), or `from_behind` (only
    when an installed library has back views; none does yet, so it is refused with that reason).
  - a Guide cast member with no Character (Reference mode and Studio samples): drawn in code
    from its Look (`guide_cast: <guide key>` in the plan, or its name), a **figure**
    (tools/look_figures.py; `fetch --guide` writes them into characters.json → `figures`).
    A Character always wins over a figure; a Look that says "voice only" is never drawn.
Someone nobody in the cast or the Repertory plays is `appearance: new` (or `claude`): Claude draws them in code
for this video (3 Dec 2026: never a rig, a draft or a proposal; a person builds every rig).

Moving (contract 26): a person on screen may have `motion`, a list of moves in
time order — {at_s, do: place | enter | exit | walk_to | run_to | face | action | expression, …}
(MOVES below; WORKER_CONTRACT.md §3.17). `people` checks every move: its
fields, the order (enter first, nothing after exit, place only first), and that
an action is one this cast member can do (its library's, and for a parts
library one of its own poses: `actions` in characters.json). A silhouette only
walks, runs, turns and jumps; someone off screen does not move. A rig
character (kind "rig": front and three-quarter views) may also turn to the
front (`face` with dir front), and any cast member with expressions may change
expression (`expression`).

Holding things (hub batch 3): a rig character's `hold` move — {at_s, do:
"hold", hold: carry | hold | take_out | put_down | phone_ear | phone_dial |
phone_look | phone_handset | none, prop, hand?, for_s?, surface?, x?, from?,
other?} — puts a prop in its hands (rig-core holdPose: the arms only, the walk
untouched). Hub batch 5: phone_ear = a mobile at the near ear, phone_look = a
phone looked at in one hand at chest height, phone_handset = a landline
handset from the ear to the mouth; a phone prop held or carried becomes
phone_look, and a handset prop at the ear phone_handset (by its name). `people` checks
it, and lists `holds_needed`: a scene whose words say a person takes, holds,
carries, puts down or calls / dials while that person has no hold move in the
scene (props never appear or move on their own).
"""
import argparse
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import look_figures as lf  # noqa: E402
import rig_library as rl  # noqa: E402

KEY = re.compile(r"\A[a-z][a-z0-9-]{0,39}\Z")
APPEARANCES = ("silhouette", "off_screen", "from_behind", "new", "claude", "repertory")
# a scene's crowd: Repertory people (when the channel uses the Repertory), people Claude designs, or silhouettes as an
# art choice only (`art_choice`: why the shot wants shadows). The shared Extras are gone.
CROWD_MODES = ("repertory", "claude", "silhouettes")
CROWD_MAX = 12


def check_crowd(scene, where):
    """A scene's `crowd` ({mode: repertory | claude | silhouettes, count: 1-12}) -> problems."""
    c = scene.get("crowd")
    if c is None:
        return []
    if not isinstance(c, dict):
        return [f"{where}: crowd must be {{mode: repertory | claude | silhouettes, count: 1-{CROWD_MAX}}}"]
    p = []
    if c.get("mode") == "extras":
        p.append(f"{where}: crowd.mode extras: the shared Extras are gone; a crowd is Repertory people (repertory) or "
                 f"people Claude designs (claude), every one different")
    elif c.get("mode") not in CROWD_MODES:
        p.append(f"{where}: crowd.mode must be repertory, claude or silhouettes")
    elif c.get("mode") == "silhouettes" and not (isinstance(c.get("art_choice"), str) and c["art_choice"].strip()):
        p.append(f"{where}: a silhouette crowd is never a default: draw real people (repertory or claude), or say why "
                 f"the shot wants shadows in crowd.art_choice")
    n = c.get("count")
    if not (isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= CROWD_MAX):
        p.append(f"{where}: crowd.count: 1-{CROWD_MAX} people")
    return p
BUILT_PREFIX = "built-"     # a character made in the Hub's New character (contract 28): its own one-character rig library
BUILT_ROOT = os.environ.get("YTCH_BUILT_DIR") or os.path.join(rl.ROOT, "work", "built-characters")
CHAR_KEYS = {"id", "key", "name", "role", "library", "parts", "poses", "expression", "tint", "seed", "flip", "sway",
             "voice", "notes", "status", "credit", "updated_at", "version",
             # contract 28: a built character's files (rig: {source, files_base, manifest_url, build_id}), a draft, a locked one
             "rig", "source", "draft", "locked",
             # hub batch 3: a version a review comment pinned ("use version 2 of Gus")
             "pinned",
             # the Hub's rig editor: an open edit of the character (null when none) and the rig files' version
             "open_edit", "rig_version"}
# what load_cast adds (a characters.json that fetch wrote is read again by people and propose):
# accepted, never trusted — each is worked out again from the library
DERIVED_KEYS = {"can_blink", "can_talk", "families", "kind", "talk_mode", "actions", "expressions", "views"}
SILHOUETTE_COLOR = "#2B2B33"
SIDES = ("left", "right")
GAITS = ("walk", "run")
# a move -> its fields: (required, optional)
MOVES = {
    "place": (("x",), ("face",)),
    "enter": (("from", "x"), ("gait",)),
    "exit": (("to",), ("gait",)),
    "walk_to": (("x",), ()),
    "run_to": (("x",), ()),
    "face": (("dir",), ()),
    "action": (("action",), ("for_s", "x")),          # hub batch 1: x = where a travelling action (a ride) ends
    "expression": (("expression",), ()),
    # hub batch 3: what the hands hold from now on (rig characters)
    "hold": (("hold",), ("prop", "hand", "for_s", "surface", "x", "from", "other")),
    # 4 Dec 2026: a puppet recipe (rig-core PUPPET_RECIPES) for for_s seconds, its props drawn with it; x = where a ride ends
    "puppet": (("recipe",), ("for_s", "x", "puppet")),
    # 12 Dec 2026: a FREE pose (rig-core FreePoseKey): keys Claude writes for the shot; no fixed list of actions
    "pose": (("keys",), ("for_s", "x", "view", "props")),
}
# rig-core PUPPET_RECIPES: name -> it travels (x allowed). Keep in step with kits/libraries/rig-core.tsx.
PUPPET_RECIPES = {"aim_gun": False, "shoot_gun": False, "drive": True, "ride_bike": True, "sit": False, "sleep": False}
PUPPET_BONES = re.compile(r"\A(torso|head|pelvis|neck|upper_arm_[rl]|forearm_[rl]|hand_[rl]|thigh_[rl]|shin_[rl]|coat)\Z")
HOLD_KINDS = ("carry", "hold", "take_out", "put_down", "phone_ear", "phone_dial", "phone_look", "phone_handset", "none")
PROP_KEY = re.compile(r"\A[a-z][a-z0-9_]{0,39}\Z")
# a scene's words that mean a hand holds something, and the hold that fits
HOLD_WORDS = [
    (re.compile(r"\b(carr(y|ies|ying|ied))\b", re.I), "carry"),
    (re.compile(r"\b(puts?|putting|sets?|setting|places?|placing|lays?|laying)\b[^.]{0,40}\b(down|on the|onto)\b", re.I), "put_down"),
    (re.compile(r"\b(takes?|taking|took|pulls?|pulling|pulled)\b[^.]{0,30}\b(out|from)\b", re.I), "take_out"),
    # hub batch 5: a landline handset, a phone looked at (before the general phone words)
    (re.compile(r"\b(landline|handset|receiver|desk ?phone|telephone)\b", re.I), "phone_handset"),
    (re.compile(r"\b(looks?|looking|stares?|staring|glances?|glancing|checks?|checking|reads?|reading|scroll(s|ing)?|text(s|ing)?)\b[^.]{0,25}\b(phone|screen|messages?|texts?)\b", re.I), "phone_look"),
    (re.compile(r"\b(on the phone|calls?|calling|called|phones?|answers? the phone)\b", re.I), "phone_ear"),
    (re.compile(r"\b(dials?|dialing|dialling|dialed)\b", re.I), "phone_dial"),
    (re.compile(r"\b(holds?|holding|held|grips?|gripping|clutch(es|ing)?|picks? up|picking up|grabs?|grabbing)\b", re.I), "hold"),
]
MAX_MOVES = 40
SILHOUETTE_ACTIONS = tuple(rl.BUILTIN_ACTIONS)


class CastError(ValueError):
    """The cast (or a plan's people) cannot be used; the message says what to fix."""


def hub(tool, args):
    import sfx
    return sfx.hub(tool, args)


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def load_manifest(lib, libs_root=rl.LIBS, built_root=None):
    """An installed library's manifest, or a built character's (downloaded by fetch into built_root/<lib>/parts.json)."""
    if isinstance(lib, str) and lib.startswith(BUILT_PREFIX):
        path = os.path.join(built_root or BUILT_ROOT, lib, "parts.json")
        if not os.path.isfile(path):
            raise CastError(f"the built character {lib} is not downloaded (tools/characters.py fetch downloads it)")
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return rl.load_manifest(lib, libs_root)


def missing_text(name):
    """Hub batch 6 (as rig-core missingCharacterText): "Dave has no character yet: build one in Characters"."""
    n = re.sub(r"[-_]+", " ", str(name or "This person").strip()) or "This person"
    return f"{n[0].upper()}{n[1:]} has no character yet: build one in Characters"


def missing_reason(c, lib, manifests, libs_root=rl.LIBS, built_root=None):
    """Why a cast member cannot be drawn (None = it can): its library is not installed or downloaded, or the
    character its parts name is not in that library — e.g. a library that is another character's own build."""
    if not isinstance(lib, str) or not lib:
        return "it has no library"
    if lib not in manifests:
        try:
            manifests[lib] = load_manifest(lib, libs_root, built_root)
        except (rl.RigError, CastError) as e:
            manifests[lib] = None
            manifests[(lib, "error")] = str(e)
    m = manifests[lib]
    if m is None:
        return f"its library {lib} is not available ({manifests.get((lib, 'error'))})"
    root = next((t for t in m.get("types", []) if t.get("root")), None)
    cid = (c.get("parts") or {}).get(root["id"]) if root else None
    if root and cid not in (m.get("parts") or {}).get(root["id"], {}):
        own = ", ".join(sorted((m.get("parts") or {}).get(root["id"], {}))) or "none"
        whose = " (that library is another character's own build)" if lib.startswith(BUILT_PREFIX) else ""
        return f"its character {cid!r} is not in {lib}{whose}; it has: {own}"
    return None


def load_cast(data, libs_root=rl.LIBS, built_root=None):
    """The Hub's answer ({channel_id, characters: [...]}) -> the checked cast:
    every character resolves exactly in an installed library, keys are unique,
    no two look the same; each gets its library's credit, and `credits` lists them."""
    if not isinstance(data, dict) or not isinstance(data.get("characters"), list):
        raise CastError("expected {channel_id, characters: [...]} (bin/hub channel_characters)")
    manifests, out, keys, looks, credits, missing = {}, [], set(), {}, [], []
    for i, c in enumerate(data["characters"]):
        where = f"character {i + 1}"
        if not isinstance(c, dict):
            raise CastError(f"{where} must be an object")
        key = c.get("key")
        if not isinstance(key, str) or not KEY.match(key):
            raise CastError(f"{where}: key must be lowercase letters, digits and dashes (got {key!r})")
        where = f"character {key}"
        if key in keys:
            raise CastError(f"two characters have the key {key!r}")
        keys.add(key)
        extra = set(c) - CHAR_KEYS - DERIVED_KEYS
        if extra:
            raise CastError(f"{where}: unknown keys {', '.join(sorted(extra))}")
        name = c.get("name")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60:
            raise CastError(f"{where}: name must be 1-60 characters")
        lib = c.get("library")
        # hub batch 6: a member whose character is not in its library (Dave pointing into Jake's built-jake-...) or
        # whose library is gone is MISSING: listed with the reason, never resolved against another character's
        # library, and the rest of the cast still loads (the planner flags anyone who names them before rendering)
        why = missing_reason(c, lib, manifests, libs_root, built_root)
        if why:
            missing.append({"key": key, "name": name.strip(), "role": (c.get("role") or "").strip() or None, "library": lib,
                            "why": why, "text": missing_text(name)})
            continue
        m = manifests[lib]
        try:
            r = rl.resolve_character(m, {k: c.get(k) for k in ("parts", "poses", "expression", "tint") if c.get(k) is not None},
                                     exact=True)
        except rl.RigError as e:
            raise CastError(f"{where}: {e}")
        sway = c.get("sway", 1)
        if not isinstance(sway, (int, float)) or isinstance(sway, bool) or not 0 <= sway <= 3:
            raise CastError(f"{where}: sway must be a number from 0 to 3")
        seed = c.get("seed", int(hashlib.sha256(key.encode()).hexdigest()[:6], 16))
        if not isinstance(seed, int) or isinstance(seed, bool):
            raise CastError(f"{where}: seed must be a whole number")
        voice = c.get("voice")
        if voice is not None and (not isinstance(voice, dict) or not re.match(r"\A[A-Za-z0-9]{8,64}\Z", str(voice.get("voice_id", "")))):
            raise CastError(f"{where}: voice must be {{voice_id, name}} or null")
        look = rl.look_of(r)
        if look in looks:
            raise CastError(f"characters {looks[look]} and {key} look the same; change a part or the tint")
        looks[look] = key
        credit = m["credit"]
        if credit not in credits:
            credits.append(credit)
        out.append({
            "id": c.get("id"), "key": key, "name": name.strip(), "role": (c.get("role") or "").strip() or None,
            "library": lib, "parts": r["parts"], "poses": r["poses"], "expression": r.get("expression"),
            "tint": r["tint"], "seed": seed, "flip": bool(c.get("flip", False)), "sway": sway, "voice": voice,
            "can_blink": r["can_blink"], "can_talk": r["can_talk"], "families": r["families"], "credit": credit,
            "kind": m.get("kind", "parts"), "talk_mode": r["talk_mode"], "actions": r["actions"],
            "expressions": r.get("expressions", list((m.get("face") or {}).get("expressions", {}))),
            "views": r.get("views", []),
            **({"rig": c["rig"], "source": (c.get("rig") or {}).get("source")} if c.get("rig") else {}),
            **({"draft": True} if c.get("draft") or c.get("status") == "draft" else {}),
            **({"locked": True} if c.get("locked") else {}),
        })
    cast = {"channel_id": data.get("channel_id"), "characters": out, "credits": credits}
    if missing:
        cast["missing"] = missing
    for k in ("new_character_source", "openai_enabled"):
        if k in data:
            cast[k] = data[k]
    built = {c["library"]: data["built"][c["library"]] for c in out
             if c["library"].startswith(BUILT_PREFIX) and isinstance(data.get("built"), dict) and c["library"] in data["built"]}
    if built:
        cast["built"] = built
    if "figures" in data or "figures_skipped" in data:
        cast.update(load_figures(data.get("figures"), data.get("figures_skipped"), out))
    return cast


def _rig_names(characters):
    names = {}
    for c in characters:
        for n in (c.get("key"), c.get("name")):
            if n:
                names.setdefault(_norm(n), c["key"])
    return names


def load_figures(figures, skipped, characters):
    """characters.json's `figures` (read again) -> checked figures; a figure that now has a
    Character (same key or name) is dropped — a Character always wins."""
    if figures is None:
        figures = []
    if not isinstance(figures, list):
        raise CastError("figures must be a list (tools/look_figures.py specs)")
    rigs = _rig_names(characters)
    out, keys, dropped = [], set(), []
    for i, f in enumerate(figures):
        probs = lf.check_figure(f)
        if probs:
            raise CastError(f"figure {i + 1} ({(f or {}).get('key') if isinstance(f, dict) else '?'}): {'; '.join(probs)}")
        if f["key"] in keys:
            raise CastError(f"two figures have the key {f['key']!r}")
        keys.add(f["key"])
        rig = rigs.get(_norm(f["key"])) or rigs.get(_norm(f["name"]))
        if rig:
            dropped.append({"key": f["key"], "name": f["name"], "why": "character", "character": rig})
            continue
        out.append(f)
    skipped = [s for s in (skipped or []) if isinstance(s, dict) and s.get("key")] + dropped
    return {"figures": out, "figures_skipped": skipped}


def add_figures(cast, guide_doc):
    """The checked cast + the Guide (a sample's claim, get_episode of a Reference-mode video,
    guide_snapshot) -> the cast with `figures` (Guide cast members with no Character, drawn from
    their Look) and `figures_skipped` (voice only, or a Character). A standard video: no figures."""
    snap = lf.snapshot_from(guide_doc)
    rep = lf.figures_for(snap, cast["characters"]) if snap else {"figures": [], "skipped": []}
    # Look figures are gone: a Guide cast member with no Character is designed by Claude (`appearance: new`)
    need = [{"key": f["key"], "name": f["name"], "look": f.get("look") or f.get("description") or ""} for f in rep["figures"]]
    return {**cast, "figures": [], "figures_skipped": rep["skipped"], "needs_design": need}


def read_cast(path, built_root=None):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as e:
        raise CastError(f"{path}: {e}")
    return load_cast(data, built_root=built_root)


def _get(url, path, download_fn=None):
    if download_fn:
        return download_fn(url, path)
    import subprocess
    os.makedirs(os.path.dirname(path), exist_ok=True)
    r = subprocess.run(["curl", "-sfL", "--max-time", "120", "-o", path, url], capture_output=True, text=True)
    if r.returncode != 0:
        raise CastError(f"could not download {os.path.basename(path)} of a built character ({url.split('?')[0][-60:]})")
    return path


def download_built(c, built_root=None, download_fn=None, public=None):
    """A built character (its `rig`: files_base + manifest_url) -> built_root/<lib>/ (parts.json, pieces, thumbs,
    and its Freestyle design when it has one); also copied into a kit's public/built/<lib>/ when `public` is given.
    -> {"manifest": the parts.json object, "base": "built/<lib>"}."""
    lib, rig = c["library"], c.get("rig") or {}
    base = rig.get("files_base")
    if not base or not str(base).startswith("https://"):
        raise CastError(f"character {c.get('key')}: the built character {lib} has no files (rig.files_base); build it again in Studio › Characters")
    root = os.path.join(built_root or BUILT_ROOT, lib)
    mpath = os.path.join(root, "parts.json")
    if not os.path.isfile(mpath):
        _get(rig.get("manifest_url") or base + "parts.json", mpath, download_fn)
    with open(mpath, encoding="utf-8") as fh:
        m = json.load(fh)
    if m.get("library") != lib or m.get("kind") != "rig":
        raise CastError(f"character {c.get('key')}: the files of {lib} are not its rig")
    for f in m.get("files") or []:
        if f.startswith("/") or ".." in f.split("/"):
            raise CastError(f"character {c.get('key')}: a file of {lib} has an unsafe path")
        dest = os.path.join(root, f)
        if not os.path.isfile(dest):
            _get(base + f, dest, download_fn)
    design = os.path.join(root, "source", "design.json")
    if rig.get("source") == "freestyle" and not os.path.isfile(design):
        try:
            _get(base + "source/design.json", design, download_fn)
        except CastError:
            pass
    if public:
        import shutil
        dest = os.path.join(public, "built", lib)
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        shutil.copytree(root, dest, ignore=shutil.ignore_patterns("source"))
    return {"manifest": m, "base": f"built/{lib}"}


VERSION_RX = [
    re.compile(r"\b(?:use|keep|go back to|back to|want)\s+(?:the\s+)?(?:version|v)\s*(\d{1,4})\s+of\s+(?:the\s+)?([A-Za-z][\w .'-]{0,40}?)(?=[,.;!?)]|\s+(?:in|for|on|every|please|again)\b|$)", re.I),
    re.compile(r"\b(?:use|keep|go back to|back to)\s+([A-Za-z][\w'-]{0,40}?)(?:['’]s)?\s+(?:version|v)\s*(\d{1,4})\b", re.I),
    re.compile(r"\b([A-Za-z][\w'-]{0,40}?)\s+(?:should be|must be|as)\s+(?:version|v)\s*(\d{1,4})\b", re.I),
]


def version_pins(texts, cast):
    """Review comments -> {cast key: version}: "use version 2 of Gus", "use Gus's version 3", "Mira should be v2"
    (hub batch 3). The name is matched to the cast by key or name (first name is enough)."""
    names = {}
    for c in (cast or {}).get("characters", []):
        names[_norm(c["key"])] = c["key"]
        for part in [c.get("name") or ""] + (c.get("name") or "").split():
            if part:
                names.setdefault(_norm(part), c["key"])
    pins = {}
    for t in texts or []:
        for i, rx in enumerate(VERSION_RX):
            for m in rx.finditer(str(t or "")):
                n, who = (m.group(1), m.group(2)) if i == 0 else (m.group(2), m.group(1))
                key = names.get(_norm(who)) or names.get(_norm(who.split()[0]) if who.split() else "")
                if key:
                    pins[key] = int(n)
    return pins


def apply_pins(ans, pins, hub_fn=None):
    """Hub batch 3: a pinned version of a cast member (bin/hub character_version) replaces its current look
    (library, parts, rig) in the channel_characters answer, so every shot of the video draws that version."""
    hub_fn = hub_fn or hub
    done = {}
    for c in ans.get("characters") or []:
        n = (pins or {}).get(c.get("key"))
        if not n:
            continue
        v = hub_fn("character_version", {"channel_id": ans.get("channel_id"), "key": c["key"], "n": int(n)})
        if not isinstance(v, dict) or v.get("n") != int(n):
            raise CastError(f"character {c['key']}: version {n} could not be read")
        c.update(library=v["library"], parts=v["parts"], rig=v.get("rig"), version=v["n"], pinned=True)
        done[c["key"]] = {"n": v["n"], "newest": v.get("newest"), "library": v["library"]}
    missing = sorted(set(pins or {}) - set(done))
    if missing:
        raise CastError(f"cannot pin a version of {', '.join(missing)}: not in the channel's cast")
    return done


def fetch(channel_id, hub_fn=None, guide=None, built_root=None, download_fn=None, public=None, pins=None):
    """bin/hub channel_characters -> the checked cast; with `guide` (the claim / get_episode / guide_snapshot
    answer) also the figures of the Guide's cast members with no Character. Built characters (contract 28)
    are downloaded first (built_root) and, with `public` (a kit's public/), copied where the video reads them.
    `pins` (hub batch 3): {key: version} from a review comment ("use version 2 of Gus"): that version, every shot."""
    ans = (hub_fn or hub)("channel_characters", {"channel_id": channel_id})
    if not isinstance(ans, dict):
        raise CastError("channel_characters answered nothing usable")
    ans.setdefault("channel_id", channel_id)
    pinned = apply_pins(ans, pins, hub_fn) if pins else {}
    built = {}
    for c in ans.get("characters") or []:
        if isinstance(c, dict) and str(c.get("library", "")).startswith(BUILT_PREFIX):
            built[c["library"]] = download_built(c, built_root, download_fn, public)
    if built:
        ans["built"] = built
    cast = load_cast(ans, built_root=built_root)
    if pinned:
        cast["pins"] = pinned
        for c in cast["characters"]:
            if c["key"] in pinned:
                c["version"], c["pinned"] = pinned[c["key"]]["n"], True
    return add_figures(cast, guide) if guide is not None else cast


def back_view_libraries(libs_root=rl.LIBS):
    try:
        return [l["id"] for l in rl.load_index(os.path.join(libs_root, "index.json"))["libraries"] if "back" in l["views"]]
    except rl.RigError:
        return []


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_hold(mv, w, member):
    """A hold move (hub batch 3): its kind, prop, hand, surface and where it comes from."""
    p = []
    kind = mv.get("hold")
    if kind not in HOLD_KINDS:
        return [f"{w}: hold must be one of {', '.join(HOLD_KINDS)} (got {kind!r})"]
    if (member or {}).get("kind") not in (None, "rig"):
        p.append(f"{w}: only a rig character holds things in its hands; draw the {mv.get('prop') or 'object'} in the set instead")
    if kind not in ("none", "phone_dial") and not mv.get("prop"):
        p.append(f"{w} ({kind}): needs the prop it holds (the prop's key, e.g. pocket_watch)")
    for k in ("prop", "other"):
        if mv.get(k) is not None and (not isinstance(mv[k], str) or not PROP_KEY.match(mv[k])):
            p.append(f"{w}: {k} must be a prop key (a-z, 0-9, _), e.g. pocket_watch")
    if "hand" in mv and mv["hand"] not in SIDES:
        p.append(f"{w}: hand must be left or right")
    if kind == "put_down" and (not _num(mv.get("surface")) or not 0 <= mv["surface"] <= 1):
        p.append(f"{w} (put_down): surface = the table's height, 0-1 of the figure's height (a table: about 0.42-0.5)")
    if "from" in mv and mv["from"] not in ("pocket", "other_hand"):
        p.append(f"{w}: from must be pocket or other_hand")
    return p


def holds_needed(plan, scene_people=None):
    """Hub batch 3: the scenes whose words say someone takes, holds, carries, puts down or calls while that person has
    no hold move there -> [{scene, name, hold, words}] (props never appear or move on their own)."""
    out = []
    for s in plan.get("scenes") or []:
        for p in s.get("characters") or []:
            if p.get("appearance") == "off_screen":
                continue
            text = " ".join(str(x or "") for x in (p.get("acting"), s.get("story_reason"), s.get("visual"), s.get("description")))
            have = {m.get("hold") for m in p.get("motion") or [] if isinstance(m, dict) and m.get("do") == "hold"}
            for rx, kind in HOLD_WORDS:
                m = rx.search(text)
                if m and kind not in have and not (kind == "hold" and have - {"none"}):
                    out.append({"scene": s.get("id"), "name": p.get("name"), "hold": kind, "words": m.group(0)})
                    break
    return out


def _check_puppet(mv, w, member):
    """A puppet move (4 Dec 2026): a recipe a rig can take, x only for a ride, and what it adds to the pose."""
    p = []
    if (member or {}).get("kind") not in (None, "rig"):
        p.append(f"{w}: only a rig character takes a puppet pose; draw that moment in code instead")
    rec = mv.get("recipe")
    if rec not in PUPPET_RECIPES:
        return p + [f"{w}: recipe must be one of {', '.join(PUPPET_RECIPES)} (got {rec!r})"]
    if "x" in mv and not PUPPET_RECIPES[rec]:
        p.append(f"{w} ({rec}): x is only for a ride (drive, ride_bike): this one stays where it is")
    extra = mv.get("puppet")
    if extra is not None:
        if not isinstance(extra, dict) or set(extra) - {"angles", "states"}:
            p.append(f"{w}: puppet adds angles {{bone: degrees}} and states {{slot: state}} to the recipe, nothing else")
        else:
            for b, v in (extra.get("angles") or {}).items():
                if not PUPPET_BONES.match(str(b)) or not _num(v) or not -180 <= v <= 180:
                    p.append(f"{w}: puppet.angles {b!r} must be a bone (torso, head, upper_arm_r…) and -180 to 180 degrees")
            for k, v in (extra.get("states") or {}).items():
                if not re.match(r"\A[a-z][a-z0-9_]{0,30}\Z", str(k)) or not isinstance(v, str):
                    p.append(f"{w}: puppet.states {k!r} must be a slot (eye, mouth, hand_r…) and a state name")
    return p


POSE_ENDS = ("hand_r", "hand_l", "foot_r", "foot_l")
POSE_KEY_FIELDS = {"t_s", "ease", "angles", "states", "reach", "front", "body", "still", "attach"}


def _check_pose(mv, w, member):
    """A free pose (12 Dec 2026): 1-40 keys at t_s seconds (rising), angles per bone, reach a hand or foot to a point in
    BODY HEIGHTS from the hips (or the shoulder, or the ground), the body turned and moved (body heights)."""
    p = []
    if (member or {}).get("kind") not in (None, "rig"):
        p.append(f"{w}: only a rig character takes a free pose; draw that moment in code instead")
    keys = mv.get("keys")
    if not isinstance(keys, list) or not 1 <= len(keys) <= 40:
        return p + [f"{w}: keys is a list of 1-40 pose keys ({{t_s, angles, reach, body, states}})"]
    last = -1.0
    for j, k in enumerate(keys):
        kw = f"{w} key {j + 1}"
        if not isinstance(k, dict):
            p.append(f"{kw}: a key is an object"); continue
        if set(k) - POSE_KEY_FIELDS:
            p.append(f"{kw}: unknown fields {sorted(set(k) - POSE_KEY_FIELDS)} (a key has {', '.join(sorted(POSE_KEY_FIELDS))})")
        t = k.get("t_s")
        if not _num(t) or t < 0 or t < last:
            p.append(f"{kw}: t_s (seconds from the start of the move) must be a number, rising key by key")
        else:
            last = t
        if k.get("ease", "ease") not in ("ease", "linear", "hold"):
            p.append(f"{kw}: ease is ease, linear or hold")
        for b, v in (k.get("angles") or {}).items():
            if not PUPPET_BONES.match(str(b)) or not _num(v) or not -180 <= v <= 180:
                p.append(f"{kw}: angles {b!r} must be a bone (torso, head, upper_arm_r…) and -180 to 180 degrees")
        for r in k.get("reach") or []:
            at = r.get("at") if isinstance(r, dict) else None
            if (not isinstance(r, dict) or r.get("end") not in POSE_ENDS or not isinstance(at, list) or len(at) != 2
                    or not all(_num(x) and -3 <= x <= 3 for x in at) or r.get("from", "hip") not in ("hip", "shoulder", "ground")):
                p.append(f"{kw}: reach is {{end: hand_r|hand_l|foot_r|foot_l, at: [x, y] in body heights (-3..3), from: hip|shoulder|ground}}")
        for a in k.get("attach") or []:
            if (not isinstance(a, dict) or not PROP_KEY.match(str(a.get("prop") or "")) or not PUPPET_BONES.match(str(a.get("bone") or ""))
                    or set(a) - {"prop", "bone", "at", "angle", "size", "grip", "behind"}):
                p.append(f"{kw}: attach is {{prop: a prop key, bone: hand_r|head|torso…, at?, angle?, size?, grip?, behind?}}")
        body = k.get("body")
        if body is not None and (not isinstance(body, dict) or set(body) - {"turn", "dx", "dy"}
                                 or not all(_num(v) for v in body.values())):
            p.append(f"{kw}: body is {{turn: degrees, dx, dy: body heights}}")
        for sk, sv in (k.get("states") or {}).items():
            if not re.match(r"\A[a-z][a-z0-9_]{0,30}\Z", str(sk)) or not isinstance(sv, str):
                p.append(f"{kw}: states {sk!r} must be a slot (eye, mouth, hand_r…) and a state name")
    if "view" in mv and not (isinstance(mv["view"], str) and re.match(r"\A[a-z][a-z0-9_-]{0,30}\Z", mv["view"])):
        p.append(f"{w}: view is a view id (side, front, three-quarter…)")
    p.extend(check_scene_props(mv.get("props"), w))
    return p


SCENE_PROP_ID = re.compile(r"\A[a-z][a-z0-9_-]{0,40}\Z")
SVG_TAGS = {"g", "path", "circle", "ellipse", "rect", "polygon", "polyline", "line"}
SVG_ATTRS = {"d", "cx", "cy", "r", "rx", "ry", "x", "y", "width", "height", "points", "x1", "y1", "x2", "y2", "fill", "stroke",
             "stroke-width", "stroke-linejoin", "stroke-linecap", "opacity", "fill-opacity", "stroke-opacity", "transform", "fill-rule"}
SVG_MAX = 60000
PROPS_MAX_BYTES = 400000


def check_svg(svg, w):
    """Claude's drawing of a scene prop: only shapes (g, path, circle, ellipse, rect, polygon, polyline, line) with
    colour, stroke and transform attributes; no script, text, image, link, style, url() or event handler (rig-core's
    safeSvg drops anything else anyway, so a problem here means the drawing would come out wrong)."""
    if not isinstance(svg, str) or not svg.strip():
        return [f"{w}: svg is the piece's drawing (SVG shapes as a string)"]
    if len(svg) > SVG_MAX:
        return [f"{w}: svg is {len(svg)} characters (at most {SVG_MAX}): simplify the drawing"]
    p = []
    for close, tag, attrs in re.findall(r"<\s*(/)?\s*([a-zA-Z]+)([^<>]*)>", svg):
        t = tag.lower()
        if t not in SVG_TAGS:
            p.append(f"{w}: <{tag}> is not allowed (only {', '.join(sorted(SVG_TAGS))})"); continue
        for a, v1, v2 in re.findall(r"([a-zA-Z:-]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", attrs):
            v = v1 or v2
            if a.lower() not in SVG_ATTRS or re.search(r"url|script|expression", v, re.I):
                p.append(f"{w}: <{t} {a}=…> is not allowed (shapes, fill, stroke, opacity, transform only)")
    if re.search(r"<!|<\?|&#|javascript:", svg, re.I):
        p.append(f"{w}: no comments, entities, doctype or links in a drawing")
    return p[:8]


def _prop_keys(keys, w):
    if keys is None:
        return []
    if not isinstance(keys, list) or not 1 <= len(keys) <= 40:
        return [f"{w}: keys is a list of 1-40 {{t_s, dx?, dy?, rot?}}"]
    p, last = [], -1.0
    for k in keys:
        if not isinstance(k, dict) or set(k) - {"t_s", "dx", "dy", "rot"} or not all(_num(v) for v in k.values()):
            p.append(f"{w}: a key is {{t_s, dx?, dy? (body heights), rot? (degrees)}}"); continue
        t = k.get("t_s")
        if not _num(t) or t < last:
            p.append(f"{w}: t_s must rise key by key")
        else:
            last = t
    return p


def check_scene_props(props, w):
    """A free pose's scene props (12 Dec 2026): the horse, bicycle, boat, blanket… Claude draws for the move."""
    if props is None:
        return []
    if not isinstance(props, list) or len(props) > 8:
        return [f"{w}: props is a list of at most 8 scene props"]
    if len(json.dumps(props)) > PROPS_MAX_BYTES:
        return [f"{w}: the props' drawings are too big (at most {PROPS_MAX_BYTES // 1000} kB): simplify them"]
    p, ids = [], set()
    allowed = {"id", "layer", "from", "at", "w", "box", "pieces", "keys", "loop_s"}
    for i, pr in enumerate(props):
        pw = f"{w} prop {i + 1}"
        if not isinstance(pr, dict):
            p.append(f"{pw}: a prop is an object"); continue
        if set(pr) - allowed:
            p.append(f"{pw}: unknown fields {sorted(set(pr) - allowed)}")
        pid = str(pr.get("id") or "")
        if not SCENE_PROP_ID.match(pid) or pid in ids:
            p.append(f"{pw}: id is a short unique name (horse-far, boat…)")
        ids.add(pid)
        if pr.get("layer") not in ("back", "front"):
            p.append(f"{pw}: layer is back (behind the character) or front (over it)")
        if pr.get("from", "ground") not in ("ground", "hip"):
            p.append(f"{pw}: from is ground or hip")
        at, box = pr.get("at"), pr.get("box")
        if not (isinstance(at, list) and len(at) == 2 and all(_num(x) and -3 <= x <= 3 for x in at)):
            p.append(f"{pw}: at is [x, y] in body heights (-3..3)")
        if not (_num(pr.get("w")) and 0.05 <= pr["w"] <= 6):
            p.append(f"{pw}: w is its width in body heights (0.05-6)")
        if not (isinstance(box, list) and len(box) == 2 and all(_num(x) and 1 <= x <= 5000 for x in box)):
            p.append(f"{pw}: box is [width, height] of its drawing's own units")
        if pr.get("loop_s") is not None and not (_num(pr["loop_s"]) and 0.1 <= pr["loop_s"] <= 20):
            p.append(f"{pw}: loop_s is 0.1-20 seconds")
        p.extend(_prop_keys(pr.get("keys"), pw))
        pieces = pr.get("pieces")
        if not isinstance(pieces, list) or not 1 <= len(pieces) <= 24:
            p.append(f"{pw}: pieces is a list of 1-24 drawn parts ({{svg, pivot?, keys?, loop_s?}})"); continue
        for j, pc in enumerate(pieces):
            cw = f"{pw} piece {j + 1}"
            if not isinstance(pc, dict) or set(pc) - {"svg", "pivot", "keys", "loop_s"}:
                p.append(f"{cw}: a piece is {{svg, pivot?, keys?, loop_s?}}"); continue
            p.extend(check_svg(pc.get("svg"), cw))
            pv = pc.get("pivot")
            if pv is not None and not (isinstance(pv, list) and len(pv) == 2 and all(_num(x) for x in pv)):
                p.append(f"{cw}: pivot is [x, y] in the box's units")
            if pc.get("loop_s") is not None and not (_num(pc["loop_s"]) and 0.1 <= pc["loop_s"] <= 20):
                p.append(f"{cw}: loop_s is 0.1-20 seconds")
            p.extend(_prop_keys(pc.get("keys"), cw))
    return p


def check_motion(motion, who, scene=None, actions=None, member=None):
    """One person's `motion` -> (normalized moves, problems). `actions` = the actions it may
    use (None = any: checked later against its library); `scene` = {start_s, end_s} to keep
    the moves inside the scene (0.5 s tolerance). `member` = its cast entry (kind,
    expressions): only a rig character turns to the front (`face` with dir front), and an
    `expression` move names one of the member's own expressions."""
    problems = []
    if not isinstance(motion, list):
        return [], [f"{who}: motion must be a list of moves"]
    if len(motion) > MAX_MOVES:
        problems.append(f"{who}: at most {MAX_MOVES} moves")
    out, last_at, on_stage, seen_exit = [], None, None, False
    for i, mv in enumerate(motion[:MAX_MOVES]):
        w = f"{who}: motion[{i}]"
        if not isinstance(mv, dict):
            problems.append(f"{w} must be an object {{at_s, do, …}}")
            continue
        do = mv.get("do")
        if do not in MOVES:
            problems.append(f"{w}: do must be one of {', '.join(MOVES)} (got {do!r})")
            continue
        need, opt = MOVES[do]
        extra = set(mv) - set(need) - set(opt) - {"at_s", "do"}
        if extra:
            problems.append(f"{w} ({do}): unknown fields {', '.join(sorted(extra))}")
        at = mv.get("at_s")
        if not _num(at) or not 0 <= at <= 7200:
            problems.append(f"{w} ({do}): at_s must be seconds from the start of the video")
            continue
        if last_at is not None and at < last_at:
            problems.append(f"{w} ({do}) at {at} s comes before the move before it ({last_at} s): moves are in time order")
        if scene and _num(scene.get("start_s")) and _num(scene.get("end_s")) and not scene["start_s"] - 0.5 <= at <= scene["end_s"] + 0.5:
            problems.append(f"{w} ({do}) at {at} s is outside its scene ({scene['start_s']}–{scene['end_s']} s)")
        last_at = at
        bad = [k for k in need if k not in mv]
        if bad:
            problems.append(f"{w} ({do}) needs {', '.join(bad)}")
            continue
        if "x" in mv and (not _num(mv["x"]) or not 0 <= mv["x"] <= 1):
            problems.append(f"{w} ({do}): x is where the feet stand, 0 (left edge) to 1 (right edge)")
        for k in ("from", "to", "dir", "face"):
            if k == "from" and do == "hold":
                continue
            if k in mv and mv[k] not in SIDES and not (k == "dir" and mv[k] == "front"):
                problems.append(f"{w} ({do}): {k} must be left or right" + (" (or front)" if k == "dir" else ""))
        if do == "face" and mv.get("dir") == "front" and (member or {}).get("kind") != "rig":
            problems.append(f"{w}: only a rig character (front and three-quarter views) turns to the front; this one faces left or right")
        if do == "expression":
            have = (member or {}).get("expressions") or []
            if not isinstance(mv["expression"], str) or mv["expression"] not in have:
                problems.append(f"{w}: expression {mv['expression']!r} is not one of its own ({', '.join(have) or 'it has none'})")
        if "gait" in mv and mv["gait"] not in GAITS:
            problems.append(f"{w} ({do}): gait must be walk or run")
        if "for_s" in mv and (not _num(mv["for_s"]) or not 0.2 <= mv["for_s"] <= 30):
            problems.append(f"{w} ({do}): for_s must be 0.2-30 seconds")
        if do == "hold":
            problems.extend(_check_hold(mv, w, member))
        if do == "puppet":
            problems.extend(_check_puppet(mv, w, member))
        if do == "pose":
            problems.extend(_check_pose(mv, w, member))
        if do == "action":
            if not isinstance(mv["action"], str) or not rl.TYPE_ID.match(mv["action"]):
                problems.append(f"{w}: action must be an action id (e.g. wave)")
            elif actions is not None and mv["action"] not in actions:
                problems.append(f"{w}: cannot {mv['action']!r} (it can: {', '.join(actions) or 'nothing'})")
        # on and off the stage: enter (or place) first, nothing after exit
        if seen_exit and do != "enter":
            problems.append(f"{w} ({do}) comes after the exit: enter again first")
        if do == "place" and i > 0:
            problems.append(f"{w}: place only as the first move (later it would jump on screen; use walk_to)")
        if do == "enter" and on_stage:
            problems.append(f"{w}: enter, but it is already on the stage (exit first, or drop the enter)")
        if do == "enter":
            on_stage, seen_exit = True, False
        elif do == "exit":
            on_stage, seen_exit = False, True
        elif on_stage is None:
            on_stage = True
        out.append(dict(mv))
    return out, problems


def check_people(plan, cast, libs_root=rl.LIBS):
    """Every scenes[].characters[] item of a ytch.plan/1 plan -> who it is on screen.

    -> {"ok", "problems": [...], "people": [{scene, name, as: cast|figure|silhouette|off_screen|from_behind, key?, motion?}],
        "proposals": [{role, scenes}]}. A person is a cast member when it names
    `cast` (a key) or its name is a cast member's name or role; a figure when it names
    `guide_cast` (a Guide cast key) or its name is a figure's name or key — unless a
    Character has that key or name (a Character always wins); a Guide cast member whose
    Look says "voice only" is off screen. Anyone else needs an `appearance`."""
    scenes = plan.get("scenes") if isinstance(plan, dict) else None
    if not isinstance(scenes, list):
        raise CastError("the plan has no scenes")
    by_key = {c["key"]: c for c in cast["characters"]}
    # hub batch 6: cast members with no drawable character (load_cast's `missing`): named in a plan -> flagged here,
    # before anything renders, never drawn from another character's library
    missing_by = {}
    for mc in cast.get("missing") or []:
        for n in (mc.get("key"), mc.get("name"), mc.get("role")):
            if n:
                missing_by.setdefault(_norm(n), mc)
    by_name = {}
    for c in cast["characters"]:
        for n in (c["name"], c.get("role"), c["key"]):
            if n:
                by_name.setdefault(_norm(n), c["key"])
    figs = {f["key"]: f for f in cast.get("figures") or []}
    fig_by_name = {}
    for f in figs.values():
        for n in (f["name"], f["key"]):
            fig_by_name.setdefault(_norm(n), f["key"])
    voice_only = {}
    for sk in cast.get("figures_skipped") or []:
        if sk.get("why") == "voice_only":
            for n in (sk.get("key"), sk.get("name")):
                if n:
                    voice_only.setdefault(_norm(n), sk["key"])
    rig_of_guide = {}
    for sk in cast.get("figures_skipped") or []:
        if sk.get("why") == "character" and sk.get("character") in by_key:
            for n in (sk.get("key"), sk.get("name")):
                if n:
                    rig_of_guide.setdefault(_norm(n), sk["character"])
    backs = back_view_libraries(libs_root)
    problems, people, uncast, new_people = [], [], {}, {}
    for s in scenes:
        sid = s.get("id", "?")
        problems += check_crowd(s, sid)
        for i, p in enumerate(s.get("characters") or []):
            if not isinstance(p, dict):
                problems.append(f"{sid}: characters[{i}] must be an object")
                continue
            name = p.get("name") or ""
            ck = p.get("cast")
            app = p.get("appearance")
            gk = p.get("guide_cast")
            if gk is not None:
                if ck is not None or app is not None:
                    problems.append(f"{sid}: {name or gk!r}: guide_cast is on its own (no cast, no appearance)")
                    continue
                k = rig_of_guide.get(_norm(gk)) or by_name.get(_norm(gk))
                if k:   # a Character for this Guide cast member: it always wins
                    people.append(_moving({"scene": sid, "name": name or by_key[k]["name"], "as": "cast", "key": k},
                                          p, s, by_key[k].get("actions"), problems))
                    continue
                if _norm(gk) in voice_only:
                    if p.get("motion"):
                        problems.append(f"{sid}: {name or gk}: the Look says voice only, so it is off screen and has no motion")
                    people.append({"scene": sid, "name": name or gk, "as": "off_screen", "key": voice_only[_norm(gk)], "why": "voice_only"})
                    continue
                fk = gk if gk in figs else fig_by_name.get(_norm(gk))
                if not fk:
                    problems.append(f"{sid}: {name or gk!r} (guide_cast {gk!r}) has no character yet: give them "
                                    f"`appearance: new` (Claude draws them in code from their Look, in the Guide's style)")
                    continue
                people.append(_moving({"scene": sid, "name": name or figs[fk]["name"], "as": "figure", "key": fk},
                                      p, s, figs[fk]["actions"], problems))
                continue
            gone = missing_by.get(_norm(ck)) if ck is not None else (missing_by.get(_norm(name)) if app is None and gk is None else None)
            if gone and (ck is not None or _norm(name) not in by_name):
                problems.append(f"{sid}: {gone['text']} ({gone['why']}); until then give {name or gone['name']} "
                                f"`appearance: new`, `silhouette` or `off_screen`")
                people.append({"scene": sid, "name": name or gone["name"], "as": "missing", "key": gone["key"]})
                continue
            if ck is not None:
                if ck not in by_key:
                    problems.append(f"{sid}: {name or ck!r} names cast {ck!r}, which is not in the cast ({', '.join(by_key) or 'none'})")
                    continue
                people.append(_moving({"scene": sid, "name": name or by_key[ck]["name"], "as": "cast", "key": ck},
                                      p, s, by_key[ck].get("actions"), problems, by_key[ck]))
                continue
            if app is None and _norm(name) in by_name:
                k = by_name[_norm(name)]
                people.append(_moving({"scene": sid, "name": name, "as": "cast", "key": k}, p, s, by_key[k].get("actions"), problems, by_key[k]))
                continue
            if app is None and _norm(name) in rig_of_guide:
                k = rig_of_guide[_norm(name)]
                people.append(_moving({"scene": sid, "name": name, "as": "cast", "key": k}, p, s, by_key[k].get("actions"), problems))
                continue
            if app is None and _norm(name) in voice_only:
                if p.get("motion"):
                    problems.append(f"{sid}: {name}: the Look says voice only, so it is off screen and has no motion")
                people.append({"scene": sid, "name": name, "as": "off_screen", "key": voice_only[_norm(name)], "why": "voice_only"})
                continue
            if app is None and _norm(name) in fig_by_name:
                fk = fig_by_name[_norm(name)]
                people.append(_moving({"scene": sid, "name": name, "as": "figure", "key": fk}, p, s, figs[fk]["actions"], problems))
                continue
            if app not in APPEARANCES:
                problems.append(f"{sid}: {name or 'a person'} is not in the cast: give `cast` (a cast key), "
                                f"`appearance: repertory` (a Repertory character plays them, when the channel uses it), "
                                f"`appearance: new` (Claude draws them in code in the channel's style) or "
                                f"`appearance: off_screen`; `silhouette` only as an art choice (`art_choice`: why)")
                continue
            if app == "claude":
                app = "new"
            if app == "new":
                # 3 Dec 2026: someone nobody in the cast or the Repertory plays: Claude DRAWS them in code for this video
                # (SVG in the composition, the Guide's style, one design in every shot). Never a rig, a draft or a build.
                role = p.get("role") or name
                if not (isinstance(role, str) and role.strip()):
                    problems.append(f"{sid}: a new character needs a role (who they are)")
                    continue
                k = _norm(role)
                new_people.setdefault(k, {"role": role.strip(), "name": name or role.strip(), "look": p.get("look"), "scenes": []})
                np_ = new_people[k]
                if sid not in np_["scenes"]:
                    np_["scenes"].append(sid)
                if p.get("importance") in ("main", "side") and np_.get("importance") != "main":
                    np_["importance"] = p["importance"]
                for al in p.get("aliases") or []:
                    if isinstance(al, str) and al.strip() and al.strip() not in np_.setdefault("aliases", []):
                        np_["aliases"].append(al.strip())
                if p.get("speaks"):
                    np_["speaks"] = True
                if not np_.get("look") and p.get("look"):
                    np_["look"] = p.get("look")
                people.append({"scene": sid, "name": name, "as": "new", "role": role.strip()})
                continue
            if app == "repertory":
                # ERP v44: a supporting role played by a shared Repertory character (the channel's Guide switch
                # "Supporting roles: use Repertory"); tools/repertory.py plan says who (or flags "needs a new character")
                role = p.get("role") or name
                if not (isinstance(role, str) and role.strip()):
                    problems.append(f"{sid}: a Repertory role needs a role (who they are: doctor, police officer, grandma…)")
                    continue
                if p.get("plays") is not None and not (isinstance(p["plays"], str) and re.fullmatch(r"[0-9a-f-]{36}", p["plays"])):
                    problems.append(f"{sid}: {name or role}: plays must be a Repertory character id (a note line from Review script and plan)")
                    continue
                if p.get("speaks") and p.get("importance") == "main":
                    problems.append(f"{sid}: {name or role} is a main character: the Repertory plays supporting roles only (cast them, or appearance: new)")
                    continue
                people.append(_moving({"scene": sid, "name": name or role, "as": "repertory", "role": role.strip(),
                                       **({"plays": p["plays"]} if p.get("plays") else {})}, p, s, None, problems))
                continue
            if app == "silhouette" and not (isinstance(p.get("art_choice"), str) and p["art_choice"].strip()):
                problems.append(f"{sid}: {name or 'a person'} as a silhouette: never a default. Give them a character "
                                f"(`appearance: repertory` or `new`), or say why the shot wants a shadow in `art_choice`")
                continue
            if app == "from_behind" and not backs:
                problems.append(f"{sid}: {name or 'a person'} from behind: no installed library has back views; "
                                f"use silhouette or off_screen")
                continue
            if app == "off_screen" and p.get("motion"):
                problems.append(f"{sid}: {name or 'a person'} is off screen, so it has no motion")
            people.append(_moving({"scene": sid, "name": name, "as": app}, p, s, list(SILHOUETTE_ACTIONS), problems)
                          if app != "off_screen" else {"scene": sid, "name": name, "as": app})
            role = _norm(p.get("role") or name)
            if role:
                uncast.setdefault(role, {"role": p.get("role") or name, "scenes": []})
                if sid not in uncast[role]["scenes"]:
                    uncast[role]["scenes"].append(sid)
    # never the same character twice in one shot: a crowd is different people, never copies of one
    seen = {}
    for e in people:
        who = e.get("key") or e.get("plays")
        if who and e.get("as") in ("cast", "figure", "repertory"):
            seen.setdefault((e["scene"], e["as"], who), []).append(e.get("name") or who)
    for (sid, _as, who), names in seen.items():
        if len(names) > 1:
            problems.append(f"{sid}: {names[0]} is in this scene {len(names)} times: never the same character twice in "
                            f"one shot (a crowd is different Repertory people, or people Claude designs)")
    # 12 Dec 2026, people move freely: Claude decides how every person on screen moves; nobody only stands there
    problems += still_people(scenes, people)
    designs = list(new_people.values())
    # 3 Dec 2026: people Claude draws in code (`appearance: new`) need no build, so they never hold the plan back
    # hub batch 3: a hand that should hold something (a CHECK: fix it, or say in the scene why not)
    missing = sorted({p["name"] for p in people if p.get("as") == "missing"})
    return {"ok": not problems, "problems": problems, "people": people,
            "drawn_by_claude": designs, "designs_needed": designs, "holds_needed": holds_needed(plan), "missing_characters": missing}


STILL_MOVES = {"place", "face", "expression"}
STILL_MAX_S = 3.0


def still_people(scenes, people):
    """12 Dec 2026: every person seen for more than STILL_MAX_S seconds of a scene moves in it (a pose, a walk, an
    action, a hold, a puppet recipe): Claude decides how. Stillness on purpose says why in `still_because`."""
    out = []
    person_of = {}
    for s in scenes:
        for p in s.get("characters") or []:
            if isinstance(p, dict):
                person_of[(s.get("id", "?"), p.get("name") or p.get("cast") or p.get("role"))] = (s, p)
    for e in people:
        if e.get("as") not in ("cast", "figure", "repertory", "new"):
            continue
        s, p = person_of.get((e["scene"], e.get("name")), (None, None))
        if s is None:
            continue
        a, b = s.get("start_s"), s.get("end_s")
        if not (_num(a) and _num(b)) or b - a <= STILL_MAX_S:
            continue
        if isinstance(p.get("still_because"), str) and p["still_because"].strip():
            continue
        moves = [m for m in (p.get("motion") or []) if isinstance(m, dict) and m.get("do") not in STILL_MOVES]
        if not moves and not p.get("action"):
            out.append(f"{e['scene']}: {e.get('name') or 'a person'} only stands there for {b - a:.0f} s: decide how they "
                       f"move for the story (a `pose` with keys, walk_to, an action, a hold, hands that talk), or say why "
                       f"stillness is the point in `still_because`")
    return out


def _moving(entry, person, scene, actions, problems, member=None):
    """Add a person's checked motion to its `people` entry (and its problems to the report's)."""
    if person.get("motion") is None:
        return entry
    who = f"{scene.get('id', '?')}: {entry['name'] or entry.get('key') or 'a person'}"
    moves, probs = check_motion(person["motion"], who, scene, actions, member)
    problems.extend(probs)
    entry["motion"] = moves
    return entry


def main(argv):
    ap = argparse.ArgumentParser(prog="characters.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch"); f.add_argument("channel_id"); f.add_argument("--out", required=True)
    f.add_argument("--guide", help="the sample's claim / get_episode / guide_snapshot JSON: adds the Look figures")
    f.add_argument("--public", help="a kit's public/ folder: built characters are copied into public/built/<library>/")
    f.add_argument("--pin", action="append", default=[], help="hub batch 3: key=version (a review comment's \"use version 2 of Gus\"), repeatable")
    f.add_argument("--pins-from", dest="pins_from", help="review comments JSON ([{body}] or [text]): every \"use version N of <name>\" is pinned")
    c = sub.add_parser("check"); c.add_argument("file")
    p = sub.add_parser("people"); p.add_argument("plan"); p.add_argument("--cast", required=True); p.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "fetch":
            guide = None
            if a.guide:
                try:
                    with open(a.guide, encoding="utf-8") as fh:
                        guide = json.load(fh)
                except (OSError, json.JSONDecodeError) as e:
                    raise CastError(f"{a.guide}: {e}")
            pins = {}
            for p in a.pin:
                k, _, n = p.partition("=")
                if not n.isdigit():
                    raise CastError(f"--pin {p}: key=version, e.g. gus=2")
                pins[k.strip()] = int(n)
            if a.pins_from:
                with open(a.pins_from, encoding="utf-8") as fh:
                    comments = json.load(fh)
                texts = [c.get("body") if isinstance(c, dict) else c for c in (comments.get("comments", comments) if isinstance(comments, dict) else comments)]
                probe = hub("channel_characters", {"channel_id": a.channel_id}) or {}
                pins.update(version_pins(texts, {"characters": [c for c in probe.get("characters") or [] if isinstance(c, dict) and c.get("key")]}))
            cast = fetch(a.channel_id, guide=guide, public=a.public, pins=pins or None)
            with open(a.out, "w", encoding="utf-8") as fh:
                json.dump(cast, fh, indent=1)
            print(f"{len(cast['characters'])} characters ({', '.join(c['key'] for c in cast['characters']) or 'none'}); "
                  f"credits: {'; '.join(cast['credits']) or 'none'}")
            for k, v in (cast.get("pins") or {}).items():
                print(f"  {k}: version {v['n']} pinned (newest {v.get('newest')}), in every shot")
            if guide is not None:
                print(f"{len(cast['figures'])} figures drawn from the Look ({', '.join(f['key'] for f in cast['figures']) or 'none'})"
                      + "".join(f"; {s['key']}: {'voice only, off screen' if s['why'] == 'voice_only' else 'is the Character ' + s['character']}"
                                for s in cast["figures_skipped"]))
                for f in cast["figures"]:
                    if f.get("unshown"):
                        print(f"  {f['key']}: the figure cannot show {', '.join(f['unshown'])}")
            return 0
        if a.cmd == "check":
            cast = read_cast(a.file)
            print(f"ok: {len(cast['characters'])} characters, no twins")
            return 0
        if a.cmd == "people":
            with open(a.plan, encoding="utf-8") as fh:
                plan = json.load(fh)
            plan = plan.get("plan", plan) if isinstance(plan, dict) and "scenes" not in plan else plan
            rep = check_people(plan, read_cast(a.cast))
            text = json.dumps(rep, indent=1)
            if a.out:
                with open(a.out, "w", encoding="utf-8") as fh:
                    fh.write(text + "\n")
            print(text)
            return 0 if rep["ok"] else 1
    except (CastError, rl.RigError, lf.FigureError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
