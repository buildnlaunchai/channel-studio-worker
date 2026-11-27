#!/usr/bin/env python3
"""Animals on four legs (hub batch 1, phase 3): a cat, a dog, any pet, as a cut-out rig.

The same path as a person (tools/character_build.py): a parts sheet made in ChatGPT with OUR prompt is
cut into parts, the joints are measured from each part's shape, and a caparison.rig/1 rig is built —
but with an animal's body: a body in side view and in three-quarter view, a head in front and side
view (no face parts, no ears), four legs (front and back, upper and lower, round joints), a tail in
three segments and separate ears, plus the same eyes, brows, nine lip-sync mouths and expression
mouths as a person. No hands: an animal never points or waves.

    python3 tools/quadruped.py prompt [--name Pepper] [--look "…"] [--style "…"]
    python3 tools/quadruped.py body "<name, role and look words>"      # biped or quadruped, from the cast card
    python3 tools/quadruped.py upload <sheet.png> --key pepper --name Pepper --out <dir>   # = character_build.py upload --body quadruped

Views: "side" (walks, trots, sits, lies down; faces the side) and "three-quarter" (the body turned
toward us and the head facing the camera: `face front` turns an animal's head to us). Actions: idle,
walk, trot (the run role), sit, lie down, jump (a hop), stretch, tail swish, ear twitch, head turn;
blinks, expressions and lip sync like a person. The poses are solved with rig_library's forward
kinematics (the same as rig-core's), so the paws (and a lying body) end on the floor; a pose's
`drop` lowers the body while it holds.
"""
import argparse
import json
import math
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import autorig  # noqa: E402
import parts_sheet as ps  # noqa: E402
import rig_library as rl  # noqa: E402

BODY = "quadruped"
EYES = ("eye-open", "eye-half", "eye-closed", "eye-wide", "eye-happy", "eye-sad", "eye-angry")
BROWS = ("brow-neutral", "brow-raised", "brow-angry", "brow-worried", "brow-happy", "brow-surprised")
LAYOUT = (
    ("body", ("body-side", "body-3q")),
    ("heads", ("head-front", "head-side")),
    ("faces", ("face-front", "face-side")),
    ("legs", ("front-upper", "front-lower", "back-upper", "back-lower")),
    ("tail", ("tail-1", "tail-2", "tail-3", "ear-front", "ear-side")),
    ("eyes", EYES),
    ("brows", BROWS),
    ("mouths", tuple(f"mouth-{m}" for m in ps.MOUTHS)),
    ("expressions", tuple(f"mouth-{m}" for m in ps.EXPRESSION_MOUTHS)),
)
PARTS = tuple(p for _r, ps_ in LAYOUT for p in ps_)
ROW_WORDS = {
    "body": "row 1 (body): the body in side view and in three-quarter view, no head, legs or tail",
    "heads": "row 2 (heads): the head facing the camera and in side view, no face, no ears",
    "faces": "row 3 (face reference): the two heads again with their face",
    "legs": "row 4 (legs): front leg upper and lower, back leg upper and lower",
    "tail": "row 5 (tail and ears): three tail pieces from the base to the tip, an ear from the front, an ear from the side",
    "eyes": "row 6 (eyes): open, half closed, closed, wide, happy, sad, angry",
    "brows": "row 7 (brows): neutral, raised, angry, worried, happy, surprised",
    "mouths": "row 8 (mouths): the nine lip-sync mouths",
    "expressions": "row 9 (expression mouths): big smile, grin, frown, shout, sad",
}

