#!/usr/bin/env python3
"""Hub batch 1, phase 5: a channel's BACKGROUNDS (reusable locations).

A person describes a place in plain words ("the Extra Cheese pizzeria street at night"); the Hub shows the prompt
for ChatGPT (this file's PROMPT, synced to the Hub as kits/libraries/backgrounds.json): FOUR separate pictures in
the Guide's style, one per LAYER, no characters:

  sky     the far background (sky, far city, far hills): fills the whole frame, moves least
  mid     the middle (the buildings, the shop fronts, the trees): transparent (or plain white) above them
  ground  the ground plane the characters stand on (street, floor, grass): from the horizon line down
  fore    ONE foreground prop at the left or right edge (a lamp post, a hydrant, a plant): moves most

The person uploads the four pictures; a build of source "location" (tools/character_build.py job) runs `build`:
each layer keyed off its plain white background when it has no transparency (tools/rig_cutout.py: soft edges),
fitted to 16:9 (bottom kept), measured (the horizon and the floor band from the ground layer, the light spots
from the bright warm/neon parts of the mid layer, the fog color at the horizon, the foreground prop's side), and
checked (an empty layer, a ground with no floor, a foreground prop that covers the middle). The result is a
location folder:

  <key>/sky.png, mid.png, ground.png, fore.png, location.json (caparison.location/1), LICENSE.md, still.png

drawn by kits/libraries/location-core.tsx (<LocationPlate>: the layers with parallax, fog that drifts, lights
that glow and breathe slowly — never a flicker or a flash) and used by Studio samples and production videos as
image plates; `groundAt(location, depth)` puts characters on the ground plane (depth 0 = the horizon, 1 = the
front of the floor band).

    python3 tools/backgrounds.py prompt "the Extra Cheese pizzeria street at night" --style "…"
    python3 tools/backgrounds.py build <out_dir> --key pizzeria_street --name "Pizzeria street" \
        --sky sky.png --mid mid.png --ground ground.png --fore fore.png [--words "…"]
    python3 tools/backgrounds.py still <folder> [--cast cast.json]   # the still preview (and with the cast in it)
    python3 tools/backgrounds.py reel <folder> --out r.mp4 [--cast cast.json]
    python3 tools/backgrounds.py fetch <channel_id> --out $W/locations.json --public <kit>/public [--depth]   # for a video
    python3 tools/backgrounds.py json        # the rules and prompt for the Hub (kits/libraries/backgrounds.json)
"""
import argparse
import json
import os
import re
import sys

import numpy as np
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import png_io  # noqa: E402
import rig_cutout as rc  # noqa: E402

SCHEMA = "caparison.location/1"
W, H = 1920, 1080
HORIZON = 0.58               # where the prompt puts the horizon line (part of the height, from the top)
# id, what it is (for the prompt and the panel), parallax depth (0 = still, 1 = the ground plane), opaque?
LAYERS = (
    ("sky", "the far background: sky and anything far away", 0.08, True),
    ("mid", "the middle: the buildings, shop fronts or trees", 0.35, False),
    ("ground", "the ground plane the characters stand on", 1.0, False),
    ("fore", "one foreground prop at the left or right edge", 1.4, False),
)
LAYER_IDS = tuple(x[0] for x in LAYERS)
WORDS_MAX = 300
KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")

PROMPT = """Make FOUR separate pictures, one after the other, for a 2D animated video background: {place}.
They are LAYERS of the same scene that will be stacked on top of each other and moved for parallax, so draw
them as one scene: the same camera (eye level, straight on, landscape 3:2, 1536x1024), the same light, the same
perspective and the same horizon line at {horizon}% down from the top.

Art style: {style}. Flat 2D cartoon background art, clean shapes, no photo texture.
NO characters: no people, no animals, no faces, no hands. No text except signs that belong to the place.
No watermark, no frame, no border, no labels.

Picture 1, SKY / FAR BACKGROUND: only the sky and what is far away (far skyline, far hills, the moon, clouds).
It fills the WHOLE picture edge to edge (nothing transparent). Nothing near.

Picture 2, MIDDLE: the main buildings / shop fronts / trees of the place, standing on the horizon line at {horizon}%
down, spanning the whole width. Everything ABOVE and AROUND them is TRANSPARENT (if you cannot make it transparent,
plain pure white #FFFFFF). Below the horizon line: nothing (transparent or white). Windows and lamps may glow.

Picture 3, GROUND PLANE: only the floor the characters will stand on (street, sidewalk, floor, grass), seen from
the same camera, from the horizon line at {horizon}% down to the bottom edge, the whole width, with a few
details on it (cracks, puddles, tiles, a curb) but nothing standing up. Everything above the horizon line is
TRANSPARENT (or plain pure white).

Picture 4, ONE FOREGROUND PROP: {fore}, close to the camera, standing on the bottom edge at the {side} edge of the
picture, about half the picture's height, cut off by the bottom edge. Everything else TRANSPARENT (or plain pure
white). Only this one object.

Keep the four pictures in exactly the same style, palette and light. Download each one."""

