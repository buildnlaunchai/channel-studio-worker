#!/usr/bin/env python3
"""Empty frames (4 Dec 2026): a frame with nothing on it but its background is never shown in a video or a sample.

    python3 tools/frame_check.py frame <still.png>
    python3 tools/frame_check.py stills <dir>              # every still of a storyboard / stills review
    python3 tools/frame_check.py video <video.mp4>         # the render: empty stretches longer than 1 s
    python3 tools/frame_check.py patch <video.mp4> --out <fixed.mp4>   # QC's last resort: fill every empty stretch

How it measures: the frame is compared with a very blurred copy of itself (its background: a flat colour, a gradient,
a vignette), and edges are found; what differs from the background or has an edge is content. A frame whose content
covers less than 3 % of it is empty (the Bezos video's 0:48 frame: a dark gradient; 2:06: one short line of text).
It is the same for every channel and every look: a minimal look still has its subject on screen.

Exit 1 when something is empty.

patch (6 Dec 2026: the Bezos video failed QC three times on empty frames): QC never fails a video for them. When the
real fix (the shot drawn again, its chunks rendered again) is not possible or did not work, `patch` fills each empty
stretch with the nearest frame that has content (before it, else after it) under a slow 4 % push, faded in and out
over 0.2 s; the sound is kept as it is. It checks the result again and says what it filled. The video check leaves out the first 0.5 s (a fade in) and the last 3 s (the planned
black end hold); a dip to black between scenes is shorter than 1 s and passes.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

EMPTY_SHARE = 0.03
EMPTY_MAX_S = 1.0
W, H = 320, 180


def _load(path):
    import png_io
    a = png_io.read_rgba(path)[..., :3]
    return a


def content_share(rgb):
    """The share of the frame (0-1) that is something other than its background."""
    import cv2
    a = np.asarray(rgb, dtype=np.float32)
    if a.max() > 1.5:
        a = a / 255.0
    a = cv2.resize(a, (W, H), interpolation=cv2.INTER_AREA)
    bg = cv2.resize(cv2.resize(a, (8, 5), interpolation=cv2.INTER_AREA), (W, H), interpolation=cv2.INTER_CUBIC)
    diff = np.abs(a - bg).max(axis=2)
    g = a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    edge = np.sqrt(gx * gx + gy * gy)
    mask = ((diff > 0.10) | (edge > 0.6)).astype(np.uint8)
    mask = cv2.dilate(mask, np.ones((3, 3), np.uint8))
    return float(mask.mean())


def is_empty(rgb):
    return content_share(rgb) < EMPTY_SHARE


def check_stills(folder):
    """-> [{still, share}] of the empty ones."""
    out = []
    for fn in sorted(os.listdir(folder)):
        if not fn.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
            continue
        try:
            share = content_share(_load(os.path.join(folder, fn)))
        except Exception as e:  # noqa: BLE001 - an unreadable still is named, not fatal
            out.append({"still": fn, "share": None, "error": str(e)[:200]})
            continue
        if share < EMPTY_SHARE:
            out.append({"still": fn, "share": round(share, 4)})
    return out


def _frames(path, fps):
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps={fps},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True, timeout=1800).stdout
    n = len(raw) // (W * H * 3)
    return np.frombuffer(raw[: n * W * H * 3], dtype=np.uint8).reshape(n, H, W, 3)


def stretches(empty, fps, head_s=0.5, tail_s=3.0, max_s=EMPTY_MAX_S):
    """empty: one bool per sample at fps -> [{start_s, end_s}] runs of empty samples longer than max_s."""
    dur = len(empty) / fps
    out, start = [], None
    for i, e in enumerate(list(empty) + [False]):
        t = i / fps
        if e and head_s <= t <= dur - tail_s:
            start = t if start is None else start
        elif start is not None:
            if t - start > max_s:
                out.append({"start_s": round(start, 1), "end_s": round(t, 1)})
            start = None
    return out


def check_video(path, fps=2.0, head_s=0.5, tail_s=3.0):
    """-> [{start_s, end_s}] stretches longer than EMPTY_MAX_S where every frame is empty."""
    frames = _frames(path, fps)
    return stretches([content_share(f) < EMPTY_SHARE for f in frames], fps, head_s, tail_s)


def _probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate:format=duration", "-of", "json", path],
                       check=True, capture_output=True, text=True)
    d = json.loads(r.stdout)
    st = d["streams"][0]
    num, _, den = st["r_frame_rate"].partition("/")
    return int(st["width"]), int(st["height"]), float(num) / float(den or 1), float(d["format"]["duration"])


def _grab(path, t, out):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, t):.3f}", "-i", path, "-frames:v", "1", out],
                   check=True, capture_output=True, timeout=120)
    return out


def source_time(path, start_s, end_s, dur, tmp, look=(0.3, 0.8, 1.5, 3.0)):
    """The nearest moment with content: just before the stretch, else just after it. None when there is none near."""
    tries = [start_s - d for d in look] + [end_s + d for d in look]
    for t in tries:
        if not 0 <= t < dur - 0.05:
            continue
        p = _grab(path, t, os.path.join(tmp, f"src-{t:.2f}.png"))
        if not is_empty(_load(p)):
            return t, p
    return None


def patch(path, out, stretches_=None, run=subprocess.run):
    """Fill every empty stretch with the nearest frame that has content (a slow push, soft edges). -> report."""
    found = check_video(path) if stretches_ is None else stretches_
    if not found:
        if os.path.abspath(path) != os.path.abspath(out):
            import shutil
            shutil.copyfile(path, out)
        return {"ok": True, "filled": [], "left": []}
    w, h, fps, dur = _probe(path)
    tmp = tempfile.mkdtemp(prefix="ytch-patch-")
    inputs, chains, filled, left = ["-i", path], [], [], []
    last = "[0:v]"
    for k, st in enumerate(found):
        s0, s1 = float(st["start_s"]) - 0.25, float(st["end_s"]) + 0.25     # a little over each edge
        s0, s1 = max(0.0, s0), min(dur, s1)
        src = source_time(path, float(st["start_s"]), float(st["end_s"]), dur, tmp)
        if not src:
            left.append(st)
            continue
        t_src, img = src
        d = s1 - s0
        n = max(1, int(round(d * fps)))
        inputs += ["-loop", "1", "-framerate", f"{fps:g}", "-t", f"{d:.3f}", "-i", img]
        idx = sum(1 for x in inputs if x == "-i") - 1
        fade = min(0.2, d / 4)
        chains.append(f"[{idx}:v]scale={w * 2}:{h * 2},zoompan=z='1+0.04*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                      f":d=1:s={w}x{h}:fps={fps:g},format=yuva420p,fade=in:st=0:d={fade:.2f}:alpha=1,"
                      f"fade=out:st={d - fade:.2f}:d={fade:.2f}:alpha=1,setpts=PTS-STARTPTS+{s0:.3f}/TB[f{k}]")
        nxt = f"[v{k}]"
        chains.append(f"{last}[f{k}]overlay=eof_action=pass:enable='between(t,{s0:.3f},{s1:.3f})'{nxt}")
        last = nxt
        filled.append({**st, "from_s": round(t_src, 2)})
    try:
        if not filled:
            return {"ok": False, "filled": [], "left": left, "message": "no frame with content near the empty stretches"}
        cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chains), "-map", last, "-map", "0:a?",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "copy",
               "-movflags", "+faststart", out]
        r = run(cmd, capture_output=True, text=True, timeout=7200)
        if r.returncode != 0:
            return {"ok": False, "filled": [], "left": found, "message": (r.stderr or "")[-400:]}
        again = check_video(out)
        return {"ok": not again, "filled": filled, "left": left + again}
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("frame"); f.add_argument("path")
    s = sub.add_parser("stills"); s.add_argument("dir")
    v = sub.add_parser("video"); v.add_argument("path")
    p = sub.add_parser("patch"); p.add_argument("path"); p.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "patch":
        rep = patch(a.path, a.out)
        print(json.dumps(rep, indent=1))
        return 0 if rep["ok"] else 1
    if a.cmd == "frame":
        share = content_share(_load(a.path))
        print(json.dumps({"empty": share < EMPTY_SHARE, "content_share": round(share, 4)}))
        return 1 if share < EMPTY_SHARE else 0
    if a.cmd == "stills":
        bad = check_stills(a.dir)
        print(json.dumps({"ok": not bad, "empty": bad,
                          **({"do": "put the shot's subject, chart, document or people in these frames (nothing but a "
                                    "background is never shown), shoot the stills again"} if bad else {})}, indent=1))
        return 1 if bad else 0
    bad = check_video(a.path)
    print(json.dumps({"ok": not bad, "empty_stretches": bad,
                      **({"do": "fill these moments (the scene's subject on screen from its first frame), render again"} if bad else {})}, indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