PROMPT = """Create a CHARACTER PARTS SHEET for a 2D cut-out animation rig of an ANIMAL on four legs.

Character: {who}
Look: {look}
Art style: {style}

Canvas: portrait (1024 x 1536). Plain pure white background. No text, no labels, no numbers, no letters, no grid, no borders, no shadows on the background.

Draw every part SEPARATELY, all at the SAME SCALE as the whole animal, in one consistent style: the same outline weight and the same colors everywhere (a black animal stays black, with a slightly lighter edge so its shape reads on black).
SPACING (important, the sheet is cut apart by a program): leave a clear gap of plain white, at least 30 pixels wide, between every two parts and between the rows. No part may touch or overlap another part, not even with a whisker, a claw, a hair or an outline. Spread each row evenly across the whole width of the canvas, and keep every row on its own line.
JOINTS (important, the parts turn around them): every leg end that meets another part is drawn ROUND, a full half-circle the width of the leg, so two parts overlap smoothly when the joint bends: both ends of each upper leg, the top of each lower leg, the base of each tail piece and the join between tail pieces, and the base of each ear. No flat or square cut ends.
Nine rows, each read left to right:

Row 1, BODY (2 parts), with NO head, NO legs, NO tail and NO ears (only the torso with its chest and rump, the neck a short round stub at the front): 1) the body in SIDE VIEW facing RIGHT (the chest at the right, the rump at the left); 2) the body in THREE-QUARTER VIEW, turned toward us, the chest at the right.
Row 2, HEADS (2 parts), with NO eyes, NO eyebrows, NO mouth and NO ears (keep the nose, the muzzle, the cheeks and the whiskers): 1) the head facing the camera; 2) the head in SIDE VIEW facing RIGHT.
Row 3, FACE REFERENCE (2 parts): the two heads from row 2 again, the same size, now WITH their neutral face (eyes, eyebrows, closed mouth), still without ears.
Row 4, LEGS (4 parts), each hanging STRAIGHT DOWN, the paw at the bottom pointing RIGHT: 1) a front leg's upper part, shoulder to elbow, both ends round; 2) a front leg's lower part with its paw, the top end round; 3) a back leg's upper part (the thigh), hip to hock, both ends round; 4) a back leg's lower part with its paw, the top end round.
Row 5, TAIL AND EARS (5 parts): 1) the tail's BASE piece, standing straight UP, its bottom end round; 2) the tail's MIDDLE piece, straight up, both ends round; 3) the tail's TIP piece, straight up, its bottom end round; 4) ONE ear seen from the front, standing up, its base at the bottom; 5) ONE ear seen from the side, standing up, its base at the bottom.
Row 6, EYES (7 parts), ONE eye each, all the same size, the animal's own eye shape and color: 1) open; 2) half closed; 3) closed (a curved line); 4) wide open; 5) happy, squinting (an upward arc, like ^); 6) sad, the upper lid drooping toward the outer corner; 7) angry, the upper lid pulled down toward the nose.
Row 7, EYEBROWS (6 parts), ONE brow each (a soft tuft of fur above the eye): 1) neutral; 2) raised; 3) angry, slanting down toward the nose; 4) worried, slanting up toward the nose; 5) happy, a soft high arch; 6) surprised, a high round arch.
Row 8, MOUTHS (9 parts) for lip sync, all the same size, the animal's own muzzle mouth, in this order: A) closed, pressed together (M, B, P); B) slightly open, teeth together (S, T, EE); C) open (EH); D) wide open (AA); E) rounded open (OH); F) puckered, a small O (OO, W); G) upper teeth on the lower lip (F, V); H) open with the tongue up (L); X) relaxed closed mouth at rest.
Row 9, EXPRESSION MOUTHS (5 parts), the same scale as row 8: 1) a big open smile; 2) a wide grin, teeth together; 3) a frown, the corners down; 4) a shout (a yowl or a bark), wide open; 5) a small sad mouth.

Nothing may be cut off by the edge of the canvas."""

ANIMAL_WORDS = ("cat", "kitten", "kitty", "dog", "puppy", "pup", "hound", "animal", "pet", "fox", "wolf", "horse", "pony",
                "cow", "pig", "sheep", "lamb", "goat", "bear", "lion", "tiger", "leopard", "cheetah", "panther", "deer",
                "rabbit", "bunny", "hamster", "mouse", "rat", "raccoon", "squirrel", "ferret", "otter", "donkey", "mule",
                "camel", "elephant", "rhino", "hippo", "zebra", "giraffe", "dragon", "lizard", "dinosaur", "creature", "beast",
                "four legs", "four-legged", "quadruped", "paws", "tabby", "terrier", "retriever", "labrador", "poodle",
                "beagle", "bulldog", "collie", "husky", "corgi", "spaniel", "dachshund", "persian", "siamese")
PERSON_WORDS = ("man", "woman", "boy", "girl", "person", "agent", "officer", "clerk", "guard", "driver", "rider", "owner",
                "mother", "father", "kid", "child", "teen", "doctor", "nurse", "chef", "cook", "teacher", "worker")