FORE_DEFAULT = "a prop that belongs to the place (a lamp post, a fire hydrant, a potted plant, a mailbox)"


class LocationError(ValueError):
    """A plain message for the person (what is wrong with which picture, and what to do)."""


def key_of(words, n=40):
    v = re.sub(r"[^a-z0-9]+", "_", str(words or "").lower()).strip("_")
    v = re.sub(r"^(the|a|an)_", "", v)[:n].strip("_")
    return v if v and v[0].isalpha() else ("place_" + v)[:n] if v else "place"


def prompt(place, style=None, fore=None, side="left"):
    place = re.sub(r"\s+", " ", str(place or "")).strip()
    if not 3 <= len(place) <= WORDS_MAX:
        raise LocationError(f'Say the place in 3 to {WORDS_MAX} characters, e.g. "the pizzeria street at night".')
    return PROMPT.format(place=place, style=(style or "the channel's style (match the attached style pictures)").strip(),
                         horizon=round(HORIZON * 100), fore=(fore or FORE_DEFAULT).strip(), side=side if side in ("left", "right") else "left")


def plan(words, name=None, style=None, fore=None, side="left"):
    """The plain words -> the location's plan (the Hub writes the same one: backgrounds.json)."""
    text = prompt(words, style, fore, side)
    w = re.sub(r"\s+", " ", words).strip()
    nm = (name or w[:1].upper() + w[1:])[:60]
    return {"schema": "caparison.location_plan/1", "key": key_of(name or w), "name": nm, "words": w,
            "layers": [{"id": i, "words": t} for i, t, _d, _o in LAYERS], "prompt": text}


# ── the pictures ─────────────────────────────────────────────────────────────

FRAME_HORIZON = 0.55          # where the horizon sits in the 16:9 frame after fitting (a little above the middle)


def _fit(rgba, horizon_src=None):
    """float RGBA (any size) -> exactly W x H: scaled to cover, centred across; up and down the same window for every
    layer, chosen so the source's horizon (rows, from the ground layer) lands at FRAME_HORIZON (else the bottom kept)."""
    h, w = rgba.shape[:2]
    k = max(W / w, H / h)
    pre = np.concatenate([rgba[..., :3] * rgba[..., 3:4], rgba[..., 3:4]], axis=2)
    if k < 1:
        pre = ndi.gaussian_filter(pre, sigma=(0.5 * (1 / k - 1), 0.5 * (1 / k - 1), 0))
    nh, nw = max(H, int(round(h * k))), max(W, int(round(w * k)))
    o = np.stack([ndi.zoom(pre[..., c], (nh / h, nw / w), order=1, mode="nearest", grid_mode=True) for c in range(4)], axis=2)
    x0 = (o.shape[1] - W) // 2
    y0 = o.shape[0] - H
    if horizon_src is not None:
        y0 = int(np.clip(round(horizon_src * k - FRAME_HORIZON * H), 0, o.shape[0] - H))
    o = np.clip(o[y0:y0 + H, x0:x0 + W], 0, 1)
    al = o[..., 3:4]
    return np.concatenate([np.where(al > 1e-4, o[..., :3] / np.maximum(al, 1e-4), 0.0), al], axis=2)


def _raw_horizon(rgba):
    """The ground layer's first row that is mostly floor (rows of the source picture), or None."""
    rows = np.where((rgba[..., 3] > 0.5).mean(axis=1) >= 0.6)[0]
    return int(rows[0]) if len(rows) else None


