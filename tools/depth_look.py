#!/usr/bin/env python3
"""Look: 2.5D Depth (contract 29): the per-channel switch and the rules of the layered-depth look.

A channel with **Look: 2.5D Depth** on (Studio › Guide, default OFF) has every scene of its samples and videos
built as a small stage of up to five planes under an eased virtual camera (pipeline/motion/src/depth.tsx):

  far 0.15 · distant 0.35 · middle 0.6 · subject 1.0 · foreground 1.4   (parallax speed, relative to the camera)

with a 2–4 % push and gentle trucks, at most ONE tilt per video (<= 10 deg), an occasional rack focus, at most one
foreground occlusion per scene, key + rim light on the cut-out characters masked to their own alpha (colors from
the scene's light sources), soft contact shadows, haze and a light blur on the far planes, film grain, a vignette
and a gentle light flicker. Off, nothing changes: no rule here applies and the render gate passes.

This file is the one source of the numbers: `json` writes pipeline/motion/src/depth-rules.generated.ts, which the
Remotion components import (a test keeps them in step).

    python3 tools/depth_look.py look $W/claim.json [--project <dir>]   # on/off from the Hub's answer (+ src/depth-look.ts)
    python3 tools/depth_look.py check $W/build/recipe.json             # every scene's `depth` block (plan or recipe)
    python3 tools/depth_look.py gate <project> --claim $W/claim.json   # before a render: on -> the project uses the stage
    python3 tools/depth_look.py json                                   # rewrite depth-rules.generated.ts
"""
import argparse
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RULES_TS = os.path.join(ROOT, "pipeline", "motion", "src", "depth-rules.generated.ts")

# back to front: (name, parallax speed, what lives there)
PLANES = (
    ("far", 0.15, "sky, distant city, horizon"),
    ("distant", 0.35, "far buildings, hills, the back wall"),
    ("middle", 0.6, "the setting: street, room, desk"),
    ("subject", 1.0, "the character or the object the line is about"),
    ("foreground", 1.4, "a lamp post, a plant, a frame edge, papers"),
)
PLANE_NAMES = tuple(p[0] for p in PLANES)
SPEED = {p[0]: p[1] for p in PLANES}

RULES = {
    "schema": "caparison.depth_rules/1",
    "planes": [{"id": n, "speed": s, "words": w} for n, s, w in PLANES],
    "camera": {
        # push: scale 1.00 -> 1 + push on the subject plane, far planes less (by their speed)
        "push_min": 0.02, "push_max": 0.04, "push_default": 0.03,
        # truck: px on the subject plane at 1920 wide (scaled with the frame)
        "truck_min": 40, "truck_max": 120, "truck_default": 80,
        "perspective": 1200,
        "tilt_max_deg": 10, "tilts_per_video": 1, "tilt_frames_min": 12,
        "rack_px_min": 2, "rack_px_max": 6, "rack_frames_min": 10, "rack_frames_max": 15,
        "racks_per_scene": 1, "rack_scene_share": 0.34,
        "occlusions_per_scene": 1,
    },
    # far planes lighter and lower in contrast (tinted toward the haze), a light blur on the far plane
    "atmosphere": {
        "far": {"haze": 0.15, "contrast": 0.8, "saturate": 0.85, "blur": 1.5},
        "distant": {"haze": 0.1, "contrast": 0.88, "saturate": 0.92, "blur": 0.6},
        "middle": {"haze": 0.04, "contrast": 0.96, "saturate": 1.0, "blur": 0},
        "subject": {"haze": 0, "contrast": 1, "saturate": 1, "blur": 0},
        "foreground": {"haze": 0, "contrast": 1, "saturate": 1, "blur": 0},
        "foreground_soft_blur": 6,
    },
    # light on the cut-out characters (strengths 0-1); rim width in px at 1080 tall
    "light": {"key": 0.8, "rim": 0.9, "rim_px": 8, "ambient": 0.6, "shadow": 0.55, "bounce": 0.45},
    # the finish: grain (overlay), vignette, a gentle light flicker (never a flash: slow noise, small)
    "finish": {"grain": 0.16, "vignette": 0.6, "flicker": 0.03, "flicker_period_s": 1.2},
}


class DepthError(ValueError):
    """A plain message for the run (which scene, what is wrong, what to do)."""


