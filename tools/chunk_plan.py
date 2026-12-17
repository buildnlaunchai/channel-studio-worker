#!/usr/bin/env python3
"""Render chunks cut at scene starts, so a later round re-renders only the scenes that changed (18 Dec 2026).

Chunks used to be fixed frame windows (0-1499, 1500-2999, …). When one shot got longer, every frame after it moved,
so every later chunk looked "changed" and the whole rest of the video rendered again. Now a chunk always starts at a
scene's first frame and holds whole scenes, and it is known by its scenes (their ids and lengths), not by its frames:
a scene that only moved later on the timeline is still the same chunk, and its old file is reused.

    python3 tools/chunk_plan.py plan --scenes <plan.json | recipe.json> --frames <total frames> [--fps 30] \\
        [--max 1500] --out work/render/chunks.json
    python3 tools/chunk_plan.py reuse --chunks work/render/chunks.json --episode work/episode.json \\
        --project <the new animation source> --composition <id> --src <12 hex of the new source tar> \\
        --out work/render/reuse.json [--dir work/render/old]
    python3 tools/chunk_plan.py note --chunk 3 --of 7 --frames 4500-5999 --src <12 hex> --key <chunk key> --url <publicUrl> [--where computer]

plan  — the scenes (`scenes` of a plan, `shots` of a reference recipe: each {id, start_s, end_s}) grouped into chunks of
        at most --max frames, each starting on a scene's first frame (where a chunk starts depends on the scene, not on
        the frames before it, so a longer scene leaves the later chunks as they were); a scene longer than --max is split into equal
        parts (its own chunks). The frames before the first scene go with the first chunk, the frames after the last
        with the last. Each chunk's `key` is the hash of its scenes' ids and lengths in frames.
reuse — for each new chunk, the newest `Render chunk …` note of an earlier round or run with the same key (`scenes=`)
        is a candidate; the same src and frames = reused as is. Otherwise it is reused only when the new source draws
        the same picture: stills of the new source at the chunk's NEW frames (its first frames, quarter points and last
        frames) against the old file's frames at the same places in the chunk (small grey thumbnails; a caption, a
        colour or a moved prop that changed shows up). Prints and writes [{n, frames, key, action: reuse | render,
        url?, why}]. A chunk with no candidate, a file that is gone (404) or a picture that changed is rendered.
note  — the chunk note to add after uploading a chunk: `Render chunk NN/MM frames A-B src=<hash> scenes=<key> where=<computer|cloud>: <url>`.

Exit 0 · 1 bad input.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

NOTE_RE = re.compile(r"^Render chunk (\d+)/(\d+) frames (\d+)-(\d+) src=([0-9a-f]{6,64})((?:\s+[a-z_]+=[^\s:]+)*):\s*(\S+)")
SCENES_RE = re.compile(r"\bscenes=([0-9a-f]{6,64})\b")
MEAN_MAX = 4.0       # mean grey difference (0-255) between a new still and the old chunk's frame
PEAK_MAX = 40.0      # 99.5th percentile: a small changed thing (a caption, a prop) is a peak, not a mean
GROUP = 3            # about one scene in 3 starts a chunk by itself (see plan)


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def scenes_of(doc):
    """[{id, start_s, end_s}] from a plan (`scenes`) or a recipe (`shots`), in time order."""
    items = doc.get("scenes") if isinstance(doc, dict) and isinstance(doc.get("scenes"), list) else \
        doc.get("shots") if isinstance(doc, dict) and isinstance(doc.get("shots"), list) else doc if isinstance(doc, list) else []
    out = []
    for i, s in enumerate(items):
        if isinstance(s, dict) and _num(s.get("start_s")) and _num(s.get("end_s")) and s["end_s"] > s["start_s"]:
            out.append({"id": str(s.get("id") or s.get("scene_id") or f"S{i + 1}"), "start_s": float(s["start_s"]), "end_s": float(s["end_s"])})
    return sorted(out, key=lambda s: s["start_s"])


def _key(parts):
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()[:16]


def plan(scenes, total, fps=30, max_frames=1500):
    """Chunks [{n, of, frames: [a, b], scenes: [ids], key}], every one starting on a scene's first frame."""
    if total < 1:
        raise ValueError("the video has no frames")
    cuts = []           # (first frame, scene id, part, parts)
    starts = sorted({max(0, min(total - 1, int(round(s["start_s"] * fps)))): s["id"] for s in scenes}.items())
    if not starts:
        starts = [(0, "all")]
    bounds = [f for f, _ in starts] + [total]
    for i, (f0, sid) in enumerate(starts):
        f1 = bounds[i + 1]
        if i == 0:
            f0 = 0                                  # the lead-in goes with the first scene
        length = f1 - f0
        if length <= 0:
            continue
        parts = max(1, -(-length // max_frames))
        step = -(-length // parts)
        for p in range(parts):
            a = f0 + p * step
            b = min(f1, a + step)
            if b > a:
                cuts.append({"a": a, "b": b, "scene": sid, "part": p, "parts": parts})
    # Where a chunk starts depends only on the scene itself (its id's hash, like content-defined chunking) and on the
    # chunk so far, so a scene that got longer changes the grouping of its own chunk and at most the next one: the
    # chunks after them start on the same scenes as before and keep their keys.
    chunks, cur = [], []
    for c in cuts:
        size = sum(x["b"] - x["a"] for x in cur)
        anchor = int(hashlib.sha256(c["scene"].encode()).hexdigest(), 16) % GROUP == 0
        if cur and (anchor or c["parts"] > 1 or cur[-1]["parts"] > 1 or size + (c["b"] - c["a"]) > max_frames):
            chunks.append(cur)
            cur = []
        cur.append(c)
    if cur:
        chunks.append(cur)
    out = []
    for i, ch in enumerate(chunks):
        a, b = ch[0]["a"], ch[-1]["b"] - 1
        key = _key([[c["scene"], c["b"] - c["a"], c["part"], c["parts"]] for c in ch])
        out.append({"n": i + 1, "of": len(chunks), "frames": [a, b], "scenes": [c["scene"] for c in ch], "key": key})
    return out


def notes_of(episode):
    """The chunk notes in the order they were written: [{n, of, frames, src, key, url}]."""
    out = []
    notes = (episode or {}).get("notes") or []
    notes = sorted([n for n in notes if isinstance(n, dict)], key=lambda n: str(n.get("created_at") or ""))
    for n in notes:
        for line in str(n.get("body") or "").splitlines():
            m = NOTE_RE.match(line.strip())
            if m:
                k = SCENES_RE.search(m.group(6) or "")
                out.append({"n": int(m.group(1)), "of": int(m.group(2)), "frames": [int(m.group(3)), int(m.group(4))],
                            "src": m.group(5), "key": k.group(1) if k else None, "url": m.group(7)})
    return out


def note(n, of, frames, src, key, url, where=None):
    return f"Render chunk {n:02d}/{of:02d} frames {frames[0]}-{frames[1]} src={src} scenes={key}{f' where={where}' if where else ''}: {url}"


def sample_offsets(length):
    """Where in a chunk to compare: the first frames (a cut or a transition in), the quarter points, the last frames."""
    if length <= 0:
        return []
    pts = {0, 1, 2, length // 4, length // 2, (3 * length) // 4, length - 3, length - 2, length - 1}
    return sorted(p for p in pts if 0 <= p < length)


def _grey(path, size=(320, 180)):
    from PIL import Image
    import numpy as np
    with Image.open(path) as im:
        return np.asarray(im.convert("L").resize(size, Image.BILINEAR), dtype=np.float32)


def same_picture(a_png, b_png):
    """True when two frames draw the same picture (after a lossy encode): (ok, mean, peak)."""
    import numpy as np
    try:
        d = np.abs(_grey(a_png) - _grey(b_png))
    except (OSError, ValueError):
        return False, None, None
    mean, peak = float(d.mean()), float(np.percentile(d, 99.5))
    return mean <= MEAN_MAX and peak <= PEAK_MAX, round(mean, 2), round(peak, 2)


def _download(url, dst, run):
    r = run(["curl", "-sfL", "--max-time", "900", "-o", dst, url], capture_output=True, text=True)
    return getattr(r, "returncode", 1) == 0 and os.path.exists(dst) and os.path.getsize(dst) > 0


def _old_frames(mp4, offsets, out_dir, run):
    """The old chunk's frames at these offsets (frame numbers inside the chunk) as PNGs; None when one is missing."""
    os.makedirs(out_dir, exist_ok=True)
    sel = "+".join(f"eq(n\\,{o})" for o in offsets)
    r = run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-vf", f"select='{sel}'", "-vsync", "0",
             os.path.join(out_dir, "f%03d.png")], capture_output=True, text=True)
    files = [os.path.join(out_dir, f"f{i + 1:03d}.png") for i in range(len(offsets))]
    if getattr(r, "returncode", 1) != 0 or not all(os.path.exists(f) for f in files):
        return None
    return files


def _new_stills(project, composition, frames, out_dir, run, log):
    import stills_review
    try:
        return stills_review.shoot(project, composition, frames, out_dir, run=run, log=log)
    except SystemExit as e:
        log(f"chunk_plan: stills of the new source did not render ({e}); every changed-source chunk renders again")
        return None


def reuse(chunks, episode, project, composition, src, work_dir, run=subprocess.run, log=print,
          stills_fn=None, frames_fn=None, compare_fn=None):
    stills_fn = stills_fn or (lambda frames, out: _new_stills(project, composition, frames, out, run, log))
    frames_fn = frames_fn or (lambda mp4, offs, out: _old_frames(mp4, offs, out, run))
    compare_fn = compare_fn or same_picture
    old = notes_of(episode)
    by_key = {}
    for o in old:                      # the newest note of a key wins
        if o["key"]:
            by_key[o["key"]] = o
    by_frames = {(o["src"], tuple(o["frames"])): o for o in old}
    plans, todo = [], []
    for c in chunks:
        same = by_frames.get((src, tuple(c["frames"])))
        if same:
            plans.append({**c, "action": "reuse", "url": same["url"], "why": "the same source and frames"})
            continue
        cand = by_key.get(c["key"])
        if not cand:
            plans.append({**c, "action": "render", "why": "new or changed scenes"})
            continue
        if cand["src"] == src:
            plans.append({**c, "action": "reuse", "url": cand["url"], "why": "the same source; the scenes only moved on the timeline"})
            continue
        plans.append({**c, "action": "check", "url": cand["url"], "old_frames": cand["frames"]})
        todo.append(len(plans) - 1)
    if todo:
        want = []
        for i in todo:
            c = plans[i]
            length = c["frames"][1] - c["frames"][0] + 1
            want += [c["frames"][0] + o for o in sample_offsets(length)]
        shot = stills_fn(sorted(set(want)), os.path.join(work_dir, "new"))
        new_at = dict(zip(sorted(set(want)), shot)) if shot else {}
        for i in todo:
            c = plans[i]
            length = c["frames"][1] - c["frames"][0] + 1
            offs = sample_offsets(length)
            mp4 = os.path.join(work_dir, f"old-{c['n']:02d}.mp4")
            if not new_at:
                plans[i] = {**c, "action": "render", "why": "the new source's stills did not render"}
            elif not _download(c["url"], mp4, run):
                plans[i] = {**c, "action": "render", "why": "the old chunk is gone"}
            else:
                olds = frames_fn(mp4, offs, os.path.join(work_dir, f"old-{c['n']:02d}"))
                if not olds:
                    plans[i] = {**c, "action": "render", "why": "the old chunk's frames could not be read"}
                else:
                    worst = None
                    ok = True
                    for o, old_png in zip(offs, olds):
                        new_png = new_at.get(c["frames"][0] + o)
                        same, mean, peak = compare_fn(new_png, old_png) if new_png else (False, None, None)
                        if not same:
                            ok, worst = False, {"offset": o, "mean": mean, "peak": peak}
                            break
                    plans[i] = ({**c, "action": "reuse", "file": mp4, "why": f"the same picture at {len(offs)} frames (scenes only moved)"} if ok
                                else {**c, "action": "render", "why": f"the picture changed (frame {c['frames'][0] + worst['offset']})", "diff": worst})
            plans[i].pop("old_frames", None)
    return plans


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--scenes", required=True)
    p.add_argument("--frames", type=int, required=True, help="the video's total frames")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--max", type=int, default=1500)
    p.add_argument("--out")
    r = sub.add_parser("reuse")
    r.add_argument("--chunks", required=True)
    r.add_argument("--episode", required=True)
    r.add_argument("--project", required=True)
    r.add_argument("--composition", required=True)
    r.add_argument("--src", required=True)
    r.add_argument("--out")
    r.add_argument("--dir")
    n = sub.add_parser("note")
    n.add_argument("--chunk", type=int, required=True)
    n.add_argument("--of", type=int, required=True)
    n.add_argument("--frames", required=True)
    n.add_argument("--src", required=True)
    n.add_argument("--key", required=True)
    n.add_argument("--url", required=True)
    n.add_argument("--where", choices=["computer", "cloud"])
    a = ap.parse_args(argv)
    if a.cmd == "note":
        f = [int(x) for x in a.frames.split("-")]
        print(note(a.chunk, a.of, f, a.src, a.key, a.url, a.where))
        return 0
    if a.cmd == "plan":
        with open(a.scenes, encoding="utf-8") as fh:
            sc = scenes_of(json.load(fh))
        try:
            out = plan(sc, a.frames, a.fps, a.max)
        except ValueError as e:
            print(json.dumps({"error": str(e)}))
            return 1
    else:
        with open(a.chunks, encoding="utf-8") as fh:
            chunks = json.load(fh)
        with open(a.episode, encoding="utf-8") as fh:
            ep = json.load(fh)
        out = reuse(chunks, ep, a.project, a.composition, a.src, a.dir or tempfile.mkdtemp(prefix="chunks-"),
                    log=lambda m: print(m, file=sys.stderr))
        out = {"chunks": out, "reuse": sum(1 for c in out if c["action"] == "reuse"),
               "render": sum(1 for c in out if c["action"] == "render")}
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