def read_layer(path, lid):
    """A layer's picture -> float RGBA at its own size. The sky is opaque; the others keep their transparency, or
    (a picture with none) lose the plain white around the art, with soft edges."""
    try:
        raw = png_io.read_rgba(path)
    except png_io.ImageError as e:
        raise LocationError(f"The {lid} picture could not be read: {e}.")
    if raw.shape[0] < 200 or raw.shape[1] < 300:
        raise LocationError(f"The {lid} picture is too small ({raw.shape[1]}x{raw.shape[0]}); upload the full-size picture.")
    a = raw.astype(np.float64) / 255.0
    if lid == "sky":
        a[..., 3] = 1.0
    elif (raw[..., 3] < 128).mean() < 0.02:            # no real transparency: key the white paper out
        rgb = raw[..., :3]
        a = rc.unmatte(rgb, rc.background(rgb))
    return a


def read_layers(paths):
    """The four pictures -> {id: float RGBA W x H}, all cut with the same window (the ground's horizon decides it)."""
    raw = {k: read_layer(paths[k], k) for k in LAYER_IDS}
    sizes = {k: v.shape[:2] for k, v in raw.items()}
    g = raw["ground"]
    hz = _raw_horizon(g)
    out = {}
    for k, v in raw.items():
        # a layer of another size than the ground: its horizon scaled with its height
        src = None if hz is None else hz * v.shape[0] / g.shape[0]
        out[k] = _fit(v, src)
    if len(set(sizes.values())) > 1:
        out["_note"] = "The four pictures are not the same size; they were fitted to one frame."
    return out


def _rows(alpha, thr):
    return alpha.mean(axis=1) >= thr


def measure(layers):
    """The location's numbers from its layers (all W x H float RGBA) and its problems (plain words)."""
    problems, warnings = [], []
    cov = {k: float((v[..., 3] > 0.5).mean()) for k, v in layers.items()}
    if cov["sky"] < 0.98:
        problems.append("The sky picture must fill the whole frame.")
    for k, lo in (("mid", 0.05), ("ground", 0.12), ("fore", 0.01)):
        if cov[k] < lo:
            problems.append(f"The {k} picture looks empty (or it is all white). Make it again with the prompt.")
    g = layers["ground"][..., 3]
    full = np.where(_rows(g, 0.6))[0]
    horizon = int(full[0]) if len(full) else int(HORIZON * H)
    if not len(full) or full[-1] < H * 0.9:
        problems.append("The ground picture has no floor along its bottom edge: draw the ground from the horizon to the bottom.")
    if cov["ground"] > 0.85:
        warnings.append("The ground picture covers almost the whole frame: the floor starts very high.")
    horizon = int(np.clip(horizon, H * 0.25, H * 0.85))
    m = layers["mid"][..., 3]
    mid_rows = np.where(m.mean(axis=1) >= 0.3)[0]
    mid_bottom = int(mid_rows[-1]) if len(mid_rows) else horizon
    if len(mid_rows) and mid_bottom < horizon - 0.08 * H:
        warnings.append("The middle layer ends above the ground: a gap of sky shows under the buildings.")
    f = layers["fore"][..., 3] > 0.5
    fore = None
    if f.any():
        ys, xs = np.where(f)
        x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
        side = "left" if (x0 + x1) / 2 < W / 2 else "right"
        fore = {"box": [x0, y0, x1 - x0 + 1, y1 - y0 + 1], "side": side}
        cx = (x0 + x1) / 2
        middle = f[:, int(W * 0.3):int(W * 0.7)].mean()
        if 0.3 * W < cx < 0.7 * W or middle > 0.12:
            problems.append("The foreground prop covers the middle of the frame where the characters stand: draw it at the left or right edge.")
        if y1 < H * 0.9:
            warnings.append("The foreground prop does not reach the bottom edge: it may look like it floats.")
    # the floor band characters stand in: from a little under the horizon to near the bottom
    floor = {"back": round((horizon + 0.12 * (H - horizon)) / H, 4), "front": round((H - 0.06 * (H - horizon)) / H, 4)}
    # the fog: the sky's color just above the horizon (a night street: a dark blue haze; a day park: a pale haze)
    sky = layers["sky"]
    band = sky[max(0, horizon - int(0.12 * H)):horizon, :, :3]
    fog = "#%02x%02x%02x" % tuple(int(round(c * 255)) for c in np.median(band.reshape(-1, 3), axis=0))
    lum = float((sky[..., :3] @ [0.2126, 0.7152, 0.0722]).mean())
    lights = light_spots(layers["mid"]) if lum < 0.3 else []          # lights glow at night (by day bright paint is not a light)
    return {"horizon": round(horizon / H, 4), "mid_bottom": round(mid_bottom / H, 4), "floor": floor, "fore": fore,
            "fog": {"color": fog, "amount": 0.35 if lum < 0.3 else 0.22}, "lights": lights,
            "night": lum < 0.3, "coverage": {k: round(v, 3) for k, v in cov.items()}}, problems, warnings


