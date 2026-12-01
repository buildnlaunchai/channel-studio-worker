#!/usr/bin/env python3
"""The animation map of a painted place (Snowy Studio): where its picture should move, written ONCE per place and
reused by every video (location.json "life", drawn by <PlaceLife> / <SpaceLocation> in pipeline/motion life.tsx).

Claude looks at the picture and writes the spots: every lamp, window, torch, fire, flag, banner, curtain, tree or
bush, water, chimney, steam source, the falling snow or rain, dust in a light shaft. A spot is a box on the picture
(parts of its width and height, 0..1, as on the sheet's grid) and a kind:

    glow     a lamp, a lit window, a screen, a torch's halo, the moon      (breathes slowly, never flickers)
    flame    a fire, a torch, a candle, a forge, a fireplace               (tongues, sparks, glow)
    flag     a flag, a banner, a curtain, washing on a line                (the painting itself waves there)
    foliage  trees, bushes, grass, a vine                                  (the painting itself sways)
    water    a river, a lake, a puddle, a fountain                         (the painting itself ripples)
    smoke    a chimney, a fire's smoke, a smoking ruin
    steam    a kettle, a cup, a quench tub, a vent, hot springs
    embers   sparks over a fire, a forge, lava
    dust     motes in a light shaft or an old room
    snow / rain   weather (box = where it falls, often the whole picture)
    sparkle  magic, stars, glints
    rays     a light shaft from a window or a gap

    python3 tools/place_anim.py sheet <place folder> --out $W/sheet.png      # the picture with a 0.1 grid: LOOK at it
    python3 tools/place_anim.py auto <place folder> --out $W/auto.json       # a start: warm bright spots as glows
    python3 tools/place_anim.py check <anim.json>                            # the format (exit 1 with the problems)
    python3 tools/place_anim.py apply <place folder> <anim.json>             # into location.json "life"

anim.json: {"spots": [{"kind": "flame", "box": [0.44, 0.31, 0.12, 0.15], "note": "the forge fire",
            "color": "#ff9a3c", "strength": 0.8}, ...]}  — 3 to 16 spots, the ones that matter most; a spot's box
covers just the thing (a flag's cloth, not the pole). Then save the place again (tools/place_plates.py save).
"""
import argparse
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import png_io  # noqa: E402

SCHEMA = "place-life/1"
KINDS = ["glow", "flame", "flag", "foliage", "water", "smoke", "steam", "embers", "dust", "snow", "rain", "sparkle", "rays"]
MAX_SPOTS = 16
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class AnimError(ValueError):
    """A plain message."""


def problems(anim):
    out = []
    if not isinstance(anim, dict) or not isinstance(anim.get("spots"), list):
        return ['the file is {"spots": [...]}']
    spots = anim["spots"]
    if not spots:
        out.append("no spots: a place with nothing that moves still has light, air or weather (at least one)")
    if len(spots) > MAX_SPOTS:
        out.append(f"{len(spots)} spots: at most {MAX_SPOTS} (keep the ones that matter)")
    for i, s in enumerate(spots):
        tag = f"spot {i + 1}"
        if not isinstance(s, dict):
            out.append(f"{tag} is not an object")
            continue
        if s.get("kind") not in KINDS:
            out.append(f"{tag}: kind is one of {', '.join(KINDS)}")
        b = s.get("box")
        if not (isinstance(b, list) and len(b) == 4 and all(isinstance(v, (int, float)) for v in b)):
            out.append(f"{tag}: box is [x, y, w, h], parts of the picture (0..1)")
        else:
            x, y, w, h = b
            if not (0 <= x <= 1 and 0 <= y <= 1 and 0.005 <= w <= 1 and 0.005 <= h <= 1 and x + w <= 1.001 and y + h <= 1.001):
                out.append(f"{tag}: box {b} is not inside the picture (x, y, w, h in 0..1, w and h at least 0.005)")
        if "color" in s and s["color"] is not None and not COLOR_RE.match(str(s["color"])):
            out.append(f"{tag}: color is #rrggbb")
        if "strength" in s and not (isinstance(s["strength"], (int, float)) and 0 <= s["strength"] <= 1):
            out.append(f"{tag}: strength is 0..1")
        if "note" in s and len(str(s["note"])) > 120:
            out.append(f"{tag}: note is at most 120 characters")
    return out