# ── the switch ───────────────────────────────────────────────────────────────

def _truthy(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "on", "yes")
    return False


def look_of(doc):
    """The Hub's answer (a sample claim, get_episode / claim_episode, or a run's episode.json) -> is Look: 2.5D Depth on?
    Read from `look.depth`, `sample.look_depth`, `channel.look_depth` or `episode.channel.look_depth`; anything else
    (missing, null, an older Hub) is OFF, so a channel that never turned it on never changes."""
    if not isinstance(doc, dict):
        return False
    look = doc.get("look")
    if isinstance(look, dict) and "depth" in look:
        return _truthy(look.get("depth"))
    for k in ("sample", "channel"):
        v = doc.get(k)
        if isinstance(v, dict) and "look_depth" in v:
            return _truthy(v.get("look_depth"))
    ep = doc.get("episode")
    if isinstance(ep, dict):
        return look_of(ep)
    return _truthy(doc.get("look_depth"))


def write_project_flag(project, on):
    """<project>/src/depth-look.ts: the switch for the Remotion project (`<DepthLook on={DEPTH_LOOK}>`)."""
    src = os.path.join(project, "src")
    os.makedirs(src, exist_ok=True)
    path = os.path.join(src, "depth-look.ts")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("// Written by tools/depth_look.py look (the channel's Look: 2.5D Depth switch). Do not edit.\n")
        fh.write(f"export const DEPTH_LOOK = {'true' if on else 'false'};\n")
    return path


# ── a scene's depth block ────────────────────────────────────────────────────