def light_spots(mid, most=8):
    """The lights of the middle layer (lit windows, a neon sign, a lamp) -> up to `most` glow spots {x, y, r (parts
    of W/H), color}, biggest first. A light is colored and bright: a saturated color near full brightness (neon), or
    a warm or tinted bright color (a lit window); plain white paint (an awning stripe) is not a light. Letters of
    one sign are one light."""
    rgb, a = mid[..., :3], mid[..., 3]
    mx, mn = rgb.max(axis=2), rgb.min(axis=2)
    sat = mx - mn
    lum = rgb @ [0.2126, 0.7152, 0.0722]
    hot = (a > 0.6) & (((sat > 0.35) & (mx > 0.88)) | ((lum > 0.62) & (sat > 0.25)))
    hot = ndi.binary_opening(hot, iterations=1)
    groups, n = ndi.label(ndi.binary_dilation(hot, iterations=6))      # one sign's letters together
    if not n:
        return []
    lab = np.where(hot, groups, 0)
    sizes = ndi.sum(np.ones_like(lab), lab, range(1, n + 1))
    out = []
    for i in np.argsort(sizes)[::-1][:most]:
        if sizes[i] < 0.0004 * W * H:
            break
        m = lab == i + 1
        ys, xs = np.where(m)
        col = np.median(rgb[m], axis=0)
        r = max(xs.max() - xs.min(), ys.max() - ys.min()) / 2
        out.append({"x": round(float(xs.mean()) / W, 4), "y": round(float(ys.mean()) / H, 4), "r": round(float(r * 1.5) / W, 4),
                    "color": "#%02x%02x%02x" % tuple(int(round(c * 255)) for c in col)})
    return out


def build(out_dir, key, name, paths, words="", style=None, log=print):
    """Four layer pictures -> a location folder out_dir/<key>/ (the layers, location.json, LICENSE.md).
    -> (folder, location dict, warnings). A picture that is wrong raises LocationError with what to redo."""
    if not KEY_RE.match(key or ""):
        raise LocationError("A location key is lowercase letters, digits and _, starting with a letter.")
    missing = [k for k in LAYER_IDS if not paths.get(k)]
    if missing:
        raise LocationError(f"Upload all four pictures (missing: {', '.join(missing)}).")
    layers = read_layers(paths)
    note = layers.pop("_note", None)
    m, problems, warnings = measure(layers)
    if note:
        warnings.append(note)
    if problems:
        raise LocationError(" ".join(problems))
    folder = os.path.join(out_dir, key)
    os.makedirs(folder, exist_ok=True)
    files = []
    for lid, _t, depth, _o in LAYERS:
        png_io.write_png(os.path.join(folder, f"{lid}.png"), layers[lid])
        files.append({"id": lid, "file": f"{lid}.png", "depth": depth})
    loc = {"schema": SCHEMA, "key": key, "name": (name or key)[:60], "words": words, "size": [W, H], "layers": files, **m,
           # Look: 2.5D Depth (contract 29): the depth stage's plane of each layer (tools/depth_planes.py)
           "planes": {"sky": "far", "mid": "distant", "ground": "floor", "fore": "foreground"}}
    with open(os.path.join(folder, "location.json"), "w", encoding="utf-8") as fh:
        json.dump(loc, fh, indent=1)
    with open(os.path.join(folder, "LICENSE.md"), "w", encoding="utf-8") as fh:
        fh.write(f"# {loc['name']}: license\n\nThe channel's own background (pictures a person made with our prompt and uploaded "
                 "to the Hub). Use it in this channel's videos.\n")
    log(f"location {key}: horizon {m['horizon']}, {len(m['lights'])} light(s), fog {m['fog']['color']}; warnings: {warnings}")
    return folder, loc, warnings


