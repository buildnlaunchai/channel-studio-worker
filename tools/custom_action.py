#!/usr/bin/env python3
"""Custom actions on a built character (hub batch 1, phase 4): "rides a red delivery scooter", "cooks at a stove".

A person writes the action in plain words. The Hub shows a ChatGPT prompt for the extra pose parts (in the
character's style) and the PROPS, each a separate part with the same spacing and round-joint rules as a parts
sheet. The person uploads the picture; the worker cuts it, measures the props, places them on the rig and
builds the action: the props move (wheels spin, the whole thing bounces), the action may travel across the
stage, and the character still talks, blinks, turns its head and lip-syncs. A still and the live builder show
it; Approve saves it on the character, and its props join the channel's prop library (reusable).

    python3 tools/custom_action.py plan "rides a red delivery scooter" --name Rico [--look …] [--style …] [--body biped] [--reuse scooter] > plan.json
    python3 tools/custom_action.py design <built dir> --plan plan.json --sheet props.png --out design.json   # the default design (adjust it)
    python3 tools/custom_action.py build <built dir> --plan plan.json --sheet props.png [--design design.json] [--props-dir <dir>]

plan     — the action's id and label, the kind of action (ride, cook, hold, use), the props and the pose parts the
           sheet holds (rows), and the ChatGPT prompt. Deterministic: the Hub runs the same rules (synced JSON).
design   — where each prop goes and how the body poses, as JSON you can edit: {"views": {view: {"angles", "slots",
           "props": {prop bone: {"parent", "at", "piece", "pivot", "scale", "z": "front"|"behind"|"after:<bone>"}},
           "spin", "bob", "drop"}}, "loop", "travel"}. The default is computed from the rig (the seat under the hips,
           the hands on the handlebar, the wheels on the floor); look at the still and adjust it.
build    — the action added to the built library in place (pieces, prop bones, the pose, library.json's action),
           parts.json rebuilt. -> {"action", "props": [...]}.
"""
import argparse
import json
import math
import os
import re
import shutil
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import autorig  # noqa: E402
import parts_sheet as ps  # noqa: E402
import png_io  # noqa: E402
import rig_library as rl  # noqa: E402

COLORS = ("red", "blue", "green", "yellow", "orange", "purple", "pink", "black", "white", "gray", "grey", "brown", "silver",
          "gold", "teal", "cream", "mint", "navy", "maroon")
# prop words -> (kind, [(part, words, real size as a share of the character's height, count)])
PROPS = {
    "scooter": ("ride", [("scooter-body", "the {color}scooter WITHOUT its wheels, in side view facing RIGHT: its body, the seat, the "
                                          "handlebar and the front fork{extra}", 0.85, 1),
                         ("scooter-wheel", "ONE wheel seen from the side: a round tire with its hub, a full circle", 0.21, 2)]),
    "moped": ("ride", None), "vespa": ("ride", None), "motorbike": ("ride", None), "motorcycle": ("ride", None),
    "bicycle": ("ride", [("bike-frame", "the {color}bicycle WITHOUT its wheels, in side view facing RIGHT: the frame, the seat, the "
                                        "handlebar and the pedals{extra}", 0.95, 1),
                         ("bike-wheel", "ONE bicycle wheel seen from the side: tire, rim and spokes, a full circle", 0.4, 2)]),
    "bike": ("ride", None),
    "skateboard": ("ride", [("skateboard-deck", "the {color}skateboard deck WITHOUT its wheels, in side view facing RIGHT", 0.45, 1),
                            ("skateboard-wheel", "ONE small skateboard wheel seen from the side, a full circle", 0.06, 2)]),
    "stove": ("cook", [("stove", "the {color}stove (or cooker) seen from the side facing RIGHT, its burners on top{extra}", 0.55, 1),
                       ("pan", "a frying pan seen from the side, its handle pointing LEFT, nothing in it", 0.32, 1)]),
    "oven": ("cook", None), "cooker": ("cook", None),
}
ALIASES = {"moped": "scooter", "vespa": "scooter", "motorbike": "scooter", "motorcycle": "scooter", "bike": "bicycle",
           "oven": "stove", "cooker": "stove"}
