#!/usr/bin/env python3
"""Visual gates (hub batch 3, phase 4): what a person saw in QC, measured before a render.

    python3 tools/visual_gates.py layout work/<ep>/layout-*.json [--json out.json]
        # kits/libraries/layout-check.ts: text fits its box, building signs above the entrance, characters not cut
        # by the frame's edge, no head cropped at the top, no wall clock or prop right behind a head, background
        # edges never shown (overscan), doors open on their action, one design per named prop
    python3 tools/visual_gates.py plan work/plan/final_plan.json [--layouts work/<ep>/layout-*.json] [--json out.json]
        # the plan: a scene that says someone opens a door has a door event on that action (scenes[].doors[]);
        # a scene where someone walks across the frame has a camera that follows them (camera.move says track,
        # follow or pan; with --layouts, the shot's camera really moves with them)
    python3 tools/visual_gates.py all --plan … --layouts … [--json out.json]

Exit 0 = every gate passes, 1 = a gate failed (the report says where and what to do), 2 = bad input.
From the QC of DIT "The Case of the Lost Hour" V1. The numbers come from pipeline/motion/src/layout.ts, the same
file the components draw with (<FitBox>, <FacadeSign>, <Door>, <EndHold>), and rig-core for the characters.
The render's own gates (no dark strip at the frame's edges, at least 2 s of black at the end) are in
tools/measure.py render (`edge_strips`, `end_black`).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
CHECKER = os.path.join("kits", "libraries", "layout-check.ts")

DOOR_RX = re.compile(r"\b(opens?|opening|opened|pushes|pulls|swings?|flings?|throws?)\b[^.]{0,30}\bdoor\b|\bdoor\b[^.]{0,20}\b(opens?|swings? open|creaks? open)\b", re.I)
TRACK_RX = re.compile(r"\b(track(s|ing)?|follow(s|ing)?|pan(s|ning)?|truck(s|ing)?|dolly|with (him|her|them))\b", re.I)
WALK_SPAN = 0.35        # a walk across this much of the stage is a walking shot: the camera goes with them


def run_layout(files, deno=None):
    """-> the layout gate's report {ok, problems, checked}."""
    deno = deno or shutil.which("deno")
    if not deno:
        return {"ok": False, "problems": [{"shot": "-", "gate": "layout", "problem": "deno is not installed: the layout gate cannot run"}], "checked": {}}
    r = subprocess.run([deno, "run", "--no-check", "--allow-read", "--allow-env=NODE_ENV", "--config", "kits/libraries/deno.test.json", CHECKER,
                        *[os.path.abspath(f) for f in files]], cwd=REPO, capture_output=True, text=True, timeout=900,
                       env={**os.environ, "NO_COLOR": "1"})
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"ok": False, "problems": [{"shot": "-", "gate": "layout", "problem": (r.stderr or r.stdout)[-600:]}], "checked": {}}


def _scene_text(s):
    bits = [s.get("set"), s.get("visual"), s.get("description"), s.get("story_reason")]
    bits += [c.get("acting") for c in s.get("characters") or []]
    return " ".join(str(b or "") for b in bits)


def walk_span(s):
    """How far (0-1 of the stage) the farthest walker of the scene goes."""
    best = 0.0
    for c in s.get("characters") or []:
        x = None
        for m in c.get("motion") or []:
            if not isinstance(m, dict):
                continue
            if m.get("do") == "place" and isinstance(m.get("x"), (int, float)):
                x = m["x"]
            elif m.get("do") == "enter" and isinstance(m.get("x"), (int, float)):
                start = 0.0 if m.get("from") == "left" else 1.0
                best = max(best, abs(m["x"] - start))
                x = m["x"]
            elif m.get("do") in ("walk_to", "run_to") and isinstance(m.get("x"), (int, float)):
                if x is not None:
                    best = max(best, abs(m["x"] - x))
                x = m["x"]
            elif m.get("do") == "exit" and x is not None:
                best = max(best, (1.0 - x) if m.get("to") == "right" else x)
    return best


def _layout_shots(layouts):
    shots = {}
    for f in layouts or []:
        with open(f) as fh:
            d = json.load(fh)
        for s in d.get("shots") or []:
            shots.setdefault(s.get("id"), []).append(dict(s, _fps=d.get("fps", 30)))
    return shots


