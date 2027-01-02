#!/usr/bin/env python3
"""Look: 3D (Look options › Space = 3D): the whole video is real 3D, and no two videos look alike.

`'@motion/three'` is only an engine (camera, light, air, water, joints, ways to make a solid). Every place, person,
vehicle, building, light and camera style is designed for the one video that needs it, in src/this-video/. This tool
says whether a channel chose 3D, checks that every shot really is 3D, and compares a new video with the earlier 3D
videos of the same workspace (every channel), so the look is never repeated.

    python3 tools/space_3d.py on --channel <id> [--episode work/episode.json]      # {"on": true|false}
    python3 tools/space_3d.py brief --channel <id> [--sample <id>] [--episode <id>]  # the earlier worlds: make another one
    python3 tools/space_3d.py gate <project> [--world $W/build/world.json]         # every scene is 3D (exit 4 = fix)
    python3 tools/space_3d.py compare <project> --world … --stills <dir> --channel <id> [--sample|--episode <id>]
    python3 tools/space_3d.py keep    <project> --world … --stills <dir> --channel <id> [--sample|--episode <id>] --title "…"

world.json: {"place", "time", "people", "things", "light", "camera", "shapes": one plain sentence each,
             "palette": ["#rrggbb", …]}
Exit codes: 0 fine; 4 change it, then run again; 1 a real error.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
FIELDS = ("place", "time", "people", "things", "light", "camera", "shapes")
FLAT = ("DepthSpace", "DepthStage", "DepthPlane", "LocationScene", "DepthLocation", "SpaceLocation", "LibraryRig",
        "LibraryActor", "FigureActor", "FigureRig")
FLOOR = os.path.join(REPO, "pipeline", "motion", "src", "three", "floor")   # six scenes: the least a 3D video may look like
CAST_DIR = "cast3d"          # the channel's own fixed characters: meant to be the same in every video
SKETCH, RUN = 700, 12
# Calibrated on six scenes of six stories and on copies of them (tools/tests/test_space_3d.py): two scenes written on
# their own share under 0.15 of their code; a scene that keeps 60% of another one, or all of it with new colours and
# numbers, shares over 0.4.
CODE_MAX, WORDS_MAX, WORDS_WITH_COLOUR, COLOUR_MAX = 0.35, 0.6, 0.35, 0.8
STOP_WORDS = set("a an the and or of in on at to with from by for as is are its it this that very small big large old new "
                 "one two three some people person man woman light dark soft hard warm cool camera slow low high wide "
                 "made like over under near far".split())
COMPARED = "place", "people", "things", "shapes"


def hub(tool, args):
    p = subprocess.run([sys.executable, os.path.join(REPO, "bin", "hub"), tool, "-"], input=json.dumps(args),
                       capture_output=True, text=True, cwd=REPO, timeout=600)
    if p.returncode != 0:
        raise RuntimeError((p.stdout or p.stderr or "bin/hub failed").strip()[-300:])
    return json.loads(p.stdout) if p.stdout.strip() else None


# ── the switch ───────────────────────────────────────────────────────────────
def is_on(channel_id, episode=None, hub_fn=None):
    """Did the channel choose 3D? A video that took a library style's look, or a
    sample that tries one (its claim), follows that look's Space. An older Hub, or
    one that does not answer, is off: a channel that never chose 3D never changes."""
    look = (episode or {}).get("look") if isinstance(episode, dict) else None
    space = ((look or {}).get("look_options") or {}).get("space") if isinstance(look, dict) else None
    if space:
        return space == "3d"
    if not channel_id:
        return False
    try:
        opts = ((hub_fn or hub)("has_work", {}) or {}).get("look_options") or {}
    except Exception as e:  # noqa: BLE001
        print(f"space_3d: the Hub did not answer has_work ({e})", file=sys.stderr)
        return False
    return (opts.get(str(channel_id)) or {}).get("space") == "3d"


# ── every shot is 3D ─────────────────────────────────────────────────────────
def scene_files(project):
    """The files of this one video (src/this-video/), without the channel's fixed cast."""
    root = os.path.join(project, "src", "this-video")
    out = []
    for dp, dn, fns in os.walk(root):
        dn[:] = sorted(d for d in dn if d not in ("node_modules", CAST_DIR))
        out += [os.path.join(dp, f) for f in sorted(fns) if f.endswith((".tsx", ".ts"))]
    return out