EXTRA_WORDS = {"delivery": ", with a delivery box on the back"}
POSE_PARTS = {"ride": [("hand-grip", "a hand closed around a horizontal bar (a handlebar), seen from the side, the wrist at the TOP")],
              "cook": [("hand-grip", "a hand closed around a handle, seen from the side, the wrist at the TOP")],
              "hold": [("hand-grip", "a hand closed around a handle, seen from the side, the wrist at the TOP")]}
LABEL_MAX, WORDS_MAX = 60, 300

PROMPT = """Create a PROPS AND POSE PARTS SHEET for a 2D cut-out animation rig: {who} {what}.

Character: {who}
Look: {look}
Art style: {style}. Match the attached character parts sheet exactly: the same outline weight, the same colors, the same flat shading and the SAME SCALE (a prop is drawn at its real size next to the character).

Canvas: landscape (1536 x 1024). Plain pure white background. No text, no labels, no numbers, no letters, no grid, no borders, no shadows on the background.

Draw every part SEPARATELY. SPACING (important, the sheet is cut apart by a program): leave a clear gap of plain white, at least 30 pixels wide, between every two parts and between the rows. No part may touch or overlap another part. Spread each row evenly across the whole width, and keep every row on its own line.
JOINTS (important): every part that turns (a hand, a wheel, a pan's handle end) is drawn ROUND where it joins; a wheel is a full circle; no flat or square cut ends. Draw each prop WITHOUT the character and without its moving parts (the wheels are separate parts).
{rows}

Nothing may be cut off by the edge of the canvas."""


class ActionError(ValueError):
    pass


def slug(s, n=32):
    v = re.sub(r"[^a-z0-9]+", "_", str(s or "").lower()).strip("_")[:n].strip("_")
    return v if v and v[0].isalpha() else ("a_" + v if v else "action")


def plan(words, name=None, look=None, style=None, body="biped", reuse=()):
    """The plain words -> {id, label, kind, props, pose_parts, rows, prompt}."""
    w = re.sub(r"\s+", " ", str(words or "")).strip()
    if not 3 <= len(w) <= WORDS_MAX:
        raise ActionError(f"Say the action in 3 to {WORDS_MAX} characters, e.g. \"rides a red delivery scooter\".")
    low = w.lower()
    color = next((c for c in COLORS if re.search(rf"\b{c}\b", low)), "")
    extra = "".join(t for k, t in EXTRA_WORDS.items() if re.search(rf"\b{k}\b", low))
    found = None
    for word in PROPS:
        if re.search(rf"\b{word}s?\b", low):
            found = ALIASES.get(word, word)
            break
    props, kind = [], "use"
    if found:
        kind, specs = PROPS[found]
        for part, txt, size, count in specs:
            props.append({"part": part, "words": txt.format(color=f"{color} " if color else "", extra=extra), "size": size, "count": count,
                          "reused": part.split("-")[0] in reuse or part in reuse})
    else:
        noun = re.sub(r"^(?:\w+s\s+)?(?:(?:in|on|at|into|onto|with|by)\s+)?(?:(?:a|an|the|his|her|their|its)\s+)?", "",
                      low.split(" with ")[-1]).strip() or "the prop"
        props.append({"part": "prop-" + slug(noun.split()[-1] if noun.split() else "thing", 20).replace("_", "-"),
                      "words": f"the {noun} on its own, as it looks when the character {w}", "size": 0.35, "count": 1, "reused": False})
        kind = "hold"
    pose_parts = [] if body == "quadruped" else [{"part": p, "words": t} for p, t in POSE_PARTS.get(kind, [])]
    rows = []
    if pose_parts:
        rows.append({"row": "pose", "words": "row 1 (pose parts): " + "; ".join(p["words"] for p in pose_parts), "parts": [p["part"] for p in pose_parts]})
    drawn = [p for p in props if not p["reused"]]
    if drawn:
        rows.append({"row": "props", "words": f"row {len(rows) + 1} (props): " + "; ".join(p["words"] for p in drawn), "parts": [p["part"] for p in drawn]})
    lines = []
    for i, r in enumerate(rows, 1):
        title = "POSE PARTS" if r["row"] == "pose" else "PROPS"
        items = pose_parts if r["row"] == "pose" else drawn
        lines.append(f"Row {i}, {title} ({len(items)} part{'s' if len(items) != 1 else ''}): " +
                     "; ".join(f"{k}) {it['words']}" for k, it in enumerate(items, 1)) + ".")
    reused_words = ", ".join(p["part"] for p in props if p["reused"])
    if reused_words:
        lines.append(f"(Do not draw: {reused_words} — the channel already has it.)")
    label = (w[0].upper() + w[1:])[:LABEL_MAX]
    who = (name or "the character").strip()
    first = (re.findall(r"[a-z]+", re.sub(r"^(?:is|he|she|it|they|are)\s+", "", low)) or ["use"])[0]
    if first.endswith("ing"):
        verb = first[:-3]
    elif first.endswith("ies"):
        verb = first[:-3] + "y"
    elif first.endswith(("ches", "shes", "sses", "xes", "zes")):
        verb = first[:-2]
    elif first.endswith("s") and not first.endswith("ss"):
        verb = first[:-1]
    else:
        verb = first
    verb = {"rid": "ride", "carri": "carry", "hav": "have", "mak": "make", "driv": "drive", "us": "use"}.get(verb, verb)
    nouns = [t for t in re.findall(r"[a-z]+", low.split(first, 1)[-1])
             if t not in ("a", "an", "the", "his", "her", "their", "its", "at", "on", "with", "in", "to") and t not in COLORS]
    aid = slug(f"{verb}_{found}") if found else slug(f"{verb}_{'_'.join(nouns[-2:])}")
    out = {"schema": "caparison.custom_action/1", "id": aid, "label": label, "words": w, "kind": kind,
           "body": body, "props": props, "pose_parts": pose_parts, "rows": rows,
           "prompt": PROMPT.format(who=who, what=w, look=(look or "as on the attached parts sheet").strip(),
                                   style=(style or "the channel's style").strip(), rows="\n".join(lines))}
    if not rows:
        out["prompt"] = ""          # nothing to draw: every prop comes from the channel's library
    return out