def clean(anim):
    spots = []
    for s in anim["spots"][:MAX_SPOTS]:
        c = {"kind": s["kind"], "box": [round(float(v), 4) for v in s["box"]]}
        for k in ("color", "strength", "note"):
            if s.get(k) is not None:
                c[k] = round(float(s[k]), 3) if k == "strength" else str(s[k])[:120]
        spots.append(c)
    return {"schema": SCHEMA, "spots": spots}


def _base(folder):
    with open(os.path.join(folder, "location.json"), encoding="utf-8") as fh:
        loc = json.load(fh)
    p = os.path.join(folder, loc.get("base") or "base.png")
    if not os.path.isfile(p):
        raise AnimError(f"{p} is missing: run tools/place_depth.py make {folder} first")
    return loc, png_io.read_rgba(p).astype(np.float64) / 255.0


def sheet(folder, out):
    """The picture with a grid every 0.1 (thicker at 0.5), to read boxes off."""
    _loc, im = _base(folder)
    h, w = im.shape[:2]
    g = im.copy()
    for k in range(1, 10):
        t = 3 if k == 5 else 1
        x, y = int(k * w / 10), int(k * h / 10)
        g[:, max(0, x - t):x + t, :3] = g[:, max(0, x - t):x + t, :3] * 0.3 + np.array([1.0, 0.2, 0.6]) * 0.7
        g[max(0, y - t):y + t, :, :3] = g[max(0, y - t):y + t, :, :3] * 0.3 + np.array([1.0, 0.2, 0.6]) * 0.7
    g[..., 3] = 1
    png_io.write_png(out, g)
    return out


def auto(folder):
    """A start without eyes: warm, bright, small spots -> glows (lamps, windows, torches). Claude adds the rest."""
    from scipy import ndimage as ndi
    _loc, im = _base(folder)
    rgb = im[..., :3]
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722])
    warm = (rgb[..., 0] > rgb[..., 2] + 0.12) & (lum > max(0.55, float(np.percentile(lum, 98))))
    lab, n = ndi.label(ndi.binary_dilation(warm, iterations=4))
    spots = []
    h, w = lum.shape
    for sl in ndi.find_objects(lab)[:40]:
        if sl is None:
            continue
        ys, xs = sl
        bw, bh = (xs.stop - xs.start) / w, (ys.stop - ys.start) / h
        if bw * bh > 0.03 or bw < 0.004 or bh < 0.004:
            continue
        spots.append({"kind": "glow", "box": [round(xs.start / w, 4), round(ys.start / h, 4), round(max(bw, 0.01), 4), round(max(bh, 0.01), 4)],
                      "strength": 0.6, "note": "a warm light (auto)"})
    spots.sort(key=lambda s: -s["box"][2] * s["box"][3])
    return {"schema": SCHEMA, "spots": spots[:8]}


def apply(folder, anim):
    p = problems(anim)
    if p:
        raise AnimError("; ".join(p))
    path = os.path.join(folder, "location.json")
    with open(path, encoding="utf-8") as fh:
        loc = json.load(fh)
    loc["life"] = clean(anim)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(loc, fh, indent=1)
    return loc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheet"); s.add_argument("folder"); s.add_argument("--out", required=True)
    a = sub.add_parser("auto"); a.add_argument("folder"); a.add_argument("--out")
    c = sub.add_parser("check"); c.add_argument("file")
    p = sub.add_parser("apply"); p.add_argument("folder"); p.add_argument("file")
    x = ap.parse_args(argv)
    try:
        if x.cmd == "sheet":
            print(json.dumps({"sheet": sheet(x.folder, x.out)}))
            return 0
        if x.cmd == "auto":
            res = auto(x.folder)
            if x.out:
                with open(x.out, "w", encoding="utf-8") as fh:
                    json.dump(res, fh, indent=1)
            print(json.dumps(res, indent=1))
            return 0
        with open(x.file, encoding="utf-8") as fh:
            anim = json.load(fh)
        if x.cmd == "check":
            pr = problems(anim)
            print(json.dumps({"ok": not pr, "problems": pr}))
            return 0 if not pr else 1
        loc = apply(x.folder, anim)
        print(json.dumps({"key": loc.get("key"), "spots": len(loc["life"]["spots"])}))
        return 0
    except (AnimError, OSError, ValueError) as e:
        print(json.dumps({"error": str(e)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
