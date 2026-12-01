#!/usr/bin/env python3
"""Real depth for a painted place (Snowy Studio): one picture -> a depth map -> depth layers that move like a 3D photo.

A painted place (an OpenAI Place, any one-picture background) has no layers of its own. Cutting it on a horizon line
tore it (nothing is painted behind its walls and tables). This gives it REAL depth instead:

  1. the depth of every pixel: Depth Anything V2 Small (Apache-2.0, tools/models/depth-anything-v2-small-q8.onnx,
     run with onnxruntime on the CPU, a few seconds; installed with pip once when missing). Without the model or
     onnxruntime, a ground-plane depth from the place's horizon (the floor recedes, everything above it is far):
     still right for the floor and the feet, never a failure;
  2. that depth turned into distances for <DepthSpace> (px at 1920 wide): the row where people's feet stand is the
     subject plane (z 0), the farthest thing about z 6000, things in front of the people negative;
  3. N depth LAYERS (back to front, overlapping soft bands in inverse depth, so a continuous floor never shows a
     seam): each holds the picture where it is at that depth, and behind every nearer thing, within a margin, the
     picture continued from what is at its own depth or farther (filled), so a camera move reveals painted-looking
     background, never a hole. The back layer covers the whole frame. Stacked at rest they ARE the picture;
  4. location.json gets "depth": {layers [{file, z, box}], grid (z on a 48 x 27 grid, for placing people and
     effects), p0, source, model} and "base": "base.png" (the picture fitted to 16:9, for <PlaceLife>).

    python3 tools/place_depth.py make <place folder> [--layers 10] [--no-model]     # -> location.json "depth"
    python3 tools/place_depth.py check <place folder>                               # the files are there and sane
    python3 tools/place_depth.py where <place folder> --x 0.5 --y 0.88              # the z at a point (feet)

Then draw it with <SpaceLocation place base> inside <DepthSpace painted="depth" horizon={placeHorizon(place)}>, people
with placeOn(place, x, y) (pipeline/motion space.tsx): their feet stay on the painted floor in every move.
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import backgrounds as bg  # noqa: E402
import png_io  # noqa: E402

W, H = bg.W, bg.H
MODEL = os.path.join(HERE, "models", "depth-anything-v2-small-q8.onnx")
MODEL_NAME = "depth-anything-v2-small (q8, Apache-2.0)"
SCHEMA = "place-depth/1"
P0 = round(W * 0.9)            # BASE_P(1920) in pipeline/motion space-math.ts
Z_FAR = 6000.0                 # the farthest thing (the sky, distant mountains)
Z_NEAR = -0.55 * P0            # the nearest thing we allow (in front of the people, never through the lens)
GRID = (48, 27)
MARGIN = 0.035                 # how far (part of the width) a layer continues behind nearer things
MEAN, STD = np.array([0.485, 0.456, 0.406]), np.array([0.229, 0.224, 0.225])


class DepthError(ValueError):
    """A plain message (which place, what is wrong)."""


# ── the depth of each pixel ──────────────────────────────────────────────────

def _session():
    try:
        import onnxruntime as ort  # noqa: F401
    except ImportError:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--break-system-packages", "onnxruntime"],
                           capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            return None, "onnxruntime could not be installed"
        try:
            import onnxruntime as ort  # noqa: F401
        except ImportError:
            return None, "onnxruntime could not be loaded"
    import onnxruntime as ort
    if not os.path.isfile(MODEL):
        return None, "the depth model is not in tools/models"
    try:
        return ort.InferenceSession(MODEL, providers=["CPUExecutionProvider"]), None
    except Exception as e:  # noqa: BLE001 — a broken model file: the ground-plane depth
        return None, f"the depth model could not be loaded ({str(e)[:80]})"


def _resize(a, h, w, order=1):
    return np.stack([ndi.zoom(a[..., c], (h / a.shape[0], w / a.shape[1]), order=order, mode="nearest", grid_mode=True)
                     for c in range(a.shape[2])], axis=2) if a.ndim == 3 else \
        ndi.zoom(a, (h / a.shape[0], w / a.shape[1]), order=order, mode="nearest", grid_mode=True)


def model_disparity(rgb, sess):
    """Depth Anything V2: relative inverse depth (bigger = nearer), the picture's size, 0..1."""
    h = 518
    w = int(round(h * rgb.shape[1] / rgb.shape[0] / 14)) * 14
    x = (_resize(rgb, h, w) - MEAN) / STD
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    name = sess.get_inputs()[0].name
    out = np.asarray(sess.run(None, {name: x})[0], dtype=np.float64)
    out = out.reshape(out.shape[-2], out.shape[-1])
    d = _resize(out, rgb.shape[0], rgb.shape[1])
    lo, hi = np.percentile(d, 1), np.percentile(d, 99.5)
    return np.clip((d - lo) / max(1e-6, hi - lo), 0, 1)