# ---------------------------------------------------------------- props: measured from their shapes

def prop_joints(part, rgba):
    """A prop's points (piece px): a wheel's center; a vehicle's seat, grip and axles; a stove's top; a pan's handle end."""
    m = autorig._mask(rgba)
    y0, y1, x0, x1 = autorig._rows(m)
    w, h = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    top = lambda fx: float(np.argmax(m[:, int(round(x0 + fx * w))]))      # noqa: E731
    if part.endswith("-wheel"):
        return {"center": [cx, cy], "radius": [max(w, h) / 2, 0.0]}
    if part.endswith(("-body", "-frame", "-deck")):
        return {"seat": [x0 + 0.38 * w, top(0.38)], "grip": [x0 + 0.86 * w, top(0.86) + 0.04 * h],
                "back_axle": [x0 + 0.2 * w, y1 - 0.12 * h], "front_axle": [x0 + 0.86 * w, y1 - 0.1 * h],
                "foot": [x0 + 0.55 * w, y1 - 0.3 * h], "bottom": [cx, float(y1)]}
    if part == "pan":
        return {"handle": [x0 + 0.06 * w, cy], "center": [x0 + 0.62 * w, cy]}
    if part == "stove":
        return {"top": [cx, float(y0)], "bottom": [cx, float(y1)], "front": [x0 + 0.1 * w, y0 + 0.1 * h]}
    return {"handle": [x0 + 0.2 * w, cy], "center": [cx, cy], "bottom": [cx, float(y1)]}


# ---------------------------------------------------------------- the rig: load, change, save

def _load(folder):
    with open(os.path.join(folder, "build.json"), encoding="utf-8") as fh:
        build = json.load(fh)
    cid = build["character"]
    with open(os.path.join(folder, cid, "rig.json"), encoding="utf-8") as fh:
        rig = json.load(fh)
    with open(os.path.join(folder, "library.json"), encoding="utf-8") as fh:
        lib = json.load(fh)
    return build, cid, rig, lib