def body_type(text):
    """A cast card's words (name, role, look) -> "quadruped" or "biped". A person's word wins over an animal's
    in the same card only when no animal word is in the role ("cat owner" is a person; "black cat" an animal)."""
    t = " " + re.sub(r"[^a-z0-9 -]+", " ", str(text or "").lower()) + " "
    has = lambda words: [w for w in words if re.search(rf"(?<![a-z]){re.escape(w)}s?(?![a-z])", t)]  # noqa: E731
    animals, people = has(ANIMAL_WORDS), has(PERSON_WORDS)
    if not animals:
        return "biped"
    if people and re.search(r"(?<![a-z])(" + "|".join(map(re.escape, animals)) + r")s?\s+(" + "|".join(map(re.escape, people)) + r")", t):
        return "biped"              # "cat owner", "dog walker"-like: a person with an animal word before them
    return BODY


def prompt(name=None, look=None, style=None):
    return PROMPT.format(who=(name or "the animal").strip(), look=(look or "as described by the channel's cast card").strip(),
                         style=(style or "flat 2D cartoon with clean outlines, matching the channel's style images").strip())


# ---------------------------------------------------------------- joints from the parts' shapes

def _profile(m):
    """Per column: (top row, bottom row) of the silhouette, or (nan, nan)."""
    any_ = m.any(axis=0)
    top = np.where(any_, np.argmax(m, axis=0), np.nan).astype(float)
    bot = np.where(any_, m.shape[0] - 1 - np.argmax(m[::-1], axis=0), np.nan).astype(float)
    return top, bot


def _at(m, fx, fy):
    """The point at fx across the silhouette's width, fy of the way from its top to its bottom in that column."""
    y0, y1, x0, x1 = autorig._rows(m)
    x = x0 + fx * (x1 - x0)
    top, bot = _profile(m)
    cols = np.where(~np.isnan(top))[0]
    c = int(cols[np.argmin(np.abs(cols - x))])
    return [float(c), float(top[c] + fy * (bot[c] - top[c]))]


def body_side_joints(m):
    """A body in side view facing right: the neck (front, high), the shoulder and hip (where the legs go, low),
    the tail (back, high), the far legs a little further in."""
    y0, y1, x0, x1 = autorig._rows(m)
    w, h = x1 - x0, y1 - y0
    j = {"neck": _at(m, 0.86, 0.32), "shoulder": _at(m, 0.74, 0.72), "hip": _at(m, 0.24, 0.66), "tail": _at(m, 0.05, 0.3)}
    j["shoulder_far"] = [j["shoulder"][0] + 0.05 * w, j["shoulder"][1] - 0.04 * h]
    j["hip_far"] = [j["hip"][0] + 0.06 * w, j["hip"][1] - 0.04 * h]
    return j


def body_3q_joints(m):
    """A body in three-quarter view (turned toward us, the chest at the right): the near legs at the front of
    the chest and the rump, the far ones behind them."""
    y0, y1, x0, x1 = autorig._rows(m)
    w, h = x1 - x0, y1 - y0
    return {"neck": _at(m, 0.78, 0.26), "shoulder": _at(m, 0.74, 0.78), "shoulder_far": _at(m, 0.86, 0.7),
            "hip": _at(m, 0.2, 0.72), "hip_far": [_at(m, 0.2, 0.72)[0] + 0.1 * w, _at(m, 0.2, 0.72)[1] - 0.05 * h],
            "tail": _at(m, 0.06, 0.3)}


def head_joints(m, view):
    """The neck (where the head sits on the body) and the ears' bases."""
    y0, y1, x0, x1 = autorig._rows(m)
    w, h = x1 - x0, y1 - y0
    if view == "front":
        return {"neck": [x0 + 0.5 * w, y1 - 0.16 * h], "ear_r": _at(m, 0.24, 0.08), "ear_l": _at(m, 0.76, 0.08)}
    return {"neck": [x0 + 0.34 * w, y1 - 0.2 * h], "ear_near": _at(m, 0.38, 0.07), "ear_far": _at(m, 0.56, 0.05)}


def leg_joints(m, paw=False):
    """A leg piece hanging down: its round top, and its bottom (the next joint), or a paw's two contacts."""
    j = autorig.limb_joints(m)
    if not paw:
        return j
    y0, y1, _x0, _x1 = autorig._rows(m)
    s = autorig.shin_joints(m)
    return {"top": j["top"], "heel": s["heel"], "toe": s["toe"]}


