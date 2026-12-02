#!/usr/bin/env python3
"""Find frames drawn as a repeated grid (2 Dec 2026: cloud renders of 2.5D Depth scenes came out as the same picture in a
3 x 3 or 2 x 2 grid; the person's own computer drew them right).

    python3 tools/tile_check.py video <chunk.mp4> [--every 1.0]     # exit 1 when any sampled frame is tiled
    python3 tools/tile_check.py frame <still.png>

A tiled chunk is rendered again on the person's computer (render_on mine / any), or in the cloud with Chrome's
`--gl=swangle` (`npx remotion render … --gl=swangle`); never shipped.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

SIZE = (216, 120)          # w, h: divisible by 2 and 3
THRESH = 0.92              # normalized correlation of the frame with itself shifted by a tile, both ways


def _corr(a, b):
    a = a - a.mean()
    b = b - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 1e-6 else 0.0


def tiled(gray):
    """gray: H x W float array (any size) -> the tile count (2 or 3) when the frame repeats, else 0."""
    import cv2
    g = cv2.resize(gray.astype(np.float32), SIZE, interpolation=cv2.INTER_AREA)
    if g.std() < 4:                         # a flat frame (black, a fade) repeats trivially
        return 0
    h, w = g.shape
    for k in (3, 2):
        sx, sy = w // k, h // k
        cx = _corr(g[:, :-sx], g[:, sx:])
        cy = _corr(g[:-sy, :], g[sy:, :])
        if cx > THRESH and cy > THRESH:
            return k
    return 0


def check_frame(path):
    import cv2
    im = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if im is None:
        raise ValueError(f"{path} could not be read")
    return tiled(im)


def check_video(path, every=1.0):
    bad = []
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps=1/{every},scale=432:240", os.path.join(d, "f%05d.png")],
                       check=True, timeout=900)
        for i, fn in enumerate(sorted(os.listdir(d))):
            k = check_frame(os.path.join(d, fn))
            if k:
                bad.append({"t": round(i * every, 2), "grid": f"{k}x{k}"})
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("video"); v.add_argument("path"); v.add_argument("--every", type=float, default=1.0)
    f = sub.add_parser("frame"); f.add_argument("path")
    a = ap.parse_args(argv)
    if a.cmd == "frame":
        k = check_frame(a.path)
        print(json.dumps({"tiled": bool(k), "grid": f"{k}x{k}" if k else None}))
        return 1 if k else 0
    bad = check_video(a.path, a.every)
    print(json.dumps({"ok": not bad, "tiled_frames": len(bad), "first": bad[:5],
                      **({"do": "render this chunk again on the person's computer, or in the cloud with --gl=swangle"} if bad else {})}))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
