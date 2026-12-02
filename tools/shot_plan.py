#!/usr/bin/env python3
"""The shot planner's helpers (.claude/skills/shot-planner/SKILL.md). No quotas: only real mistakes are refused.

    python3 tools/shot_plan.py check <plan.json> [--cast characters.json]   # exit 1 on a real mistake
    python3 tools/shot_plan.py summary <plan.json>                          # the mix, to look at with fresh eyes (never a gate)
    python3 tools/shot_plan.py frames <plan.json> [--fps 30]                # the middle frame of every shot (the storyboard)

A plan's shots live in `scenes[].shots` (a reference video's recipe: `shots`, each with its scene). One shot:
{id, at_s, end_s, size, framing?, subject?, people: [{name, expression?, action?, looks_at?}], story?, set?, camera?, why?}.
Chapters may carry a colour script: `chapters[].colour = {mood, palette: [#hex], light}`.
"""
import argparse
import json
import re
import sys

SIZES = ("wide", "full", "medium", "close", "extreme_close", "insert", "over_shoulder", "two_shot", "pov")
FRAMINGS = ("left_third", "center", "right_third", "low_angle", "high_angle", "dutch", "pov", "symmetrical")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def shots_of(plan):
    """-> [(scene or None, shot)] from scenes[].shots, else a recipe's top-level shots."""
    out = []
    for s in plan.get("scenes") or []:
        for sh in s.get("shots") or []:
            out.append((s, sh))
    if not out:
        scenes = {s.get("id"): s for s in plan.get("scenes") or []}
        for sh in plan.get("shots") or []:
            out.append((scenes.get(sh.get("scene")), sh))
    return out


def expressions_by_name(cast):
    out = {}
    for c in (cast or {}).get("characters") or []:
        ex = c.get("expressions")
        if ex:
            for n in (c.get("key"), c.get("name"), c.get("role")):
                if n:
                    out[_norm(n)] = ex
    return out


def check(plan, cast=None):
    """-> problems (real mistakes only)."""
    probs = []
    exprs = expressions_by_name(cast)
    for scene, sh in shots_of(plan):
        sid = sh.get("id") or "?"
        if sh.get("size") not in SIZES:
            probs.append(f"{sid}: size must be one of {', '.join(SIZES)}")
        if sh.get("framing") is not None and sh["framing"] not in FRAMINGS:
            probs.append(f"{sid}: framing must be one of {', '.join(FRAMINGS)}")
        a, z = sh.get("at_s"), sh.get("end_s")
        if not isinstance(a, (int, float)) or not isinstance(z, (int, float)) or z <= a:
            probs.append(f"{sid}: at_s and end_s (end after start) are needed")
        elif scene is not None and isinstance(scene.get("start_s"), (int, float)) and isinstance(scene.get("end_s"), (int, float)):
            if a < scene["start_s"] - 0.05 or z > scene["end_s"] + 0.05:
                probs.append(f"{sid}: {a}-{z} s is outside its scene {scene.get('id')} ({scene['start_s']}-{scene['end_s']} s)")
        people = sh.get("people") or []
        if not people and not (sh.get("subject") or sh.get("story")):
            probs.append(f"{sid}: say what the shot shows (people, subject or story)")
        in_scene = None
        if scene is not None and scene.get("characters") is not None:
            in_scene = {_norm(p.get("name")) for p in scene.get("characters") or [] if isinstance(p, dict)}
        seen = set()
        for p in people:
            n = _norm(p.get("name"))
            if not n:
                probs.append(f"{sid}: every person in a shot has a name")
                continue
            if n in seen:
                probs.append(f"{sid}: {p.get('name')} is in this shot twice: never the same character twice in one shot")
            seen.add(n)
            if in_scene is not None and n not in in_scene:
                probs.append(f"{sid}: {p.get('name')} is not in scene {scene.get('id')}'s characters")
            e = p.get("expression")
            if e and n in exprs and e not in exprs[n]:
                probs.append(f"{sid}: {p.get('name')} cannot show {e!r} (they can: {', '.join(exprs[n])})")
    for ch in plan.get("chapters") or []:
        col = ch.get("colour")
        if col is None:
            continue
        if not isinstance(col, dict):
            probs.append(f"chapter {ch.get('id')}: colour must be {{mood, palette, light}}")
            continue
        for h in col.get("palette") or []:
            if not (isinstance(h, str) and HEX.match(h)):
                probs.append(f"chapter {ch.get('id')}: colour.palette takes #RRGGBB colors ({h!r})")
    return probs


def summary(plan):
    """The mix (counts, never a verdict)."""
    shots = shots_of(plan)
    sizes, sets, empty, nobody_acts, exprs = {}, {}, 0, 0, {}
    for scene, sh in shots:
        sizes[sh.get("size")] = sizes.get(sh.get("size"), 0) + 1
        st = sh.get("set") or {}
        place = (st.get("place") if isinstance(st, dict) else st) or (scene or {}).get("location") or (scene or {}).get("set")
        if place:
            sets.setdefault(place, set()).add((st.get("angle") if isinstance(st, dict) else None) or "")
            sets.setdefault(f"{place}#uses", set()).add(sh.get("id"))
        people = sh.get("people") or []
        if not people:
            empty += 1
        elif not any(p.get("action") for p in people):
            nobody_acts += 1
        for p in people:
            if p.get("expression"):
                exprs[p["expression"]] = exprs.get(p["expression"], 0) + 1
    places = {k: {"uses": len(sets.get(f"{k}#uses", ())), "angles": len(v)} for k, v in sets.items() if not k.endswith("#uses")}
    colours = {ch.get("id"): (ch.get("colour") or {}).get("mood") for ch in plan.get("chapters") or []}
    return {"shots": len(shots), "sizes": sizes, "places": places, "shots_without_people": empty,
            "shots_where_nobody_acts": nobody_acts, "expressions": exprs, "colour_script": colours}


def frames(plan, fps=30):
    return [{"id": sh.get("id"), "frame": int(round((sh["at_s"] + sh["end_s"]) / 2 * fps))}
            for _, sh in shots_of(plan) if isinstance(sh.get("at_s"), (int, float)) and isinstance(sh.get("end_s"), (int, float))]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("plan"); c.add_argument("--cast")
    s = sub.add_parser("summary"); s.add_argument("plan")
    f = sub.add_parser("frames"); f.add_argument("plan"); f.add_argument("--fps", type=float, default=30)
    a = ap.parse_args(argv)
    with open(a.plan, encoding="utf-8") as fh:
        plan = json.load(fh)
    plan = plan.get("plan", plan) if isinstance(plan, dict) else plan
    if a.cmd == "check":
        cast = json.load(open(a.cast, encoding="utf-8")) if a.cast else None
        probs = check(plan, cast)
        print(json.dumps({"ok": not probs, "problems": probs}, indent=1, ensure_ascii=False))
        return 1 if probs else 0
    if a.cmd == "summary":
        print(json.dumps(summary(plan), indent=1, ensure_ascii=False))
        return 0
    print(json.dumps(frames(plan, a.fps)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