def _camera_moves(shot):
    cam = shot.get("camera") or {}
    if cam.get("location"):
        return bool(cam["location"].get("follow") or any(abs(x) > 1 for x in cam["location"].get("shift") or []))
    xs = [k.get("x") for k in cam.get("keys") or [] if isinstance(k.get("x"), (int, float))]
    return len(xs) > 1 and max(xs) - min(xs) > 40


def check_plan(plan, layouts=None):
    """The plan's doors and walking shots (and, with layouts, the shots built from them) -> {ok, problems, checked}."""
    plan = plan.get("plan", plan)
    shots = _layout_shots(layouts)
    problems, n = [], {"doors": 0, "walks": 0}
    for s in plan.get("scenes") or []:
        sid = s.get("id")
        if DOOR_RX.search(_scene_text(s)):
            n["doors"] += 1
            doors = s.get("doors") or []
            if not doors:
                problems.append({"shot": sid, "gate": "door_on_action", "problem": "someone opens a door here: add the door to the scene "
                                 "(scenes[].doors: [{at_s, id}]) so it starts shut and opens on the action (<Door at>)"})
            elif shots.get(sid) is not None:
                # a layout shot's door: frames of the composition; start_s = the video's seconds at the shot's first frame
                built = [float(sh.get("start_s", 0)) + (b["at"] - sh.get("from", 0)) / sh["_fps"] for sh in shots[sid] for b in sh.get("doors") or []]
                for d in doors:
                    if not any(abs(t - float(d["at_s"])) <= 0.35 for t in built):
                        problems.append({"shot": sid, "gate": "door_on_action", "at_s": d["at_s"],
                                         "problem": f"the plan's door at {d['at_s']} s does not open on it in the shot (layout doors[]: at = the action)"})
        span = walk_span(s)
        if span >= WALK_SPAN:
            n["walks"] += 1
            if not TRACK_RX.search(str((s.get("camera") or {}).get("move") or "")):
                problems.append({"shot": sid, "gate": "walk_tracking", "problem": f"someone walks across {span:.0%} of the frame but the camera "
                                 f"move \"{(s.get('camera') or {}).get('move', '')}\" does not go with them: track or pan with the walk "
                                 "(location-core followShift, layout followKeys, DepthStage track)"})
            elif shots.get(sid) is not None and not any(_camera_moves(sh) for sh in shots[sid]):
                problems.append({"shot": sid, "gate": "walk_tracking", "problem": "the plan tracks the walk, but the shot's camera stands still"})
    return {"ok": not problems, "problems": problems, "checked": n}


def _print(rep, as_json=None):
    if as_json:
        with open(as_json, "w") as fh:
            json.dump(rep, fh, indent=1)
    print(f"visual gates: {'ALL PASS' if rep['ok'] else 'FAILED'} ({', '.join(f'{k} {v}' for k, v in rep.get('checked', {}).items())})")
    for p in rep["problems"]:
        at = f" at {p['at_s']} s" if p.get("at_s") is not None else ""
        print(f"  FAIL {p['gate']} · {p['shot']}{at}: {p['problem']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    lp = sub.add_parser("layout")
    lp.add_argument("files", nargs="+")
    lp.add_argument("--json")
    pp = sub.add_parser("plan")
    pp.add_argument("plan")
    pp.add_argument("--layouts", nargs="*")
    pp.add_argument("--json")
    al = sub.add_parser("all")
    al.add_argument("--plan", required=True)
    al.add_argument("--layouts", nargs="+", required=True)
    al.add_argument("--json")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "layout":
            rep = run_layout(a.files)
        else:
            with open(a.plan) as fh:
                plan = json.load(fh)
            rep = check_plan(plan, a.layouts)
            if a.cmd == "all":
                lay = run_layout(a.layouts)
                rep = {"ok": rep["ok"] and lay["ok"], "problems": rep["problems"] + lay["problems"],
                       "checked": {**rep["checked"], **lay.get("checked", {})}}
    except (OSError, ValueError) as e:
        print(json.dumps({"error": str(e)}))
        return 2
    _print(rep, a.json)
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
