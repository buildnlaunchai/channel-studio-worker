#!/usr/bin/env python3
"""Empty frames (4 Dec 2026): a frame with nothing on it but its background is never shown in a video or a sample.

    python3 tools/frame_check.py frame <still.png>
    python3 tools/frame_check.py stills <dir>              # every still of a storyboard / stills review
    python3 tools/frame_check.py video <video.mp4>         # the render: empty stretches longer than 1 s

How it measures: the frame is compared with a very blurred copy of itself (its background: a flat colour, a gradient,
a vignette), and edges are found; what differs from the background or has an edge is content. A frame whose content
covers less than 3 % of it is empty (the Bezos video's 0:48 frame: a dark gradient; 2:06: one short line of text).
It is the same for every channel and every look: a minimal look still has its subject on screen.

Exit 1 when something is empty. The video check leaves out the first 0.5 s (a fade in) and the last 3 s (the planned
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


def check_video(path, fps=2.0, head_s=0.5, tail_s=3.0):
    """-> [{start_s, end_s}] stretches longer than EMPTY_MAX_S where every frame is empty."""
    frames = _frames(path, fps)
    dur = len(frames) / fps
    empty = [content_share(f) < EMPTY_SHARE for f in frames]
    out, start = [], None
    for i, e in enumerate(empty + [False]):
        t = i / fps
        if e and head_s <= t <= dur - tail_s:
            start = t if start is None else start
        elif start is not None:
            if t - start > EMPTY_MAX_S:
                out.append({"start_s": round(start, 1), "end_s": round(t, 1)})
            start = None
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("frame"); f.add_argument("path")
    s = sub.add_parser("stills"); s.add_argument("dir")
    v = sub.add_parser("video"); v.add_argument("path")
    a = ap.parse_args(argv)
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
