#!/usr/bin/env python3
"""The floor and a long build in parts (9 Dec 2026).

The floor is a sample the person approved (the Guide's golden.floor): new samples and full videos start from its
project (the kit, characters, animals, sets, components, caption style it built) and must be at least as good, with
their own story and shots. A full video is built like a long sample, chapter by chapter, and kept on the Hub between
runs so the next run goes on where this one stopped.

    python3 tools/floor.py fetch --from work/episode.json --out $W/floor [--project $W/project]
        # golden.floor of the Guide (an episode's guide, a sample claim's snapshot): the clip, a still every 4 s, and
        # its project unpacked into --project (default <out>/project). Prints the brief ({} = no floor).
    python3 tools/floor.py keep --episode work/episode.json --project $W/project --done 3 --of 8
        # the project so far -> the Hub (a "Build in progress" note on the card)
    python3 tools/floor.py restore --episode work/episode.json --out $W/project
        # the newest "Build in progress" of this stage -> --out; prints {"done", "of"} ({} = start from the floor)

Exit codes: 0 done (also "nothing to do"); 1 a real error (printed).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PROGRESS = re.compile(r"Build in progress: (https://\S+) \(chapters? 1[–-](\d+) of (\d+)\)")
DO = ("The floor: a sample the person approved. Watch it (and its stills) before you plan. What you make must be AT "
      "LEAST this good: drawing, animals and people, light, motion, captions, sound. Beat it where you can. It is a "
      "minimum, never a template: a different topic gets its own story, sets, shots and layout; never copy its script, "
      "shots or captions.")


def hub(tool, args):
    p = subprocess.run([sys.executable, os.path.join(REPO, "bin", "hub"), tool, "-"], input=json.dumps(args),
                       capture_output=True, text=True, cwd=REPO, timeout=900)
    try:
        data = json.loads(p.stdout) if p.stdout.strip() else None
    except ValueError:
        data = None
    if p.returncode != 0:
        raise RuntimeError((data or {}).get("error") if isinstance(data, dict) else (p.stderr.strip()[-300:] or "bin/hub failed"))
    return data


def floor_of(doc):
    """golden.floor from a sample claim ({snapshot}), get_episode ({guide}) or a bare snapshot; None when there is none."""
    if not isinstance(doc, dict):
        return None
    for snap in (doc.get("snapshot"), doc.get("guide"), doc):
        if isinstance(snap, dict):
            fl = (snap.get("golden") or {}).get("floor") if isinstance(snap.get("golden"), dict) else None
            if isinstance(fl, dict) and fl.get("url"):
                return fl
    return None


def fetch(fl, out, project=None, run=subprocess.run, hub_fn=None):
    """The floor's clip, stills and project. Never raises: what does not come down is simply missing."""
    if not isinstance(fl, dict) or not fl.get("url"):
        return {}
    hub_fn = hub_fn or hub
    os.makedirs(out, exist_ok=True)
    clip = os.path.join(out, "floor.mp4")
    ok = getattr(run(["curl", "-sfL", "--max-time", "600", "-o", clip, fl["url"]], capture_output=True, text=True), "returncode", 1) == 0
    have = ok and os.path.exists(clip)
    if have:
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", clip, "-vf", "fps=1/4,scale=960:-2", os.path.join(out, "f%02d.jpg")],
            capture_output=True, text=True)
    src = fl.get("source_url")
    if not src and fl.get("sample_id"):
        try:
            src = (hub_fn("sample_source", {"sample_id": fl["sample_id"]}) or {}).get("source_url")
        except Exception:  # noqa: BLE001 - an older Hub or a sample gone: no project
            src = None
    proj = None
    if src:
        proj = project or os.path.join(out, "project")
        os.makedirs(proj, exist_ok=True)
        tgz = os.path.join(out, "floor-source.tgz")
        r = run(["curl", "-sfL", "--max-time", "600", "-o", tgz, src], capture_output=True, text=True)
        if getattr(r, "returncode", 1) == 0 and os.path.exists(tgz):
            x = run(["tar", "-xzf", tgz, "-C", proj, "--no-same-owner"], capture_output=True, text=True)
            proj = proj if getattr(x, "returncode", 1) == 0 else None
        else:
            proj = None
    if proj:
        # its voice and sound belong to its own story: never this one's
        import shutil
        shutil.rmtree(os.path.join(proj, "_sample_audio"), ignore_errors=True)
    start = (f" START FROM ITS PROJECT ({proj}): npm install there and build in it. Keep its kit: the theme, the "
             "characters, animals and props it drew, its sets and components, its caption style and camera language. "
             "Write this video's own scenes (src/this-video/ or new compositions); replace its story, never reuse its "
             "shots.") if proj else (
             " Its project was not kept (an older sample): before you build, rebuild its look from the clip and the "
             "stills in the kit (its characters and animals, sets, caption style), then build on that.")
    return {"title": fl.get("title"), "url": fl["url"], "clip": clip if have else None, "stills": out if have else None,
            "project": proj, "summary": fl.get("summary"), "do": DO + start}


