#!/usr/bin/env python3
"""tools/character_move.py — "Tell Claude how it moves" (083, 12 Dec 2026): check Claude's moves for one built
character and write the save file; download the character to draw stills of the moves.

    python3 tools/character_move.py check work/move/moves.json --move <move_id> [--note "…"] --out work/move/save.json
    python3 tools/character_move.py fetch work/move/get.json --out work/move/char     # parts.json + its pieces
    python3 tools/character_move.py stills work/move/moves.json --char work/move/char --out work/move/sheet.png

moves.json is a plan's `motion` list for ONE person (CLAUDE.md › People move freely): place / enter / walk_to /
run_to / face / expression / hold / puppet / pose moves, seconds from the start. At most 12 moves, 20 s in all.
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import characters as c  # noqa: E402

MAX_MOVES, MAX_S = 12, 20.0
# rig-core draws these on every rig (the ones a rig did not store too)
EXPRESSIONS = ["neutral", "happy", "sad", "angry", "scared", "surprised", "shocked", "worried", "tired", "suspicious",
               "determined", "scheming"]
ROOT = os.path.dirname(HERE)
PREVIEW = os.path.join(ROOT, "kits", "libraries", "preview")


def check(moves):
    """-> (moves, problems): the person's moves as a plan would hold them, plus what is wrong."""
    if not isinstance(moves, list) or not 1 <= len(moves) <= MAX_MOVES:
        return moves, [f"moves is a list of 1-{MAX_MOVES} moves"]
    end = 0.0
    for mv in moves:
        if isinstance(mv, dict) and c._num(mv.get("at_s")):
            end = max(end, mv["at_s"] + (mv.get("for_s") if c._num(mv.get("for_s")) else 1.0))
    probs = []
    if end > MAX_S:
        probs.append(f"the test is {end:.1f} s long: at most {MAX_S:.0f} s")
    _, more = c.check_motion(moves, "the character", {"start_s": 0, "end_s": MAX_S + 0.5}, None, {"kind": "rig", "expressions": EXPRESSIONS})
    return moves, probs + more


def _get(url, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with urllib.request.urlopen(url, timeout=60) as r, open(path, "wb") as fh:
        fh.write(r.read())


def fetch(get, out):
    """The character's parts.json and every file it names, from its files_base (public R2)."""
    ch = get["character"]
    base = (ch.get("files_base") or "").rstrip("/") + "/"
    man = os.path.join(out, "parts.json")
    _get(ch["manifest_url"], man)
    m = json.load(open(man))
    files = set()

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "file" and isinstance(v, str):
                    files.add(v)
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(m)
    for f in sorted(files):
        if ".." in f or f.startswith("/"):
            continue
        _get(base + f, os.path.join(out, f))
    return {"manifest": man, "files": len(files)}


def stills(moves, char_dir, out, seconds=None):
    m = json.load(open(os.path.join(char_dir, "parts.json")))
    job = {"stills": [{"id": "MoveSheet", "out": os.path.abspath(out), "files": os.path.abspath(char_dir), "base": "c1",
                       "props": {"manifest": m, "moves": moves, **({"seconds": seconds} if seconds else {})}}]}
    jp = os.path.abspath(out) + ".job.json"
    json.dump(job, open(jp, "w"))
    subprocess.run(["node", os.path.join(PREVIEW, "render-character.mjs"), jp], check=True, cwd=PREVIEW)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="character_move.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("check"); k.add_argument("moves"); k.add_argument("--move", required=True)
    k.add_argument("--note", default=""); k.add_argument("--out", required=True)
    f = sub.add_parser("fetch"); f.add_argument("get"); f.add_argument("--out", required=True)
    s = sub.add_parser("stills"); s.add_argument("moves"); s.add_argument("--char", required=True); s.add_argument("--out", required=True)
    s.add_argument("--seconds", default="")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        moves, probs = check(json.load(open(a.moves)))
        if probs:
            print(json.dumps({"ok": False, "problems": probs}, indent=1))
            return 1
        json.dump({"move_id": a.move, "moves": moves, "note": a.note[:500]}, open(a.out, "w"))
        print(json.dumps({"ok": True, "out": a.out}))
        return 0
    if a.cmd == "fetch":
        print(json.dumps(fetch(json.load(open(a.get)), a.out)))
        return 0
    secs = [float(x) for x in a.seconds.split(",") if x.strip()] or None
    print(stills(json.load(open(a.moves)), a.char, a.out, secs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
