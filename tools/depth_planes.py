#!/usr/bin/env python3
"""Look: 2.5D Depth (contract 29): the planes of a background.

A channel's backgrounds (tools/backgrounds.py: four plates a person made with our prompt) already come apart for
parallax; this maps them onto the depth stage's planes:

  sky -> far (0.15)   mid -> distant (0.35)   ground -> floor (sheared: the horizon at 0.35, the subject's feet at
  1.0)   fore -> foreground (1.4)            (the characters are the subject plane, 1.0)

A channel with only FLAT backgrounds (one picture: a kit's set, an older still, a single generated picture) gets its
planes faked from that one picture (`split`), because a flattened picture moved as one block never looks deep:

  1. the picture is fitted to 16:9 and its horizon found (the strongest run of horizontal edges in the middle band,
     where the ground meets the buildings);
  2. the SKY is what is connected to the top edge and close in color to each column's own sky;
  3. far.png = the whole picture with everything that is not sky painted over with the sky above it (a clean plate:
     no hole ever shows when the nearer planes slide), distant.png = the non-sky above the horizon (and a band
     below it, under the floor's soft edge), floor.png = the horizon down, with a soft top edge;
  4. a location.json (caparison.location/1, "synthetic": "split") like a real background's, so <DepthLocation> and
     <LocationScene> draw it the same way.

There is no foreground in one picture that could be cut out safely; the scene adds its own foreground pieces.

    python3 tools/depth_planes.py planes <folder>/location.json          # the planes of a location
    python3 tools/depth_planes.py split <picture> --out <dir> --key office [--name "The office"]
    python3 tools/depth_planes.py ensure <folder>                         # a one-picture location -> split in place
"""
import argparse
import json
import os
import sys

import numpy as np
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import backgrounds as bg  # noqa: E402
import depth_look as dl  # noqa: E402
import png_io  # noqa: E402

W, H = bg.W, bg.H
LAYER_PLANE = {"sky": "far", "mid": "distant", "middle": "middle", "ground": "floor", "fore": "foreground"}
SPLIT_SCHEMA = "split"


class PlaneError(ValueError):
    """A plain message (which picture, what is wrong)."""


def planes_of(loc):
    """A location (location.json) -> its planes back to front: [{id, file, plane, speed}] (+ the floor's horizon and
    feet). A layer of an unknown id is refused: a far piece must never sit on top of a near one."""
    out = []
    for L in loc.get("layers") or []:
        plane = (loc.get("planes") or {}).get(L.get("id")) or LAYER_PLANE.get(L.get("id"))
        if not plane:
            raise PlaneError(f"the layer {L.get('id')!r} of {loc.get('key')} has no depth plane")
        speed = dl.SPEED["distant"] if plane == "floor" else dl.SPEED[plane]
        out.append({"id": L["id"], "file": L["file"], "plane": plane, "speed": speed})
    order = ["far", "distant", "middle", "floor", "foreground"]
    out.sort(key=lambda p: order.index(p["plane"]))
    return {"planes": out, "floor": floor_of(loc), "flat": len(out) < 3}


def floor_of(loc):
    """The floor the subject stands on: the horizon and the feet row (parts of the height). The feet stand a little
    in front of the middle of the location's floor band."""
    hz = float(loc.get("horizon") or bg.FRAME_HORIZON)
    fl = loc.get("floor") or {}
    back, front = float(fl.get("back", hz + 0.06)), float(fl.get("front", 0.96))
    return {"horizon": round(hz, 4), "feet": round(back + 0.65 * (front - back), 4)}


# ── one flat picture -> planes ───────────────────────────────────────────────

def horizon_of(rgb):
    """The horizon row of a flat picture (part of the height): the topmost row between 35 % and 85 % of the height
    where a horizontal edge runs across most of the width (where the floor meets the walls or the buildings: a full
    width line, unlike an awning or a window sill). Else the strongest such row."""
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722])
    gy = np.abs(np.diff(ndi.gaussian_filter(lum, 1.5), axis=0))
    strong = gy > max(0.02, float(np.percentile(gy, 90)))
    cover = ndi.maximum_filter1d(strong.astype(float), 5, axis=0).mean(axis=1)   # a line may wander a row or two
    lo, hi = int(0.35 * len(cover)), int(0.85 * len(cover))
    rows = np.where(cover[lo:hi] >= 0.75)[0]
    y = lo + int(rows[0]) if len(rows) else lo + int(np.argmax(cover[lo:hi]))
    return (y + 1) / rgb.shape[0]


