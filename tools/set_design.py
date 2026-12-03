#!/usr/bin/env python3
"""Set design (3 Dec 2026): every set of THIS video, designed before any scene is animated. Nothing is kept for later
videos; a set is reused only inside the same video.

    python3 tools/set_design.py check $W/build/sets.json [--plan $W/plan.json]
                                       # the set list: every scene has a set, main sets rich, objects specific, layers, light
    python3 tools/set_design.py stills <dir>
                                       # the set stills (set-<key>-wide.png, -medium.png, -close.png): empty areas,
                                       # washed out or flat frames, a close framing with nothing in it

sets.json:
    {"sets": [{"key": "forge", "name": "Victor's forge", "scenes": ["S1", "S3"], "role": "main" | "minor",
               "shots": ["wide", "medium", "close"],
               "objects": [{"what": "an anvil scarred by hammer blows", "layer": "mid"}, ...],
               "light": {"key": "left", "color": "#ffb060", "sources": ["the forge fire"]},
               "palette": ["#2b2118", "#d9822b", ...]}]}

A set used in 2 or more scenes (or `role: main`) is a MAIN set: at least 15 specific objects over 3 or more layers.
A minor set (one short shot): at least 6. "Specific" = what it is, made of and like ("a brass oil lamp with a cracked
glass chimney"), never a word like "props" or "furniture". Exit 1 lists what to fix.
"""
import argparse
import json
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import png_io  # noqa: E402

LAYERS = ("sky", "far", "back", "mid", "floor", "near")
SHOTS = ("wide", "full", "medium", "close", "extreme_close", "over_shoulder", "insert", "two_shot")
LIGHT_SIDES = ("left", "right", "top", "back", "front", "below")
MAIN_MIN, MINOR_MIN, MAIN_LAYERS = 15, 6, 3
VAGUE = {"props", "prop", "stuff", "things", "items", "furniture", "decor", "decoration", "decorations", "objects",
         "details", "clutter", "misc", "background", "elements", "assets"}

# stills
GRID = 8                 # the frame in GRID x GRID cells
EMPTY_CELL = 0.012       # a cell with less edge density than this is empty
EMPTY_MAX = 0.45         # more than this share of empty cells = an empty set
CLOSE_EMPTY_MAX = 0.6    # a close framing may be calmer, never blank
BRIGHT, DARK, FLAT = 0.88, 0.05, 0.06


def _words(text):
    return [w for w in re.split(r"[^a-z0-9']+", str(text or "").lower()) if w]


def check(doc, plan=None):
    """-> {"ok", "problems", "sets"}: what to fix before animating."""
    probs, out = [], []
    sets = (doc or {}).get("sets")
    if not isinstance(sets, list) or not sets:
        return {"ok": False, "problems": ["sets.json needs a non-empty `sets` list"], "sets": []}
    seen = set()
    for i, s in enumerate(sets):
        if not isinstance(s, dict):
            probs.append(f"sets[{i}] must be an object")
            continue
        key = str(s.get("key") or "")
        who = key or f"sets[{i}]"
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", key):
            probs.append(f"{who}: key must be lower case letters, digits, - or _")
        if key in seen:
            probs.append(f"{who}: two sets with the same key")
        seen.add(key)
        scenes = [str(x) for x in (s.get("scenes") or [])]
        if not scenes:
            probs.append(f"{who}: name the scenes it is used in")
        main = s.get("role") == "main" or len(scenes) >= 2
        objs = s.get("objects") or []
        good, layers = 0, set()
        for j, o in enumerate(objs):
            what = o.get("what") if isinstance(o, dict) else o
            words = _words(what)
            if len(words) < 3 or set(words) <= VAGUE or (words and words[-1] in VAGUE and len(words) < 5):
                probs.append(f"{who}: object {j + 1} ({what!r}) is not specific: say what it is, made of and like")
                continue
            good += 1
            if isinstance(o, dict) and o.get("layer") in LAYERS:
                layers.add(o["layer"])
        need = MAIN_MIN if main else MINOR_MIN
        if good < need:
            probs.append(f"{who}: {good} specific objects; a {'main' if main else 'minor'} set needs at least {need}")
        if main and len(layers) < MAIN_LAYERS:
            probs.append(f"{who}: objects on {len(layers)} layer(s) ({', '.join(sorted(layers)) or 'none'}); a main set "
                         f"spreads them over {MAIN_LAYERS}+ of {', '.join(LAYERS)} so the camera can move through it")
        light = s.get("light") or {}
        if light.get("key") not in LIGHT_SIDES:
            probs.append(f"{who}: light.key must say where the key light comes from ({', '.join(LIGHT_SIDES)})")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(light.get("color") or "")):
            probs.append(f"{who}: light.color must be a #rrggbb colour")
        shots = s.get("shots") or []
        bad = [x for x in shots if x not in SHOTS]
        if not shots or bad:
            probs.append(f"{who}: shots must list the framings it needs ({', '.join(SHOTS)})"
                         + (f"; unknown: {', '.join(map(str, bad))}" if bad else ""))
        out.append({"key": key, "main": main, "objects": good, "layers": sorted(layers), "shots": shots})
    if plan:
        used = {sc for s in sets if isinstance(s, dict) for sc in (s.get("scenes") or [])}
        for sc in plan.get("scenes") or []:
            sid = sc.get("id")
            if sid and sid not in used and not sc.get("no_set"):
                probs.append(f"{sid}: no set names this scene (add it to a set's scenes, or `no_set: true` for a card)")
    return {"ok": not probs, "problems": probs, "sets": out}