def _cast_props(cast, at_rest=False):
    """[{folder, depth, size?, moves?, parts?}] (built characters' library folders) -> the cast props and extra folders.
    `at_rest` (a still): each one placed where its moves end, facing the way it ends."""
    out, extra = [], []
    for i, c in enumerate(cast or []):
        if at_rest and c.get("moves"):
            xs = [m["x"] for m in c["moves"] if "x" in m]
            face = next((m.get("face") or m.get("dir") for m in reversed(c["moves"]) if m.get("face") or m.get("dir")), None)
            c = {**c, "moves": [{"at": 0, "do": "place", "x": xs[-1] if xs else 0.5, **({"face": face} if face in ("left", "right", "front") else {})}]}
        with open(os.path.join(c["folder"], "parts.json"), encoding="utf-8") as fh:
            m = json.load(fh)
        base = f"cast{i}-{os.path.basename(os.path.normpath(c['folder']))}"
        extra.append({"files": os.path.abspath(c["folder"]), "base": base})
        out.append({"manifest": m, "base": base, "depth": c.get("depth", 0.5), **{k: c[k] for k in ("size", "moves", "parts") if k in c}})
    return out, extra


def still(folder, out=None, title=None, cast=None, run=None):
    """The location's still preview (the plate at rest, three camera moves) -> still.png in the folder."""
    import character_build as cb
    with open(os.path.join(folder, "location.json"), encoding="utf-8") as fh:
        loc = json.load(fh)
    out = out or os.path.join(folder, "still.png")
    props, extra = _cast_props(cast, at_rest=True)
    job = {"id": "LocationStill", "props": {"location": loc, "title": title or loc["name"], **({"cast": props} if props else {})},
           "files": os.path.abspath(folder), "base": f"loc-{loc['key']}", "out": os.path.abspath(out), "extra": extra}
    job["props"]["base"] = job["base"]
    cb.render_stills([job], **({"run": run} if run else {}))
    return out


def reel(folder, out, cast=None, seconds=8, camera=None, run=None):
    """A short reel of the location (the camera drifts, lights breathe, fog moves) with the cast in it -> mp4."""
    import character_build as cb
    with open(os.path.join(folder, "location.json"), encoding="utf-8") as fh:
        loc = json.load(fh)
    props, extra = _cast_props(cast)
    base = f"loc-{loc['key']}"
    job = {"id": "LocationReel", "video": True, "props": {"location": loc, "base": base, "cast": props, "seconds": seconds, **({"camera": camera} if camera else {})},
           "files": os.path.abspath(folder), "base": base, "out": os.path.abspath(out), "extra": extra}
    cb.render_stills([job], **({"run": run} if run else {}))
    return out


ROOT = os.path.dirname(HERE)
LOC_ROOT = os.path.join(ROOT, "work", "locations")


def fetch(channel_id, out=None, public=None, hub_fn=None, download_fn=None, root=None, depth=False):
    """bin/hub channel_locations -> every approved background downloaded (its four layers and location.json) into
    work/locations/<channel>/<key>/ and, with `public` (a kit's public/), copied to public/locations/<key>/.
    `depth` (Look: 2.5D Depth on): a FLAT background (fewer than three plates) is split into planes first
    (tools/depth_planes.py ensure); a four-plate background is never touched.
    -> {"channel_id", "locations": [{key, name, words, base: "locations/<key>", location}]} (also written to `out`)."""
    import characters as chars
    ans = (hub_fn or chars.hub)("channel_locations", {"channel_id": channel_id})
    if not isinstance(ans, dict) or not isinstance(ans.get("locations"), list):
        raise LocationError("channel_locations answered nothing usable")
    got = []
    for L in ans["locations"]:
        key, base = L.get("key") or "", L.get("files_base") or ""
        if not KEY_RE.match(key) or not base.startswith("https://") or not base.endswith("/"):
            continue                                         # a row the Hub would never send; skip it, never guess
        folder = os.path.join(root or LOC_ROOT, channel_id, key)
        loc = L.get("location") or {}
        extra = [x.get("file") for x in (loc.get("depth") or {}).get("layers") or []] + ([loc["base"]] if loc.get("base") else [])
        for f in [x.get("file") for x in loc.get("layers") or []] + extra + ["location.json"]:
            if not f or f.startswith("/") or ".." in f.split("/"):
                raise LocationError(f"the background {key} has an unsafe file name")
            dest = os.path.join(folder, f)
            if not os.path.isfile(dest):
                chars._get(base + f, dest, download_fn)
        with open(os.path.join(folder, "location.json"), encoding="utf-8") as fh:
            loc = json.load(fh)
        if depth and len(loc.get("layers") or []) < 3:
            import depth_planes
            _f, loc, _changed = depth_planes.ensure(folder)
        if public:
            import shutil
            dest = os.path.join(public, "locations", key)
            if os.path.isdir(dest):
                shutil.rmtree(dest)
            shutil.copytree(folder, dest)
        got.append({"key": key, "name": L.get("name") or key, "words": L.get("words") or "", "base": f"locations/{key}", "location": loc})
    res = {"channel_id": channel_id, "locations": got}
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1)
    return res


