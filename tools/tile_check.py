#!/usr/bin/env python3
"""Find frames drawn as a repeated grid (2 Dec 2026: cloud renders of 2.5D Depth scenes came out as one piece of the
picture repeated over the whole frame; the person's own computer drew them right).

    python3 tools/tile_check.py video <chunk.mp4> [--every 0.25]    # exit 1 when any sampled frame is tiled
    python3 tools/tile_check.py frame <still.png>

4 Dec 2026: the repeated piece is 780 x 380 px at 1080p (not a third or a half of the frame: the old check looked only
for those and missed the Bezos video's hundreds of tiled frames), so any period is searched for: a frame is tiled when
some horizontal shift (1/8 to 6/10 of the width) AND some vertical shift (1/8 to 6/10 of the height) give almost the
same picture, measured against the frame's own contrast (tiled about 0.01 across and 0.2 down; a real frame 0.6 or
more). The cause: several tabs of ONE browser drawing a 3D space (ytch-render-agent renders a 2.5D Depth bundle with
one tab per browser since 4 Dec). A tiled chunk is rendered again with one tab (`--concurrency=1`); never shipped.

21 Dec 2026: a clean snow slope (flat white, one soft shade line across it, a regular dashed orange trail) was read
as tiled (shot L085a). Such a frame is the same along the slope for EVERY horizontal shift, and a soft edge gives a
vertical error that only grows with the shift, so both errors were small next to its tiny contrast. A real repeat is
a DIP: the error at the period is far below the error at other shifts (tiled 0.00-0.08 of the median shift's error;
smooth or one-way frames 0.27 or more) and lower than at a slightly smaller shift (a slope's best shift is simply the
smallest one searched). Both axes must show such a dip.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

SIZE = (160, 90)           # w, h
ACROSS, DOWN = 0.2, 0.4    # the most error a tiled frame shows for its best shift, across and down (/ contrast)
DIP = 0.25                 # the most error the best shift shows against the median shift's error (a real period dips)
BACK = 2                   # the best shift must beat the shift this many px smaller (else it is a slope, not a period)


def _err(g, axis, d):
    return float(np.abs(g[:, :-d] - g[:, d:]).mean() if axis == 1 else np.abs(g[:-d] - g[d:]).mean())


def _best(g, axis):
    """-> (error, shift, dip): the shift (1/8 to 6/10 of the axis) whose picture is closest to the frame's own, and
    whether that shift is a real period: a dip well below the other shifts and below a slightly smaller shift."""
    h, w = g.shape
    n = w if axis == 1 else h
    lo = max(2, n // 8)
    errs = [_err(g, axis, d) for d in range(lo, int(n * 0.6))]
    i = int(np.argmin(errs))
    e, d = errs[i], lo + i
    before = _err(g, axis, d - BACK) if d - BACK >= 1 else float("inf")
    dip = e <= DIP * float(np.median(errs)) and e < before
    return e, d, dip


def tiled(gray):
    """gray: H x W float array (any size) -> (dx, dy) the repeat in px of THIS frame when it is tiled, else 0."""
    import cv2
    g = cv2.resize(gray.astype(np.float32), SIZE, interpolation=cv2.INTER_AREA)
    contrast = float(np.abs(g - g.mean()).mean())
    if contrast < 2:                        # a flat frame (black, a fade) repeats trivially
        return 0
    ex, dx, dip_x = _best(g, 1)
    if ex / contrast >= ACROSS or not dip_x:
        return 0
    ey, dy, dip_y = _best(g, 0)
    if ey / contrast >= DOWN or not dip_y:
        return 0
    h, w = gray.shape[:2]
    return (round(dx * w / SIZE[0]), round(dy * h / SIZE[1]))


def check_frame(path):
    import cv2
    im = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if im is None:
        raise ValueError(f"{path} could not be read")
    return tiled(im)


def check_video(path, every=0.25):
    bad = []
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps=1/{every},scale=480:270", os.path.join(d, "f%05d.png")],
                       check=True, timeout=900)
        for i, fn in enumerate(sorted(os.listdir(d))):
            k = check_frame(os.path.join(d, fn))
            if k:
                bad.append({"t": round(i * every, 2), "repeat": f"{k[0] / 480:.0%} x {k[1] / 270:.0%} of the frame"})
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("video"); v.add_argument("path"); v.add_argument("--every", type=float, default=0.25)
    f = sub.add_parser("frame"); f.add_argument("path")
    a = ap.parse_args(argv)
    if a.cmd == "frame":
        k = check_frame(a.path)
        print(json.dumps({"tiled": bool(k), "repeat_px": list(k) if k else None}))
        return 1 if k else 0
    bad = check_video(a.path, a.every)
    print(json.dumps({"ok": not bad, "tiled_frames": len(bad), "first": bad[:5],
                      **({"do": "render this chunk again with one browser tab (--concurrency=1), or on the person's computer"} if bad else {})}))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