def _read(p):
    with open(p, encoding="utf-8", errors="replace") as fh:
        t = fh.read()
    return re.sub(r"/\*.*?\*/", " ", re.sub(r"(?m)(^|\s)//.*$", " ", t), flags=re.S)


def gate(project, world=None, lens=False):
    """lens: every shot must say its lens (a new video; not a feedback round or an improve of one from before 2 Jan 2027)."""
    files = scene_files(project)
    text = {f: _read(f) for f in files}
    problems = []
    if not any(re.search(r"<\s*Space3D\b", t) for t in text.values()):
        problems.append("This channel's Look is 3D, but no scene in src/this-video/ uses <Space3D> ('@motion/three').")
    for f, t in text.items():
        flat = [u for u in FLAT if re.search(r"<\s*" + u + r"\b", t)]
        if flat:
            problems.append(f"{os.path.basename(f)}: {', '.join(f'<{u}>' for u in flat)} is flat or 2.5D. With 3D every shot of the "
                            "video is 3D: make the place and the people as solids inside <Space3D>.")
    bare = [os.path.basename(f) for f, t in text.items() if len(re.findall(r"<\s*Space3D\b", t)) > len(re.findall(r"\blens\s*=", t))] if lens else []
    if bare:
        problems.append(f"{', '.join(bare)}: a <Space3D> without `lens`. Say what is sharp, e.g. lens={{{{ focus: subject }}}}, or lens={{null}} "
                        "when everything must be sharp on purpose (a map, a wide view).")
    if world is not None:
        miss = [k for k in FIELDS if len(str((world or {}).get(k) or "").split()) < 3]
        if miss:
            problems.append(f"build/world.json: say in a plain sentence what is this video's own {', '.join(miss)}.")
        if len([c for c in (world or {}).get("palette") or [] if re.fullmatch(r"#[0-9a-fA-F]{6}", str(c))]) < 4:
            problems.append("build/world.json: palette needs at least 4 colours (#rrggbb).")
    return {"ok": not problems, "problems": problems, "files": len(files)}


# ── a video's fingerprint ────────────────────────────────────────────────────
def code_sketch(texts):
    """The smallest hashes (at most SKETCH) of every run of RUN words of the scenes' code. Numbers and colours are left out, so a copied
    scene with other sizes and colours is still the same scene. Imports do not count."""
    seen = set()
    for t in texts:
        t = re.sub(r"(?s)\bimport\b.*?;", " ", t)
        t = re.sub(r"#[0-9a-fA-F]{3,8}\b", "C", t)
        t = re.sub(r"(?<![\w.])\d*\.?\d+(?:e-?\d+)?", "0", t)
        w = re.findall(r"\w+|[<>/]", t)
        seen |= {hashlib.sha1(" ".join(w[i:i + RUN]).encode()).hexdigest()[:10] for i in range(max(0, len(w) - RUN + 1))}
    return sorted(seen)[:SKETCH]


def code_alike(a, b):
    """How much of the shorter one is also in the other (0..1). A long video keeps only its smallest hashes, so both are
    cut at the same hash first."""
    if not a or not b:
        return 0.0
    top = min(a[-1] if len(a) >= SKETCH else "g", b[-1] if len(b) >= SKETCH else "g")
    x, y = {h for h in a if h <= top}, {h for h in b if h <= top}
    return len(x & y) / min(len(x), len(y)) if min(len(x), len(y)) >= 20 else 0.0