def tail_joints(m):
    """A tail piece standing up: its base (bottom, round) and its end (top)."""
    j = autorig.limb_joints(m)
    return {"base": j["bottom"], "end": j["top"]}


def ear_joints(m):
    y0, y1, x0, x1 = autorig._rows(m)
    return {"base": [autorig._cx(m, y1 - 0.15 * (y1 - y0), y1), y1 - 0.12 * (y1 - y0)]}


def measure(pieces):
    """{part: rgba} -> {part: {"size": [w, h], "joints": {…}}} for every part a quadruped rig needs."""
    out = {}
    for p, rgba in pieces.items():
        a = np.asarray(rgba)
        m = autorig._mask(a)
        size = [int(a.shape[1]), int(a.shape[0])]
        if p == "body-side":
            j = body_side_joints(m)
        elif p == "body-3q":
            j = body_3q_joints(m)
        elif p in ("head-front", "head-side"):
            j = head_joints(m, "front" if p == "head-front" else "side")
        elif p in ("front-upper", "back-upper"):
            j = leg_joints(m)
        elif p in ("front-lower", "back-lower"):
            j = leg_joints(m, paw=True)
        elif p.startswith("tail-"):
            j = tail_joints(m)
        elif p.startswith("ear-"):
            j = ear_joints(m)
        else:
            j = {}
        out[p] = {"size": size, "joints": {k: [round(float(v[0]), 1), round(float(v[1]), 1)] for k, v in j.items()}}
    return out


def body_bottom(m, n=12):
    """Points along a body's underside (piece px), so a lying pose can rest it on the floor."""
    y0, y1, x0, x1 = autorig._rows(m)
    _top, bot = _profile(m)
    xs = np.linspace(x0 + 0.1 * (x1 - x0), x1 - 0.1 * (x1 - x0), n)
    return [[round(float(x), 1), round(float(bot[int(round(x))]), 1)] for x in xs if not np.isnan(bot[int(round(x))])]


# ---------------------------------------------------------------- the rig

_r = autorig._r
LEGS = (("fn", "front", "shoulder"), ("ff", "front", "shoulder_far"), ("bn", "back", "hip"), ("bf", "back", "hip_far"))
# walk: a lateral sequence (back right, front right, back left, front left, a quarter apart); trot: diagonal pairs
WALK = {"fu": [[0, -24], [0.2, -8], [0.45, 14], [0.6, 20], [0.72, 6], [0.86, -18]],
        "fl": [[0, 2], [0.4, 0], [0.6, 18], [0.7, 46], [0.8, 34], [0.92, 6]],
        "bu": [[0, -20], [0.25, -4], [0.5, 14], [0.62, 18], [0.75, 0], [0.88, -16]],
        "bl": [[0, 4], [0.45, 2], [0.6, -16], [0.72, -40], [0.84, -24], [0.94, 0]],
        "tail": [[0, -4], [0.25, 4], [0.5, -4], [0.75, 4]], "head": [[0, -1.5], [0.25, 1.5], [0.5, -1.5], [0.75, 1.5]]}
RUN = {"fu": [[0, -34], [0.2, -10], [0.42, 22], [0.55, 30], [0.7, 8], [0.85, -26]],
       "fl": [[0, 4], [0.4, 2], [0.55, 30], [0.68, 70], [0.8, 48], [0.92, 10]],
       "bu": [[0, -30], [0.22, -6], [0.45, 22], [0.58, 28], [0.72, 2], [0.86, -24]],
       "bl": [[0, 6], [0.4, 4], [0.55, -26], [0.68, -60], [0.8, -36], [0.92, 0]],
       "tail": [[0, -10], [0.5, 10]], "head": [[0, -3], [0.5, 3]], "lean": [[0, -2], [0.5, 2]]}
WALK_BONES = {"upper_bn": ["bu", 0], "lower_bn": ["bl", 0], "upper_fn": ["fu", 0.25], "lower_fn": ["fl", 0.25],
              "upper_bf": ["bu", 0.5], "lower_bf": ["bl", 0.5], "upper_ff": ["fu", 0.75], "lower_ff": ["fl", 0.75],
              "tail_1": ["tail", 0], "head": ["head", 0]}