def _height(rig, sizes, view):
    pl = rl.rig_pose(rig, view, sizes)
    ys = []
    for bid, b in pl.items():
        if any(x.get("prop") for x in rig["views"][view]["bones"] if x["id"] == bid):
            continue
        w, h = sizes[b["piece"]]
        ys += [rl.apply_affine(b["image"], x, y)[1] for x, y in ((0, 0), (w, 0), (0, h), (w, h))]
    return max(ys) - min(ys), max(rl._lowest_contact(rig, pl, f)[0][1] for f in rl.rig_feet(rig, view))


def _world(placed, bone, pt):
    return rl.apply_affine(placed[bone]["image"], *pt)


def _inv(m):
    a, b, c, d, e, f = m
    det = a * d - b * c
    return (d / det, -b / det, -c / det, a / det, (c * f - d * e) / det, (b * e - a * f) / det)


def _local(placed, bone, sizes_bone_piece, world_pt):
    """A world point in a bone's piece px (to set a child's `at`)."""
    return rl.apply_affine(_inv(placed[bone]["image"]), *world_pt)


def default_design(rig, sizes, plan_, prop_sizes, prop_pts):
    """The default design: the props scaled to the character, placed by kind, the body posed, the wheels on the floor."""
    body = plan_.get("body", "biped")
    views = ["three-quarter"] if body != "quadruped" else ["side"]
    if body != "quadruped" and "three-quarter" not in rig["views"]:
        views = [next(v for v in rig["views"] if rig["views"][v]["faces"] == "side")]
    root = rig["views"][views[0]]["bones"][0]["id"]
    out = {"schema": "caparison.custom_action_design/1", "loop": True, "travel": plan_["kind"] == "ride", "views": {}}
    for view in views:
        H, ground = _height(rig, sizes, view)
        bones = {b["id"]: b for b in rig["views"][view]["bones"]}
        d = {"angles": {}, "slots": {}, "props": {}, "spin": {}, "show": []}
        scale = {}
        for p in plan_["props"]:
            pw, ph = prop_sizes[p["part"]]
            long = max(pw, ph)
            scale[p["part"]] = round(p["size"] * H / max(1.0, long), 4)
        kind = plan_["kind"]
        hand = "grip" if "hand-grip" in prop_sizes else None
        if kind == "ride" and body != "quadruped":
            # seated: the thighs forward, the shins down to the footboard, both hands forward on the handlebar
            d["angles"].update({"thigh_r": -78.0, "thigh_l": -74.0, "shin_r": 70.0, "shin_l": 66.0, "torso": 4.0})
            if hand:
                d["slots"].update({"hand_r": hand, "hand_l": hand})
        elif kind == "cook" and body != "quadruped":
            d["angles"].update({"upper_arm_r": -36.0, "forearm_r": -64.0, "upper_arm_l": -24.0, "forearm_l": -40.0})
            if hand:
                d["slots"].update({"hand_r": hand})
            d["wiggle"] = {"forearm_r": [7, 22]}
        elif body != "quadruped":
            d["angles"].update({"upper_arm_r": -30.0, "forearm_r": -50.0})
            if hand:
                d["slots"].update({"hand_r": hand})
        posed = rl.rig_pose(rig, view, sizes, angles=d["angles"], states=d["slots"])
        hip = _world(posed, root, bones[root]["pivot"])
        for p in plan_["props"]:
            part, k = p["part"], scale[p["part"]]
            pts = prop_pts[part]
            if part.endswith(("-body", "-frame", "-deck")):
                # the seat goes under the hips (a deck under the feet)
                want = hip if not part.endswith("-deck") else (hip[0], ground)
                anchor = pts["seat"] if not part.endswith("-deck") else pts["bottom"]
                bid = slug(part)
                # drawn between the far leg (behind it) and the near leg (in front of it)
                far = next((b for b in ("thigh_l", "upper_bf") if b in bones), None)
                d["props"][bid] = {"parent": root, "piece": part, "pivot": [round(anchor[0], 1), round(anchor[1], 1)], "scale": k,
                                   "at": [round(v, 1) for v in _local(posed, root, None, (want[0], want[1] + 0.02 * H))],
                                   "z": f"after:{far}" if far else "behind"}
                d["show"].append(bid)
                wheel = next((q["part"] for q in plan_["props"] if q["part"].endswith("-wheel")), None)
                if wheel:
                    for axle in ("back_axle", "front_axle"):
                        wid = slug(f"{wheel}_{axle.split('_')[0]}")
                        c = prop_pts[wheel]["center"]
                        d["props"][wid] = {"parent": bid, "piece": wheel, "pivot": [round(c[0], 1), round(c[1], 1)],
                                           "scale": round(scale[wheel] / k, 4), "at": [round(v, 1) for v in pts[axle]],
                                           "z": f"behind:{bid}" if axle == "back_axle" else f"after:{bid}"}
                        d["show"].append(wid)
                        d["spin"][wid] = 14.0
                    d["bob"] = [round(0.006 * H, 2), 9]
            elif part == "stove":
                at = (hip[0] + 0.42 * H, ground)
                d["props"]["stove"] = {"parent": root, "piece": part, "pivot": [round(v, 1) for v in pts["bottom"]], "scale": k,
                                       "at": [round(v, 1) for v in _local(posed, root, None, at)], "z": "after:pelvis" if "pelvis" in bones else "front"}
                d["show"].append("stove")
            elif part.endswith("-wheel"):
                continue
            else:
                arm = "forearm_r" if "forearm_r" in bones else root
                wrist = bones.get("hand_r", {}).get("at") if arm == "forearm_r" else None
                bid = slug(part)
                d["props"][bid] = {"parent": arm, "piece": part, "pivot": [round(v, 1) for v in pts.get("handle", pts["center"])],
                                   "scale": k, "at": wrist or [0, 0], "z": "front"}
                d["show"].append(bid)
        if kind == "ride" and body != "quadruped":
            _reach_grip(rig, view, sizes, prop_sizes, prop_pts, d, bones, H)
        # the wheels (or the feet) on the floor
        trial = apply_design(json.loads(json.dumps(rig)), {view: d}, sizes_with(sizes, prop_sizes), dry=True)
        pl = rl.rig_pose(trial, view, sizes_with(sizes, prop_sizes), angles=d["angles"], states=d["slots"])
        low = []
        for bid in d["show"]:
            if bid.endswith(("back", "front")) and bid in pl:
                part = d["props"][bid]["piece"]
                c, r = prop_pts[part]["center"], prop_pts[part]["radius"][0]
                low.append(_world(pl, bid, (c[0], c[1] + r))[1])
        if low:
            d["drop"] = round(ground - max(low), 1)
        else:
            feet = [rl._lowest_contact(trial, pl, f)[0][1] for f in rl.rig_feet(trial, view)]
            d["drop"] = round(ground - max(feet), 1) if kind != "ride" else 0.0
        out["views"][view] = d
    return out


