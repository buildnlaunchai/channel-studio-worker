#!/usr/bin/env python3
"""Share the stills Claude looked at with the Hub, one per shot (4 Dec 2026: the video page's Overview ›
Visuals › Shots shows each shot's still as soon as it is shared).

    python3 tools/share_stills.py --episode work/episode.json --stills $W/review/pass1 --recipe $W/build/recipe.json
    python3 tools/share_stills.py --episode work/episode.json --stills $W/storyboard --plan $W/plan.json [--fps 30]

--stills  a folder of still-<frame>.png (tools/stills_review.py shoot writes them).
--recipe  a reference build's recipe (shots[]: id, start_s, end_s), or
--plan    a standard video's plan (shots with id, at_s, end_s; tools/shot_plan.py).

Each still goes to the shot whose time holds its frame, as a JPEG 640 px wide named shot-<shot id>.jpg
(`upload_url … episode_id=<id> kind=frame`: the Hub registers it on the card). One still per shot: the one nearest
the shot's middle. A still outside every shot is skipped. Sharing again replaces what the page shows (it shows the
newest file of each shot). A failed upload is a warning, never a failure of the stage: it prints what was shared.

Exit codes: 0 done (also when nothing could be shared), 2 wrong arguments.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def shots_of(recipe=None, plan=None):
    """-> [{"id", "start", "end"}] in seconds, from a recipe (start_s) or a plan (at_s)."""
    out = []
    src = []
    if recipe:
        src = (recipe.get("recipe", recipe) or {}).get("shots") or []
    elif plan:
        import shot_plan
        src = [sh for _, sh in shot_plan.shots_of(plan.get("plan", plan) if isinstance(plan, dict) else plan)]
    for sh in src:
        if not isinstance(sh, dict) or not sh.get("id"):
            continue
        a = sh.get("start_s", sh.get("at_s"))
        b = sh.get("end_s")
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and b > a:
            out.append({"id": str(sh["id"]), "start": float(a), "end": float(b)})
    return out


def stills_in(folder):
    """-> {frame: path} for still-<frame>.png."""
    out = {}
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        m = re.fullmatch(r"still-(\d+)\.png", name)
        if m:
            out[int(m.group(1))] = os.path.join(folder, name)
    return out


def pick(stills, shots, fps=30):
    """-> [(shot id, path)]: per shot, the still nearest its middle (only stills inside the shot)."""
    best = {}
    for frame, path in stills.items():
        t = frame / fps
        for sh in shots:
            if sh["start"] <= t < sh["end"]:
                d = abs(t - (sh["start"] + sh["end"]) / 2)
                if sh["id"] not in best or d < best[sh["id"]][0]:
                    best[sh["id"]] = (d, path)
                break
    order = [sh["id"] for sh in shots]
    return [(sid, best[sid][1]) for sid in order if sid in best]


def to_jpeg(png, out_dir, width=640, run=subprocess.run):
    """-> (bytes, content type): a JPEG width px wide (ffmpeg), else the PNG itself."""
    out = os.path.join(out_dir, os.path.basename(png)[:-4] + ".jpg")
    if shutil.which("ffmpeg"):
        r = run(["ffmpeg", "-loglevel", "error", "-y", "-i", png, "-vf", f"scale={width}:-2", "-q:v", "4", out],
                capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(out):
            with open(out, "rb") as fh:
                return fh.read(), "image/jpeg"
    with open(png, "rb") as fh:
        return fh.read(), "image/png"


def share(episode_id, picks, hub_fn, put_fn, convert=to_jpeg, log=print):
    """-> {"shared": [{shot, url}], "failed": [{shot, error}]}."""
    res = {"shared": [], "failed": []}
    tmp = tempfile.mkdtemp(prefix="ytch-share-")
    try:
        for sid, path in picks:
            try:
                data, ctype = convert(path, tmp)
                ext = "jpg" if ctype == "image/jpeg" else "png"
                safe = re.sub(r"[^A-Za-z0-9]", "", sid) or "x"
                u = hub_fn("upload_url", {"file_name": f"shot-{safe}.{ext}", "episode_id": episode_id, "kind": "frame"})
                put_fn(u["signedUrl"], data, u.get("contentType") or ctype)
                res["shared"].append({"shot": sid, "url": u.get("publicUrl")})
                log(f"shared {sid}")
            except Exception as e:  # noqa: BLE001 - a still that does not go up is a warning only
                res["failed"].append({"shot": sid, "error": str(e)[:200]})
                log(f"warning: {sid}: {e}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return res


def main(argv=None, hub_fn=None, put_fn=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--episode", required=True)
    ap.add_argument("--stills", required=True)
    ap.add_argument("--recipe")
    ap.add_argument("--plan")
    ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if not (a.recipe or a.plan):
        ap.error("--recipe or --plan is needed")
    with open(a.episode, encoding="utf-8") as fh:
        ep = json.load(fh)
    ep = ep.get("result", ep)
    eid = (ep.get("card") or {}).get("id") or ep.get("episode_id")
    if not eid:
        ap.error("the episode file has no card.id")
    load = lambda p: json.load(open(p, encoding="utf-8")) if p else None  # noqa: E731
    shots = shots_of(load(a.recipe), load(a.plan))
    picks = pick(stills_in(a.stills), shots, a.fps)
    if a.dry_run:
        print(json.dumps({"episode_id": eid, "shots": len(shots), "picks": [{"shot": s, "still": p} for s, p in picks]}, indent=1))
        return 0
    if hub_fn is None or put_fn is None:
        import handoff
        hub_fn, put_fn = hub_fn or handoff.hub, put_fn or handoff.put
    res = share(eid, picks, hub_fn, put_fn)
    print(json.dumps({"episode_id": eid, "shots": len(shots), "shared": len(res["shared"]), "failed": res["failed"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