RUN_BONES = {"upper_fn": ["fu", 0], "lower_fn": ["fl", 0], "upper_bf": ["bu", 0], "lower_bf": ["bl", 0],
             "upper_ff": ["fu", 0.5], "lower_ff": ["fl", 0.5], "upper_bn": ["bu", 0.5], "lower_bn": ["bl", 0.5],
             "tail_1": ["tail", 0], "head": ["head", 0], "torso": ["lean", 0]}
ACTIONS = {
    "idle": {"label": "Idle"}, "walk": {"label": "Walk", "gait": "walk"}, "trot": {"label": "Trot", "gait": "run"},
    "sit": {"label": "Sit", "pose": "sit"}, "lie_down": {"label": "Lie down", "pose": "lie_down"},
    "jump": {"label": "Jump", "pose": "jump", "hop": True}, "stretch": {"label": "Stretch", "pose": "stretch"},
    "tail_swish": {"label": "Tail swish", "pose": "tail_swish", "loop": True},
    "ear_twitch": {"label": "Ear twitch", "pose": "ear_twitch", "loop": True},
    "head_turn": {"label": "Head turn", "pose": "head_turn"},
}
ROLES = {"idle": "idle", "walk": "walk", "run": "trot"}


def build_rig(parts, face, name="Animal", feature_scale=None):
    """parts: measure()'s output; face: {"front": find_face(…), "side": find_face(…)} -> a caparison.rig/1 rig.
    Poses are left empty here; solve_poses() fills them with the pieces' sizes."""
    J = {p: parts[p]["joints"] for p in parts}
    size = {p: parts[p]["size"] for p in parts}
    for p in ("body-side", "body-3q", "head-front", "head-side", "front-upper", "front-lower", "back-upper", "back-lower",
              "tail-1", "tail-2", "tail-3", "ear-front", "ear-side"):
        if p not in parts:
            raise autorig.RigBuildError(f"missing part {p}")
    fscale = {v: float((face.get(v) or {}).get("scale") or feature_scale or 1.0) for v in ("front", "side")}
    pieces = {p: {} for p in parts if not p.startswith("face-")}
    for p in ("front-lower", "back-lower"):
        pieces[p] = {"contacts": [_r(J[p]["heel"]), _r(J[p]["toe"])]}
    for p in parts:
        if p.startswith(("eye-", "brow-", "mouth-")):
            pieces[p] = {"scale": round(fscale["front"], 4)}
            st = p.split("-", 1)[1]
            lift = autorig.BROW_LIFT.get(st) if p.startswith("brow-") else autorig.EYE_SHIFT.get(st) if p.startswith("eye-") else None
            if lift:
                w, h = size[p]
                pieces[p]["pivot"] = [round(w / 2, 1), round(h / 2 - lift * h, 1)]

    def legs(body):
        bones = []
        for side, kind, joint in LEGS:
            up, lo = f"{kind}-upper", f"{kind}-lower"
            far = side.endswith("f")
            lean_u = autorig._axis(J[up]["top"], J[up]["bottom"])
            bones.append({"id": f"upper_{side}", "parent": "torso", "at": _r(J[body][joint]), "piece": up, "pivot": _r(J[up]["top"]),
                          **({"rot": round(lean_u, 2)} if abs(lean_u) > 0.5 else {}), **({"scale": [0.96, 0.96]} if far else {})})
            bones.append({"id": f"lower_{side}", "parent": f"upper_{side}", "at": _r(J[up]["bottom"]), "piece": lo, "pivot": _r(J[lo]["top"])})
        return bones

    def tail(body):
        # each piece is drawn standing up: at rest the base leans back (left) and up, the tip curls up again
        out = [{"id": "tail_1", "parent": "torso", "at": _r(J[body]["tail"]), "piece": "tail-1", "pivot": _r(J["tail-1"]["base"]), "rot": -62.0},
               {"id": "tail_2", "parent": "tail_1", "at": _r(J["tail-1"]["end"]), "piece": "tail-2", "pivot": _r(J["tail-2"]["base"]), "rot": 28.0},
               {"id": "tail_3", "parent": "tail_2", "at": _r(J["tail-2"]["end"]), "piece": "tail-3", "pivot": _r(J["tail-3"]["base"]), "rot": 26.0}]
        return out

    def face_bones(head, v):
        f = face.get(v) or {}
        eyes, brows, mouth = f["eyes"], f["brows"], f["mouth"]
        far = {} if v == "front" else {"scale": [0.82, 1]}
        bones = [{"id": "eye_r", "parent": "head", "at": _r(eyes[0]), "slot": "eye"},
                 {"id": "eye_l", "parent": "head", "at": _r(eyes[1]), "slot": "eye", **({"mirror": True} if v == "front" else far)},
                 {"id": "brow_r", "parent": "head", "at": _r(brows[0]), "slot": "brow"},
                 {"id": "brow_l", "parent": "head", "at": _r(brows[1]), "slot": "brow", **({"mirror": True} if v == "front" else far)},
                 {"id": "mouth", "parent": "head", "at": _r(mouth), "slot": "mouth", **({} if v == "front" else {"scale": [0.9, 1]})}]
        if v == "side":
            for b in bones:
                b.setdefault("scale", [1, 1])
                b["scale"] = [round(b["scale"][0] * fscale["side"] / fscale["front"], 4), round(b["scale"][1] * fscale["side"] / fscale["front"], 4)]
        return bones

    views = {}
    for v, body, head, fv in (("side", "body-side", "head-side", "side"), ("three-quarter", "body-3q", "head-front", "front")):
        bones = [{"id": "torso", "piece": body, "pivot": _r(J[body]["hip"])}]
        bones += legs(body) + tail(body)
        bones.append({"id": "head", "parent": "torso", "at": _r(J[body]["neck"]), "piece": head, "pivot": _r(J[head]["neck"])})
        if v == "side":
            hj = J[head]
            bones += [{"id": "ear_far", "parent": "head", "at": _r(hj["ear_far"]), "piece": "ear-side", "pivot": _r(J["ear-side"]["base"]),
                       "rot": 6.0, "scale": [0.92, 0.92]},
                      {"id": "ear_near", "parent": "head", "at": _r(hj["ear_near"]), "piece": "ear-side", "pivot": _r(J["ear-side"]["base"]), "rot": -4.0}]
        else:
            hj = J[head]
            bones += [{"id": "ear_r", "parent": "head", "at": _r(hj["ear_r"]), "piece": "ear-front", "pivot": _r(J["ear-front"]["base"]), "rot": -14.0},
                      {"id": "ear_l", "parent": "head", "at": _r(hj["ear_l"]), "piece": "ear-front", "pivot": _r(J["ear-front"]["base"]), "rot": 14.0,
                       "mirror": True}]
        bones += face_bones(head, fv)
        feat = ["eye_r", "eye_l", "brow_r", "brow_l", "mouth"]
        if v == "side":
            draw = ["tail_3", "tail_2", "tail_1", "lower_bf", "upper_bf", "lower_ff", "upper_ff", "ear_far", "torso",
                    "lower_bn", "upper_bn", "lower_fn", "upper_fn", "ear_near", "head"] + feat
        else:
            draw = ["tail_3", "tail_2", "tail_1", "lower_bf", "upper_bf", "lower_ff", "upper_ff", "torso",
                    "lower_bn", "upper_bn", "lower_fn", "upper_fn", "ear_r", "ear_l", "head"] + feat
        views[v] = {"label": "Side" if v == "side" else "Three-quarter", "faces": "side" if v == "side" else "camera",
                    "root": [0, 600], "bones": bones, "draw": draw}
    return {
        "schema": autorig.RIG_SCHEMA, "body": BODY,
        "about": f"{name}'s cut-out rig on four legs, built by tools/quadruped.py from its parts (hub batch 1). Units: the parts' "
                 "pixels. The side view faces right; 'n' = the near legs (in front of the body), 'f' = the far legs.",
        "pieces": pieces,
        "slots": {
            "eye": {"pattern": "eye-{state}", "states": [s for s in autorig.EYE_STATES if f"eye-{s}" in parts], "default": "open"},
            "brow": {"pattern": "brow-{state}", "states": [s for s in autorig.BROW_STATES if f"brow-{s}" in parts], "default": "neutral"},
            "mouth": {"pattern": "mouth-{state}", "states": [s for s in autorig.MOUTH_STATES if f"mouth-{s}" in parts], "default": "x"},
        },
        "views": views, "default_view": "side", "poses": {},
        "gaits": {"walk": {"view": "side", "frames": 36, "curves": WALK, "bones": dict(WALK_BONES)},
                  "run": {"view": "side", "frames": 22, "curves": RUN, "bones": dict(RUN_BONES)}},
        "idle": {"breathe": {"torso": 0.014, "period": 110},
                 "sway": {"tail_1": 3.0, "tail_2": 5.0, "tail_3": 7.0, "head": 1.0, "ear_near": 1.2, "ear_r": 1.2}},
        "face": {"expressions": autorig.expressions_for(parts), "blink": ["half", "closed", "closed", "half"], "visemes": dict(autorig.VISEMES)},
    }


