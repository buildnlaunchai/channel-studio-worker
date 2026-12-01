#!/usr/bin/env python3
"""The art direction brief (Snowy Studio): before any scene is drawn, write what a real version of its place holds.

Most empty-looking frames come from drawing straight away: a wall, a desk, a person. A real place is full of
specific things, lit from somewhere, with things near and far. The brief is that thinking, written down per scene,
for any topic (no library of sets is needed):

    $W/build/brief.json = {"schema": "snowy.art_brief/1", "scenes": [{
        "id": "S1",
        "place": "Records archive, basement, 3 a.m.",
        "details": ["steel shelving to the ceiling", "brown file boxes with hand-written labels", ...],   # 10-15
        "light": [{"source": "one bare bulb on a cord", "color": "#ffd9a0", "side": "top"},
                  {"source": "green exit sign", "color": "#3fd18a", "side": "right"}],
        "near": ["a box lid on the floor"], "mid": ["Gus with a flashlight"], "far": ["shelves into darkness"],
        "focal": "the open box under the bulb",
        "shot": "medium",             # wide | medium | close | extreme_close | insert
        "place_key": "records_archive" # a Place to reuse or to make (OpenAI Places), optional
    }]}

    python3 tools/art_brief.py check $W/build/brief.json [--recipe $W/build/recipe.json]

check — every scene has a place, 10-15 specific details (8 at least), at least one light source with a color and a
side, something near, mid and far, a focal point and a shot size; across the video more than half of the shots are
medium, close, extreme_close or insert (shot variety). Exit 1 with the problems. It checks that the thinking is
there, not how it looks: the stills review does that.
"""
import argparse
import json
import sys

SHOTS = ("wide", "medium", "close", "extreme_close", "insert")
VAGUE = {"stuff", "things", "items", "objects", "furniture", "props", "decorations", "details", "misc"}


def check(brief, recipe=None):
    problems, notes = [], []
    scenes = brief.get("scenes") if isinstance(brief, dict) else None
    if not isinstance(scenes, list) or not scenes:
        return {"ok": False, "problems": ["the brief has no scenes"], "notes": []}
    shots = []
    for i, s in enumerate(scenes):
        sid = str((s or {}).get("id") or f"#{i + 1}")
        if not isinstance(s, dict):
            problems.append(f"{sid}: not an object")
            continue
        if len(str(s.get("place") or "").strip()) < 4:
            problems.append(f"{sid}: say the place (what it is, when)")
        det = [str(d).strip() for d in (s.get("details") or []) if str(d).strip()]
        vague = [d for d in det if d.lower() in VAGUE or len(d) < 4]
        if len(det) - len(vague) < 8:
            problems.append(f"{sid}: {len(det) - len(vague)} specific details: a real place has 10-15 (name each thing: 'brass desk lamp with a green shade', not 'props')")
        lights = [L for L in (s.get("light") or []) if isinstance(L, dict) and L.get("source")]
        if not lights:
            problems.append(f"{sid}: no light source (where does the light come from, what color, from which side)")
        for L in lights:
            if not L.get("color") or L.get("side") not in ("left", "right", "top", "back", "front", "below"):
                problems.append(f"{sid}: the light '{L.get('source')}' needs a color and a side (left, right, top, back, front, below)")
        for k in ("near", "mid", "far"):
            if not (s.get(k) or []):
                problems.append(f"{sid}: nothing {k} (depth needs something near, in the middle and far)")
        if len(str(s.get("focal") or "").strip()) < 4:
            problems.append(f"{sid}: say the focal point (where the eye lands)")
        shot = s.get("shot")
        if shot not in SHOTS:
            problems.append(f"{sid}: shot is one of {', '.join(SHOTS)}")
        else:
            shots.append(shot)
    if shots:
        closer = sum(1 for x in shots if x != "wide")
        if len(shots) >= 3 and closer * 2 <= len(shots):
            notes.append(f"shot variety: {closer} of {len(shots)} shots are closer than wide; more medium shots and close-ups "
                         "(faces, hands, the object the line is about) usually tell the story better")
    if recipe:
        ids = {str(x.get("id")) for x in (recipe.get("shots") or recipe.get("scenes") or []) if isinstance(x, dict)}
        missing = sorted(ids - {str(s.get("id")) for s in scenes if isinstance(s, dict)})
        if missing:
            problems.append(f"no brief for {', '.join(missing[:12])}")
    return {"ok": not problems, "problems": problems, "notes": notes, "scenes": len(scenes)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("brief")
    c.add_argument("--recipe")
    a = ap.parse_args(argv)
    with open(a.brief, encoding="utf-8") as f:
        brief = json.load(f)
    recipe = None
    if a.recipe:
        with open(a.recipe, encoding="utf-8") as f:
            recipe = json.load(f)
    res = check(brief, recipe)
    print(json.dumps(res, indent=1))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
