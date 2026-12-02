#!/usr/bin/env python3
"""Cut a painted set into WHOLE objects (2 Dec 2026): the painted pictures (OpenAI, FLUX.2, Nano Banana) get the same
kind of layers as a vector set, so nothing tears when the camera moves.

Slicing a painting by its depth map cut a pillar in two (half in one band, half in the next) and smeared what was
behind. Here YOU name the objects; each is cut out whole along its own edges, the picture behind it is painted in,
and it stands at one depth:

  1. `sheet`: look at the picture on a 0.1 grid (tools/place_anim.py sheet) and write $W/objects.json:
     [{"key": "pillar_left", "box": [x0, y0, x1, y1], "polygon": [[x, y], ...]?}] — 0-1 of the frame, 3-14 objects:
     the things the camera should move past (pillars, a throne, a table, a tree, a near wall corner), never the floor,
     the sky or a back wall. A polygon (its outline, 8-30 points) makes the cut exact; a box alone is refined too.
  2. `cut <place folder> --objects $W/objects.json`: each object's mask (your outline, refined to the painted edges
     with GrabCut, free, on the CPU), its depth (where it stands: the depth map at its lowest rows), the background
     with every object removed and painted in behind (OpenCV inpainting, free), the background split into soft
     depth layers like tools/place_depth.py (a floor and walls have no objects left to tear), and one layer per
     object at its own depth. location.json "depth" is the same format, so <SpaceLocation> draws it unchanged, and
     its grid gives effects on an object that object's depth: they move with it.
  3. Camera moves: what each object hides was painted in, but a big move shows a wide painted-in area. `cut`
     writes depth.max_move (the dolly/truck amount that keeps every revealed strip under ~6 % of the object's width);
     plan the moves under it.

    python3 tools/place_cut.py cut <place folder> --objects objects.json [--layers 6] [--no-model]
    python3 tools/place_cut.py check-objects objects.json
"""
import argparse
import json
import os
import sys

import numpy as np
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import place_depth as pd  # noqa: E402
import png_io  # noqa: E402

W, H = pd.W, pd.H
SCHEMA = "place-cut/1"
MAX_OBJECTS = 14


class CutError(ValueError):
    """A plain message."""


def check_objects(objs):
    probs = []
    if not isinstance(objs, list) or not objs:
        return ["objects.json is a list of {key, box, polygon?}"]
    if len(objs) > MAX_OBJECTS:
        probs.append(f"at most {MAX_OBJECTS} objects (the things the camera moves past)")
    seen = set()
    for i, o in enumerate(objs):
        w = f"object {i + 1}"
        if not isinstance(o, dict):
            probs.append(f"{w}: an object"); continue
        k = o.get("key")
        if not (isinstance(k, str) and k.strip()):
            probs.append(f"{w}: a key")
        elif k in seen:
            probs.append(f"{w}: key {k!r} twice")
        seen.add(k)
        b = o.get("box")
        if not (isinstance(b, list) and len(b) == 4 and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in b) and b[2] > b[0] and b[3] > b[1]):
            probs.append(f"{w} ({k}): box [x0, y0, x1, y1] in 0-1, x1 > x0, y1 > y0")
        pg = o.get("polygon")
        if pg is not None and not (isinstance(pg, list) and len(pg) >= 3 and all(isinstance(p, list) and len(p) == 2 for p in pg)):
            probs.append(f"{w} ({k}): polygon is 3+ [x, y] points in 0-1")
    return probs


def object_mask(rgb, obj):
    """-> a bool mask (H x W) of one object: its polygon (or box) refined to the painted edges with GrabCut."""
    import cv2
    x0, y0, x1, y1 = obj["box"]
    s = 0.5
    small = cv2.resize((rgb * 255).astype(np.uint8)[..., ::-1], (int(W * s), int(H * s)), interpolation=cv2.INTER_AREA)
    mask = np.full(small.shape[:2], cv2.GC_BGD, np.uint8)
    bx = (int(x0 * W * s), int(y0 * H * s), max(2, int((x1 - x0) * W * s)), max(2, int((y1 - y0) * H * s)))
    if obj.get("polygon"):
        poly = np.array([[int(px * W * s), int(py * H * s)] for px, py in obj["polygon"]], np.int32)
        inside = np.zeros_like(mask)
        cv2.fillPoly(inside, [poly], 1)
        ring = cv2.dilate(inside, np.ones((9, 9), np.uint8)) - cv2.erode(inside, np.ones((9, 9), np.uint8))
        mask[inside == 1] = cv2.GC_PR_FGD
        mask[cv2.erode(inside, np.ones((11, 11), np.uint8)) == 1] = cv2.GC_FGD
        mask[(ring == 1) & (inside == 0)] = cv2.GC_PR_BGD
        mode = cv2.GC_INIT_WITH_MASK
        rect = None
    else:
        x, y, w, h = bx
        mask[y:y + h, x:x + w] = cv2.GC_PR_FGD
        mode, rect = cv2.GC_INIT_WITH_RECT, bx
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(small, mask, rect, bgd, fgd, 4, mode)
    except cv2.error:
        pass   # a degenerate box: keep the outline as it is
    fg = np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    lab, n = ndi.label(fg)
    if n > 1:   # keep the biggest piece (an object is one thing)
        sizes = ndi.sum(fg, lab, range(1, n + 1))
        fg = (lab == (1 + int(np.argmax(sizes)))).astype(np.uint8)
    fg = ndi.binary_fill_holes(fg).astype(np.uint8)
    return cv2.resize(fg, (W, H), interpolation=cv2.INTER_LINEAR) > 0