def _lum(path):
    a = png_io.read_rgba(path)[..., :3].astype(np.float64) / 255.0
    return a @ np.array([0.2126, 0.7152, 0.0722])


def measure_still(path):
    lum = _lum(path)
    h, w = lum.shape
    gy = np.zeros_like(lum)
    gx = np.zeros_like(lum)
    gy[1:] = np.abs(np.diff(lum, axis=0))
    gx[:, 1:] = np.abs(np.diff(lum, axis=1))
    edge = ((gy > 0.04) | (gx > 0.04)).astype(np.float64)
    cells = []
    for r in range(GRID):
        for c in range(GRID):
            cell = edge[r * h // GRID:(r + 1) * h // GRID, c * w // GRID:(c + 1) * w // GRID]
            cells.append(float(cell.mean()) if cell.size else 0.0)
    empty = sum(1 for x in cells if x < EMPTY_CELL) / len(cells)
    return {"mean": round(float(lum.mean()), 4), "std": round(float(lum.std()), 4), "empty": round(empty, 3)}


def stills(folder):
    out, bad = [], 0
    files = sorted(f for f in os.listdir(folder) if re.match(r"set-.+\.(png|jpe?g)$", f))
    if not files:
        return {"ok": False, "stills": [], "problems": [f"{folder}: no set-<key>-<framing>.png stills"]}
    for f in files:
        m = measure_still(os.path.join(folder, f))
        close = bool(re.search(r"-(close|extreme_close|insert)\.", f))
        flags = []
        if m["empty"] > (CLOSE_EMPTY_MAX if close else EMPTY_MAX):
            flags.append(f"{round(m['empty'] * 100)}% of the frame is empty: add what this place really holds there")
        if m["mean"] > BRIGHT:
            flags.append("washed out")
        if m["mean"] < DARK:
            flags.append("too dark to read")
        if m["std"] < FLAT:
            flags.append("flat: no key light, no shadows, no depth")
        bad += bool(flags)
        out.append({"still": f, **m, "flags": flags})
    return {"ok": bad == 0, "stills": out, "flagged": bad}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("sets"); c.add_argument("--plan")
    s = sub.add_parser("stills"); s.add_argument("folder")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        with open(a.sets, encoding="utf-8") as fh:
            doc = json.load(fh)
        plan = None
        if a.plan:
            with open(a.plan, encoding="utf-8") as fh:
                plan = json.load(fh)
            plan = plan.get("plan", plan) if isinstance(plan, dict) and "scenes" not in plan else plan
        rep = check(doc, plan)
    else:
        rep = stills(a.folder)
    print(json.dumps(rep, indent=1))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