# ---------------------------------------------------------------- the poses, solved on the floor

def _placed(rig, view, sizes, angles, drop=0.0):
    return rl.rig_pose(rig, view, sizes, angles=angles, offset=(0.0, drop))


def _lowest(rig, placed, under):
    """The lowest point (rig y) of the paws' contacts and the body's underside."""
    ys = []
    for b in placed.values():
        pc = rig["pieces"].get(b["piece"], {})
        for x, y in pc.get("contacts", []):
            ys.append(rl.apply_affine(b["image"], x, y)[1])
        if b["piece"] in under:
            for x, y in under[b["piece"]]:
                ys.append(rl.apply_affine(b["image"], x, y)[1])
    return max(ys)


def _paw_y(rig, placed, bone):
    b = placed[bone]
    return max(rl.apply_affine(b["image"], x, y)[1] for x, y in rig["pieces"][b["piece"]]["contacts"])


def _ground(rig, view, sizes, under):
    return _lowest(rig, _placed(rig, view, sizes, {}), {})


def _fold_to_ground(rig, view, sizes, angles, legs, ground, drop, lo=-170.0, hi=170.0, upper=0.0):
    """Bend each leg's lower joint so its paw rests where it stands at rest (`ground`: {lower bone: y}; a far
    paw stands a little higher, being further back) — a search on the lower angle, and on the upper one within
    ±`upper` degrees when the lower joint alone cannot reach (a coarse pass, then a fine one)."""
    for up, low in legs:
        base_u = angles.get(up, 0.0)

        def err(u, a):
            ang = dict(angles, **{up: float(u), low: float(a)})
            return abs(_paw_y(rig, _placed(rig, view, sizes, ang, drop), low) - ground[low])
        us = np.linspace(base_u - upper, base_u + upper, 9) if upper else [base_u]
        best = min(((u, a) for u in us for a in np.linspace(lo, hi, 69)), key=lambda ua: err(*ua))
        fu = np.linspace(best[0] - upper / 8, best[0] + upper / 8, 9) if upper else [best[0]]
        fa = np.linspace(best[1] - (hi - lo) / 68, best[1] + (hi - lo) / 68, 21)
        best = min(((u, a) for u in fu for a in fa), key=lambda ua: err(*ua))
        angles[up], angles[low] = round(float(best[0]), 1), round(float(best[1]), 1)
    return angles