def rules_json():
    """The prompt and layer words for the Hub (Studio › Backgrounds writes the same prompt), with worked examples."""
    examples = []
    for w, n, s, f, side in (("the Extra Cheese pizzeria street at night", "Pizzeria street", "flat cartoon, warm neon on deep blue", None, "left"),
                             ("a quiet school hallway after hours", None, None, "a water fountain", "right")):
        examples.append({"words": w, "name": n, "style": s, "fore": f, "side": side, "plan": plan(w, n, s, f, side)})
    return {"schema": "caparison.backgrounds/1", "generated_by": "tools/backgrounds.py json (do not edit; edit tools/backgrounds.py)",
            "layers": [{"id": i, "words": t, "depth": d} for i, t, d, _o in LAYERS], "horizon": HORIZON, "words_max": WORDS_MAX,
            "fore_default": FORE_DEFAULT, "prompt": PROMPT, "examples": examples}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prompt")
    p.add_argument("words")
    p.add_argument("--style")
    p.add_argument("--fore")
    p.add_argument("--side", default="left")
    b = sub.add_parser("build")
    b.add_argument("out_dir")
    b.add_argument("--key", required=True)
    b.add_argument("--name")
    b.add_argument("--words", default="")
    for k in LAYER_IDS:
        b.add_argument(f"--{k}", required=True)
    st = sub.add_parser("still")
    st.add_argument("folder")
    st.add_argument("--out")
    st.add_argument("--cast", help="a JSON file: [{folder, depth, size?, moves?}]")
    rl_ = sub.add_parser("reel")
    rl_.add_argument("folder")
    rl_.add_argument("--out", required=True)
    rl_.add_argument("--cast")
    rl_.add_argument("--seconds", type=float, default=8)
    fe = sub.add_parser("fetch")
    fe.add_argument("channel_id")
    fe.add_argument("--out", required=True)
    fe.add_argument("--public", help="a kit's public/ folder: the plates are copied to public/locations/<key>/")
    fe.add_argument("--depth", action="store_true", help="Look: 2.5D Depth is on: split a flat background into planes")
    j = sub.add_parser("json")
    j.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "kits", "libraries", "backgrounds.json"))
    a = ap.parse_args(argv)
    try:
        if a.cmd == "prompt":
            print(prompt(a.words, a.style, a.fore, a.side))
        elif a.cmd == "build":
            folder, loc, warnings = build(a.out_dir, a.key, a.name, {k: getattr(a, k) for k in LAYER_IDS}, a.words)
            print(json.dumps({"folder": folder, "location": loc, "warnings": warnings}, indent=1))
        elif a.cmd == "fetch":
            r = fetch(a.channel_id, a.out, a.public, depth=a.depth)
            print(f"{len(r['locations'])} background(s) -> {a.out}")
        elif a.cmd in ("still", "reel"):
            cast = None
            if a.cast:
                with open(a.cast, encoding="utf-8") as fh:
                    cast = json.load(fh)
            print(still(a.folder, a.out, cast=cast) if a.cmd == "still" else reel(a.folder, a.out, cast, a.seconds))
        else:
            with open(a.out, "w", encoding="utf-8") as fh:
                json.dump(rules_json(), fh, indent=1)
                fh.write("\n")
            print(a.out)
    except LocationError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