def inpaint(rgb, hole):
    import cv2
    img = (np.clip(rgb, 0, 1) * 255).astype(np.uint8)[..., ::-1]
    m = (hole.astype(np.uint8)) * 255
    out = cv2.inpaint(img, m, 9, cv2.INPAINT_TELEA)
    return out[..., ::-1].astype(np.float64) / 255.0


def cut(folder, objects, n=6, use_model=True, log=print):
    probs = check_objects(objects)
    if probs:
        raise CutError("; ".join(probs))
    path = os.path.join(folder, "location.json")
    with open(path, encoding="utf-8") as fh:
        loc = json.load(fh)
    rgb = pd.base_picture(folder, loc)
    sess, why = pd._session() if use_model else (None, "the model was not asked for")
    disp, source = (pd.model_disparity(rgb, sess), "model") if sess is not None else \
        (pd.ground_disparity(rgb.shape, float(loc.get("horizon") or pd.bg.FRAME_HORIZON)), "ground")
    z, d_f = pd.to_z(disp, loc)
    masks, objs = [], []
    for o in objects:
        mk = object_mask(rgb, o)
        if mk.sum() < 200:
            log(f"cut {loc.get('key')}: {o['key']} gave no clear outline, left in the background")
            continue
        ys = np.where(mk.any(axis=1))[0]
        foot = mk.copy()
        foot[: int(ys.max() - 0.12 * (ys.max() - ys.min()))] = False      # its lowest rows: where it stands
        zo = float(np.median(z[foot])) if foot.any() else float(np.median(z[mk]))
        masks.append(mk)
        objs.append((o["key"], zo))
    union = np.zeros((H, W), bool)
    for mk in masks:
        union |= mk
    hole = ndi.binary_dilation(union, iterations=6)
    bg_rgb = inpaint(rgb, hole) if hole.any() else rgb
    # the background's depth where the objects were: continued from around them
    z_bg = z.copy()
    if hole.any():
        known = ~hole
        idx = ndi.distance_transform_edt(~known, return_distances=False, return_indices=True)
        z_bg = z[tuple(idx)]
        z_bg = np.where(hole, ndi.gaussian_filter(z_bg, 6), z)
    entries = []
    for i, (rgba, zc) in enumerate(pd.layers(bg_rgb, z_bg, n)):
        box = pd._box(rgba[..., 3]) if i > 0 else (0, 0, W, H)
        if box is None:
            continue
        x, y, w, h = box
        fn = f"d{i:02d}.png"
        png_io.write_png(os.path.join(folder, fn), rgba[y:y + h, x:x + w])
        entries.append({"file": fn, "z": round(zc, 1), "box": [x, y, w, h]})
    z_final = z_bg.copy()
    max_move = 0.8
    for (key, zo), mk in zip(objs, masks):
        a = ndi.gaussian_filter(mk.astype(float), 0.7)
        a = np.where(a > 0.02, np.clip(a * 1.15, 0, 1), 0.0)
        rgba = np.concatenate([rgb, a[..., None]], axis=2)
        x, y, w, h = pd._box(a)
        fn = f"o-{key}.png"
        png_io.write_png(os.path.join(folder, fn), rgba[y:y + h, x:x + w])
        entries.append({"file": fn, "z": round(zo, 1), "box": [x, y, w, h], "object": key})
        z_final = np.where(mk, zo, z_final)
        # the parallax between the object and what is behind it: keep the revealed strip under ~6 % of its width
        behind = float(np.median(z_bg[mk]))
        rel = abs(1.0 / (pd.P0 + zo) - 1.0 / (pd.P0 + behind)) * pd.P0
        if rel > 1e-4:
            max_move = min(max_move, max(0.15, 0.06 * w / W / rel * 4))
    entries.sort(key=lambda e: -e["z"])      # back to front
    gw, gh = pd.GRID
    grid = pd._resize(z_final, gh, gw, order=0)
    png_io.write_png(os.path.join(folder, "base.png"), np.concatenate([rgb, np.ones((H, W, 1))], axis=2))
    loc["base"] = "base.png"
    loc["depth"] = {"schema": pd.SCHEMA, "cut": SCHEMA, "source": source, "model": pd.MODEL_NAME if source == "model" else None,
                    "p0": pd.P0, "size": [W, H], "feet_row": round(pd.feet_row(loc), 4), "feet_disparity": round(d_f, 4),
                    "objects": [k for k, _ in objs], "max_move": round(max_move, 2),
                    "layers": entries, "grid": {"w": gw, "h": gh, "z": [round(float(v)) for v in grid.ravel()]}}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(loc, fh, indent=1)
    log(f"cut {loc.get('key')}: {len(objs)} objects, {len(entries)} layers, max move {loc['depth']['max_move']}")
    return loc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cut"); c.add_argument("folder"); c.add_argument("--objects", required=True)
    c.add_argument("--layers", type=int, default=6); c.add_argument("--no-model", action="store_true")
    k = sub.add_parser("check-objects"); k.add_argument("objects")
    a = ap.parse_args(argv)
    try:
        with open(a.objects, encoding="utf-8") as fh:
            objs = json.load(fh)
        if a.cmd == "check-objects":
            p = check_objects(objs)
            print(json.dumps({"ok": not p, "problems": p}))
            return 1 if p else 0
        loc = cut(a.folder, objs, max(3, min(12, a.layers)), not a.no_model)
        print(json.dumps({"key": loc.get("key"), "objects": loc["depth"]["objects"], "layers": len(loc["depth"]["layers"]),
                          "max_move": loc["depth"]["max_move"]}))
        return 0
    except (CutError, pd.DepthError, OSError, ValueError) as e:
        print(json.dumps({"error": str(e)}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
