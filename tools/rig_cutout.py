#!/usr/bin/env python3
"""Cut a rig character's pieces out of its art sheets (a "rig" library, ADDING_A_LIBRARY.md).

    python3 tools/rig_cutout.py inventory <library> <character>   # every piece found per sheet (bounding boxes) + a labeled contact sheet
    python3 tools/rig_cutout.py cut <library> <character>         # cutout.json -> pieces/<piece>.png (transparent, full resolution)
    python3 tools/rig_cutout.py thumbs <library> <character>      # thumbs/<view>.png: each view at rest, for the Hub's builder
    python3 tools/rig_cutout.py check <library> <character>       # every piece cutout.json names has been cut

A rig character's art is drawn on plain white sheets (one picture per body
part, as `kits/libraries/<library>/<character>/source/*.png`, copied
unchanged). `cutout.json` names each piece: its sheet, its box, and whether
its skin is matched to the reference sheet. Cutting is deterministic:

  - the background is the white that touches the box's border (a flood
    fill), so white inside the art (eye whites, teeth, a paper clip) stays;
  - the edge band (a few pixels next to the background) is un-matted against
    the art's own outline ink: each edge pixel's alpha is how much ink it
    holds, and its color is the ink without the white, so the dark outline
    is kept, anti-aliased, with no white halo;
  - skin is matched to the reference sheet: pixels that read as skin are
    scaled, channel by channel, from the sheet's skin median to the
    reference's (shading and lines keep their ratios).

The pieces keep the sheets' full resolution; the rig (rig.json) places each
one with its own scale. Pillow is needed only here (an authoring tool, run
when a character is added); the image math is numpy and scipy, and the tests
call it on arrays.
"""
import json
import os
import sys

import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rig_library as rl  # noqa: E402

BG_MIN = 236          # a pixel whose darkest channel is at least this, touching the border, is background
BAND = 3              # edge band width in px (un-matted against the ink)
PAD = 6               # transparent margin kept around every piece


class CutError(ValueError):
    """A sheet or piece that cannot be cut; the message says what to fix."""


def background(rgb, bg_min=BG_MIN):
    """bool [h, w]: the white that touches the image border (holes of white inside the art stay)."""
    white = rgb.min(axis=2) >= bg_min
    lab, _ = ndi.label(white)
    edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    edge = edge[edge > 0]
    return np.isin(lab, edge)


def ink_color(rgb, fg):
    """The art's outline ink: the median of its darkest foreground pixels."""
    lum = rgb.mean(axis=2)
    dark = fg & (lum < np.percentile(lum[fg], 4) + 1) if fg.any() else fg
    if dark.sum() < 10:
        return np.array([30.0, 24.0, 22.0])
    return np.median(rgb[dark], axis=0)


def unmatte(rgb, bg, band=BAND, ink=None):
    """RGB on white + background mask -> float RGBA (0-1).

    Inside the art (more than `band` px from the background) alpha is 1 and the
    color is untouched. In the band and in the background, alpha is the ink
    coverage: max over channels of (255 - c) / (255 - ink), so a pixel halfway
    between the outline and the paper is half opaque; its color is what is left
    once the white is taken out. Pure paper gets alpha 0."""
    rgb = rgb.astype(np.float64)
    fg = ~bg
    if ink is None:
        ink = ink_color(rgb, fg)
    dist = ndi.distance_transform_edt(fg)               # px from the background
    near = (dist <= band)                                # the band and the background itself
    denom = np.maximum(255.0 - ink, 1.0)
    cover = np.clip(((255.0 - rgb) / denom).max(axis=2), 0.0, 1.0)
    alpha = np.where(near, cover, 1.0)
    alpha[bg & (rgb.min(axis=2) >= 250)] = 0.0
    a = np.maximum(alpha, 1e-6)[..., None]
    col = np.where(near[..., None], np.clip((rgb - (1.0 - a) * 255.0) / a, 0, 255), rgb)
    # an almost transparent pixel takes the ink's color (no bright fringe when scaled down)
    faint = (alpha < 0.08)[..., None]
    col = np.where(faint, ink[None, None, :], col)
    out = np.concatenate([col / 255.0, alpha[..., None]], axis=2)
    return out


def skin_mask(rgb):
    """Soft 0-1 weight: how much a pixel reads as skin (warm, mid-light, r > g > b)."""
    r, g, b = (rgb[..., i].astype(np.float64) for i in range(3))
    hard = (r > 120) & (r - g > 22) & (g - b > 8) & (r - b > 40) & (g > 70) & (b > 40)
    # not the coat's mustard (high r and g, low b) nor the boots' brown (dark)
    mustard = (g > 120) & (b < 70)
    w = (hard & ~mustard).astype(np.float64)
    return ndi.uniform_filter(w, 3)