def colour_of(stills):
    """How much of the picture is each colour, over all stills: 12 hues x 2 strengths, and 6 greys."""
    import cv2
    import numpy as np
    out = np.zeros(30)
    n = 0
    for p in stills:
        img = cv2.imread(p)
        if img is None:
            continue
        hsv = cv2.cvtColor(cv2.resize(img, (96, 96), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
        h, s, v = hsv[:, 0], hsv[:, 1], hsv[:, 2]
        grey = (s < 38) | (v < 26)
        idx = np.where(grey, 24 + np.minimum(5, v * 6 // 256), np.minimum(11, h * 12 // 180) * 2 + (v > 128))
        out += np.bincount(idx, minlength=30) / len(idx)
        n += 1
    return [round(float(x / n), 4) for x in out] if n else []


def colour_alike(a, b):
    return sum(min(x, y) for x, y in zip(a, b)) if a and b else 0.0


def words_of(world):
    text = " ".join(str((world or {}).get(k) or "") for k in COMPARED).lower()
    return {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in re.findall(r"[a-z][a-z'-]{2,}", text)} - STOP_WORDS


def words_alike(a, b):
    a, b = words_of(a), words_of(b)
    return len(a & b) / min(len(a), len(b)) if min(len(a), len(b)) >= 4 else 0.0


def sign(project, world, stills):
    return {"v": 1, "code": code_sketch([_read(f) for f in scene_files(project)]), "colour": colour_of(stills),
            "world": {**{k: str((world or {}).get(k) or "")[:300] for k in FIELDS}, "palette": ((world or {}).get("palette") or [])[:8]}}


def compare(mine, earlier):
    """mine = sign(); earlier = [{"title", "channel", "sign"}]. A colour match alone never refuses (a channel keeps its
    palette); the same scene, or the same place and people in the same colours, does."""
    alike, nearest = [], None
    for e in earlier or []:
        s = e.get("sign") if isinstance(e, dict) else None
        if not isinstance(s, dict):
            continue
        c = code_alike(mine["code"], s.get("code"))
        w = words_alike(mine["world"], s.get("world"))
        k = colour_alike(mine["colour"], s.get("colour"))
        row = {"title": e.get("title"), "channel": e.get("channel"), "scenes": round(c, 2), "world": round(w, 2), "colour": round(k, 2)}
        if nearest is None or c + w > nearest["scenes"] + nearest["world"]:
            nearest = row
        why = ([f"{round(c * 100)}% of its scenes are the same code: design this video's own place, people and things"] if c > CODE_MAX else []) \
            + (["the same place and people again: change where it happens, who is in it and how they are shaped"]
               if w > WORDS_MAX or (w > WORDS_WITH_COLOUR and k > COLOUR_MAX) else [])
        if why:
            alike.append({**row, "why": why})
    problems = [f"Too much like \"{a['title'] or 'an earlier video'}\"" + (f" ({a['channel']})" if a.get("channel") else "") + ": "
                + "; ".join(a["why"]) + "." for a in alike[:3]]
    return {"ok": not alike, "problems": problems, "alike": alike[:5], "nearest": nearest, "compared": len(earlier or [])}


# ── the earlier videos (Hub 119) ─────────────────────────────────────────────
def recent(channel_id, sample_id=None, episode_id=None, hub_fn=None):
    """The last 3D videos and samples of the workspace, without this one. None = the Hub
    cannot say (before 119): nothing to compare with, never a reason to stop."""
    args = {"channel_id": channel_id}
    for k, v in (("sample_id", sample_id), ("episode_id", episode_id)):
        if v:
            args[k] = v
    try:
        r = (hub_fn or hub)("space3d_recent", args)
        return r if isinstance(r, list) else None
    except Exception as e:  # noqa: BLE001
        print(f"space_3d: no earlier 3D videos to compare with ({str(e)[:160]})", file=sys.stderr)
        return None


def floor_worlds():
    """The six floor scenes count as earlier videos too: they are there to be beaten, never copied."""
    return _json(os.path.join(FLOOR, "signs.json")) or []


def brief(earlier):
    worlds = [{"title": e.get("title"), "channel": e.get("channel"), **{k: (e["sign"].get("world") or {}).get(k) for k in
              ("place", "people", "light", "camera", "palette")}} for e in earlier or [] if isinstance(e.get("sign"), dict)]
    return {"do": DO, "floor": sorted(glob.glob(os.path.join(FLOOR, "*.jpg"))), "earlier_worlds": worlds[:12]}


DO = ("Space is 3D: the WHOLE video is real 3D, every shot in <Space3D> from '@motion/three' (python3 tools/toolchain.py add "
      "<project> three); only captions and titles are flat, in its `over`. No DepthSpace, no rigs: design this video's own place, "
      "people, things, light and camera in src/this-video/ from ITS story, and write them in $W/build/world.json. Never the world "
      "of an earlier video (earlier_worlds, any channel): another place, other people with other shapes, another light. Only the "
      "channel's own fixed characters stay the same (src/this-video/cast3d/). "
      "The pictures in `floor` are the LEAST this video may look like: open them, then beat them. CLAUDE.md › Look: 3D.")


def keep(channel_id, title, sig, sample_id=None, episode_id=None, hub_fn=None):
    """Remember this video's world for the next ones. Best effort."""
    try:
        (hub_fn or hub)("space3d_save", {"channel_id": channel_id, "title": (title or "")[:200], "sign": sig,
                                         **({"sample_id": sample_id} if sample_id else {}), **({"episode_id": episode_id} if episode_id else {})})
        return True
    except Exception as e:  # noqa: BLE001
        print(f"space_3d: this video's look was not kept ({str(e)[:160]})", file=sys.stderr)
        return False


def stills_in(d):
    """The stills of a folder (one per shot), without the contact sheet."""
    return [p for p in sorted(glob.glob(os.path.join(d, "*.png")) + glob.glob(os.path.join(d, "*.jpg")))
            if "sheet" not in os.path.basename(p)] if d and os.path.isdir(d) else []


def _json(p):
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError, TypeError):
        return None


def full_check(project, world_file, stills_dir, channel_id, sample_id=None, episode_id=None, hub_fn=None, lens=False):
    """gate + compare, as a sample's review and a video's hand-off use it."""
    world = _json(world_file) or {}
    g = gate(project, world, lens)
    if not g["ok"]:
        return g
    res = compare(sign(project, world, stills_in(stills_dir)), (recent(channel_id, sample_id, episode_id, hub_fn) or []) + floor_worlds())
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("on", "brief", "gate", "compare", "keep"):
        a = sub.add_parser(name)
        if name in ("gate", "compare", "keep"):
            a.add_argument("project")
            a.add_argument("--world")
        if name in ("compare", "keep"):
            a.add_argument("--stills", required=True)
        if name != "gate":
            a.add_argument("--channel", required=True)
            a.add_argument("--sample")
            a.add_argument("--episode", help="on: work/episode.json; else the card's id")
        if name == "keep":
            a.add_argument("--title", default="")
    a = ap.parse_args(argv)
    if a.cmd == "on":
        out = {"on": is_on(a.channel, _json(a.episode) if a.episode else None)}
    elif a.cmd == "brief":
        out = brief(recent(a.channel, a.sample, a.episode))
    elif a.cmd == "gate":
        out = gate(a.project, _json(a.world) or {} if a.world else None, lens=True)
    elif a.cmd == "compare":
        out = full_check(a.project, a.world, a.stills, a.channel, a.sample, a.episode, lens=True)
    else:
        out = {"kept": keep(a.channel, a.title, sign(a.project, _json(a.world), stills_in(a.stills)), a.sample, a.episode)}
    print(json.dumps(out, indent=1))
    return 0 if out.get("ok", True) else 4


if __name__ == "__main__":
    sys.exit(main())