def keep(episode, project, done, of, run=subprocess.run, hub_fn=None):
    """The project so far -> the Hub, and one note: `Build in progress: <url> (chapters 1–N of M)`."""
    hub_fn = hub_fn or hub
    ep = json.load(open(episode, encoding="utf-8"))
    card = ep.get("card") or {}
    eid = card.get("id") or ep.get("episode_id")
    tgz = os.path.join(os.path.dirname(os.path.abspath(project)), "build-progress.tgz")
    r = run(["tar", "-czf", tgz, "-C", project, "--exclude=node_modules", "--exclude=out", "--exclude=.cache", "--exclude=*.mp4", "."],
            capture_output=True, text=True)
    if getattr(r, "returncode", 1) != 0 or not os.path.exists(tgz):
        raise RuntimeError("tar failed: " + (getattr(r, "stderr", "") or "")[-300:])
    up = hub_fn("upload_url", {"file_name": f"{eid}-build-progress-{done}of{of}.tgz", "episode_id": eid, "kind": "other"})
    with open(tgz, "rb") as fh:
        req = urllib.request.Request(up["signedUrl"], data=fh.read(), method="PUT", headers={"Content-Type": up["contentType"]})
    with urllib.request.urlopen(req, timeout=600):
        pass
    hub_fn("add_note", {"episode_id": eid, "body": f"Build in progress: {up['publicUrl']} (chapters 1–{done} of {of})"})
    return {"url": up["publicUrl"], "done": done, "of": of}


def restore(episode, out, run=subprocess.run, hub_fn=None):
    """The newest `Build in progress` note of this stage -> its project in out. {} when there is none."""
    hub_fn = hub_fn or hub
    from handoff import _when
    ep = json.load(open(episode, encoding="utf-8"))
    card = ep.get("card") or {}
    began = _when(card.get("stage_entered_at") or ep.get("stage_entered_at") or card.get("stage_changed_at"))
    best = None
    for n in ep.get("notes") or []:
        m = PROGRESS.search(str(n.get("body") or ""))
        at = _when(n.get("created_at"))
        if m and at is not None and (began is None or at > began):
            if best is None or at > best[0]:
                best = (at, m.group(1), int(m.group(2)), int(m.group(3)))
    if not best:
        return {}
    os.makedirs(out, exist_ok=True)
    tgz = os.path.join(os.path.dirname(os.path.abspath(out)), "build-progress-in.tgz")
    r = run(["curl", "-sfL", "--max-time", "600", "-o", tgz, best[1]], capture_output=True, text=True)
    if getattr(r, "returncode", 1) != 0:
        raise RuntimeError("the build in progress did not download")
    x = run(["tar", "-xzf", tgz, "-C", out, "--no-same-owner"], capture_output=True, text=True)
    if getattr(x, "returncode", 1) != 0:
        raise RuntimeError("the build in progress did not unpack")
    return {"done": best[2], "of": best[3], "project": out}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch"); f.add_argument("--from", dest="src", required=True); f.add_argument("--out", required=True); f.add_argument("--project")
    k = sub.add_parser("keep"); k.add_argument("--episode", required=True); k.add_argument("--project", required=True)
    k.add_argument("--done", type=int, required=True); k.add_argument("--of", type=int, required=True)
    r = sub.add_parser("restore"); r.add_argument("--episode", required=True); r.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "fetch":
            out = fetch(floor_of(json.load(open(a.src, encoding="utf-8"))), a.out, a.project)
        elif a.cmd == "keep":
            out = keep(a.episode, a.project, a.done, a.of)
        else:
            out = restore(a.episode, a.out)
    except (RuntimeError, OSError, ValueError, KeyError) as e:
        print(json.dumps({"error": str(e)}))
        return 1
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