def sky_mask(rgb, horizon, tol=0.11):
    """The sky: pixels above the horizon, close in color to their column's own sky (the top rows), connected to the
    top edge. -> bool [h, w]."""
    h, w = rgb.shape[:2]
    top = np.median(rgb[: max(2, int(0.04 * h))], axis=0)                  # [w, 3]: each column's sky color
    top = ndi.uniform_filter1d(top, size=31, axis=0)
    # the sky darkens / brightens toward the horizon: compare with a vertical gradient fitted per column band
    dist = np.sqrt(((rgb - top[None, :, :]) ** 2).sum(axis=2))
    rowtol = tol + 0.12 * np.linspace(0, 1, h)[:, None]                    # more room lower down (the horizon glow)
    cand = dist < rowtol
    cand[int(horizon * h):] = False
    lab, _n = ndi.label(cand)
    keep = np.unique(lab[0][lab[0] > 0])
    sky = np.isin(lab, keep)
    return ndi.binary_closing(sky, iterations=2) & (np.arange(h)[:, None] < int(horizon * h))


def clean_far(rgb, sky):
    """The far plate: the picture with every non-sky pixel replaced by the sky of its row (the median sky color of
    that row; below the last sky row, the last one's), softened, so nothing behind a nearer plane is ever a hole and
    no bright spot (a moon) is smeared down."""
    h, w = rgb.shape[:2]
    fallback = np.median(rgb[: max(2, int(0.04 * h))].reshape(-1, 3), axis=0)
    rowsky = np.tile(fallback, (h, 1))
    last = fallback
    for y in range(h):
        if sky[y].sum() >= max(8, 0.02 * w):
            last = np.median(rgb[y][sky[y]], axis=0)
        rowsky[y] = last
    rowsky = ndi.gaussian_filter1d(rowsky, 8, axis=0)
    out = np.where(sky[..., None], rgb, rowsky[:, None, :])
    blur = ndi.gaussian_filter(out, sigma=(6, 6, 0))
    soft = ndi.gaussian_filter((~sky).astype(float), 3)[..., None]
    return np.clip(out * (1 - soft) + blur * soft, 0, 1)


def _feather(mask, sigma):
    return np.clip(ndi.gaussian_filter(mask.astype(float), sigma), 0, 1)