def solve_poses(rig, sizes, under):
    """Fill rig["poses"] for both views: the angles and the body's drop so paws (and a lying body) touch the floor."""
    poses = {}
    for view in ("side", "three-quarter"):
        ground = _ground(rig, view, sizes, under)
        rest = _placed(rig, view, sizes, {})
        own = {low: _paw_y(rig, rest, low) for low in ("lower_fn", "lower_ff", "lower_bn", "lower_bf")}
        bones = {b["id"]: b for b in rig["views"][view]["bones"]}
        hip = rl.apply_affine(_placed(rig, view, sizes, {})["torso"]["image"], *bones["torso"]["pivot"])
        sh = _placed(rig, view, sizes, {})["upper_fn"]
        shoulder = rl.apply_affine(sh["image"], *bones["upper_fn"]["pivot"])
        reach = abs(shoulder[0] - hip[0])

        def lift_to_floor(angles, drop, legs=("lower_fn", "lower_ff", "lower_bn", "lower_bf")):
            """The body's drop so no paw goes under where it stands at rest (each paw against its own spot)."""
            pl = _placed(rig, view, sizes, angles, drop)
            return round(drop - max(0.0, max(_paw_y(rig, pl, f) - own[f] for f in legs)), 2)

        # sit: the front rises (the body turns about the hip), the front legs stand straight down on the floor,
        # the haunches fold forward and the back paws lie flat along the floor, pointing forward
        th = 30.0 if view == "side" else 24.0
        sit = {"torso": -th, "upper_fn": th, "upper_ff": th, "lower_fn": 0.0, "lower_ff": 0.0,
               "upper_bn": th - 48.0, "upper_bf": th - 44.0, "lower_bn": -42.0, "lower_bf": -42.0,
               "tail_1": 40.0, "tail_2": 20.0, "head": th * 0.6}
        pl = _placed(rig, view, sizes, sit, 0.0)
        drop = round(own["lower_fn"] - _paw_y(rig, pl, "lower_fn"), 2)          # the near front paw on its spot
        drop = lift_to_floor(sit, drop)                                          # nothing under the floor
        poses.setdefault("sit", {"label": "Sit", "views": {}})["views"][view] = {"angles": sit, "drop": round(drop, 1)}

        # lie down: the body low on the floor, the front legs straight forward along it, the back legs tucked
        lie = {"torso": 2.0, "upper_fn": -78.0, "upper_ff": -72.0, "lower_fn": -8.0, "lower_ff": -8.0,
               "upper_bn": -64.0, "upper_bf": -60.0, "lower_bn": 120.0, "lower_bf": 118.0, "tail_1": -26.0, "tail_2": -18.0,
               "tail_3": -10.0, "head": 4.0}
        ldrop = round(ground - _lowest(rig, _placed(rig, view, sizes, lie), under), 1)
        ldrop = lift_to_floor(lie, ldrop)
        poses.setdefault("lie_down", {"label": "Lie down", "views": {}})["views"][view] = {"angles": lie, "drop": round(ldrop, 1)}

        # stretch (a play bow): the chest down, the front legs reaching forward on the floor, the rump up
        st = {"torso": 16.0, "upper_fn": -70.0, "upper_ff": -66.0, "lower_fn": -10.0, "lower_ff": -10.0,
              "upper_bn": -14.0, "upper_bf": -14.0, "tail_1": -16.0, "tail_2": -10.0, "head": -18.0}
        st = _fold_to_ground(rig, view, sizes, st, (("upper_bn", "lower_bn"), ("upper_bf", "lower_bf")), own, 0.0, -60.0, 60.0)
        sdrop = round(ground - _lowest(rig, _placed(rig, view, sizes, st), under), 1)
        sdrop = lift_to_floor(st, sdrop)
        poses.setdefault("stretch", {"label": "Stretch", "views": {}})["views"][view] = {"angles": st, "drop": round(sdrop, 1)}

        # jump (in the air: a hop carries it): the legs tucked up, the tail out behind
        poses.setdefault("jump", {"label": "Jump", "views": {}})["views"][view] = {"angles": {
            "upper_fn": -38.0, "lower_fn": 58.0, "upper_ff": -30.0, "lower_ff": 52.0, "upper_bn": 34.0, "lower_bn": -60.0,
            "upper_bf": 28.0, "lower_bf": -54.0, "tail_1": 30.0, "torso": -6.0, "head": 4.0}}

        ear = ("ear_near", "ear_far") if view == "side" else ("ear_r", "ear_l")
        poses.setdefault("tail_swish", {"label": "Tail swish", "views": {}})["views"][view] = {
            "angles": {"tail_1": 8.0}, "wiggle": {"tail_1": [16, 40], "tail_2": [22, 40], "tail_3": [28, 40]}}
        poses.setdefault("ear_twitch", {"label": "Ear twitch", "views": {}})["views"][view] = {
            "angles": {ear[0]: -10.0}, "wiggle": {ear[0]: [12, 9], ear[1]: [5, 13]}}
        poses.setdefault("head_turn", {"label": "Head turn", "views": {}})["views"][view] = {
            "angles": {"head": -24.0 if view == "side" else 18.0, ear[0]: 8.0}, "wiggle": {"head": [5, 48]}}
    rig["poses"] = poses
    return rig


def library_extras():
    """What a quadruped's library.json says instead of a person's actions (character_build._library_json)."""
    return {"actions": {k: dict(v) for k, v in ACTIONS.items()}, "roles": dict(ROLES), "views": ["front"],
            "default_view": "side", "body": BODY}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prompt")
    p.add_argument("--name")
    p.add_argument("--look")
    p.add_argument("--style")
    b = sub.add_parser("body")
    b.add_argument("text")
    a = ap.parse_args(argv)
    if a.cmd == "prompt":
        print(prompt(a.name, a.look, a.style))
    else:
        print(body_type(a.text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