def _num(v, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise DepthError(f"{what} must be a number")
    return float(v)


def scenes_of(doc):
    """A plan (`scenes`) or a sample recipe (`shots`) -> [(id, scene)]."""
    items = doc.get("scenes") if isinstance(doc.get("scenes"), list) else doc.get("shots")
    if not isinstance(items, list):
        raise DepthError("no scenes: a plan has `scenes`, a recipe has `shots`")
    return [(str(s.get("id") or s.get("scene_id") or f"#{i + 1}"), s) for i, s in enumerate(items) if isinstance(s, dict)]


SPACE_MOVES = ("still", "dolly_in", "dolly_out", "truck_left", "truck_right", "crane_up", "crane_down", "orbit_left",
               "orbit_right", "dolly_zoom", "push_through", "tilt_down", "tilt_up")


def space_problems(sid, d):
    """A real-camera scene block (Snowy Studio, space.tsx): {"space": true, "move": {type, amount, from, to} or
    "moves": [...], "handheld": 0..1, "focus": {"z", "aperture"}, "rack": {"to": z}}. Nothing is required but a sane
    move; a foreground crossing is never asked for."""
    p, n = [], []
    moves = d.get("moves") if isinstance(d.get("moves"), list) else ([d["move"]] if isinstance(d.get("move"), dict) else [])
    for m in moves:
        if not isinstance(m, dict) or m.get("type") not in SPACE_MOVES:
            p.append(f"{sid}: depth.move.type is one of {', '.join(SPACE_MOVES)}")
            continue
        for k in ("amount", "from", "to"):
            if k in m and (isinstance(m[k], bool) or not isinstance(m[k], (int, float)) or not 0 <= m[k] <= 1):
                p.append(f"{sid}: depth.move.{k} is a number from 0 to 1")
    if len(moves) > 3:
        p.append(f"{sid}: {len(moves)} camera moves in one scene: at most 3 (one clear move reads best)")
    hh = d.get("handheld", 0)
    if isinstance(hh, bool) or not isinstance(hh, (int, float)) or not 0 <= hh <= 1:
        p.append(f"{sid}: depth.handheld is a number from 0 to 1")
    if not moves:
        n.append(f"{sid}: no camera move: a still shot is fine when the moment needs stillness")
    return p, n


def scene_problems(sid, d):
    """One scene's `depth` block -> (problems, notes). Problems block a build; notes are advice."""
    p, n = [], []
    c = RULES["camera"]
    if not isinstance(d, dict):
        return [f"{sid}: no `depth` block (Look: 2.5D Depth is on: say the scene's planes and camera)"], n
    if d.get("space") or "move" in d or "moves" in d:
        return space_problems(sid, d)
    planes = d.get("planes")
    if not isinstance(planes, list) or not planes:
        p.append(f"{sid}: depth.planes is missing (2 to 5 of {', '.join(PLANE_NAMES)})")
        planes = []
    else:
        bad = [x for x in planes if x not in PLANE_NAMES]
        if bad:
            p.append(f"{sid}: unknown plane(s) {bad} (use {', '.join(PLANE_NAMES)})")
        idx = [PLANE_NAMES.index(x) for x in planes if x in PLANE_NAMES]
        if idx != sorted(idx) or len(set(idx)) != len(idx):
            p.append(f"{sid}: depth.planes must go back to front with no repeat ({', '.join(PLANE_NAMES)})")
        if not 2 <= len(planes) <= 5:
            p.append(f"{sid}: {len(planes)} plane(s): a scene has 2 to 5 (never one flat block)")
        if "subject" not in planes:
            p.append(f"{sid}: the subject plane is missing (the character or object the line is about stays on it)")
    cam = d.get("camera") or {}
    if not isinstance(cam, dict):
        p.append(f"{sid}: depth.camera must be an object")
        cam = {}
    try:
        push = _num(cam.get("push", c["push_default"]), f"{sid}: depth.camera.push")
        if not c["push_min"] - 1e-9 <= push <= c["push_max"] + 1e-9:
            p.append(f"{sid}: push {push:g} is outside {c['push_min']:g}-{c['push_max']:g} (a slow 2-4 % push-in)")
    except DepthError as e:
        p.append(str(e))
    try:
        truck = _num(cam.get("truck", 0), f"{sid}: depth.camera.truck")
        if truck and not c["truck_min"] <= abs(truck) <= c["truck_max"]:
            p.append(f"{sid}: truck {truck:g} px: a sideways move is 0 or {c['truck_min']}-{c['truck_max']} px on the subject plane")
    except DepthError as e:
        p.append(str(e))
    tilt = d.get("tilt")
    if tilt:
        try:
            deg = _num(tilt.get("deg") if isinstance(tilt, dict) else None, f"{sid}: depth.tilt.deg")
            if abs(deg) > c["tilt_max_deg"] + 1e-9:
                p.append(f"{sid}: tilt {deg:g} deg is over {c['tilt_max_deg']} deg")
            if deg == 0:
                p.append(f"{sid}: tilt of 0 deg: leave the tilt out instead")
        except DepthError as e:
            p.append(str(e))
        if isinstance(tilt, dict) and tilt.get("axis", "y") not in ("x", "y"):
            p.append(f"{sid}: depth.tilt.axis is x or y (never a roll, spin or flip)")
    racks = d.get("rack") or []
    racks = racks if isinstance(racks, list) else [racks]
    if len(racks) > c["racks_per_scene"]:
        p.append(f"{sid}: {len(racks)} rack focuses: at most {c['racks_per_scene']} in a scene (use it rarely)")
    for r in racks:
        if not isinstance(r, dict) or r.get("to") not in PLANE_NAMES:
            p.append(f"{sid}: depth.rack.to names the plane that takes the focus ({', '.join(PLANE_NAMES)})")
        elif r.get("to") not in planes:
            p.append(f"{sid}: rack focus to {r.get('to')}, a plane the scene does not have")
    occ = d.get("occlusion") or []
    occ = occ if isinstance(occ, list) else [occ]
    if len(occ) > c["occlusions_per_scene"]:
        p.append(f"{sid}: {len(occ)} foreground crossings: one per scene is enough")
    if occ and "foreground" not in planes:
        p.append(f"{sid}: an occlusion needs the foreground plane")
    return p, n


def check(doc):
    """A whole plan / recipe -> {"ok", "problems", "notes", "scenes", "tilts", "racks"}: every scene's block, ONE tilt
    per video at most, rack focuses on about a third of the scenes at most."""
    c = RULES["camera"]
    scenes = scenes_of(doc)
    problems, notes, tilts, racks = [], [], [], 0
    for sid, s in scenes:
        p, n = scene_problems(sid, s.get("depth"))
        problems += p
        notes += n
        d = s.get("depth") if isinstance(s.get("depth"), dict) else {}
        if d.get("tilt"):
            tilts.append(sid)
        r = d.get("rack") or []
        racks += len(r) if isinstance(r, list) else 1
    if len(tilts) > c["tilts_per_video"]:
        problems.append(f"{len(tilts)} tilts ({', '.join(tilts)}): one tilt moment per video at most")
    most = max(1, math.ceil(len(scenes) * c["rack_scene_share"]))
    if racks > most:
        problems.append(f"{racks} rack focuses in {len(scenes)} scenes: at most {most} (occasional)")
    return {"ok": not problems, "problems": problems, "notes": notes, "scenes": len(scenes), "tilts": tilts, "racks": racks}


# ── the render gate ──────────────────────────────────────────────────────────

USES = ("DepthStage", "DepthPlane", "LitFigure", "DepthFinish")
SPACE_USES = ("DepthSpace",)


def project_uses(project):
    """The depth components a Remotion project's src/ uses (imports from '@motion' or the depth module)."""
    found = set()
    src = os.path.join(project, "src")
    for dp, _dn, fns in os.walk(src):
        if "node_modules" in dp:
            continue
        for fn in fns:
            if not fn.endswith((".tsx", ".ts")) or fn == "depth-look.ts":
                continue
            with open(os.path.join(dp, fn), encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            for u in USES + SPACE_USES:
                if re.search(r"<\s*" + u + r"\b", text):
                    found.add(u)
    return found


def gate(project, doc, fix_flag=False):
    """Before a render: Look: 2.5D Depth OFF -> always ok (nothing changes). ON -> the project draws its scenes on the
    depth stage, lights its characters and uses the depth finish, and its switch file says on. fix_flag: a project
    that is built on the depth stage but has no switch file gets it written here (it only mirrors the channel's
    switch), instead of failing a finished build for it."""
    on = look_of(doc)
    if not on:
        return {"ok": True, "on": False, "missing": []}
    used = project_uses(project)
    if fix_flag and used & {"DepthSpace", "DepthStage"}:
        write_project_flag(project, True)
    if "DepthSpace" in used:   # Snowy Studio: the real camera (space.tsx); people may be drawn without <LitFigure>
        missing = [u for u in ("DepthSpace", "DepthFinish") if u not in used]
    else:
        missing = [u for u in USES if u not in used]
    flag = os.path.join(project, "src", "depth-look.ts")
    problems = []
    if missing:
        problems.append("Look: 2.5D Depth is on, but the project does not use " + ", ".join(f"<{m}>" for m in missing)
                        + " (pipeline/motion depth.tsx): build every scene on <DepthStage> with <DepthPlane>s, light the"
                          " people with <LitFigure> and finish with <DepthFinish>.")
    text = ""
    if os.path.exists(flag):
        with open(flag, encoding="utf-8") as fh:
            text = fh.read()
    if "DEPTH_LOOK = true" not in text:
        problems.append("src/depth-look.ts is missing or off: run python3 tools/depth_look.py look <claim> --project <dir>.")
    return {"ok": not problems, "on": True, "missing": missing, "problems": problems}


# ── the TypeScript copy ──────────────────────────────────────────────────────

def rules_ts():
    body = json.dumps(RULES, indent=1)
    return ("// Generated by tools/depth_look.py json (do not edit; edit tools/depth_look.py).\n"
            "// Look: 2.5D Depth: plane speeds, camera limits, atmosphere, light and finish.\n"
            f"export const DEPTH_RULES = {body} as const;\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("look")
    a.add_argument("answer")
    a.add_argument("--project")
    a = sub.add_parser("check")
    a.add_argument("plan")
    a = sub.add_parser("gate")
    a.add_argument("project")
    a.add_argument("--claim", required=True)
    a = sub.add_parser("json")
    a.add_argument("--out", default=RULES_TS)
    args = ap.parse_args(argv)
    if args.cmd == "look":
        with open(args.answer, encoding="utf-8") as fh:
            on = look_of(json.load(fh))
        out = {"depth": on}
        if args.project:
            out["file"] = write_project_flag(args.project, on)
        print(json.dumps(out))
        return 0
    if args.cmd == "check":
        with open(args.plan, encoding="utf-8") as fh:
            res = check(json.load(fh))
        print(json.dumps(res, indent=1))
        return 0 if res["ok"] else 1
    if args.cmd == "gate":
        with open(args.claim, encoding="utf-8") as fh:
            res = gate(args.project, json.load(fh))
        print(json.dumps(res, indent=1))
        return 0 if res["ok"] else 4
    if args.cmd == "json":
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(rules_ts())
        print(args.out)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