def _wrist(placed, bones, side):
    return _world(placed, f"forearm_{side}", bones[f"hand_{side}"]["at"])


def _reach_grip(rig, view, sizes, prop_sizes, prop_pts, d, bones, H):
    """Both hands on the handlebar: the vehicle slides back until its grip is within the arms' reach (the rider
    leans forward a little), then each arm is solved onto the grip with the rig's own forward kinematics."""
    vb = next((b for b, pd in d["props"].items() if pd["piece"].endswith(("-body", "-frame"))), None)
    if not vb or "forearm_r" not in bones:
        return
    allsz = sizes_with(sizes, prop_sizes)
    grip_pt = prop_pts[d["props"][vb]["piece"]]["grip"]

    def placed(angles):
        trial = apply_design(json.loads(json.dumps(rig)), {view: d}, allsz, dry=True)
        return rl.rig_pose(trial, view, allsz, angles=angles, states=d["slots"])
    d["angles"]["torso"] = 16.0
    pl = placed(d["angles"])
    sh = _world(pl, "upper_arm_r", bones["upper_arm_r"]["pivot"])
    reach = math.dist(sh, _world(pl, "forearm_r", bones["forearm_r"]["pivot"])) + math.dist(_world(pl, "forearm_r", bones["forearm_r"]["pivot"]), _wrist(pl, bones, "r"))
    grip = _world(pl, vb, grip_pt)
    gap = math.dist(sh, grip) - 0.92 * reach
    if gap > 0:                        # slide the vehicle back along its line (the rider sits further forward on it),
        dx = gap * (grip[0] - sh[0]) / max(1e-6, math.dist(sh, grip))      # never past the seat's front edge
        pw = prop_sizes[d["props"][vb]["piece"]][0] * float(d["props"][vb].get("scale") or 1)
        dx = min(dx, 0.16 * pw)
        d["props"][vb]["at"] = [round(d["props"][vb]["at"][0] - dx, 1), d["props"][vb]["at"][1]]
        pl = placed(d["angles"])
        grip = _world(pl, vb, grip_pt)
    for side in ("r", "l"):
        best, err = (d["angles"].get(f"upper_arm_{side}", 0.0), d["angles"].get(f"forearm_{side}", 0.0)), 1e18
        for u in np.linspace(-150, 30, 46):
            for f in np.linspace(-150, 20, 35):
                ang = dict(d["angles"], **{f"upper_arm_{side}": float(u), f"forearm_{side}": float(f)})
                e = math.dist(_wrist(rl.rig_pose(rig, view, sizes, angles=ang, states=d["slots"]), bones, side), grip)
                if e < err:
                    best, err = (float(u), float(f)), e
        d["angles"][f"upper_arm_{side}"], d["angles"][f"forearm_{side}"] = round(best[0], 1), round(best[1], 1)
        d.setdefault("reach_error", {})[side] = round(err, 1)