def ground_disparity(shape, horizon):
    """No model: a flat floor below the horizon (inverse depth grows linearly with the row, as on a real floor), the
    rest far away. Right for the floor and the feet; walls and props get the depth of the floor below them."""
    h, w = shape[:2]
    y = (np.arange(h) + 0.5) / h
    d = np.clip((y - horizon) / max(0.05, 1 - horizon), 0, 1) * 0.92 + 0.04
    return np.tile(d[:, None], (1, w))


# ── inverse depth -> distances (px at 1920 wide) ─────────────────────────────

def feet_row(loc):
    hz = float(loc.get("horizon") or bg.FRAME_HORIZON)
    fl = loc.get("floor") or {}
    back, front = float(fl.get("back", hz + 0.06)), float(fl.get("front", 0.96))
    return back + 0.65 * (front - back)


def to_z(disp, loc):
    """Inverse depth d (0 far .. 1 near) -> z: 1/(P0+z) = a*d + b, the feet row's d at z 0, d 0 at Z_FAR."""
    h, w = disp.shape
    yf = int(np.clip(feet_row(loc), 0.3, 0.98) * h)
    band = disp[max(0, yf - 3):yf + 4, int(0.25 * w):int(0.75 * w)]
    d_f = float(np.clip(np.median(band), 0.15, 0.97))
    b = 1.0 / (P0 + Z_FAR)
    a = (1.0 / P0 - b) / d_f
    dist = 1.0 / np.maximum(a * disp + b, 1e-9)
    return np.clip(dist - P0, Z_NEAR, Z_FAR), d_f


# ── layers ────────────────────────────────────────────────────────────────────