def skin_median(rgb, mask=None):
    m = (skin_mask(rgb) > 0.99) if mask is None else mask
    if m.sum() < 50:
        return None
    return np.median(rgb[m].astype(np.float64), axis=0)


def match_skin(rgba, src, dst):
    """Scale skin pixels from the sheet's skin median `src` to the reference's `dst` (RGBA floats 0-1)."""
    rgb = rgba[..., :3] * 255.0
    w = skin_mask(rgb)[..., None] * (rgba[..., 3:4] > 0.5)
    ratio = (np.asarray(dst, float) / np.maximum(np.asarray(src, float), 1.0))[None, None, :]
    out = rgb * (1 - w) + np.clip(rgb * ratio, 0, 255) * w
    return np.concatenate([out / 255.0, rgba[..., 3:4]], axis=2)


def coat_mask(rgb):
    """bool: the coat's mustard (warm, light, low blue: not skin, not the brown boots)."""
    r, g, b = (rgb[..., i].astype(np.float64) for i in range(3))
    return (r > 120) & (g > 80) & (b < 110) & (r - b > 80) & (g - b > 45)


def match_coat(rgba, src, dst):
    """Scale the coat's mustard from the piece's median `src` to the reference's `dst` (RGBA floats 0-1)."""
    rgb = rgba[..., :3] * 255.0
    w = ndi.uniform_filter(coat_mask(rgb).astype(np.float64), 3)[..., None] * (rgba[..., 3:4] > 0.5)
    ratio = (np.asarray(dst, float) / np.maximum(np.asarray(src, float), 1.0))[None, None, :]
    out = rgb * (1 - w) + np.clip(rgb * ratio, 0, 255) * w
    return np.concatenate([out / 255.0, rgba[..., 3:4]], axis=2)


def erase_arc(rgba, cx, cy, r, side, width=4.5, inside=5.0):
    """Paint out a joint cap's circle outline where it crosses the limb (`side` of its center: "above" or
    "below"): the outline pixels on that half of the ring, more than `inside` px from the piece's edge (the
    silhouette keeps its outline), take the color of the nearest pixel that is not on the ring."""
    h, w = rgba.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.hypot(xx - cx, yy - cy)
    half = (yy < cy + 1) if side == "above" else (yy > cy - 1)
    opaque = rgba[..., 3] > 0.5
    deep = ndi.distance_transform_edt(opaque) > inside
    lum = rgba[..., :3].mean(axis=2) * 255.0
    ring = (np.abs(d - r) < width) & half & deep & (lum < 150)
    ring = ndi.binary_dilation(ring, iterations=1) & half & deep
    if not ring.any():
        return rgba
    _, (iy, ix) = ndi.distance_transform_edt(ring, return_indices=True)
    out = rgba.copy()
    out[ring, :3] = rgba[iy[ring], ix[ring], :3]      # crisp: no blur over the painted band (it showed as a smudge)
    return out


def halo_score(rgba):
    """How white the piece's visible edge is: the mean lightness of edge pixels (alpha 0.2-0.8). The outline is dark, so a clean cut scores low."""
    a = rgba[..., 3]
    edge = (a > 0.2) & (a < 0.8)
    if edge.sum() == 0:
        return 0.0
    return float(rgba[..., :3][edge].min(axis=1).mean() * 255.0)


# ---------------------------------------------------------------- files

def _pil():
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        raise CutError("rig_cutout needs Pillow (pip install pillow); only this authoring tool uses it")
    return Image, ImageDraw, ImageFont


def char_dir(library, character, root=rl.LIBS):
    d = os.path.join(root, library, character)
    if not os.path.isdir(d):
        raise CutError(f"no folder kits/libraries/{library}/{character}/")
    return d


def load_cutout(cdir):
    path = os.path.join(cdir, "cutout.json")
    if not os.path.exists(path):
        raise CutError(f"{path} is missing")
    with open(path, encoding="utf-8") as fh:
        spec = json.load(fh)
    for k in ("reference", "sheets", "pieces"):
        if k not in spec:
            raise CutError(f"cutout.json needs {k}")
    return spec


def read_rgb(path):
    Image, _, _ = _pil()
    return np.asarray(Image.open(path).convert("RGB"))