def split(picture, out_dir, key, name=None, words="", log=print):
    """One flat picture -> a location folder out_dir/<key>/ with far.png, distant.png, floor.png and location.json
    (caparison.location/1, synthetic "split"). -> (folder, location)."""
    if not bg.KEY_RE.match(key or ""):
        raise PlaneError("A location key is lowercase letters, digits and _, starting with a letter.")
    try:
        raw = png_io.read_rgba(picture).astype(np.float64) / 255.0
    except png_io.ImageError as e:
        raise PlaneError(f"The picture could not be read: {e}.")
    if raw.shape[0] < 200 or raw.shape[1] < 300:
        raise PlaneError(f"The picture is too small ({raw.shape[1]}x{raw.shape[0]}).")
    raw[..., 3] = 1.0
    img = bg._fit(raw)
    rgb = img[..., :3]
    hz = horizon_of(rgb)
    hy = int(round(hz * H))
    sky = sky_mask(rgb, hz)
    far = np.concatenate([clean_far(rgb, sky), np.ones((H, W, 1))], axis=2)
    rows = np.arange(H)[:, None]
    # distant: the non-sky above the horizon and a band below it (backs the floor's soft edge)
    band = int(0.06 * H)
    dmask = (~sky) & (rows < hy + band)
    da = _feather(dmask, 1.2) * np.clip((hy + band - rows) / (0.03 * H), 0, 1)
    distant = np.concatenate([rgb, da[..., None]], axis=2)
    # floor: the horizon down, its top edge soft over 3 % of the height
    fa = np.clip((rows - (hy - 0.01 * H)) / (0.03 * H), 0, 1) * np.ones((1, W))
    floor = np.concatenate([rgb, fa[..., None]], axis=2)
    folder = os.path.join(out_dir, key)
    os.makedirs(folder, exist_ok=True)
    for fn, a in (("far.png", far), ("distant.png", distant), ("floor.png", floor)):
        png_io.write_png(os.path.join(folder, fn), a)
    lum = float((rgb[sky] @ [0.2126, 0.7152, 0.0722]).mean()) if sky.any() else float((rgb @ [0.2126, 0.7152, 0.0722]).mean())
    night = lum < 0.3
    near_hz = rgb[max(0, hy - int(0.1 * H)):hy][sky[max(0, hy - int(0.1 * H)):hy]]
    fog_rgb = np.median(near_hz, axis=0) if len(near_hz) else np.median(rgb[:hy].reshape(-1, 3), axis=0)
    fog = "#%02x%02x%02x" % tuple(int(round(c * 255)) for c in fog_rgb)
    lights = bg.light_spots(distant) if night else []
    loc = {"schema": bg.SCHEMA, "key": key, "name": (name or key)[:60], "words": words, "size": [W, H], "synthetic": SPLIT_SCHEMA,
           "layers": [{"id": "sky", "file": "far.png", "depth": dl.SPEED["far"]}, {"id": "mid", "file": "distant.png", "depth": dl.SPEED["distant"]},
                      {"id": "ground", "file": "floor.png", "depth": 1.0}],
           "planes": {"sky": "far", "mid": "distant", "ground": "floor"},
           "horizon": round(hz, 4), "mid_bottom": round(hz, 4),
           "floor": {"back": round(hz + 0.12 * (1 - hz), 4), "front": round(1 - 0.06 * (1 - hz), 4)}, "fore": None,
           "fog": {"color": fog, "amount": 0.35 if night else 0.22}, "lights": lights, "night": night,
           "coverage": {"sky": round(float(sky.mean()), 3), "mid": round(float((da > 0.5).mean()), 3), "ground": round(float((fa > 0.5).mean()), 3)}}
    with open(os.path.join(folder, "location.json"), "w", encoding="utf-8") as fh:
        json.dump(loc, fh, indent=1)
    log(f"split {key}: horizon {loc['horizon']}, sky {loc['coverage']['sky']}, {len(lights)} light(s), fog {fog}")
    return folder, loc


def ensure(folder, log=print):
    """A location folder with fewer than three plates (a flat background) -> split its picture in place (the old
    location.json is kept as location.flat.json). A real four-plate background is left exactly as it is."""
    path = os.path.join(folder, "location.json")
    with open(path, encoding="utf-8") as fh:
        loc = json.load(fh)
    if len(loc.get("layers") or []) >= 3:
        return folder, loc, False
    src = (loc.get("layers") or [{}])[0].get("file") or "still.png"
    pic = os.path.join(folder, src)
    if not os.path.isfile(pic):
        raise PlaneError(f"the flat background {loc.get('key')} has no picture to split ({src})")
    os.replace(path, os.path.join(folder, "location.flat.json"))
    parent, key = os.path.split(os.path.normpath(folder))
    _f, new = split(pic, parent, key, loc.get("name"), loc.get("words", ""), log=log)
    return folder, new, True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("planes")
    a.add_argument("location")
    a = sub.add_parser("split")
    a.add_argument("picture")
    a.add_argument("--out", required=True)
    a.add_argument("--key", required=True)
    a.add_argument("--name")
    a.add_argument("--words", default="")
    a = sub.add_parser("ensure")
    a.add_argument("folder")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "planes":
            with open(args.location, encoding="utf-8") as fh:
                print(json.dumps(planes_of(json.load(fh)), indent=1))
        elif args.cmd == "split":
            folder, loc = split(args.picture, args.out, args.key, args.name, args.words)
            print(json.dumps({"folder": folder, "location": loc}, indent=1))
        elif args.cmd == "ensure":
            folder, loc, changed = ensure(args.folder)
            print(json.dumps({"folder": folder, "split": changed, "location": loc}, indent=1))
    except (PlaneError, bg.LocationError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 5
    return 0


if __name__ == "__main__":
    sys.exit(main())