def sizes_with(sizes, prop_sizes):
    return {**sizes, **{k: tuple(v) for k, v in prop_sizes.items()}}


def apply_design(rig, design_views, sizes, dry=False):
    """The design's prop bones added to each view (hidden unless the action shows them); -> the rig."""
    for view, d in design_views.items():
        v = rig["views"][view]
        have = {b["id"] for b in v["bones"]}
        for bid, pd in d.get("props", {}).items():
            if bid in have:
                continue
            bone = {"id": bid, "parent": pd["parent"], "at": pd["at"], "piece": pd["piece"], "pivot": pd["pivot"], "prop": True}
            if pd.get("rot"):
                bone["rot"] = pd["rot"]
            v["bones"].append(bone)
            have.add(bid)
            rig["pieces"].setdefault(pd["piece"], {})
            if pd.get("scale") and pd.get("parent") in {b["id"] for b in v["bones"] if not b.get("prop")}:
                rig["pieces"][pd["piece"]]["scale"] = pd["scale"]
            elif pd.get("scale"):
                rig["pieces"][pd["piece"]].setdefault("scale", pd["scale"])
            z = pd.get("z", "front")
            draw = v["draw"]
            if z == "front":
                draw.append(bid)
            elif z == "behind":
                draw.insert(0, bid)
            elif z.startswith("after:") and z[6:] in draw:
                draw.insert(draw.index(z[6:]) + 1, bid)
            elif z.startswith("behind:") and z[7:] in draw:
                draw.insert(draw.index(z[7:]), bid)
            else:
                draw.append(bid)
    return rig


def hand_like_fist(rgba, pdir):
    """A new hand state from a props sheet (a hand around a grip) at the size of the character's own built fist
    (same drawn area): ChatGPT draws a props sheet's hand at any size, often bigger than the head.
    -> (RGBA, the factor; 1.0 when the character has no fist piece)."""
    fist = os.path.join(pdir, "hand-fist.png")
    if not os.path.isfile(fist):
        return rgba, 1.0
    a_fist = float(autorig._mask(png_io.read_rgba(fist)).sum())
    a_new = float(autorig._mask(rgba).sum())
    if a_fist <= 0 or a_new <= 0:
        return rgba, 1.0
    k = round(math.sqrt(a_fist / a_new), 4)
    if abs(k - 1.0) < 0.03:
        return rgba, 1.0
    return autorig.resize_rgba(rgba, k), k