def fill(rgb, known):
    """Push-pull fill: the unknown pixels continued smoothly from the known ones (no hole, no hard edge)."""
    levels = []
    c, k = rgb * known[..., None], known.astype(np.float64)
    while min(c.shape[:2]) > 4:
        levels.append((c, k))
        hh, ww = (c.shape[0] // 2) * 2, (c.shape[1] // 2) * 2
        c2 = c[:hh, :ww].reshape(hh // 2, 2, ww // 2, 2, 3).sum(axis=(1, 3))
        k2 = k[:hh, :ww].reshape(hh // 2, 2, ww // 2, 2).sum(axis=(1, 3))
        c, k = c2, k2
    est = c / np.maximum(k, 1e-9)[..., None]
    if (k <= 0).all():
        est[:] = rgb.reshape(-1, 3).mean(axis=0)
    for c0, k0 in reversed(levels):
        up = _resize(est, c0.shape[0], c0.shape[1])
        here = c0 / np.maximum(k0, 1e-9)[..., None]
        wgt = np.clip(k0, 0, 1)[..., None]
        est = here * wgt + up * (1 - wgt)
    return est


def layers(rgb, z, n=10):
    """-> [(rgba, z_center)] back to front. Bands are soft triangles in inverse depth (they overlap, so the floor
    blends across bands); the alpha of each is its share of what is at or behind it, so the stack at rest is the
    picture exactly. Each layer also continues behind nearer things within MARGIN, filled from its own depth."""
    inv = 1.0 / (P0 + z)                                   # inverse distance: uniform steps = uniform parallax
    lo, hi = float(inv.min()), float(inv.max())
    centers = np.linspace(lo, hi, n)
    step = max(1e-12, centers[1] - centers[0]) if n > 1 else 1.0
    wts = [np.clip(1 - np.abs(inv - c) / step, 0, 1) for c in centers]
    wts[0] = np.where(inv <= centers[0], 1.0, wts[0])
    wts[-1] = np.where(inv >= centers[-1], 1.0, wts[-1])
    cum = np.zeros_like(inv)
    out = []
    small = (H // 4, W // 4)
    for i, (c, w8) in enumerate(zip(centers, wts)):
        cum = cum + w8
        alpha = np.where(cum > 1e-6, w8 / np.maximum(cum, 1e-6), 0.0)
        if i == 0:
            alpha = np.ones_like(alpha)
        own = w8 > 0.02                                    # this layer's pixels
        behind_ok = inv <= c + step                        # at this depth or farther: the source for the fill
        nearer = inv > c + step
        # the margin behind nearer things, next to this layer's own pixels
        own_s = _resize(own.astype(float), *small) > 0.5
        dist = ndi.distance_transform_edt(~own_s) * 4
        margin = _resize(dist, H, W) <= MARGIN * W
        cover = (nearer & margin) if i > 0 else np.ones_like(own)
        if i == 0 or cover.any():
            src = behind_ok if behind_ok.mean() > 0.002 else own
            filled = fill(rgb, src)
            col = np.where(src[..., None], rgb, filled)
        else:
            col = rgb
        a = np.maximum(alpha, cover.astype(float) * (i > 0))
        a = np.where(own | cover, a, 0.0) if i > 0 else a
        if i > 0:
            a = np.clip(ndi.gaussian_filter(a, 0.8), 0, 1) * (a > 0.003)
        rgba = np.concatenate([np.clip(col, 0, 1), a[..., None]], axis=2)
        zc = float(np.clip(1.0 / c - P0, Z_NEAR, Z_FAR))
        out.append((rgba, zc))
    return out


def _box(alpha, pad=2):
    ys, xs = np.where(alpha > 0.003)
    if not len(ys):
        return None
    y0, y1 = max(0, ys.min() - pad), min(alpha.shape[0], ys.max() + 1 + pad)
    x0, x1 = max(0, xs.min() - pad), min(alpha.shape[1], xs.max() + 1 + pad)
    return int(x0), int(y0), int(x1 - x0), int(y1 - y0)


# ── the place folder ─────────────────────────────────────────────────────────

def base_picture(folder, loc):
    """The place's picture at 16:9 (1920 x 1080): still.png fitted as the split fitted it, else the plates stacked."""
    still = os.path.join(folder, "still.png")
    if os.path.isfile(still):
        raw = png_io.read_rgba(still).astype(np.float64) / 255.0
        raw[..., 3] = 1.0
        return bg._fit(raw)[..., :3]
    acc = None
    for L in loc.get("layers") or []:
        p = os.path.join(folder, L["file"])
        if not os.path.isfile(p):
            continue
        im = png_io.read_rgba(p).astype(np.float64) / 255.0
        if im.shape[:2] != (H, W):
            im = bg._fit(im)
        acc = im[..., :3] if acc is None else acc * (1 - im[..., 3:4]) + im[..., :3] * im[..., 3:4]
    if acc is None:
        raise DepthError(f"the place {loc.get('key')} has no picture (still.png or plates)")
    return acc


def make(folder, n=10, use_model=True, log=print):
    path = os.path.join(folder, "location.json")
    try:
        with open(path, encoding="utf-8") as fh:
            loc = json.load(fh)
    except (OSError, ValueError) as e:
        raise DepthError(f"{path} could not be read ({e})")
    rgb = base_picture(folder, loc)
    sess, why = _session() if use_model else (None, "the model was not asked for")
    if sess is not None:
        disp, source = model_disparity(rgb, sess), "model"
    else:
        disp, source = ground_disparity(rgb.shape, float(loc.get("horizon") or bg.FRAME_HORIZON)), "ground"
        log(f"depth {loc.get('key')}: ground-plane depth ({why})")
    z, d_f = to_z(disp, loc)
    png_io.write_png(os.path.join(folder, "base.png"), np.concatenate([rgb, np.ones((H, W, 1))], axis=2))
    vis = 1 - (z - Z_NEAR) / (Z_FAR - Z_NEAR)
    png_io.write_png(os.path.join(folder, "depth.png"), np.concatenate([np.repeat(vis[..., None], 3, 2), np.ones((H, W, 1))], axis=2))
    entries = []
    for i, (rgba, zc) in enumerate(layers(rgb, z, n)):
        box = _box(rgba[..., 3]) if i > 0 else (0, 0, W, H)
        if box is None:
            continue
        x, y, w, h = box
        fn = f"d{i:02d}.png"
        png_io.write_png(os.path.join(folder, fn), rgba[y:y + h, x:x + w])
        entries.append({"file": fn, "z": round(zc, 1), "box": [x, y, w, h]})
    gw, gh = GRID
    grid = _resize(z, gh, gw, order=1)
    loc["base"] = "base.png"
    loc["depth"] = {"schema": SCHEMA, "source": source, "model": MODEL_NAME if source == "model" else None, "p0": P0,
                    "size": [W, H], "feet_row": round(feet_row(loc), 4), "feet_disparity": round(d_f, 4),
                    "layers": entries, "grid": {"w": gw, "h": gh, "z": [round(float(v)) for v in grid.ravel()]}}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(loc, fh, indent=1)
    log(f"depth {loc.get('key')}: {source}, {len(entries)} layers, z {round(float(z.min()))}..{round(float(z.max()))}")
    return loc


def where(loc, x, y):
    g = loc["depth"]["grid"]
    gx = min(g["w"] - 1, max(0, int(x * g["w"])))
    gy = min(g["h"] - 1, max(0, int(y * g["h"])))
    return g["z"][gy * g["w"] + gx]


def check(folder):
    with open(os.path.join(folder, "location.json"), encoding="utf-8") as fh:
        loc = json.load(fh)
    d = loc.get("depth")
    problems = []
    if not d or d.get("schema") != SCHEMA:
        return [f"{loc.get('key')}: no depth (run place_depth.py make)"]
    if not d.get("layers"):
        problems.append("no depth layers")
    for L in d.get("layers") or []:
        if not os.path.isfile(os.path.join(folder, L["file"])):
            problems.append(f"{L['file']} is missing")
    if len((d.get("grid") or {}).get("z") or []) != GRID[0] * GRID[1]:
        problems.append("the depth grid is not 48 x 27")
    if not os.path.isfile(os.path.join(folder, loc.get("base") or "base.png")):
        problems.append("base.png is missing")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("folder")
    m.add_argument("--layers", type=int, default=10)
    m.add_argument("--no-model", action="store_true")
    c = sub.add_parser("check")
    c.add_argument("folder")
    w = sub.add_parser("where")
    w.add_argument("folder")
    w.add_argument("--x", type=float, required=True)
    w.add_argument("--y", type=float, required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "make":
            loc = make(a.folder, max(3, min(16, a.layers)), not a.no_model)
            print(json.dumps({"key": loc.get("key"), "source": loc["depth"]["source"], "layers": len(loc["depth"]["layers"])}))
            return 0
        if a.cmd == "check":
            p = check(a.folder)
            print(json.dumps({"ok": not p, "problems": p}))
            return 0 if not p else 1
        with open(os.path.join(a.folder, "location.json"), encoding="utf-8") as fh:
            print(json.dumps({"z": where(json.load(fh), a.x, a.y)}))
        return 0
    except DepthError as e:
        print(json.dumps({"error": str(e)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