def write_rgba(path, rgba):
    Image, _, _ = _pil()
    arr = np.clip(np.round(rgba * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(arr, "RGBA").save(path, optimize=True)


def find_pieces(rgb, min_area=150):
    """Every piece on a sheet: [x0, y0, x1, y1, area] (connected non-white areas, sorted by row then x)."""
    fg = ndi.binary_closing(rgb.min(axis=2) < 235, iterations=2)
    lab, _ = ndi.label(fg)
    out = []
    for i, sl in enumerate(ndi.find_objects(lab)):
        area = int((lab[sl] == i + 1).sum())
        if area >= min_area:
            out.append([sl[1].start, sl[0].start, sl[1].stop, sl[0].stop, area])
    out.sort(key=lambda b: (b[1] // 80, b[0]))
    return out


def cut_piece(sheet_rgb, box, pad=PAD):
    """One piece: its box (+ margin) cut from the sheet -> RGBA floats, and the box actually used."""
    h, w = sheet_rgb.shape[:2]
    x0, y0, x1, y1 = box
    x0, y0, x1, y1 = max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad)
    crop = sheet_rgb[y0:y1, x0:x1]
    bg = background(crop)
    # only the piece: other art reaching into the margin is cleared
    lab, _ = ndi.label(~bg)
    if lab.max() > 1:
        sizes = ndi.sum(np.ones_like(lab), lab, range(1, lab.max() + 1))
        keep = 1 + int(np.argmax(sizes))
        stray = (lab > 0) & (lab != keep)
        bg = bg | ndi.binary_dilation(stray, iterations=1) & (crop.min(axis=2) >= 200) | stray
    return unmatte(crop, bg), [x0, y0, x1, y1]


def cut(library, character, root=rl.LIBS, log=print):
    cdir = char_dir(library, character, root)
    spec = load_cutout(cdir)
    out_dir = os.path.join(cdir, "pieces")
    os.makedirs(out_dir, exist_ok=True)
    sheets = {k: read_rgb(os.path.join(cdir, v)) for k, v in spec["sheets"].items()}
    ref_key, ref_box = spec["reference"]["sheet"], spec["reference"]["skin_box"]
    rx0, ry0, rx1, ry1 = ref_box
    target = skin_median(sheets[ref_key][ry0:ry1, rx0:rx1])
    medians = {}
    coat_target = None
    if spec.get("coat_reference"):
        cr = spec["coat_reference"]
        bx0, by0, bx1, by1 = cr["box"]
        ref = sheets[cr["sheet"]][by0:by1, bx0:bx1]
        coat_target = np.median(ref[coat_mask(ref)].astype(np.float64), axis=0)
    report = []
    for pid, p in spec["pieces"].items():
        sheet = sheets[p["sheet"]]
        rgba, used = cut_piece(sheet, p["box"])
        if p.get("skin"):
            if p["sheet"] not in medians:
                medians[p["sheet"]] = skin_median(sheet)
            src = medians[p["sheet"]]
            if src is not None and target is not None:
                rgba = match_skin(rgba, src, target)
        if p.get("coat") and coat_target is not None:
            rgb = rgba[..., :3] * 255.0
            m = coat_mask(rgb) & (rgba[..., 3] > 0.9)
            if m.sum() > 50:
                rgba = match_coat(rgba, np.median(rgb[m], axis=0), coat_target)
        for cx, cy, r, side in p.get("erase_arcs", []):
            rgba = erase_arc(rgba, cx, cy, r, side)
        if p.get("flip"):
            rgba = rgba[:, ::-1]
        write_rgba(os.path.join(out_dir, f"{pid}.png"), rgba)
        report.append({"piece": pid, "sheet": p["sheet"], "box": used, "size": [rgba.shape[1], rgba.shape[0]],
                       "halo": round(halo_score(rgba), 1)})
    with open(os.path.join(cdir, "pieces", "cut.json"), "w", encoding="utf-8") as fh:
        json.dump({"generated_by": "tools/rig_cutout.py cut", "skin_target": None if target is None else [round(v, 1) for v in target],
                   "skin_sheets": {k: [round(x, 1) for x in v] for k, v in medians.items() if v is not None},
                   "pieces": report}, fh, indent=1)
        fh.write("\n")
    log(f"{library}/{character}: cut {len(report)} pieces into {os.path.relpath(out_dir, rl.ROOT)}/ "
        f"(skin target {None if target is None else [round(v) for v in target]})")
    worst = max(report, key=lambda r: r["halo"]) if report else None
    if worst:
        log(f"  lightest edge: {worst['piece']} ({worst['halo']} of 255; a white halo would be over 200)")
    return report


def inventory(library, character, root=rl.LIBS, out=None, log=print):
    """Every piece per sheet with its box; a contact sheet with each box labeled by the cutout.json piece it is."""
    Image, ImageDraw, ImageFont = _pil()
    cdir = char_dir(library, character, root)
    spec = load_cutout(cdir)
    by_box = {}
    for pid, p in spec["pieces"].items():
        by_box.setdefault(p["sheet"], []).append((pid, p["box"]))
    tiles = []
    found = {}
    for key, rel in spec["sheets"].items():
        rgb = read_rgb(os.path.join(cdir, rel))
        blobs = find_pieces(rgb)
        found[key] = blobs
        img = Image.fromarray(rgb).convert("RGB")
        d = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 22)
            big = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 40)
        except OSError:
            font = big = ImageFont.load_default()
        log(f"{key} ({rel}): {len(blobs)} pieces")
        for b in blobs:
            name = next((pid for pid, bx in by_box.get(key, []) if abs(bx[0] - b[0]) < 12 and abs(bx[1] - b[1]) < 12), None)
            log(f"  {name or '(not used)':22s} box {b[:4]}  {b[2] - b[0]} x {b[3] - b[1]}")
            d.rectangle(b[:4], outline=(229, 72, 77) if name else (150, 150, 150), width=3)
            label = name or "not used"
            tw = d.textlength(label, font=font)
            ly = b[1] - 26 if b[1] >= 26 else b[1]           # inside the box when the box touches the top
            d.rectangle([b[0], ly, b[0] + tw + 8, ly + 26], fill=(229, 72, 77) if name else (150, 150, 150))
            d.text((b[0] + 4, ly + 1), label, fill=(255, 255, 255), font=font)
        d.text((16, 980), f"{key}.png", fill=(40, 40, 40), font=big)
        tiles.append(img)
        missing = [pid for pid, bx in by_box.get(key, []) if not any(abs(bx[0] - b[0]) < 12 and abs(bx[1] - b[1]) < 12 for b in blobs)]
        for pid in missing:
            log(f"  MISSING {pid}: no piece at {spec['pieces'][pid]['box']}")
    cols = 2
    w, h = tiles[0].size
    sheet = Image.new("RGB", (w * cols, h * ((len(tiles) + cols - 1) // cols)), (255, 255, 255))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * w, (i // cols) * h))
    if out:
        sheet.save(out)
        log(f"contact sheet: {out}")
    return found


def check(library, character, root=rl.LIBS):
    """-> problems: a piece the rig names but the cut did not make, or an edge that is light (a halo)."""
    cdir = char_dir(library, character, root)
    spec = load_cutout(cdir)
    probs = []
    for pid in spec["pieces"]:
        path = os.path.join(cdir, "pieces", f"{pid}.png")
        if not os.path.exists(path):
            probs.append(f"{pid}: not cut (run tools/rig_cutout.py cut {library} {character})")
    return probs


# ---------------------------------------------------------------- composing a pose (for fitting a rig)

def load_rig(cdir):
    with open(os.path.join(cdir, "rig.json"), encoding="utf-8") as fh:
        return json.load(fh)


def piece_sizes(cdir):
    out = {}
    for f in os.listdir(os.path.join(cdir, "pieces")):
        if f.endswith(".png"):
            out[f[:-4]] = rl.png_size(os.path.join(cdir, "pieces", f))
    return out


def pose_state(rig, view, pose=None, gait=None, phase=0.0, expression=None, t=0.0, sizes=None):
    """-> (angles, states, mirror) for a named pose and/or a gait phase (a pose's reach solved at frame `t`)."""
    angles, states, mirror = {}, {}, {}
    front = []
    if gait:
        angles.update(rl.gait_angles(rig["gaits"][gait], phase))
    if pose:
        pv = rig["poses"][pose]["views"].get(view, {})
        for k, v in pv.get("angles", {}).items():
            angles[k] = angles.get(k, 0.0) + v
        states.update(pv.get("slots", {}))
        mirror.update(pv.get("mirror", {}))
        front = pv.get("front_of", [])
        if pv.get("reach") and sizes is not None:
            angles, _ = rl.solve_reach(rig, view, sizes, angles, pv["reach"], states, mirror, t)
    if expression:
        states.update(rig["face"]["expressions"][expression])
    mirror["__front__"] = front
    return angles, states, mirror


def compose(cdir, view, angles=None, states=None, mirror=None, k=1.0, debug=False, offset=(0.0, 0.0), canvas=(900, 1060), origin=(450, 0)):
    """Draw a pose with Pillow: the rig's pieces in draw order (clips applied), k output px per rig unit."""
    Image, ImageDraw, _ = _pil()
    rig = load_rig(cdir)
    sizes = piece_sizes(cdir)
    placed = rl.rig_pose(rig, view, sizes, angles, states, mirror, offset)
    out = Image.new("RGBA", (int(canvas[0] * k), int(canvas[1] * k)), (0, 0, 0, 0))
    K = rl._mul(rl._tr(origin[0] * k, origin[1] * k), rl._sc(k, k))
    front = (mirror or {}).get("__front__", [])
    for bid in rl.draw_order(rig["views"][view]["draw"], front):
        b = placed[bid]
        path = os.path.join(cdir, "pieces", b["piece"] + ".png")
        if not os.path.exists(path):
            raise CutError(f"{bid}: no piece {b['piece']}")
        im = Image.open(path).convert("RGBA")
        clip = b.get("clip")
        alpha0 = im.getchannel("A") if b.get("ink") else None
        if clip:
            m = Image.new("L", im.size, 0)
            if isinstance(clip[0], (int, float)):
                ImageDraw.Draw(m).rectangle([clip[0], clip[1], clip[2] - 1, clip[3] - 1], fill=255)
            else:
                ImageDraw.Draw(m).polygon([tuple(q) for q in clip], fill=255)
            mm = np.asarray(m) / 255.0
            end = clip[3] if isinstance(clip[0], (int, float)) else b.get("fade_to")   # hub batch 6: a tapered clip fades too
            if b.get("fade") and end is not None:
                ys = np.arange(im.size[1])[:, None]
                mm = mm * np.clip((end - ys) / float(b["fade"]), 0.0, 1.0)
            a = Image.fromarray((np.asarray(im)[..., 3] * mm).astype(np.uint8))
            im.putalpha(a)
        if alpha0 is not None:
            im = rl.ink_piece(im, {**b, "_alpha": alpha0})
        a, bb, c, d, e, f = rl._mul(K, b["image"])
        det = a * d - bb * c
        inv = (d / det, -c / det, (c * f - d * e) / det, -bb / det, a / det, (bb * e - a * f) / det)
        layer = im.transform(out.size, Image.AFFINE, inv, resample=Image.BICUBIC)
        out = Image.alpha_composite(out, layer)
    if debug:
        dr = ImageDraw.Draw(out)
        for bid, b in placed.items():
            x, y = rl.apply_affine(rl._mul(K, b["frame"]), 0, 0)
            dr.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(229, 72, 77, 255))
        for foot in rl.rig_feet(rig, view):
            fb = placed[foot]
            for cx, cy in rig["pieces"][fb["piece"]]["contacts"]:
                x, y = rl.apply_affine(rl._mul(K, fb["image"]), cx, cy)
                dr.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(0, 144, 255, 255))
    return out


def thumbs(library, character, root=rl.LIBS, height=512, log=print):
    """thumbs/<view>.png: each view at rest (neutral face), cropped to the figure, `height` px tall."""
    Image, _, _ = _pil()
    cdir = char_dir(library, character, root)
    rig = load_rig(cdir)
    os.makedirs(os.path.join(cdir, "thumbs"), exist_ok=True)
    out = []
    for vid in rig["views"]:
        states = dict(rig.get("face", {}).get("expressions", {}).get("neutral", {}))
        im = compose(cdir, vid, states=states, k=1.0)
        box = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
        im = im.crop((box[0] - 8, box[1] - 8, box[2] + 8, box[3] + 8))
        k = height / im.height
        im = im.resize((max(1, round(im.width * k)), height), Image.LANCZOS)
        path = os.path.join(cdir, "thumbs", f"{vid}.png")
        im.save(path, optimize=True)
        out.append(path)
        log(f"{library}/{character}: thumbs/{vid}.png ({im.width} x {im.height})")
    return out


def main(argv):
    if len(argv) < 3 or argv[0] not in ("inventory", "cut", "check", "thumbs"):
        print(__doc__.strip())
        return 0 if argv and argv[0] in ("-h", "--help") else 2
    cmd, library, character = argv[:3]
    try:
        if cmd == "inventory":
            out = argv[argv.index("--out") + 1] if "--out" in argv else None
            inventory(library, character, out=out)
        elif cmd == "cut":
            cut(library, character)
        elif cmd == "thumbs":
            thumbs(library, character)
        else:
            probs = check(library, character)
            for p in probs:
                print("problem:", p)
            return 1 if probs else 0
    except CutError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