def build(folder, plan_, sheet=None, design=None, props_dir=None, log=print):
    """Add the action to the built library in `folder` (in place). -> {"action", "props", "design"}."""
    build_, cid, rig, lib = _load(folder)
    cdir = os.path.join(folder, cid)
    pdir = os.path.join(cdir, "pieces")
    if plan_.get("id") in (lib.get("actions") or {}):
        raise ActionError(f"{build_['name']} already has an action called {plan_['id']}.")
    pieces = {}
    layout = tuple((r["row"], tuple(r["parts"])) for r in plan_["rows"])
    if layout:
        if not sheet:
            raise ActionError("Upload the props sheet first.")
        try:
            cut, report = ps.cut_sheet(ps.read_sheet(sheet), layout, {r["row"]: r["words"] for r in plan_["rows"]})
        except (ps.SheetError, png_io.ImageError) as e:
            raise ActionError(str(e))
        pieces.update(cut)
    for p in plan_["props"]:                               # props from the channel's library: their own pictures
        if p.get("reused"):
            src = os.path.join(props_dir or "", f"{p['part']}.png")
            if not os.path.isfile(src):
                raise ActionError(f"The prop {p['part']} from the library could not be read.")
            pieces[p["part"]] = png_io.read_rgba(src).astype(np.float64) / 255.0
    prop_sizes, prop_pts = {}, {}
    for part, rgba in pieces.items():
        out = os.path.join(pdir, f"{part}.png")
        if part.startswith("hand-"):
            if os.path.exists(out):
                continue
            rgba, k = hand_like_fist(rgba, pdir)
            if k != 1.0:
                log(f"{part}: scaled x{k} to the character's own fist (never the props sheet's size)")
        png_io.write_png(out, autorig.bleed(rgba))
        a = np.asarray(rgba)
        prop_sizes[part] = (int(a.shape[1]), int(a.shape[0]))
        prop_pts[part] = prop_joints(part, a) if not part.startswith("hand-") else autorig.hand_joints(autorig._mask(a))
    sizes = rl.piece_sizes(pdir)
    for part in [p for p in prop_sizes if p.startswith("hand-")]:          # a new hand state (grip) for the hand slot
        st = part.split("-", 1)[1]
        if st not in rig["slots"]["hand"]["states"]:
            rig["slots"]["hand"]["states"].append(st)
        rig["pieces"][part] = {"pivot": [round(v, 1) for v in prop_pts[part]["wrist"]], "aim": 90}
    design = design or default_design(rig, sizes, plan_, {k: v for k, v in prop_sizes.items() if not k.startswith("hand-")} | {
        k: v for k, v in prop_sizes.items() if k.startswith("hand-")}, prop_pts)
    rig = apply_design(rig, design["views"], sizes)
    pose = {"label": plan_["label"], "views": {}}
    for view, d in design["views"].items():
        pv = {k: d[k] for k in ("angles", "slots", "spin", "bob", "drop", "show", "wiggle") if d.get(k)}
        pose["views"][view] = pv
    rig.setdefault("poses", {})[plan_["id"]] = pose
    with open(os.path.join(cdir, "rig.json"), "w", encoding="utf-8") as fh:
        json.dump(rig, fh, indent=1)
    lib.setdefault("actions", {})[plan_["id"]] = {"label": plan_["label"], "pose": plan_["id"], "loop": bool(design.get("loop", True)),
                                                  **({"travel": True} if design.get("travel") else {})}
    with open(os.path.join(folder, "library.json"), "w", encoding="utf-8") as fh:
        json.dump(lib, fh, indent=1)
    if not os.path.exists(os.path.join(folder, "LICENSE.md")):
        with open(os.path.join(folder, "LICENSE.md"), "w", encoding="utf-8") as fh:
            fh.write(f"# {build_['name']}: license\n\nCaparison's own character (made in the Hub).\n")
    import character_build as cb
    m = cb.build_manifest(folder)
    actions = dict(build_.get("custom_actions") or {})
    actions[plan_["id"]] = {"label": plan_["label"], "words": plan_["words"], "kind": plan_["kind"], "design": design,
                            "props": [p["part"] for p in plan_["props"]]}
    cb._update_build(folder, custom_actions=actions)
    props = [{"key": p["part"], "name": p["part"].replace("-", " "), "size": list(prop_sizes.get(p["part"], (0, 0))),
              "points": {k: [round(float(x), 1) for x in v] for k, v in prop_pts.get(p["part"], {}).items()}}
             for p in plan_["props"]]
    log(f"action {plan_['id']}: {len(props)} prop part(s), views {', '.join(design['views'])}; warnings: {m.get('warnings')}")
    return {"action": {"id": plan_["id"], "label": plan_["label"]}, "props": props, "design": design}


EXAMPLES = [("rides a red delivery scooter", "Rico", "biped", ()), ("cooks at a stove", "Rico", "biped", ()),
            ("is riding his bike", None, "biped", ()), ("carries a ladder", "Mira", "biped", ()),
            ("waves a white flag", None, "biped", ()), ("rides a red delivery scooter", "Rico", "biped", ("scooter",)),
            ("sits in a cardboard box", "Pepper", "quadruped", ())]


def rules_json():
    """The rules and the prompt for the Hub (its Add an action panel writes the same prompt), with worked examples
    the Hub's test checks its own port against."""
    return {"schema": "caparison.custom_actions/1", "generated_by": "tools/custom_action.py json (do not edit; edit tools/custom_action.py)",
            "colors": list(COLORS), "props": {k: {"kind": v[0], "parts": [list(x) for x in v[1]] if v[1] else None} for k, v in PROPS.items()},
            "aliases": ALIASES, "extra_words": EXTRA_WORDS, "pose_parts": {k: [list(x) for x in v] for k, v in POSE_PARTS.items()},
            "prompt": PROMPT, "label_max": LABEL_MAX, "words_max": WORDS_MAX,
            "examples": [{"words": w, "name": n, "body": b, "reuse": list(r), "plan": plan(w, n, body=b, reuse=r)} for w, n, b, r in EXAMPLES]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("words")
    p.add_argument("--name")
    p.add_argument("--look")
    p.add_argument("--style")
    p.add_argument("--body", default="biped", choices=("biped", "quadruped"))
    p.add_argument("--reuse", nargs="*", default=[])
    j = sub.add_parser("json")
    j.add_argument("--out", required=True)
    for name in ("design", "build"):
        s = sub.add_parser(name)
        s.add_argument("folder")
        s.add_argument("--plan", required=True)
        s.add_argument("--sheet")
        s.add_argument("--props-dir")
        if name == "design":
            s.add_argument("--out", required=True)
        else:
            s.add_argument("--design")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "json":
            with open(a.out, "w", encoding="utf-8") as fh:
                json.dump(rules_json(), fh, indent=1, ensure_ascii=False)
            return 0
        if a.cmd == "plan":
            print(json.dumps(plan(a.words, a.name, a.look, a.style, a.body, tuple(a.reuse)), indent=1))
            return 0
        with open(a.plan, encoding="utf-8") as fh:
            pl = json.load(fh)
        folder = os.path.abspath(a.folder)
        if a.cmd == "design":
            import tempfile
            base = tempfile.mkdtemp(prefix="action-design-")
            tmp = os.path.join(base, os.path.basename(folder))      # a library's folder is named after its id
            shutil.copytree(folder, tmp)
            try:
                res = build(tmp, pl, a.sheet, None, a.props_dir, log=lambda m: None)
            finally:
                shutil.rmtree(base, ignore_errors=True)
            with open(a.out, "w", encoding="utf-8") as fh:
                json.dump(res["design"], fh, indent=1)
            print(json.dumps({"design": a.out}))
            return 0
        design = None
        if a.design:
            with open(a.design, encoding="utf-8") as fh:
                design = json.load(fh)
        print(json.dumps(build(folder, pl, a.sheet, design, a.props_dir), indent=1))
        return 0
    except (ActionError, autorig.RigBuildError, rl.RigError) as e:
        print(json.dumps({"error": str(e)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
