#!/usr/bin/env python3
"""Character libraries (kits/libraries/<id>/): check them, build their part manifests and the catalog.

    python3 tools/rig_library.py build                 # every library: library.json + svg/ -> parts.json; then index.json + libraries.generated.ts
    python3 tools/rig_library.py check                 # every manifest valid, every generated file current (exit 1 when stale)
    python3 tools/rig_library.py list                  # the installed libraries, their part counts and credits
    python3 tools/rig_library.py report <library>      # what the build found (anchors, views, face split, warnings)
    python3 tools/rig_library.py resolve <library> '<json spec>'   # a character spec -> the exact parts the rig draws

A library is any folder under kits/libraries/ that holds a library.json
(schema "caparison.library/1"; ADDING_A_LIBRARY.md has the format). Nothing
here, in <LibraryRig> or in the Hub names a library: everything a library
needs is in its own library.json, so a new folder shows up in the catalog
(index.json), the Remotion registry (libraries.generated.ts) and the Hub's
Character Builder after one build. The copied files are never changed.

Two kinds of library, chosen by the manifest's "kind":
  "parts"   (the default) cut-out SVG parts assembled into a figure, read by
            one of two parsers ("parser"):
    "paths"  flat paths with translate() groups and polygon masks;
             exact bounding boxes, so poses can be aligned on one ground line,
             and the only parser that can split faces (blink, talk).
    "tree"   any SVG made of safe shape elements and transforms:
             kept as a checked element tree; unknown elements are refused and
             unknown attributes dropped, so nothing executable reaches a page.
  "frames"  whole-character PNG frames (one picture per pose): named actions
            made of frame sequences (fps, loop) or single poses. The build
            reads every frame (size, opaque box), locks the frames of a
            "lock" action onto the ground line, and measures how far the
            planted foot moves between the frames of the walk and run cycles,
            so a character moves exactly as far as its feet do (no sliding).
"""
import difflib
import json
import math
import os
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIBS = os.path.join(ROOT, "kits", "libraries")
INDEX = os.path.join(LIBS, "index.json")
REGISTRY = os.path.join(LIBS, "libraries.generated.ts")
SCHEMA = "caparison.library/1"
INDEX_SCHEMA = "caparison.libraries/1"
GENERATED_BY = "tools/rig_library.py build (do not edit; edit library.json and rebuild)"

HEX = re.compile(r"\A#[0-9a-fA-F]{6}\Z")
LIB_ID = re.compile(r"\A[a-z][a-z0-9-]{1,39}\Z")
TYPE_ID = re.compile(r"\A[a-z][a-z0-9_]{0,29}\Z")
PART_ID = re.compile(r"\A[a-z0-9][a-z0-9-]{0,79}\Z")        # a frames library's character id (the Hub's part id form)
FRAME_NAME = re.compile(r"\A[A-Za-z0-9]{1,40}\Z")
VIEWS = ("front", "back", "side")
KINDS = ("parts", "frames", "rig")
FACINGS = ("front", "left", "right")
# Motion (rig-core's moves) needs these from every library: what the figure does
# while standing, walking and running. A frames library names an action for each
# (roles); a parts library glides with a step bob and a lean, so they are built in.
ROLES = ("idle", "walk", "run")
OPTIONAL_ROLES = ("talk",)
# An action every library can do without art of its own: a hop (squash, rise, land).
BUILTIN_ACTIONS = {"jump": {"label": "Jump", "hop": True}}
FRAMES_TYPE = "character"         # a frames library's one part type: which character
FRAMES_FAMILY = "frames"


class RigError(ValueError):
    """A library, part or character the rig cannot use; the message says what to fix."""


def slug(name):
    """'Smile Big.svg' -> 'smile-big', '* None' -> 'none', 'crossed_arms-1' -> 'crossed-arms-1'."""
    base = os.path.splitext(os.path.basename(str(name)))[0]
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")


def _rel(path):
    return os.path.relpath(path, ROOT)


# ---------------------------------------------------------------- the "paths" parser

_TAG = re.compile(r"<(/?)([a-zA-Z]+)\b([^>]*?)(/?)>", re.S)
_ATTR = re.compile(r'([a-zA-Z:-]+)="([^"]*)"')
_TRANSLATE = re.compile(r"\A\s*translate\(\s*(-?[\d.]+)[\s,]+(-?[\d.]+)\s*\)\s*\Z")
_NUM = re.compile(r"-?\d+(?:\.\d+)?(?:e-?\d+)?")
_ALLOWED = {"svg", "title", "desc", "defs", "g", "path", "polygon", "mask", "use"}
_LEAVES = ("path", "polygon", "use")


def parse_svg(path):
    """-> {"canvas": [w, h], "layers": [{"d", "fill", "dx", "dy", "clip"?}]} in drawing order.

    Only paths, groups with a translate, and a <mask> made of one polygon
    (turned into a clip) are accepted. Anything else raises, so a new asset
    with an unknown feature is caught at build time."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    canvas = None
    stack = []          # (tag, dx, dy)
    polygons = {}       # id -> points (defs)
    masks = {}          # id -> polygon id
    layers = []
    mask_open = None
    for m in _TAG.finditer(text):
        closing, tag, attrs_s, selfclose = m.group(1), m.group(2), m.group(3), m.group(4)
        if tag not in _ALLOWED:
            raise RigError(f"{os.path.basename(path)}: unsupported SVG element <{tag}>")
        if closing:
            if tag in _LEAVES:              # never pushed: their closing tag must not pop a group
                continue
            while stack and stack[-1][0] != tag:
                stack.pop()
            if stack:
                stack.pop()
            if tag == "mask":
                mask_open = None
            continue
        attrs = dict(_ATTR.findall(attrs_s))
        dx = stack[-1][1] if stack else 0.0
        dy = stack[-1][2] if stack else 0.0
        if "transform" in attrs:
            t = _TRANSLATE.match(attrs["transform"])
            if not t:
                raise RigError(f"{os.path.basename(path)}: only translate() transforms are supported")
            dx, dy = dx + float(t.group(1)), dy + float(t.group(2))
        if tag == "svg":
            vb = [float(x) for x in attrs.get("viewBox", "").split()]
            if len(vb) != 4 or vb[0] or vb[1]:
                raise RigError(f"{os.path.basename(path)}: expected a viewBox starting at 0 0")
            canvas = [vb[2], vb[3]]
        elif tag == "polygon":
            polygons[attrs.get("id", "")] = attrs.get("points", "")
        elif tag == "mask":
            mask_open = attrs.get("id", "")
            masks[mask_open] = None
        elif tag == "use" and mask_open is not None:
            ref = attrs.get("xlink:href") or attrs.get("href") or ""
            masks[mask_open] = ref.lstrip("#")
        elif tag == "path":
            d = attrs.get("d", "")
            if re.search(r"[^MCLZ\d\s,.\-e]", d):
                raise RigError(f"{os.path.basename(path)}: path uses commands other than M C L Z")
            layer = {"d": d, "fill": attrs.get("fill", "#000000").upper(), "dx": dx, "dy": dy}
            mref = re.match(r"\Aurl\(#([^)]+)\)\Z", attrs.get("mask", ""))
            if mref:
                poly = polygons.get(masks.get(mref.group(1)) or "")
                if not poly:
                    raise RigError(f"{os.path.basename(path)}: mask {mref.group(1)} is not a single polygon")
                layer["clip"] = poly
            layers.append(layer)
        if not selfclose and tag not in _LEAVES:
            stack.append((tag, dx, dy))
    if canvas is None:
        raise RigError(f"{os.path.basename(path)}: no <svg> viewBox")
    return {"canvas": canvas, "layers": layers}


def subpaths(d):
    """Split a path's d into its subpaths (each starts with M)."""
    return [p.strip() for p in re.split(r"(?=M)", d) if p.strip()]


def _cubic_extrema(p0, p1, p2, p3):
    """The values of one cubic Bézier coordinate at its ends and its turning points."""
    vals = [p0, p3]
    a = -p0 + 3 * p1 - 3 * p2 + p3
    b = 2 * (p0 - 2 * p1 + p2)
    c = p1 - p0
    roots = []
    if abs(a) < 1e-12:
        if abs(b) > 1e-12:
            roots.append(-c / b)
    else:
        disc = b * b - 4 * a * c
        if disc >= 0:
            r = disc ** 0.5
            roots += [(-b + r) / (2 * a), (-b - r) / (2 * a)]
    for t in roots:
        if 0 < t < 1:
            mt = 1 - t
            vals.append(mt ** 3 * p0 + 3 * mt * mt * t * p1 + 3 * mt * t * t * p2 + t ** 3 * p3)
    return vals


def bbox(d, dx=0.0, dy=0.0):
    """The exact bounding box of an absolute M/L/C/Z path (curve extremes, not control points)."""
    xs, ys = [], []
    cur = start = None
    for cmd, args in re.findall(r"([MLCZ])([^MLCZ]*)", d):
        nums = [float(x) for x in _NUM.findall(args)]
        if cmd == "M":
            cur = start = (nums[0], nums[1])
            xs.append(cur[0]); ys.append(cur[1])
            for i in range(2, len(nums) - 1, 2):     # implicit L after M
                cur = (nums[i], nums[i + 1]); xs.append(cur[0]); ys.append(cur[1])
        elif cmd == "L":
            for i in range(0, len(nums) - 1, 2):
                cur = (nums[i], nums[i + 1]); xs.append(cur[0]); ys.append(cur[1])
        elif cmd == "C":
            for i in range(0, len(nums) - 5, 6):
                c1, c2, end = nums[i:i + 2], nums[i + 2:i + 4], nums[i + 4:i + 6]
                xs += _cubic_extrema(cur[0], c1[0], c2[0], end[0])
                ys += _cubic_extrema(cur[1], c1[1], c2[1], end[1])
                cur = (end[0], end[1])
        elif cmd == "Z":
            cur = start
    if not xs:
        return None
    return [min(xs) + dx, min(ys) + dy, max(xs) + dx, max(ys) + dy]


# Every character can show the standard expressions (2 Dec 2026: "expression set must"): its own stored ones first,
# then each standard one rig-core draws from the rig's eye, brow and mouth states (EXPRESSION_RULES there).
STANDARD_EXPRESSIONS = ("neutral", "happy", "sad", "angry", "scared", "surprised", "shocked", "worried", "tired",
                        "suspicious", "determined", "scheming")


def rig_expressions(rig):
    """A rig character's expressions: its stored ones, plus the standard set when it has eyes and a mouth to show them."""
    have = list((rig.get("face") or {}).get("expressions", {}))
    slots = rig.get("slots") or {}
    if "eye" in slots and "mouth" in slots:
        have += [e for e in STANDARD_EXPRESSIONS if e not in have]
    return have


def _union(boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def _inside(a, b):
    return a is not b and b[0] <= a[0] and b[1] <= a[1] and a[2] <= b[2] and a[3] <= b[3]


def flatten(sub, steps=8):
    """One subpath (absolute M/L/C/Z) -> a polygon of points (each curve sampled `steps` times)."""
    pts, cur = [], None
    for cmd, args in re.findall(r"([MLCZ])([^MLCZ]*)", sub):
        nums = [float(x) for x in _NUM.findall(args)]
        if cmd in "ML":
            for i in range(0, len(nums) - 1, 2):
                cur = (nums[i], nums[i + 1]); pts.append(cur)
        elif cmd == "C":
            for i in range(0, len(nums) - 5, 6):
                x1, y1, x2, y2, x3, y3 = nums[i:i + 6]
                x0, y0 = cur
                for k in range(1, steps + 1):
                    t = k / steps; mt = 1 - t
                    pts.append((mt ** 3 * x0 + 3 * mt * mt * t * x1 + 3 * mt * t * t * x2 + t ** 3 * x3,
                                mt ** 3 * y0 + 3 * mt * mt * t * y1 + 3 * mt * t * t * y2 + t ** 3 * y3))
                cur = (x3, y3)
    return pts


def point_in(poly, pt):
    """Even-odd ray cast: is pt inside the polygon?"""
    x, y = pt
    inside = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def outer_groups(parts):
    """Group subpaths into shapes: a subpath lying inside another (a hole, a pupil) joins it.
    -> [(outer_index, [indices])] where the outer is the one no other subpath contains."""
    boxes = [bbox(p) for p in parts]
    polys = [flatten(p) for p in parts]
    owner = list(range(len(parts)))
    for i, b in enumerate(boxes):
        area = lambda q: (q[2] - q[0]) * (q[3] - q[1])
        hosts = [j for j, o in enumerate(boxes)
                 if i != j and _inside(b, o) and point_in(polys[j], polys[i][0])]
        if hosts:
            owner[i] = min(hosts, key=lambda j: area(boxes[j]))     # the shape directly around it

    def top(i):
        seen = set()
        while owner[i] != i and i not in seen:
            seen.add(i); i = owner[i]
        return i
    groups = {}
    for i in range(len(parts)):
        groups.setdefault(top(i), []).append(i)
    return [(k, sorted(v)) for k, v in sorted(groups.items())], boxes


FACE_REGIONS = ("brows", "eyes", "nose", "mouth")


def split_face(d, rules):
    """Split one face path into its regions -> {"brows", "eyes", "nose", "mouth", "blink_ok"}.

    Subpaths are grouped into shapes (a hole or pupil joins the shape around
    it, so the even-odd fill still works) and each shape is placed by its
    centre: the mouth at or below rules["mouth_y"]; the nose at or below
    rules["nose_y"] when its centre x is inside rules["nose_x"]; above
    nose_y, on each side of rules["mid_x"], the LOWEST shape is the eye and
    the shapes above it are brows. Anything else (tears, sweat) is kept with
    the brows. A side with a single shape has its brow and eye drawn as one
    stroke: the face is marked blink_ok = False (a blink would erase the brow)."""
    parts = subpaths(d)
    groups, boxes = outer_groups(parts)
    out = {r: [] for r in FACE_REGIONS}
    nx0, nx1 = rules["nose_x"]
    sides = {"L": [], "R": []}
    for k, members in groups:
        b = boxes[k]
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        if cy >= rules["mouth_y"]:
            region = "mouth"
        elif cy >= rules["nose_y"] and nx0 <= cx <= nx1:
            region = "nose"
        elif cy < rules["nose_y"]:
            sides["L" if cx < rules["mid_x"] else "R"].append((cy, members))
            continue
        else:
            region = "brows"
        out[region] += [parts[i] for i in members]
    blink_ok = True
    for side in sides.values():
        side.sort(key=lambda t: t[0])
        if len(side) == 1:
            blink_ok = False
        for n, (cy, members) in enumerate(side):
            out["eyes" if n == len(side) - 1 else "brows"] += [parts[i] for i in members]
    res = {r: " ".join(v) for r, v in out.items()}
    res["blink_ok"] = blink_ok and bool(res["eyes"])
    return res


# ---------------------------------------------------------------- the "tree" parser

TREE_ELEMENTS = {"g", "path", "polygon", "polyline", "rect", "circle", "ellipse", "line",
                 "defs", "mask", "clipPath", "use", "linearGradient", "radialGradient", "stop"}
SKIP_ELEMENTS = {"title", "desc", "metadata"}
# SVG attribute -> React prop. Anything else is dropped (and reported).
TREE_ATTRS = {
    "id": "id", "d": "d", "points": "points", "x": "x", "y": "y", "width": "width", "height": "height",
    "cx": "cx", "cy": "cy", "r": "r", "rx": "rx", "ry": "ry", "x1": "x1", "y1": "y1", "x2": "x2", "y2": "y2",
    "fill": "fill", "fill-rule": "fillRule", "fill-opacity": "fillOpacity", "opacity": "opacity",
    "stroke": "stroke", "stroke-width": "strokeWidth", "stroke-linecap": "strokeLinecap",
    "stroke-linejoin": "strokeLinejoin", "stroke-opacity": "strokeOpacity", "stroke-miterlimit": "strokeMiterlimit",
    "transform": "transform", "mask": "mask", "clip-path": "clipPath", "clip-rule": "clipRule",
    "href": "href", "{http://www.w3.org/1999/xlink}href": "href",
    "offset": "offset", "stop-color": "stopColor", "stop-opacity": "stopOpacity",
    "gradientUnits": "gradientUnits", "gradientTransform": "gradientTransform",
    "maskUnits": "maskUnits", "maskContentUnits": "maskContentUnits", "clipPathUnits": "clipPathUnits",
    "fx": "fx", "fy": "fy",
}
_URL_REF = re.compile(r"\Aurl\(#[A-Za-z0-9_.:-]+\)\Z")
_HASH_REF = re.compile(r"\A#[A-Za-z0-9_.:-]+\Z")
_SAFE_VALUE = re.compile(r"\A[A-Za-z0-9#%.,()\s+\-]*\Z")


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def parse_svg_tree(path, id_prefix):
    """-> {"canvas": [w, h], "layers": [node], "dropped": [attr names]} where node =
    {"el": tag, "a": {react props}, "c": [nodes]}. Ids get `id_prefix` so two
    parts never share one; references (url(#…), #…) follow."""
    with open(path, "rb") as fh:
        raw = fh.read()
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise RigError(f"{os.path.basename(path)}: DOCTYPE or ENTITY declarations are not allowed")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        raise RigError(f"{os.path.basename(path)}: not valid SVG XML ({e})")
    if _local(root.tag) != "svg":
        raise RigError(f"{os.path.basename(path)}: the root element is not <svg>")
    vb = [float(x) for x in root.attrib.get("viewBox", "").replace(",", " ").split()]
    if len(vb) != 4 or vb[0] or vb[1]:
        raise RigError(f"{os.path.basename(path)}: expected a viewBox starting at 0 0")
    dropped = set()

    def ref(v):
        if v.startswith("#"):
            return "#" + id_prefix + v[1:]
        return re.sub(r"url\(#", "url(#" + id_prefix, v)

    def node(el):
        tag = _local(el.tag)
        if tag in SKIP_ELEMENTS:
            return None
        if tag not in TREE_ELEMENTS:
            raise RigError(f"{os.path.basename(path)}: unsupported SVG element <{tag}>")
        a = {}
        for k, v in el.attrib.items():
            prop = TREE_ATTRS.get(k)
            if prop is None:
                dropped.add(_local(k))
                continue
            v = v.strip()
            if prop == "id":
                a["id"] = id_prefix + v
            elif prop == "href":
                if not _HASH_REF.match(v):
                    raise RigError(f"{os.path.basename(path)}: <{tag}> links outside the file ({v!r})")
                a["href"] = ref(v)
            elif "url(" in v:
                if not _URL_REF.match(v):
                    raise RigError(f"{os.path.basename(path)}: {k}={v!r} is not a local url(#id)")
                a[prop] = ref(v)
            elif prop in ("d", "points"):
                if not re.match(r"\A[MmLlHhVvCcSsQqTtAaZz0-9eE\s,.+\-]*\Z", v):
                    raise RigError(f"{os.path.basename(path)}: <{tag}> has an odd {k}")
                a[prop] = v
            else:
                if not _SAFE_VALUE.match(v) or re.search(r"(?i)javascript|expression\(|data", v):
                    raise RigError(f"{os.path.basename(path)}: {k}={v!r} has characters a shape value never needs")
                a[prop] = v.upper() if prop in ("fill", "stroke", "stopColor") and HEX.match(v) else v
        kids = [n for n in (node(c) for c in el) if n]
        out = {"el": tag, "a": a}
        if kids:
            out["c"] = kids
        return out

    layers = [n for n in (node(c) for c in root) if n]
    return {"canvas": [vb[2], vb[3]], "layers": layers, "dropped": sorted(dropped)}


# ---------------------------------------------------------------- PNG frames (the "frames" kind)

_PNG_SIG = b"\x89PNG\r\n\x1a\n"
_PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}       # color type -> samples per pixel


def png_size(path):
    """(width, height) from the IHDR chunk, without decoding."""
    with open(path, "rb") as fh:
        head = fh.read(24)
    if head[:8] != _PNG_SIG or head[12:16] != b"IHDR":
        raise RigError(f"{os.path.basename(path)}: not a PNG file")
    return struct.unpack(">II", head[16:24])


def _png_rows(path):
    """-> (width, height, color type, bytes per pixel, [unfiltered row bytes], palette alpha map or None).

    Standard library only (zlib): 8-bit, non-interlaced PNGs of any color type.
    Anything else raises, so an odd file is caught at build time."""
    name = os.path.basename(path)
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:8] != _PNG_SIG:
        raise RigError(f"{name}: not a PNG file")
    pos, idat, ihdr, trns, plte = 8, [], None, b"", b""
    while pos + 8 <= len(data):
        ln, typ = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if typ == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", body)
        elif typ == b"IDAT":
            idat.append(body)
        elif typ == b"tRNS":
            trns = body
        elif typ == b"PLTE":
            plte = body
        elif typ == b"IEND":
            break
    if not ihdr:
        raise RigError(f"{name}: no IHDR chunk")
    w, h, depth, ctype, _, _, interlace = ihdr
    if depth != 8 or ctype not in _PNG_CHANNELS or interlace:
        raise RigError(f"{name}: only 8-bit, non-interlaced PNGs are supported (bit depth {depth}, color type {ctype}, interlace {interlace})")
    try:
        raw = zlib.decompress(b"".join(idat))
    except zlib.error as e:
        raise RigError(f"{name}: broken image data ({e})")
    bpp = _PNG_CHANNELS[ctype]
    stride = w * bpp
    if len(raw) < h * (stride + 1):
        raise RigError(f"{name}: image data is shorter than {w} x {h}")
    amap = bytes(trns[k] if k < len(trns) else 255 for k in range(256)) if ctype == 3 else None
    prev = bytearray(stride)
    rows = []
    i = 0
    for _ in range(h):
        ft = raw[i]
        line = bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        if ft == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 255
        elif ft == 2:
            line = bytearray((a + b) & 255 for a, b in zip(line, prev))
        elif ft == 3:
            for x in range(stride):
                line[x] = (line[x] + (((line[x - bpp] if x >= bpp else 0) + prev[x]) >> 1)) & 255
        elif ft == 4:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                b = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        elif ft != 0:
            raise RigError(f"{name}: unknown PNG row filter {ft}")
        rows.append(line)
        prev = line
    return w, h, ctype, bpp, rows, (amap, plte)


def read_png_alpha(path):
    """-> (width, height, [one bytes row of alpha (0-255) per pixel row]); a palette PNG takes its alpha
    from tRNS, a PNG without alpha is opaque."""
    w, h, ctype, _, rows, (amap, _) = _png_rows(path)
    out = []
    for line in rows:
        if ctype == 6:
            out.append(bytes(line[3::4]))
        elif ctype == 4:
            out.append(bytes(line[1::2]))
        elif ctype == 3:
            out.append(bytes(line).translate(amap))
        else:
            out.append(b"\xff" * w)
    return w, h, out


def read_png_rgba(path):
    """-> (width, height, bytes of RGBA, 4 per pixel, row after row): RGB and RGBA PNGs (what tools/rig_cutout.py writes)."""
    w, h, ctype, _, rows, _ = _png_rows(path)
    if ctype == 6:
        return w, h, b"".join(bytes(r) for r in rows)
    if ctype == 2:
        out = bytearray()
        for r in rows:
            for x in range(w):
                out += r[3 * x:3 * x + 3] + b"\xff"
        return w, h, bytes(out)
    raise RigError(f"{os.path.basename(path)}: read_png_rgba reads RGB or RGBA PNGs (color type {ctype})")


OPAQUE = 128        # alpha at or above this is "the drawing" (anti-aliased edges below it are not)


def alpha_box(rows):
    """[x0, y0, x1, y1) of the opaque pixels, or None for an empty frame."""
    ys = [y for y, r in enumerate(rows) if max(r) >= OPAQUE]
    if not ys:
        return None
    xs = [x for x in range(len(rows[0])) if any(rows[y][x] >= OPAQUE for y in ys)]
    return [xs[0], ys[0], xs[-1] + 1, ys[-1] + 1]


def opaque_runs(row, min_width=6):
    """The opaque stretches of one pixel row, [(x0, x1)] inclusive, at least `min_width` wide (a foot, not a toe tip)."""
    out, x, w = [], 0, len(row)
    while x < w:
        if row[x] >= OPAQUE:
            s = x
            while x < w and row[x] >= OPAQUE:
                x += 1
            if x - s >= min_width:
                out.append((s, x - 1))
        else:
            x += 1
    return out


def measure_advance(frames, ground, band, forward=1):
    """How far the figure moves between the frames of a walk or run cycle, in canvas pixels.

    `frames` = [(rows, drop)] in cycle order (drop = how far the frame is moved down
    to stand on the ground line). For each frame and the next (the last wraps to the
    first), the feet are the opaque stretches `band` pixels above the ground line in
    both frames; the planted foot is the one that moves backward the least (a
    swinging foot moves forward). The figure moves forward by exactly that much, so
    the planted foot stays where it is on screen. Steps with no planted foot in both
    frames (a passing pose, a flight phase) take the mean of the measured ones.
    -> (advance per step, how many steps were measured)."""
    feet = []
    for rows, drop in frames:
        y = ground - 1 - band - drop
        low = max((yy for yy, r in enumerate(rows) if max(r) >= OPAQUE), default=-1) + drop
        feet.append(opaque_runs(rows[y]) if 0 <= y < len(rows) and low >= ground - 1 - band else [])
    n = len(frames)
    shifts = []
    for i in range(n):
        best = None
        for a in feet[i]:
            for b in feet[(i + 1) % n]:
                if abs((a[1] - a[0]) - (b[1] - b[0])) > 10:
                    continue
                s = forward * ((b[0] + b[1]) - (a[0] + a[1])) / 2     # < 0: the foot moved backward
                if -70 <= s <= 3 and (best is None or abs(s) < abs(best)):
                    best = s
        shifts.append(None if best is None else max(0.0, -best))
    found = [s for s in shifts if s is not None]
    if not found:
        return None, 0
    mean = sum(found) / len(found)
    return [round(s if s is not None else mean, 1) for s in shifts], len(found)


def frame_name(file_name):
    """'character_robot_walk0.png' -> 'walk0' (the text after the last underscore)."""
    return os.path.splitext(os.path.basename(file_name))[0].rsplit("_", 1)[-1]


def tree_fills(nodes):
    """Every fill color used in a tree (to check tint fills and silhouettes)."""
    out = set()
    for n in nodes:
        f = n.get("a", {}).get("fill")
        if f and HEX.match(f):
            out.add(f.upper())
        out |= tree_fills(n.get("c", []))
    return out


# ---------------------------------------------------------------- rigs (the "rig" kind): bones, poses, gaits

def _mul(m, n):
    """Affine m · n; an affine is (a, b, c, d, e, f) as SVG's matrix(): x' = a x + c y + e, y' = b x + d y + f."""
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + c * B, b * A + d * B, a * C + c * D, b * C + d * D, a * E + c * F + e, b * E + d * F + f)


def _tr(x, y):
    return (1.0, 0.0, 0.0, 1.0, float(x), float(y))


def _rot(deg):
    r = math.radians(deg)
    return (math.cos(r), math.sin(r), -math.sin(r), math.cos(r), 0.0, 0.0)


def _sc(sx, sy):
    return (float(sx), 0.0, 0.0, float(sy), 0.0, 0.0)


def apply_affine(m, x, y):
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def _pair(v, default=1.0):
    if v is None:
        return (default, default)
    if isinstance(v, (int, float)):
        return (float(v), float(v))
    return (float(v[0]), float(v[1]))


def curve_at(keys, phase):
    """A periodic curve [[phase 0-1, value], …] at `phase` (wraps): cubic Hermite with Catmull-Rom tangents.
    rig-core.tsx (curveAt) computes exactly this, so a pose measured here is the pose drawn there."""
    n = len(keys)
    if n == 1:
        return float(keys[0][1])
    p = phase % 1.0
    ps = [k[0] for k in keys]
    vs = [k[1] for k in keys]
    i = n - 1
    for j in range(n):
        if ps[j] <= p:
            i = j
    j = (i + 1) % n
    p0, p1 = ps[i], ps[j] + (1.0 if j <= i else 0.0)
    if p < p0:
        p += 1.0
    span = max(1e-9, p1 - p0)
    t = (p - p0) / span

    def tangent(k):
        a, b = (k - 1) % n, (k + 1) % n
        pa = ps[a] - (1.0 if a >= k else 0.0)
        pb = ps[b] + (1.0 if b <= k else 0.0)
        return (vs[b] - vs[a]) / max(1e-9, pb - pa)
    m0, m1 = tangent(i) * span, tangent(j) * span
    t2, t3 = t * t, t * t * t
    return (2 * t3 - 3 * t2 + 1) * vs[i] + (t3 - 2 * t2 + t) * m0 + (-2 * t3 + 3 * t2) * vs[j] + (t3 - t2) * m1


def gait_angles(gait, phase):
    """{bone: degrees} of a gait at a phase (0-1 of its cycle). A bone's entry is [curve, phase offset]
    or [curve, phase offset, gain] (a coat panel follows its leg's curve, later and smaller)."""
    out = {}
    for bid, e in gait["bones"].items():
        cv, off = e[0], e[1]
        gain = e[2] if len(e) > 2 else 1.0
        out[bid] = gain * curve_at(gait["curves"][cv], phase + off)
    return out


# rig-core's natural walk and run (batch 2) draw every rig that has legs from their own keys, never from the stored
# gait curves above: the chest leans into the step and the head keeps level against it. A check of a drawn walk or run
# (character_build.neck_check) poses THIS, not the stored curves (whose run turns the head 7-8 degrees against the
# chest for the whole cycle; the drawn run turns it 4-6). Kept equal to rig-core (gaitParams, bodyAngles) by
# tools/tests/fixtures/natural_head.json, which both test suites check.
NATURAL_SWAY_MAX = 1.0          # rig-core SWAY_MAX
# the weight and energy rig-core guesses from a character's name and role (gaitStyleFromText), and the default
GUESSED_GAIT_STYLES = [{}, {"weight": 0.3, "energy": 0.85}, {"weight": 0.85, "energy": 0.2},
                       {"weight": 0.8, "energy": 0.4}, {"weight": 0.6, "energy": 0.25}]


def _unit(v):
    return 2.0 * (max(0.0, min(1.0, 0.5 if v is None else float(v))) - 0.5)


def natural_body_angles(kind, phase, style=None):
    """A person's chest and head in rig-core's steady natural walk or run (`kind` "walk" | "run") at `phase` (0-1 of
    the stride), for a weight and energy (0-1; rig-core GaitStyle): {"torso": deg, "head": deg (against the
    torso)}. A start's anticipation and a stop's settle stay inside this range (the head turns at most +1.6)."""
    st = style or {}
    e, w = _unit(st.get("energy")), _unit(st.get("weight"))
    heavy = max(0.0, w)
    if kind == "run":
        lean, lean_osc, steady, nod = 9 + 2 * e + 2 * heavy, 0.9, 0.9, 1.2
    else:
        lean, lean_osc, steady, nod = 2.5 + 1 * e + 4 * heavy, 0.7 + 0.2 * e, 0.85, 0.8 + 0.5 * e
    tau = 2 * math.pi
    osc = min(NATURAL_SWAY_MAX, lean_osc)
    torso = lean + osc * math.cos(tau * (2 * phase - 0.15))
    body_turn = osc * math.cos(tau * (2 * (phase - 0.04) - 0.15))
    head = -steady * body_turn - 0.55 * lean + nod * math.cos(tau * (2 * phase - 0.3))
    return {"torso": torso, "head": head}


def has_natural_gait(rig, view_id):
    """Does rig-core walk this rig the natural way (a person's two legs: thighs and shins in the view)?"""
    bones = {b.get("id") for b in ((rig.get("views") or {}).get(view_id) or {}).get("bones") or []}
    return {"thigh_r", "shin_r", "thigh_l", "shin_l"} <= bones


def _angle(m):
    return math.degrees(math.atan2(m[1], m[0]))


def _wrap(d):
    return (d + 180.0) % 360.0 - 180.0


def reach_target(rig, placed, reach, t=0.0):
    """The point (rig coordinates) a reach aims at: `at` on the `to` bone's piece, moved along `path` (piece
    pixels, periodic over `period` frames) at frame `t`."""
    ax, ay = reach["at"]
    path = reach.get("path")
    if path:
        n = len(path)
        ph = (t / reach.get("period", 24)) % 1.0
        ax += curve_at([[i / n, p[0]] for i, p in enumerate(path)], ph)
        ay += curve_at([[i / n, p[1]] for i, p in enumerate(path)], ph)
    return apply_affine(placed[reach["to"]]["image"], ax, ay)


def solve_reach(rig, view_id, sizes, angles, reach, states=None, mirror=None, t=0.0, grow=None):
    """Two-bone IK (as rig-core.tsx solveReach): new angles for reach["bones"] (an upper arm and its forearm)
    so that the point `tip` of the `end` bone's piece (a pen tip, a fist) lands on the reach's target. Of the
    two elbow positions, `bend` (1 or -1) picks one, else the one nearer the pose's own angles wins. The hand keeps its angle to the forearm. -> (angles, the tip's distance to the target after)."""
    b1, b2 = reach["bones"]
    placed = rig_pose(rig, view_id, sizes, angles, states, mirror, grow=grow)
    tx, ty = reach_target(rig, placed, reach, t)
    u, f = placed[b1]["frame"], placed[b2]["frame"]
    sx, sy = u[4], u[5]
    ex, ey = f[4], f[5]
    tip = apply_affine(placed[reach["end"]]["image"], *reach["tip"])
    th_u, th_f = _angle(u), _angle(f)
    l1 = math.hypot(ex - sx, ey - sy)
    phi1 = math.degrees(math.atan2(ey - sy, ex - sx)) - th_u
    l2 = math.hypot(tip[0] - ex, tip[1] - ey)
    phi2 = math.degrees(math.atan2(tip[1] - ey, tip[0] - ex)) - th_f
    d = math.hypot(tx - sx, ty - sy)
    d = min(max(d, abs(l1 - l2) + 1e-6), l1 + l2 - 1e-6)
    psi = math.degrees(math.atan2(ty - sy, tx - sx))
    beta = math.degrees(math.acos(max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)))))
    best = None
    for sgn in ((reach["bend"],) if reach.get("bend") in (1, -1) else (1, -1)):
        dir1 = psi + sgn * beta
        ex2, ey2 = sx + l1 * math.cos(math.radians(dir1)), sy + l1 * math.sin(math.radians(dir1))
        dir2 = math.degrees(math.atan2(ty - ey2, tx - ex2))
        d1 = _wrap((dir1 - phi1) - th_u)
        d2 = _wrap(((dir2 - phi2) - (dir1 - phi1)) - (th_f - th_u))
        cost = abs(d1) + abs(d2)
        if best is None or cost < best[0]:
            best = (cost, d1, d2)
    out = dict(angles)
    out[b1] = out.get(b1, 0.0) + best[1]
    out[b2] = out.get(b2, 0.0) + best[2]
    after = rig_pose(rig, view_id, sizes, out, states, mirror, grow=grow)
    tip2 = apply_affine(after[reach["end"]]["image"], *reach["tip"])
    return out, math.hypot(tip2[0] - tx, tip2[1] - ty)


def draw_order(draw, front_of=()):
    """A view's draw order with a pose's `front_of` bones moved to the end, in the pose's order (the last is on top)."""
    return [b for b in draw if b not in front_of] + [b for b in front_of if b in draw]


def rig_piece_of(rig, bone, states=None):
    """The piece a bone draws: its own, or its slot's piece for the slot's state (None = draws nothing)."""
    if "piece" in bone:
        return bone["piece"]
    slot = rig["slots"][bone["slot"]]
    state = (states or {}).get(bone["id"]) or (states or {}).get(bone["slot"]) or slot["default"]
    return slot["pattern"].replace("{state}", state).replace("{side}", bone.get("side", ""))


def rig_piece_scale(rig, bone, piece):
    p = rig["pieces"].get(piece, {})
    base = _pair(p.get("scale", rig["slots"][bone["slot"]].get("scale", 1.0) if "slot" in bone else 1.0))
    mul = _pair(bone.get("scale"))
    return (base[0] * mul[0], base[1] * mul[1])


def rig_piece_pivot(rig, bone, piece, sizes):
    if "pivot" in bone and "piece" in bone:
        return bone["pivot"]
    p = rig["pieces"].get(piece, {})
    if "pivot" in p:
        return p["pivot"]
    w, h = sizes[piece]
    return [w / 2.0, h / 2.0]


def _bone_width(rig, bone, sizes):
    """A bone's drawn width (rig units): its piece's width (a rect clip's, if narrower) times its scale (rig-core boneWidth)."""
    if not bone or "piece" not in bone or bone["piece"] not in sizes:
        return None
    pd = rig["pieces"].get(bone["piece"], {})
    w = sizes[bone["piece"]][0]
    c = bone.get("clip", pd.get("clip"))
    if c and isinstance(c[0], (int, float)):
        w = min(w, c[2] - c[0])
    return w * abs(_pair(pd.get("scale", 1.0))[0] * _pair(bone.get("scale"))[0])


def hip_widen(rig, view_id, sizes):
    """Hub batch 6 (as rig-core hipWiden): how much wider the hips' PIECE is drawn in a view that does not face us, so
    hips / torso is the same as facing us (three-quarter hips were narrowed to the legs' span under a wide jacket).
    Only the piece: the legs keep their joints. 1 facing us."""
    view = rig["views"].get(view_id)
    front = next((k for k, v in rig["views"].items() if v.get("faces") == "camera"), None)
    if not view or not front or view.get("faces") == "camera":
        return 1.0
    bone = lambda v, i: next((b for b in rig["views"][v]["bones"] if b["id"] == i), None)  # noqa: E731
    hf, tf = _bone_width(rig, bone(front, "pelvis"), sizes), _bone_width(rig, bone(front, "torso"), sizes)
    hv, tv = _bone_width(rig, bone(view_id, "pelvis"), sizes), _bone_width(rig, bone(view_id, "torso"), sizes)
    if not (hf and tf and hv and tv):
        return 1.0
    f = max(0.75, min(1.6, (hf / tf) * tv / hv))
    return min(f, max(1.0, _hip_fit(rig, view, sizes)))


HIP_FIT_INSET = 0.06   # the share of a thigh piece's width outside its drawn outline (the cut margin)


def _hip_fit(rig, view, sizes):
    """Hub batch 6 (as rig-core hipFit): hips cut straight at the crotch (jeans: they blend into the thighs) are never
    drawn wider than the thighs' outer span at rest — any width past the legs there shows as a hard step, a
    see-through fade or a bare cut. How much wider than stored they may be (inf = no limit: drawn shorts, a skirt)."""
    bones = {b["id"]: b for b in view["bones"]}
    pel = bones.get("pelvis")
    if not pel or "piece" not in pel or pel["piece"] not in sizes:
        return float("inf")
    pd = rig["pieces"].get(pel["piece"], {})
    c = pel.get("clip", pd.get("clip"))
    if not c or not isinstance(c[0], (int, float)):
        return float("inf")
    x0, x1 = c[0], c[2]
    px = (pel.get("pivot") or pd.get("pivot") or [sizes[pel["piece"]][0] / 2.0])[0]
    hs = abs(_pair(pd.get("scale", 1.0))[0] * _pair(pel.get("scale"))[0])
    lo, hi = [], []
    for tid in ("thigh_r", "thigh_l"):
        t = bones.get(tid)
        if not t or "piece" not in t or t["piece"] not in sizes or not t.get("at"):
            return float("inf")
        tp = rig["pieces"].get(t["piece"], {})
        w = sizes[t["piece"]][0]
        tpx = (t.get("pivot") or tp.get("pivot") or [w / 2.0])[0]
        k = abs(_pair(tp.get("scale", 1.0))[0] * _pair(t.get("scale"))[0]) / hs     # thigh px -> hip px
        lo.append(t["at"][0] + (HIP_FIT_INSET * w - tpx) * k)
        hi.append(t["at"][0] + ((1 - HIP_FIT_INSET) * w - tpx) * k)
    L, R = min(lo), max(hi)
    if not (x1 > px > x0):
        return float("inf")
    return max(0.0, min((R - px) / (x1 - px), (px - L) / (px - x0)))


def rig_pose(rig, view_id, sizes, angles=None, states=None, mirror=None, offset=(0.0, 0.0), grow=None, nudge=None):
    """Forward kinematics of one view: {bone id: {frame, piece, image}}.

    frame = the bone's frame (origin at its joint, rig units) -> rig coordinates;
    image = the bone's piece pixels -> rig coordinates (None when it draws nothing).
    A child's joint is the point `at` on its parent's piece. A slot piece with an
    `aim` (the way it points in its own pixels) is turned to point down its bone."""
    view = rig["views"][view_id]
    angles = angles or {}
    mirror = mirror or {}
    out = {}
    for bone in view["bones"]:
        bid = bone["id"]
        piece = rig_piece_of(rig, bone, states)
        rot = bone.get("rot", 0.0) + angles.get(bid, 0.0)
        if "parent" not in bone:
            rx, ry = view["root"]
            frame = _mul(_tr(rx + offset[0], ry + offset[1]), _rot(rot))
        else:
            par = out[bone["parent"]]
            psx, psy = par["scale"]
            px, py = par["pivot"]
            ax, ay = bone["at"]
            nx, ny = (nudge or {}).get(bid, (0.0, 0.0))        # hub batch 5 (as rig-core): a walk gathers the hips' joints
            frame = _mul(par["frame"], _mul(_tr((ax - px) * psx + nx, (ay - py) * psy + ny), _rot(rot)))
        sx, sy = rig_piece_scale(rig, bone, piece)
        gx, gy = (grow or {}).get(bid, (1.0, 1.0))
        sx, sy = sx * gx, sy * gy
        pivot = rig_piece_pivot(rig, bone, piece, sizes)
        aim = rig["pieces"].get(piece, {}).get("aim")
        # 14 Dec 2026: one drawing per eye and brow state: the second eye and brow mirrored in every view (rig-core pairedFlip)
        slot = rig.get("slots", {}).get(bone.get("slot") or "")
        paired = (bid in ("eye_l", "brow_l") and not bone.get("piece") and bool(slot)
                  and "{side}" not in (slot.get("pattern") or ""))
        flip = mirror.get(bid, bone.get("mirror", paired))
        img = frame
        if aim is not None:
            img = _mul(img, _rot((90.0 - aim) * (-1 if flip else 1)))
        wide = hip_widen(rig, view_id, sizes) if bid == "pelvis" else 1.0      # hub batch 6: the hips as wide as facing us
        img = _mul(img, _mul(_sc((-sx if flip else sx) * wide, sy), _tr(-pivot[0], -pivot[1])))
        # a bone's own clip has no fade (facing away from us the hips end in a V: _taper_hips)
        out[bid] = {"frame": frame, "piece": piece, "image": img, "scale": (sx, sy), "pivot": pivot,
                    "clip": bone.get("clip", rig["pieces"].get(piece, {}).get("clip")),
                    "fade": 0 if ("clip" in bone or bid == "pelvis") else rig["pieces"].get(piece, {}).get("fade", 0)}
    if view.get("faces") != "camera":
        _taper_hips(rig, view, out, sizes)
    return out


INK_LINE = (27, 26, 31)   # rig-core INK_LINE: a cut edge inked in the built characters' dark ink
THIGH_INSET = 0.12   # the share of a thigh piece's width outside its fill (ink, cut margin): the hips end inside it


def _inv(m):
    a, b, c, d, e, f = m
    det = a * d - b * c
    return (d / det, -b / det, -c / det, a / det, (c * f - d * e) / det, (b * e - a * f) / det)


def hip_fade(rig, piece, sizes=None):
    """The hips' band at the crotch cut, in their px (rig-core hipFade): the build's stored `fade`, else 12 % of the
    piece; 0 when the hips have no crotch cut."""
    pd = rig["pieces"].get(piece, {})
    c = pd.get("clip")
    if not c or not isinstance(c[0], (int, float)):
        return 0.0
    if pd.get("fade"):
        return float(pd["fade"])
    h = (sizes or {}).get(piece, pd.get("size") or (0, 0))[1]
    return max(3.0, 0.12 * float(h))


def thigh_span(pd, w, y):
    """Where a thigh is really drawn across at row y of its piece (rig-core thighSpan): its measured `edges`, else the
    width less THIGH_INSET each side."""
    e = pd.get("edges") or []
    if e:
        k = 0
        while k < len(e) - 1 and e[k + 1][0] <= y:
            k += 1
        A, B = e[k], e[min(len(e) - 1, k + 1)]
        t = max(0.0, min(1.0, (y - A[0]) / (B[0] - A[0]))) if B[0] > A[0] else 0.0
        return (A[1] + (B[1] - A[1]) * t, A[2] + (B[2] - A[2]) * t)
    return (THIGH_INSET * w, (1 - THIGH_INSET) * w)


def _taper_hips(rig, view, out, sizes):
    """As rig-core taperHips (12 Dec 2026): hips cut straight at the crotch, in a view that does not face us, end in an
    opaque V over the legs (no see-through fade): full width above the band, then in to the thighs' drawn outer edges
    for this pose and down to the crotch between the hip joints."""
    pel = out.get("pelvis")
    c = pel and pel.get("clip")
    if not c or not isinstance(c[0], (int, float)):
        return
    x0, y0, x1, y1 = c
    band = hip_fade(rig, pel["piece"], sizes)
    yt = max(y0, y1 - band)
    pel["fade"], pel["fade_to"] = 0, None
    legs = [(b, out[b["id"]]) for b in view["bones"] if b["id"] in ("thigh_r", "thigh_l") and b.get("at") and b["id"] in out]
    if len(legs) < 2 or not band or not yt < y1:
        return
    inv = _inv(pel["image"])
    xs, joints = [], []
    for _, p in legs:
        if p["piece"] not in sizes:
            return
        w, h = sizes[p["piece"]]
        pd = rig["pieces"].get(p["piece"], {})
        joints.append(apply_affine(inv, p["frame"][4], p["frame"][5])[0])
        top, bot = p["pivot"][1], p["pivot"][1] + 0.6 * max(1.0, h - p["pivot"][1])
        sT, sB = thigh_span(pd, w, top), thigh_span(pd, w, bot)
        for i in (0, 1):
            A = apply_affine(inv, *apply_affine(p["image"], sT[i], top))
            B = apply_affine(inv, *apply_affine(p["image"], sB[i], bot))
            if abs(B[1] - A[1]) < 1e-6:
                continue
            t = (yt - A[1]) / (B[1] - A[1])
            xs.append(A[0] + t * (B[0] - A[0]))
    if len(xs) < 2:
        return
    L, R = max(x0, min(xs)), min(x1, max(xs))
    if R > L:
        M = max(L + 1, min(R - 1, (joints[0] + joints[1]) / 2))
        ys = max(y0, yt - band)                     # the sides taper in from one band higher: a slope, never a ledge
        pel["clip"] = [[x0, y0], [x1, y0], [x1, ys], [R, yt], [M, y1], [L, yt], [x0, ys]]
        pw, ph = sizes.get(pel["piece"], (100, 100))
        pel["ink"] = [[[x0, ys], [L, yt]], [[x1, ys], [R, yt]]]   # the sloped sides inked where the hips are drawn
        pel["ink_width"] = max(2.0, 0.03 * min(pw, ph))


def ink_piece(im, b):
    """12 Dec 2026 (as rig-core): a placed piece's `ink` lines drawn on its RGBA picture (PIL), shown only where the
    picture was drawn before its clip (its own alpha), so a cut side reads as its outline."""
    import numpy as np
    from PIL import Image as _Image, ImageDraw as _Draw
    if not b.get("ink"):
        return im
    base = im.copy()
    lines = _Image.new("RGBA", im.size, (0, 0, 0, 0))
    for p0, p1 in b["ink"]:
        _Draw.Draw(lines).line([tuple(p0), tuple(p1)], fill=INK_LINE + (255,), width=max(1, int(round(b.get("ink_width", 3)))))
    a = np.asarray(lines)[..., 3].astype(float) * (np.asarray(b["_alpha"]) / 255.0 if "_alpha" in b else 1.0)
    lines.putalpha(_Image.fromarray(a.astype(np.uint8)))
    return _Image.alpha_composite(base, lines)


def clip_contains(clip, x, y):
    """Is the piece point (x, y) inside a clip (a rect [x0, y0, x1, y1] or a polygon [[x, y], …]; None = all)?"""
    if not clip:
        return True
    if isinstance(clip[0], (int, float)):
        return clip[0] <= x < clip[2] and clip[1] <= y < clip[3]
    return point_in([tuple(p) for p in clip], (x, y))


def _lowest_contact(rig, placed, bone_id):
    """The lowest of a foot's contact points (rig coordinates) and its index."""
    b = placed[bone_id]
    pts = [apply_affine(b["image"], x, y) for x, y in rig["pieces"][b["piece"]]["contacts"]]
    k = max(range(len(pts)), key=lambda i: pts[i][1])
    return pts[k], k


def rig_feet(rig, view_id):
    """The bones whose pieces have ground contact points (the feet), in draw order."""
    return [b["id"] for b in rig["views"][view_id]["bones"] if "piece" in b and rig["pieces"].get(b["piece"], {}).get("contacts")]


def measure_gait(rig, gait, sizes):
    """A gait's cycle, sampled once per frame: how far the body moves (advance, rig units)
    and how far it drops (drop, + = down) at each sample, so the stance foot stays planted
    on the ground: the stance foot is the lower one; the body moves forward by exactly as
    much as that foot's lowest contact point moves back, and down until the lowest foot
    touches the rest pose's ground. -> {advance, drop, stride, ground}."""
    view = gait["view"]
    feet = rig_feet(rig, view)
    if len(feet) < 2:
        raise RigError(f"gait in view {view}: needs two feet (pieces with contacts)")
    rest = rig_pose(rig, view, sizes)
    ground = max(_lowest_contact(rig, rest, f)[0][1] for f in feet)
    n = gait["frames"]
    poses = [rig_pose(rig, view, sizes, angles=gait_angles(gait, i / n)) for i in range(n)]
    drop, adv = [], []
    for i in range(n):
        lows = {f: _lowest_contact(rig, poses[i], f) for f in feet}
        stance = max(feet, key=lambda f: lows[f][0][1])
        drop.append(round(ground - lows[stance][0][1], 2))
        (x0, _), k = lows[stance]
        nxt = poses[(i + 1) % n][stance]
        x1, _ = apply_affine(nxt["image"], *rig["pieces"][nxt["piece"]]["contacts"][k])
        adv.append(max(0.0, x0 - x1))
    raw = list(adv)
    win = int(gait.get("smooth", 1))
    if win > 1:          # a circular moving average: an even speed, the stance foot slides by the difference
        h = win // 2
        adv = [sum(raw[(i + j) % n] for j in range(-h, h + 1)) / (2 * h + 1) for i in range(n)]
    # how far the stance foot slides over a cycle (0 when the feet are planted exactly)
    slide = max(abs(sum(adv[:i + 1]) - sum(raw[:i + 1])) for i in range(n))
    return {"advance": [round(a, 2) for a in adv], "drop": drop, "stride": round(sum(adv), 1), "ground": round(ground, 2),
            "slide": round(slide, 1)}


# ---------------------------------------------------------------- manifest checks

def _pt(v, what):
    if not (isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)):
        raise RigError(f"{what} must be a point [x, y]")
    return v


def _text(v, what, lo=1, hi=500):
    if not isinstance(v, str) or not lo <= len(v.strip()) <= hi:
        raise RigError(f"{what} must be text of {lo}-{hi} characters")
    return v.strip()


def validate_library(lib, folder):
    """Check a library.json (before reading its SVGs); raises RigError naming the field."""
    name = os.path.basename(folder.rstrip("/"))
    w = f"{name}/library.json"
    if not isinstance(lib, dict):
        raise RigError(f"{w}: must be a JSON object")
    if lib.get("schema") != SCHEMA:
        raise RigError(f"{w}: schema must be \"{SCHEMA}\"")
    lid = lib.get("id")
    if not isinstance(lid, str) or not LIB_ID.match(lid):
        raise RigError(f"{w}: id must be 2-40 lowercase letters, digits and dashes, starting with a letter")
    if lid != name:
        raise RigError(f"{w}: id {lid!r} must equal its folder name {name!r}")
    _text(lib.get("name"), f"{w}: name", 1, 60)
    lic = lib.get("license")
    if not isinstance(lic, dict):
        raise RigError(f"{w}: license must be an object {{name, url, file, commercial_use, attribution_required}}")
    _text(lic.get("name"), f"{w}: license.name", 1, 120)
    if not isinstance(lic.get("url"), str) or not lic["url"].startswith("https://"):
        raise RigError(f"{w}: license.url must be an https:// link to the license")
    if not isinstance(lic.get("file"), str) or not os.path.isfile(os.path.join(folder, lic["file"])):
        raise RigError(f"{w}: license.file must name the license file in the library folder")
    if lic.get("commercial_use") is not True:
        raise RigError(f"{w}: license.commercial_use must be true: a library that is not free for commercial use cannot be installed")
    if not isinstance(lic.get("attribution_required"), bool):
        raise RigError(f"{w}: license.attribution_required must be true or false")
    _text(lib.get("credit"), f"{w}: credit", 1, 200)
    _text(lib.get("art_style"), f"{w}: art_style", 1, 500)
    _text(lib.get("source"), f"{w}: source", 1, 1000)
    views = lib.get("views")
    if not isinstance(views, list) or "front" not in views or any(v not in VIEWS for v in views):
        raise RigError(f"{w}: views must list \"front\" (and may add {', '.join(VIEWS[1:])})")
    kind = lib.get("kind", "parts")
    if kind not in KINDS:
        raise RigError(f"{w}: kind must be \"parts\" (SVG parts assembled into a figure), \"frames\" (whole-character PNG frames) or \"rig\" (cut-out pieces on bones)")
    if lib.get("facing", "front") not in FACINGS:
        raise RigError(f"{w}: facing must be \"front\", \"left\" or \"right\" (the way the drawn figures face)")
    if kind == "frames":
        return _validate_frames(lib, folder, w)
    if kind == "rig":
        return _validate_rig_library(lib, folder, w)
    if lib.get("parser") not in ("paths", "tree"):
        raise RigError(f"{w}: parser must be \"paths\" or \"tree\"")
    fams = lib.get("families")
    if not isinstance(fams, dict) or not fams:
        raise RigError(f"{w}: families must name at least one pose family (e.g. standing)")
    for fid, f in fams.items():
        if not TYPE_ID.match(fid):
            raise RigError(f"{w}: family id {fid!r}: lowercase letters, digits and _ only")
        if not isinstance(f, dict) or not isinstance(f.get("anchors"), dict):
            raise RigError(f"{w}: families.{fid} needs anchors {{name: [x, y]}}")
        for an, p in f["anchors"].items():
            _pt(p, f"{w}: families.{fid}.anchors.{an}")
        if "canvas" in f:
            _pt(f["canvas"], f"{w}: families.{fid}.canvas")
        lean = f.get("lean", 0)
        if not isinstance(lean, (int, float)) or isinstance(lean, bool) or not 0 <= lean <= 3:
            raise RigError(f"{w}: families.{fid}.lean must be a number from 0 to 3")
    if not isinstance(lib.get("mix_families"), bool):
        raise RigError(f"{w}: mix_families must be true or false (may one character stand in one scene and sit in another?)")
    ground = lib.get("ground")
    if not isinstance(ground, dict) or ground.get("mode") not in ("align", "canvas"):
        raise RigError(f"{w}: ground.mode must be \"align\" (every pose on one measured ground line) or \"canvas\"")
    if any(f not in fams for f in ground.get("canvas_families", [])) or not isinstance(ground.get("canvas_families", []), list):
        raise RigError(f"{w}: ground.canvas_families must list families whose ground is the canvas bottom")
    if ground["mode"] == "align" and lib["parser"] != "paths":
        raise RigError(f"{w}: ground.mode \"align\" needs the \"paths\" parser (exact bounding boxes)")
    types = lib.get("part_types")
    if not isinstance(types, list) or not types:
        raise RigError(f"{w}: part_types must list the part types")
    seen, roots = [], []
    for i, t in enumerate(types):
        where = f"{w}: part_types[{i}]"
        if not isinstance(t, dict) or not isinstance(t.get("id"), str) or not TYPE_ID.match(t["id"]):
            raise RigError(f"{where}: id must be lowercase letters, digits and _")
        tid = t["id"]
        if tid in seen:
            raise RigError(f"{where}: part type {tid!r} is listed twice")
        _text(t.get("label"), f"{where} ({tid}): label", 1, 40)
        if t.get("root"):
            roots.append(tid)
            folders = t.get("folders")
            if not isinstance(folders, dict) or set(folders) != set(fams):
                raise RigError(f"{where} ({tid}): the root part type needs folders {{family: folder}} for every family ({', '.join(fams)})")
            for fam, fo in folders.items():
                _folder(folder, fo, f"{where} ({tid}).folders.{fam}")
            if "attach" in t:
                raise RigError(f"{where} ({tid}): the root part type is not attached to anything (use \"at\")")
        else:
            _folder(folder, t.get("folder"), f"{where} ({tid}).folder")
            att = t.get("attach")
            if att is None and "at" not in t:
                raise RigError(f"{where} ({tid}): give \"at\": [x, y] (its place in the figure) or \"attach\"")
            if att is not None:
                if not isinstance(att, dict):
                    raise RigError(f"{where} ({tid}).attach must be an object")
                if "anchor" in att:
                    for fid, f in fams.items():
                        if att["anchor"] not in f["anchors"]:
                            raise RigError(f"{where} ({tid}).attach.anchor {att['anchor']!r} is not an anchor of family {fid}")
                elif "to" in att:
                    if att["to"] not in seen:
                        raise RigError(f"{where} ({tid}).attach.to must name a part type listed before it")
                    _pt(att.get("at"), f"{where} ({tid}).attach.at")
                else:
                    raise RigError(f"{where} ({tid}).attach needs \"anchor\" or \"to\" + \"at\"")
        if "at" in t:
            _pt(t["at"], f"{where} ({tid}).at")
        if "canvas" in t:
            _pt(t["canvas"], f"{where} ({tid}).canvas")
        if "tilt" in t:
            if not isinstance(t["tilt"], dict):
                raise RigError(f"{where} ({tid}).tilt must be {{pivot: [x, y]}}")
            _pt(t["tilt"].get("pivot"), f"{where} ({tid}).tilt.pivot")
        for flag in ("optional", "poseable", "root"):
            if flag in t and not isinstance(t[flag], bool):
                raise RigError(f"{where} ({tid}).{flag} must be true or false")
        seen.append(tid)
    if len(roots) != 1:
        raise RigError(f"{w}: exactly one part type must be the root (\"root\": true), found {len(roots)}")
    order = lib.get("draw_order")
    if not isinstance(order, list) or sorted(order) != sorted(seen):
        raise RigError(f"{w}: draw_order must list every part type once ({', '.join(seen)})")
    sway = lib.get("sway")
    if not isinstance(sway, dict) or not isinstance(sway.get("cut"), bool):
        raise RigError(f"{w}: sway must be {{pivot, cut, upper?}}")
    for fid, f in fams.items():
        if sway.get("pivot") not in f["anchors"]:
            raise RigError(f"{w}: sway.pivot must be an anchor of every family (missing in {fid})")
    if not sway["cut"]:
        up = sway.get("upper")
        if not isinstance(up, list) or not up or any(u not in seen or u == roots[0] for u in up):
            raise RigError(f"{w}: sway.upper must list the part types that lean from the pivot (not the root)")
    tint = lib.get("tint")
    if tint is not None:
        if not isinstance(tint, dict):
            raise RigError(f"{w}: tint must be {{label, fills, presets}} or null")
        _text(tint.get("label"), f"{w}: tint.label", 1, 40)
        fills = tint.get("fills")
        if not isinstance(fills, dict) or not fills or any(not HEX.match(k) or not isinstance(v, (int, float)) or not 0.2 <= v <= 1.5
                                                           for k, v in fills.items()):
            raise RigError(f"{w}: tint.fills must map #RRGGBB colors to a shade factor (0.2-1.5)")
        if any(not isinstance(p, str) or not HEX.match(p) for p in tint.get("presets", [])):
            raise RigError(f"{w}: tint.presets must be #RRGGBB colors")
    face = lib.get("face")
    if face is not None:
        if not isinstance(face, dict) or face.get("type") not in seen:
            raise RigError(f"{w}: face.type must name the part type that holds the faces")
        if lib["parser"] != "paths":
            raise RigError(f"{w}: faces (blink, talk) need the \"paths\" parser")
        for k in ("split", "expressions", "blink", "talk"):
            if not isinstance(face.get(k), dict):
                raise RigError(f"{w}: face.{k} must be an object")
    outfits = lib.get("outfits", {})
    if not isinstance(outfits, dict) or any(k not in seen or not isinstance(v, dict) for k, v in outfits.items()):
        raise RigError(f"{w}: outfits must be {{poseable part type: {{part id: outfit group}}}}")
    for k in outfits:
        if not next(t for t in types if t["id"] == k).get("poseable"):
            raise RigError(f"{w}: outfits.{k}: only a poseable part type has outfit groups")
    for k in ("defaults", "silhouette"):
        if not isinstance(lib.get(k), dict):
            raise RigError(f"{w}: {k} must give a part for every part type that is not optional")
    pad = lib.get("view_pad", 30)
    if not isinstance(pad, (int, float)) or not 0 <= pad <= 500:
        raise RigError(f"{w}: view_pad must be a number from 0 to 500")
    acts = lib.get("actions", {})
    if not isinstance(acts, dict):
        raise RigError(f"{w}: actions must be {{action id: {{label, poses?: {{pose part type: [part ids]}}, family?}}}}")
    poseable = [t["id"] for t in types if t.get("poseable")]
    for aid, a in acts.items():
        where = f"{w}: actions.{aid}"
        if not TYPE_ID.match(aid):
            raise RigError(f"{where}: an action id is lowercase letters, digits and _")
        if not isinstance(a, dict):
            raise RigError(f"{where} must be an object")
        _text(a.get("label"), f"{where}.label", 1, 40)
        if "poses" not in a and "family" not in a:
            raise RigError(f"{where}: give \"poses\" (the pose parts that do it) or \"family\" (a pose family, e.g. sitting)")
        if "poses" in a and (not isinstance(a["poses"], dict) or not a["poses"]
                             or any(k not in poseable or not isinstance(v, list) or not v for k, v in a["poses"].items())):
            raise RigError(f"{where}.poses must be {{pose part type ({', '.join(poseable)}): [part ids]}}")
        if "family" in a and a["family"] not in fams:
            raise RigError(f"{where}.family must be one of the families ({', '.join(fams)})")
    return lib


def _number(v, what, lo, hi):
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not lo <= v <= hi:
        raise RigError(f"{what} must be a number from {lo} to {hi}")
    return v


def _validate_frames(lib, folder, w):
    """The rest of a frames library's library.json (whole-character PNG frames)."""
    canvas = _pt(lib.get("canvas"), f"{w}: canvas (every frame's size in pixels)")
    if any(not isinstance(v, int) or not 16 <= v <= 4096 for v in canvas):
        raise RigError(f"{w}: canvas must be whole pixel sizes from 16 to 4096")
    ground = lib.get("ground")
    if not isinstance(ground, dict) or ground.get("mode") != "canvas":
        raise RigError(f"{w}: ground.mode must be \"canvas\" (the ground line is the bottom of every frame)")
    _number(ground.get("contact_band", 4), f"{w}: ground.contact_band", 1, 40)
    if lib.get("facing") not in ("left", "right"):
        raise RigError(f"{w}: facing must be \"left\" or \"right\": the way the walk and run cycles move")
    chars = lib.get("characters")
    if not isinstance(chars, dict) or not chars:
        raise RigError(f"{w}: characters must be {{character id: {{label, folder}}}}")
    for cid, c in chars.items():
        if not PART_ID.match(cid):
            raise RigError(f"{w}: character id {cid!r}: lowercase letters, digits and dashes")
        if not isinstance(c, dict):
            raise RigError(f"{w}: characters.{cid} must be {{label, folder}}")
        _text(c.get("label"), f"{w}: characters.{cid}.label", 1, 40)
        _folder(folder, c.get("folder"), f"{w}: characters.{cid}.folder", ".png")
    acts = lib.get("actions")
    if not isinstance(acts, dict) or not acts:
        raise RigError(f"{w}: actions must name the actions {{id: {{label, frames, fps?, loop?, lock?, hop?}}}}")
    for aid, a in acts.items():
        where = f"{w}: actions.{aid}"
        if not TYPE_ID.match(aid):
            raise RigError(f"{where}: an action id is lowercase letters, digits and _")
        if not isinstance(a, dict):
            raise RigError(f"{where} must be an object")
        _text(a.get("label"), f"{where}.label", 1, 40)
        fr = a.get("frames")
        if not isinstance(fr, list) or not fr or len(fr) > 60 or any(not isinstance(x, str) or not FRAME_NAME.match(x) for x in fr):
            raise RigError(f"{where}.frames must list 1-60 frame names (a frame file's name after its last _)")
        if len(fr) > 1:
            _number(a.get("fps"), f"{where}.fps (a sequence needs its speed)", 1, 60)
        elif "fps" in a:
            _number(a["fps"], f"{where}.fps", 1, 60)
        for flag in ("loop", "hop"):
            if flag in a and not isinstance(a[flag], bool):
                raise RigError(f"{where}.{flag} must be true or false")
        if a.get("lock", False) not in (True, False, "cycle"):
            raise RigError(f"{where}.lock must be true (every frame on the ground line), \"cycle\" (the whole cycle by one amount) or false")
    roles = lib.get("roles")
    if not isinstance(roles, dict) or any(r not in roles for r in ROLES):
        raise RigError(f"{w}: roles must name the action for {', '.join(ROLES)} (and may name {', '.join(OPTIONAL_ROLES)})")
    for r, aid in roles.items():
        if r not in ROLES + OPTIONAL_ROLES:
            raise RigError(f"{w}: roles.{r}: the roles are {', '.join(ROLES + OPTIONAL_ROLES)}")
        if aid not in acts:
            raise RigError(f"{w}: roles.{r} names {aid!r}, which is not an action")
    for r in ("walk", "run"):
        a = acts[roles[r]]
        if len(a["frames"]) < 2 or not a.get("loop"):
            raise RigError(f"{w}: roles.{r} must be a looping cycle of 2 or more frames (actions.{roles[r]})")
    tint = lib.get("tint")
    if tint is not None:
        if not isinstance(tint, dict) or tint.get("mode") != "wash":
            raise RigError(f"{w}: a frames library's tint is {{label, mode: \"wash\", strength, presets}} (a color washed over the frames) or null")
        _text(tint.get("label"), f"{w}: tint.label", 1, 40)
        _number(tint.get("strength"), f"{w}: tint.strength", 0.05, 1)
        if any(not isinstance(p, str) or not HEX.match(p) for p in tint.get("presets", [])):
            raise RigError(f"{w}: tint.presets must be #RRGGBB colors")
    for k in ("defaults", "silhouette"):
        v = lib.get(k)
        if not isinstance(v, dict) or set(v) != {FRAMES_TYPE} or v[FRAMES_TYPE] not in chars:
            raise RigError(f"{w}: {k} must be {{\"{FRAMES_TYPE}\": a character id}}")
    return lib


def _folder(lib_dir, rel, what, ext=".svg"):
    if not isinstance(rel, str) or rel.startswith("/") or ".." in rel.split("/"):
        raise RigError(f"{what} must be a folder inside the library")
    full = os.path.join(lib_dir, rel)
    if not os.path.isdir(full):
        raise RigError(f"{what}: {rel} does not exist")
    if not any(f.lower().endswith(ext) for f in os.listdir(full)):
        raise RigError(f"{what}: {rel} holds no {ext} files")
    return full


# ---------------------------------------------------------------- build

def library_dirs(root=LIBS):
    """Every installed library: the folders under kits/libraries/ that hold a library.json."""
    if not os.path.isdir(root):
        return []
    return [os.path.join(root, d) for d in sorted(os.listdir(root))
            if not d.startswith((".", "_")) and os.path.isfile(os.path.join(root, d, "library.json"))]


def load_library(folder):
    path = os.path.join(folder, "library.json")
    try:
        with open(path, encoding="utf-8") as fh:
            lib = json.load(fh)
    except json.JSONDecodeError as e:
        raise RigError(f"{os.path.basename(folder)}/library.json is not valid JSON: {e.msg} (line {e.lineno})")
    return validate_library(lib, folder)


def _files(folder):
    return sorted(f for f in os.listdir(folder) if f.lower().endswith(".svg"))


def _type(lib, tid):
    return next(t for t in lib["part_types"] if t["id"] == tid)


def _root(lib):
    return next(t for t in lib["part_types"] if t.get("root"))


def type_offsets(lib):
    """{type: {family: [x, y]}}: where each part type's top-left sits in the figure, per family."""
    out = {}
    for t in lib["part_types"]:
        out[t["id"]] = {}
        for fid, f in lib["families"].items():
            if t.get("root") or "attach" not in t:
                p = t.get("at", [0, 0])
            elif "anchor" in t["attach"]:
                p = f["anchors"][t["attach"]["anchor"]]
            else:
                base = out[t["attach"]["to"]][fid]
                p = [base[0] + t["attach"]["at"][0], base[1] + t["attach"]["at"][1]]
            out[t["id"]][fid] = [round(p[0], 2), round(p[1], 2)]
    return out


def tilt_groups(lib):
    """{type: the part type whose tilt moves it (itself or the type it hangs from), or None}."""
    out = {}
    for t in lib["part_types"]:
        if t.get("tilt"):
            out[t["id"]] = t["id"]
        elif "attach" in t and "to" in t["attach"]:
            out[t["id"]] = out.get(t["attach"]["to"])
        else:
            out[t["id"]] = None
    return out


def build_library(folder, lib=None):
    """Read a library's files -> its parts.json dict. Raises RigError on anything it cannot use."""
    lib = lib or load_library(folder)
    if lib.get("kind", "parts") == "frames":
        return build_frames_library(folder, lib)
    if lib.get("kind") == "rig":
        return build_rig_library(folder, lib)
    lid = lib["id"]
    paths_parser = lib["parser"] == "paths"
    fams = json.loads(json.dumps(lib["families"]))
    parts = {t["id"]: {} for t in lib["part_types"]}
    warnings = []
    face_cfg = lib.get("face")
    outfits = lib.get("outfits", {})

    def read(path, pid, ptype):
        if paths_parser:
            return parse_svg(path)
        svg = parse_svg_tree(path, f"{lid}-{ptype}-{pid.replace('/', '-')}-")
        if svg["dropped"]:
            warnings.append(f"{ptype} {pid}: ignored attributes {', '.join(svg['dropped'])}")
        return svg

    for t in lib["part_types"]:
        tid = t["id"]
        sources = [(fam, fo) for fam, fo in t["folders"].items()] if t.get("root") else [(None, t["folder"])]
        for fam, fo in sources:
            for name in _files(os.path.join(folder, fo)):
                pid = f"{fam}/{slug(name)}" if fam else slug(name)
                if not slug(name):
                    raise RigError(f"{lid}: {fo}/{name} has no usable name")
                if pid in parts[tid]:
                    raise RigError(f"{lid}: two {tid} files make the id {pid!r}; rename one")
                svg = read(os.path.join(folder, fo, name), pid, tid)
                want = (fams[fam].get("canvas") if fam else None) or t.get("canvas")
                if want and svg["canvas"] != [float(want[0]), float(want[1])]:
                    warnings.append(f"{tid} {pid}: canvas {svg['canvas']} differs from {want}")
                entry = {"file": f"{fo}/{name}", "name": os.path.splitext(name)[0], "canvas": svg["canvas"]}
                if fam:
                    entry["family"] = fam
                if t.get("poseable"):
                    entry["outfit"] = outfits.get(tid, {}).get(pid, slug(name))
                if face_cfg and tid == face_cfg["type"]:
                    if len(svg["layers"]) != 1:
                        raise RigError(f"{lid}: face {name}: expected one compound path, found {len(svg['layers'])}")
                    layer = svg["layers"][0]
                    split = face_cfg["split"]
                    rules = {**split, **split.get("overrides", {}).get(pid, {})}
                    regions = split_face(layer["d"], rules)
                    if not regions["mouth"]:
                        warnings.append(f"face {pid}: no mouth found (it keeps its own drawing while talking)")
                    entry["fill"] = layer["fill"]
                    entry.update(regions)
                    # rounded like a part's box, so the file is the same on every machine (the last float digit is not)
                    entry["bbox"] = {r: ([round(v, 1) for v in b] if (b := bbox(regions[r])) else None) for r in FACE_REGIONS}
                    if not regions["blink_ok"] and pid not in face_cfg["blink"].get("skip", []) and pid != face_cfg["blink"]["face"]:
                        warnings.append(f"face {pid}: a brow and an eye are one stroke, so it does not blink")
                else:
                    entry["layers"] = svg["layers"]
                    if paths_parser:
                        box = _union([bbox(l["d"], l["dx"], l["dy"]) for l in svg["layers"]])
                        entry["bbox"] = [round(v, 1) for v in box] if box else None
                parts[tid][pid] = entry
        if not parts[tid]:
            raise RigError(f"{lid}: part type {tid} has no SVG files")
    for tid, table in outfits.items():
        for pid in table:
            if pid not in parts[tid]:
                raise RigError(f"{lid}/library.json outfits.{tid} names an unknown part {pid!r}")

    offsets = type_offsets(lib)
    root = _root(lib)
    rid = root["id"]
    pad = lib.get("view_pad", 30)
    ground = lib["ground"]
    exclude = set(ground.get("exclude", []))
    for pid in exclude:
        if pid not in parts[rid]:
            raise RigError(f"{lid}/library.json ground.exclude names an unknown {rid} {pid!r}")
    for fid, f in fams.items():
        fam_parts = [(pid, p) for pid, p in parts[rid].items() if p["family"] == fid]
        if not fam_parts:
            raise RigError(f"{lid}: family {fid} has no {rid} files")
        ro = offsets[rid][fid]
        if ground["mode"] == "align" and fid not in ground.get("canvas_families", []) and any(p["bbox"] for _, p in fam_parts):
            usual = [p for pid, p in fam_parts if pid not in exclude and p["bbox"]]
            g = max(p["bbox"][3] for p in usual)
            f["ground"] = round(g + ro[1], 1)
            for pid, p in fam_parts:
                p["drop"] = round(g - p["bbox"][3], 1) if pid not in exclude and p["bbox"] else 0
        else:
            canvas_h = f.get("canvas", [0, max(p["canvas"][1] for _, p in fam_parts)])[1]
            f["ground"] = round(ro[1] + canvas_h, 1) if isinstance(ro[1] + canvas_h, float) else ro[1] + canvas_h
            for _, p in fam_parts:
                p["drop"] = 0
        # one view box per family (every usual root part plus everything that hangs on it), so a
        # character keeps its size when it changes pose; very wide extras simply draw past it
        boxes = []
        for pid, p in fam_parts:
            if pid in exclude:
                continue
            if paths_parser and p.get("bbox"):
                b = p["bbox"]
                boxes.append([b[0] + ro[0], b[1] + ro[1] + p["drop"], b[2] + ro[0], b[3] + ro[1] + p["drop"]])
            else:
                boxes.append([ro[0], ro[1], ro[0] + p["canvas"][0], ro[1] + p["canvas"][1]])
        for t in lib["part_types"]:
            if t.get("root"):
                continue
            o = offsets[t["id"]][fid]
            for p in parts[t["id"]].values():
                if face_cfg and t["id"] == face_cfg["type"]:
                    continue        # inside its head
                if paths_parser:
                    for l in p["layers"]:
                        boxes.append(bbox(l["d"], l["dx"] + o[0], l["dy"] + o[1]))
                else:
                    boxes.append([o[0], o[1], o[0] + p["canvas"][0], o[1] + p["canvas"][1]])
        u = _union(boxes)
        f["view"] = [round(u[0] - pad), round(u[1] - pad), round(u[2] - u[0] + 2 * pad), round(u[3] - u[1] + 2 * pad)]

    manifest = {
        "version": 2,
        "kind": "parts",
        "library": lid,
        "generated_by": GENERATED_BY,
        "name": lib["name"],
        "credit": lib["credit"],
        "license": lib["license"],
        "source": lib["source"],
        "art_style": lib["art_style"],
        "views": lib["views"],
        "parser": lib["parser"],
        "facing": lib.get("facing", "front"),
        "actions": {**BUILTIN_ACTIONS, **{k: dict(v) for k, v in lib.get("actions", {}).items()}},
        "families": fams,
        "mix_families": lib["mix_families"],
        "types": [{k: v for k, v in {
            "id": t["id"], "label": t["label"], "root": bool(t.get("root")), "optional": bool(t.get("optional")),
            "poseable": bool(t.get("poseable")), "tilt": t.get("tilt"),
            "tilt_by": tilt_groups(lib)[t["id"]], "offset": offsets[t["id"]],
        }.items() if v is not None} for t in lib["part_types"]],
        "draw_order": lib["draw_order"],
        "sway": lib["sway"],
        "tint": lib.get("tint"),
        "face": face_cfg,
        "defaults": lib["defaults"],
        "silhouette": lib["silhouette"],
        "parts": parts,
    }
    _check_refs(manifest)
    manifest["warnings"] = warnings
    return manifest


def build_frames_library(folder, lib):
    """A frames library's PNGs -> its parts.json dict: one part type (the character),
    each character's frames (file, opaque box), the per-frame drop of every "lock"
    action (its feet on the ground line), and the measured advance of the walk and
    run cycles (ROLES), so moving never slides the feet."""
    lid = lib["id"]
    cw, ch = lib["canvas"]
    ground = ch                       # mode "canvas": the bottom of every frame
    band = lib["ground"].get("contact_band", 4)
    forward = 1 if lib["facing"] == "right" else -1
    acts = lib["actions"]
    roles = lib["roles"]
    used = []
    for a in acts.values():
        for f in a["frames"]:
            if f not in used:
                used.append(f)
    warnings = []
    chars = {}
    boxes = []
    for cid, c in lib["characters"].items():
        fo = c["folder"]
        by_name = {}
        for name in sorted(f for f in os.listdir(os.path.join(folder, fo)) if f.lower().endswith(".png")):
            fn = frame_name(name)
            if not FRAME_NAME.match(fn):
                raise RigError(f"{lid}: {fo}/{name}: its frame name {fn!r} (after the last _) is not letters and digits")
            if fn in by_name:
                raise RigError(f"{lid}: {fo}/{by_name[fn]} and {name} are both frame {fn!r}; rename one")
            by_name[fn] = name
        missing = [f for f in used if f not in by_name]
        if missing:
            raise RigError(f"{lid}: character {cid} has no frame {', '.join(missing)} in {fo}/ (the actions use it)")
        unused = sorted(set(by_name) - set(used))
        if unused:
            warnings.append(f"{cid}: frames no action uses: {', '.join(unused)}")
        frames, alpha = {}, {}
        for fn in used:
            path = os.path.join(folder, fo, by_name[fn])
            w, h, rows = read_png_alpha(path)
            if [w, h] != [cw, ch]:
                raise RigError(f"{lid}: {fo}/{by_name[fn]} is {w} x {h}, not the canvas {cw} x {ch}")
            box = alpha_box(rows)
            if not box:
                raise RigError(f"{lid}: {fo}/{by_name[fn]} is empty (no opaque pixel)")
            frames[fn] = {"file": f"{fo}/{by_name[fn]}", "bbox": box}
            alpha[fn] = rows
            boxes.append(box)
        per_action = {}
        for aid, a in acts.items():
            if a.get("lock") == "cycle":        # the whole cycle by one amount: its lowest frame stands on the ground
                drops = [ground - max(frames[f]["bbox"][3] for f in a["frames"])] * len(a["frames"])
            else:                               # each frame on the ground (true), or as drawn
                drops = [ground - frames[f]["bbox"][3] if a.get("lock") else 0 for f in a["frames"]]
            entry = {}
            if any(drops):
                entry["drop"] = drops
            if aid in (roles["walk"], roles["run"]):
                adv, n = measure_advance([(alpha[f], d) for f, d in zip(a["frames"], drops)], ground, band, forward)
                if adv is None:
                    raise RigError(f"{lid}: character {cid}: no planted foot found in the {aid} cycle "
                                   f"(feet {band} px above the ground line in two frames in a row); check ground.contact_band")
                entry["advance"] = adv
                entry["measured"] = n           # steps with a planted foot in both frames; the rest take their mean
                entry["stride"] = round(sum(adv), 1)
            if entry:
                per_action[aid] = entry
        idle = acts[roles["idle"]]["frames"][0]
        chars[cid] = {"name": c["label"], "file": frames[idle]["file"], "canvas": [cw, ch], "family": FRAMES_FAMILY,
                      "frames": frames, "actions": per_action}
    u = _union(boxes)
    fam = {"label": "Character", "anchors": {}, "lean": 0, "ground": ground,
           "view": [0, 0, cw, ch], "drawn": [u[0], u[1], u[2], u[3]]}
    actions = {}
    for aid, a in acts.items():
        e = {"label": a["label"], "frames": a["frames"], "fps": a.get("fps", 0), "loop": bool(a.get("loop"))}
        if a.get("lock"):
            e["lock"] = a["lock"]
        if a.get("hop"):
            e["hop"] = True
        actions[aid] = e
    for aid, a in BUILTIN_ACTIONS.items():
        if aid not in actions:
            actions[aid] = {"label": a["label"], "frames": [acts[roles["idle"]]["frames"][0]], "fps": 0, "loop": False, "hop": True}
    manifest = {
        "version": 2,
        "kind": "frames",
        "library": lid,
        "generated_by": GENERATED_BY,
        "name": lib["name"],
        "credit": lib["credit"],
        "license": lib["license"],
        "source": lib["source"],
        "art_style": lib["art_style"],
        "views": lib["views"],
        "parser": "frames",
        "canvas": [cw, ch],
        "facing": lib["facing"],
        "families": {FRAMES_FAMILY: fam},
        "mix_families": False,
        "types": [{"id": FRAMES_TYPE, "label": "Character", "root": True, "optional": False, "poseable": False,
                   "offset": {FRAMES_FAMILY: [0, 0]}}],
        "draw_order": [FRAMES_TYPE],
        "sway": None,
        "tint": lib.get("tint"),
        "face": None,
        "actions": actions,
        "roles": roles,
        "defaults": lib["defaults"],
        "silhouette": lib["silhouette"],
        "parts": {FRAMES_TYPE: chars},
    }
    _check_refs(manifest)
    manifest["warnings"] = warnings
    return manifest


# ---------------------------------------------------------------- the "rig" kind: a library.json and its rigs

RIG_SCHEMA = "caparison.rig/1"
RIG_TYPES = (FRAMES_TYPE, "view")      # a rig library's part types: which character, and which view of it
RIG_FAMILY = "rig"
BONE_ID = TYPE_ID
STATE_ID = re.compile(r"\A[a-z][a-z0-9-]{0,39}\Z")
GAIT_IDS = ("walk", "run")


def _validate_rig_library(lib, folder, w):
    """The rest of a rig library's library.json (cut-out characters with bones)."""
    if lib.get("facing") not in ("left", "right"):
        raise RigError(f"{w}: facing must be \"left\" or \"right\": the way the three-quarter view faces")
    chars = lib.get("characters")
    if not isinstance(chars, dict) or not chars:
        raise RigError(f"{w}: characters must be {{character id: {{label, rig, default_view, thumbs}}}}")
    for cid, c in chars.items():
        where = f"{w}: characters.{cid}"
        if not PART_ID.match(cid) or "/" in cid:
            raise RigError(f"{where}: a character id is lowercase letters, digits and dashes")
        if not isinstance(c, dict):
            raise RigError(f"{where} must be {{label, rig, default_view, thumbs}}")
        _text(c.get("label"), f"{where}.label", 1, 40)
        rel = c.get("rig")
        if not isinstance(rel, str) or rel.startswith("/") or ".." in rel.split("/") or not os.path.isfile(os.path.join(folder, rel)):
            raise RigError(f"{where}.rig must name the character's rig.json inside the library")
        thumbs = c.get("thumbs")
        if not isinstance(thumbs, dict) or not thumbs:
            raise RigError(f"{where}.thumbs must be {{view: a PNG in the library}} (tools/rig_cutout.py thumbs makes them)")
        for v, t in thumbs.items():
            if not isinstance(t, str) or ".." in t.split("/") or not t.endswith(".png") or not os.path.isfile(os.path.join(folder, t)):
                raise RigError(f"{where}.thumbs.{v}: {t} is missing (tools/rig_cutout.py thumbs {os.path.basename(folder)} {cid})")
    acts = lib.get("actions")
    if not isinstance(acts, dict) or not acts:
        raise RigError(f"{w}: actions must name the actions {{id: {{label, pose? | gait?}}}}")
    for aid, a in acts.items():
        where = f"{w}: actions.{aid}"
        if not TYPE_ID.match(aid) or not isinstance(a, dict):
            raise RigError(f"{where}: an action id is lowercase letters, digits and _, and its value an object")
        _text(a.get("label"), f"{where}.label", 1, 40)
        if "pose" in a and "gait" in a:
            raise RigError(f"{where}: a pose or a gait, not both")
        if "gait" in a and a["gait"] not in GAIT_IDS:
            raise RigError(f"{where}.gait must be {' or '.join(GAIT_IDS)}")
        if "pose" in a and not (isinstance(a["pose"], str) and TYPE_ID.match(a["pose"])):
            raise RigError(f"{where}.pose must name a pose of the characters' rigs")
        if "loop" in a and not isinstance(a["loop"], bool):
            raise RigError(f"{where}.loop must be true or false")
    roles = lib.get("roles")
    if not isinstance(roles, dict) or any(r not in roles for r in ROLES):
        raise RigError(f"{w}: roles must name the action for {', '.join(ROLES)}")
    for r, aid in roles.items():
        if r not in ROLES + OPTIONAL_ROLES or aid not in acts:
            raise RigError(f"{w}: roles.{r} must name one of the actions")
    for r in ("walk", "run"):
        if acts[roles[r]].get("gait") != r:
            raise RigError(f"{w}: roles.{r} must be an action with \"gait\": \"{r}\"")
    tint = lib.get("tint")
    if tint is not None:
        if not isinstance(tint, dict) or tint.get("mode") != "wash":
            raise RigError(f"{w}: a rig library's tint is {{label, mode: \"wash\", strength, presets}} or null")
        _text(tint.get("label"), f"{w}: tint.label", 1, 40)
        _number(tint.get("strength"), f"{w}: tint.strength", 0.05, 1)
        if any(not isinstance(p, str) or not HEX.match(p) for p in tint.get("presets", [])):
            raise RigError(f"{w}: tint.presets must be #RRGGBB colors")
    for k in ("defaults", "silhouette"):
        v = lib.get(k)
        if not isinstance(v, dict) or set(v) != set(RIG_TYPES) or v[FRAMES_TYPE] not in chars:
            raise RigError(f"{w}: {k} must be {{\"{FRAMES_TYPE}\": a character id, \"view\": one of its views}}")
    return lib


_SVG_SIZE = re.compile(r'<svg\b[^>]*?\bwidth="([\d.]+)(?:px)?"[^>]*?\bheight="([\d.]+)(?:px)?"', re.S)
_SVG_VIEWBOX = re.compile(r'<svg\b[^>]*?\bviewBox="\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)\s*"', re.S)


def svg_size(path):
    """(width, height) of an SVG piece (contract 28: a Freestyle character's pieces are SVGs): its width
    and height attributes, else its viewBox."""
    with open(path, encoding="utf-8") as fh:
        head = fh.read(4096)
    m = _SVG_SIZE.search(head) or _SVG_VIEWBOX.search(head)
    if not m:
        raise RigError(f"{os.path.basename(path)}: an SVG piece needs width and height (or a viewBox)")
    return (int(round(float(m.group(1)))), int(round(float(m.group(2)))))


def piece_sizes(pdir):
    """{piece id: (w, h)} for every PNG or SVG piece in a pieces/ folder."""
    out = {}
    for f in sorted(os.listdir(pdir)):
        if f.endswith(".png"):
            out[f[:-4]] = png_size(os.path.join(pdir, f))
        elif f.endswith(".svg"):
            out[f[:-4]] = svg_size(os.path.join(pdir, f))
    return out


def piece_ext(pdir, pid):
    return ".png" if os.path.isfile(os.path.join(pdir, pid + ".png")) else ".svg"


def load_rig(folder, rel):
    """A character's rig.json, checked against its pieces: -> (rig, {piece: (w, h)}, pieces folder)."""
    path = os.path.join(folder, rel)
    where = os.path.relpath(path, LIBS) if path.startswith(LIBS) else rel
    try:
        with open(path, encoding="utf-8") as fh:
            rig = json.load(fh)
    except json.JSONDecodeError as e:
        raise RigError(f"{where} is not valid JSON: {e.msg} (line {e.lineno})")
    if not isinstance(rig, dict) or rig.get("schema") != RIG_SCHEMA:
        raise RigError(f"{where}: schema must be \"{RIG_SCHEMA}\"")
    pdir = os.path.join(os.path.dirname(path), "pieces")
    if not os.path.isdir(pdir):
        raise RigError(f"{where}: no pieces/ folder next to it (tools/rig_cutout.py cut)")
    sizes = piece_sizes(pdir)
    pieces, slots, views = rig.get("pieces"), rig.get("slots"), rig.get("views")
    if not isinstance(pieces, dict) or not isinstance(slots, dict) or not isinstance(views, dict) or not views:
        raise RigError(f"{where}: needs pieces, slots and views")
    for pid, p in pieces.items():
        if pid not in sizes:
            raise RigError(f"{where}: pieces.{pid}: no pieces/{pid}.png (or .svg)")
        if "scale" in p:
            sc = p["scale"]
            if not (isinstance(sc, (int, float)) or (isinstance(sc, list) and len(sc) == 2)):
                raise RigError(f"{where}: pieces.{pid}.scale must be a number or [x, y]")
        for k in ("pivot",):
            if k in p:
                _pt(p[k], f"{where}: pieces.{pid}.{k}")
        if "aim" in p:
            _number(p["aim"], f"{where}: pieces.{pid}.aim", -360, 360)
        if "clip" in p:
            _clip(p["clip"], f"{where}: pieces.{pid}.clip")
        if "fade" in p:
            if not isinstance(p.get("clip"), list) or len(p["clip"]) != 4 or not isinstance(p["clip"][0], (int, float)):
                raise RigError(f"{where}: pieces.{pid}.fade needs a rect clip (it fades the clip's bottom edge)")
            _number(p["fade"], f"{where}: pieces.{pid}.fade", 1, 200)
        for c in p.get("contacts", []):
            _pt(c, f"{where}: pieces.{pid}.contacts")
        for e in p.get("edges", []):
            if not (isinstance(e, list) and len(e) == 3 and all(isinstance(v, (int, float)) for v in e) and e[1] <= e[2]):
                raise RigError(f"{where}: pieces.{pid}.edges is a list of [y, x0, x1] rows")
    for sid, s in slots.items():
        if not TYPE_ID.match(sid) or not isinstance(s, dict) or "{state}" not in str(s.get("pattern", "")):
            raise RigError(f"{where}: slots.{sid} needs a pattern with {{state}}")
        if not isinstance(s.get("states"), list) or not s["states"] or s.get("default") not in s["states"]:
            raise RigError(f"{where}: slots.{sid} needs states and a default among them")
        for st in s["states"]:
            if not STATE_ID.match(st):
                raise RigError(f"{where}: slots.{sid}: state {st!r} is not lowercase letters, digits and dashes")
    used = set()
    for vid, v in views.items():
        vw = f"{where}: views.{vid}"
        if not STATE_ID.match(vid) or not isinstance(v, dict):
            raise RigError(f"{vw}: a view id is lowercase letters, digits and dashes")
        _text(v.get("label"), f"{vw}.label", 1, 40)
        if v.get("faces") not in ("camera", "side"):
            raise RigError(f"{vw}.faces must be \"camera\" (drawn facing us) or \"side\" (drawn facing the library's facing; mirrored to face the other way)")
        _pt(v.get("root"), f"{vw}.root")
        seen = {}
        for b in v.get("bones", []):
            bid = b.get("id")
            if not isinstance(bid, str) or not BONE_ID.match(bid) or bid in seen:
                raise RigError(f"{vw}: bone {bid!r}: a unique id of lowercase letters, digits and _")
            if "parent" in b:
                if b["parent"] not in seen:
                    raise RigError(f"{vw}: bone {bid}: its parent {b['parent']!r} must come before it")
                _pt(b.get("at"), f"{vw}: bone {bid}.at")
                if "slot" in seen[b["parent"]]:
                    raise RigError(f"{vw}: bone {bid}: a slot bone ({b['parent']}) cannot have children")
            elif seen:
                raise RigError(f"{vw}: bone {bid} has no parent; only the first bone is the root")
            if "clip" in b:
                _clip(b["clip"], f"{vw}: bone {bid}.clip")
            if ("piece" in b) == ("slot" in b):
                raise RigError(f"{vw}: bone {bid} draws a piece or a slot (one of them)")
            if "piece" in b:
                if b["piece"] not in pieces:
                    raise RigError(f"{vw}: bone {bid}: piece {b['piece']!r} is not in pieces")
                _pt(b.get("pivot"), f"{vw}: bone {bid}.pivot")
                used.add(b["piece"])
            else:
                if b["slot"] not in slots:
                    raise RigError(f"{vw}: bone {bid}: unknown slot {b['slot']!r}")
                for st in slots[b["slot"]]["states"]:
                    pid = slots[b["slot"]]["pattern"].replace("{state}", st).replace("{side}", b.get("side", ""))
                    if pid not in sizes:
                        raise RigError(f"{vw}: bone {bid}: slot state {st!r} needs pieces/{pid}.png")
                    used.add(pid)
            seen[bid] = b
        if not seen:
            raise RigError(f"{vw}: needs bones")
        draw = v.get("draw")
        # 15 Dec 2026: a bone left out of draw is a HIDDEN layer (Rig Studio's hide, Hub 064, character_build
        # apply_layer_fixes): it is not drawn but still carries its children. Only unknown or repeated ids are errors,
        # and something must be drawn. (Before, a hidden pelvis failed every rebuild: "missing ['pelvis']".)
        if not isinstance(draw, list) or not draw:
            raise RigError(f"{vw}.draw must list the bones it draws, back to front")
        extra = sorted(set(draw) - set(seen))
        twice = sorted({b for b in draw if draw.count(b) > 1})
        if extra or twice:
            raise RigError(f"{vw}.draw must list each bone at most once (unknown {extra}, twice {twice})")
        v["_bones"] = seen
    if not any(v["faces"] == "side" for v in views.values()):
        raise RigError(f"{where}: needs a view that faces the side (it walks and runs in it)")
    feet_views = [vid for vid in views if len(rig_feet(rig, vid)) >= 2]
    if not feet_views:
        raise RigError(f"{where}: no view has two feet (pieces with contacts)")
    for poid, po in (rig.get("poses") or {}).items():
        pw = f"{where}: poses.{poid}"
        if not TYPE_ID.match(poid) or not isinstance(po, dict) or not isinstance(po.get("views"), dict) or not po["views"]:
            raise RigError(f"{pw}: needs a label and views {{view: {{angles, slots, …}}}}")
        _text(po.get("label"), f"{pw}.label", 1, 40)
        for vid, pv in po["views"].items():
            if vid not in views:
                raise RigError(f"{pw}.views.{vid}: no such view")
            bones = views[vid]["_bones"]
            for k in ("angles", "wiggle", "slots", "mirror"):
                for bid in (pv.get(k) or {}):
                    if bid not in bones:
                        raise RigError(f"{pw}.views.{vid}.{k}: no bone {bid!r}")
            for bid, st in (pv.get("slots") or {}).items():
                if "slot" not in bones[bid] or st not in slots[bones[bid]["slot"]]["states"]:
                    raise RigError(f"{pw}.views.{vid}.slots.{bid}: {st!r} is not a state of its slot")
            for bid, wv in (pv.get("wiggle") or {}).items():
                if not (isinstance(wv, list) and len(wv) == 2 and wv[1] > 0):
                    raise RigError(f"{pw}.views.{vid}.wiggle.{bid} must be [degrees, period in frames]")
            if "drop" in pv:            # hub batch 1: how far the body lowers while the pose holds (an animal sits or lies down)
                _number(pv["drop"], f"{pw}.views.{vid}.drop", -2000, 2000)
            # hub batch 1 (custom actions): the prop bones it shows, bones that keep turning, a bounce
            for bid in pv.get("show", []):
                if bid not in bones or not bones[bid].get("prop"):
                    raise RigError(f"{pw}.views.{vid}.show: {bid!r} is not a prop bone of the view")
            for bid, rate in (pv.get("spin") or {}).items():
                if bid not in bones:
                    raise RigError(f"{pw}.views.{vid}.spin: no bone {bid!r}")
                _number(rate, f"{pw}.views.{vid}.spin.{bid}", -90, 90)
            if "bob" in pv and not (isinstance(pv["bob"], list) and len(pv["bob"]) == 2 and pv["bob"][1] > 0):
                raise RigError(f"{pw}.views.{vid}.bob must be [rig units, period in frames]")
            for bid in pv.get("front_of", []):
                if bid not in bones:
                    raise RigError(f"{pw}.views.{vid}.front_of: no bone {bid!r}")
            rc = pv.get("reach")
            if rc is not None:
                rw = f"{pw}.views.{vid}.reach"
                if not isinstance(rc, dict) or not isinstance(rc.get("bones"), list) or len(rc["bones"]) != 2:
                    raise RigError(f"{rw}: {{bones: [upper, lower], end, tip, to, at, path?, period?}}")
                b1, b2 = rc["bones"]
                if b1 not in bones or b2 not in bones or bones[b2].get("parent") != b1:
                    raise RigError(f"{rw}.bones: two bones, the second the child of the first")
                if rc.get("end") not in bones or rc.get("to") not in bones:
                    raise RigError(f"{rw}: end and to must be bones of the view")
                e = rc["end"]
                while e not in (b2, None):
                    e = bones[e].get("parent")
                if e != b2:
                    raise RigError(f"{rw}.end must hang from {b2}")
                _pt(rc.get("tip"), f"{rw}.tip")
                _pt(rc.get("at"), f"{rw}.at")
                for q in rc.get("path", []):
                    _pt(q, f"{rw}.path")
                if rc.get("bend", 1) not in (1, -1):
                    raise RigError(f"{rw}.bend must be 1 or -1 (which side the elbow goes)")
                if "period" in rc:
                    _number(rc["period"], f"{rw}.period", 2, 600)
    for gid, g in (rig.get("gaits") or {}).items():
        gw = f"{where}: gaits.{gid}"
        if gid not in GAIT_IDS or not isinstance(g, dict) or g.get("view") not in views or views[g["view"]]["faces"] != "side":
            raise RigError(f"{gw}: a gait is walk or run, in a view that faces the side")
        if g["view"] not in feet_views:
            raise RigError(f"{gw}: its view has no feet")
        if not isinstance(g.get("frames"), int) or not 8 <= g["frames"] <= 120:
            raise RigError(f"{gw}.frames must be 8-120 (the cycle's length in frames at 30 fps)")
        for cid, keys in (g.get("curves") or {}).items():
            if not isinstance(keys, list) or not keys or any(not (isinstance(k, list) and len(k) == 2 and 0 <= k[0] < 1) for k in keys):
                raise RigError(f"{gw}.curves.{cid} must be [[phase 0-1, degrees], …]")
            if [k[0] for k in keys] != sorted(k[0] for k in keys):
                raise RigError(f"{gw}.curves.{cid}: phases in order")
        for bid, e in (g.get("bones") or {}).items():
            if not isinstance(e, list) or len(e) not in (2, 3):
                raise RigError(f"{gw}.bones.{bid} must be [curve, phase offset] or [curve, phase offset, gain]")
            if bid not in views[g["view"]]["_bones"] or e[0] not in g["curves"]:
                raise RigError(f"{gw}.bones.{bid}: an unknown bone or curve")
    face = rig.get("face") or {}
    slot_of = {}
    for v in views.values():
        for b in v["_bones"].values():
            if "slot" in b:
                slot_of[b["slot"]] = True
    bone_slot = {}                       # a bone that draws from a slot: an expression may set it alone (one brow)
    for v in views.values():
        for bid, b in v["_bones"].items():
            if "slot" in b:
                bone_slot[bid] = b["slot"]
    for eid, ex in (face.get("expressions") or {}).items():
        if not STATE_ID.match(eid):
            raise RigError(f"{where}: face.expressions.{eid}: lowercase letters, digits and dashes")
        for sid, st in ex.items():
            slot = sid if sid in slots else bone_slot.get(sid)
            if slot not in slots or st not in slots[slot]["states"]:
                raise RigError(f"{where}: face.expressions.{eid}.{sid}: {st!r} is not a state of that slot")
    eye = next((s for s in slots if s in (face.get("eyes_slot", "eye"),)), None)
    for st in face.get("blink", []):
        if not eye or st not in slots[eye]["states"]:
            raise RigError(f"{where}: face.blink: {st!r} is not an eye state")
    mouth = face.get("mouth_slot", "mouth")
    for vis, st in (face.get("visemes") or {}).items():
        if mouth not in slots or st not in slots[mouth]["states"]:
            raise RigError(f"{where}: face.visemes.{vis}: {st!r} is not a mouth state")
    for v in views.values():
        v.pop("_bones", None)
    return rig, sizes, used


def _clip(v, what):
    """A clip: [x0, y0, x1, y1] or a polygon [[x, y], …] (3 or more points), in the piece's pixels."""
    if isinstance(v, list) and len(v) == 4 and all(isinstance(x, (int, float)) for x in v):
        return v
    if isinstance(v, list) and len(v) >= 3 and all(isinstance(q, list) and len(q) == 2 for q in v):
        return v
    raise RigError(f"{what} must be [x0, y0, x1, y1] or a polygon [[x, y], …] in the piece's pixels")


def _rest_box(rig, vid, sizes, shift):
    pl = rig_pose(rig, vid, sizes, offset=(0.0, shift))
    props = {b["id"] for b in rig["views"][vid]["bones"] if b.get("prop")}     # a hidden prop never sizes the character
    xs, ys = [], []
    for bid, b in pl.items():
        if bid in props:
            continue
        w, h = sizes[b["piece"]]
        for x, y in ((0, 0), (w, 0), (0, h), (w, h)):
            px, py = apply_affine(b["image"], x, y)
            xs.append(px)
            ys.append(py)
    return min(xs), min(ys), max(xs), max(ys)


def _pose_box(rig, vid, sizes, pv, shift):
    """The box of a pose that shows props (a custom action: the scooter), the props it shows included."""
    pl = rig_pose(rig, vid, sizes, angles=pv.get("angles"), states=pv.get("slots"), offset=(0.0, shift + float(pv.get("drop") or 0)))
    shown = set(pv.get("show") or [])
    hidden = {b["id"] for b in rig["views"][vid]["bones"] if b.get("prop") and b["id"] not in shown}
    xs, ys = [], []
    for bid, b in pl.items():
        if bid in hidden:
            continue
        w, h = sizes[b["piece"]]
        for x, y in ((0, 0), (w, 0), (0, h), (w, h)):
            px, py = apply_affine(b["image"], x, y)
            xs.append(px)
            ys.append(py)
    return min(xs), min(ys), max(xs), max(ys)


def build_rig_library(folder, lib):
    """A rig library -> its parts.json dict: per character the compiled rig (every piece's
    file and size, the views lined up on one ground line, the poses, the gaits with their
    measured advance and drop so the feet stay planted, the face), the views as a part type."""
    lid = lib["id"]
    chars, views_seen, warnings, boxes, files = {}, {}, [], [], []
    ground = None
    compiled = {}
    pose_boxes = {}                  # an action whose pose shows props: how far it reaches past the rest box
    for cid, c in lib["characters"].items():
        rig, sizes, used = load_rig(folder, c["rig"])
        cdir = os.path.dirname(c["rig"])
        if c.get("default_view", next(iter(rig["views"]))) not in rig["views"]:
            raise RigError(f"{lid}: characters.{cid}.default_view is not one of its views")
        for v in c["thumbs"]:
            if v not in rig["views"]:
                raise RigError(f"{lid}: characters.{cid}.thumbs.{v}: no such view in its rig")
        grounds = {}
        for vid in rig["views"]:
            feet = rig_feet(rig, vid)
            if len(feet) < 2:
                raise RigError(f"{lid}: {cid}: view {vid} has no feet (contacts)")
            rest = rig_pose(rig, vid, sizes)
            grounds[vid] = max(_lowest_contact(rig, rest, f)[0][1] for f in feet)
        compiled[cid] = (rig, sizes, used, cdir, grounds)
        g = max(grounds.values())
        ground = g if ground is None else max(ground, g)
    for cid, c in lib["characters"].items():
        rig, sizes, used, cdir, grounds = compiled[cid]
        out = json.loads(json.dumps(rig))
        out.pop("about", None)
        out["pieces"] = {}
        for pid in sorted(used):
            e = dict(rig["pieces"].get(pid, {}))
            e["file"] = f"{cdir}/pieces/{pid}{piece_ext(os.path.join(folder, cdir, 'pieces'), pid)}"
            e["size"] = list(sizes[pid])
            out["pieces"][pid] = e
            files.append(e["file"])
        for vid, v in out["views"].items():
            v["shift"] = round(ground - grounds[vid], 2)       # down by this much: every view stands on one ground line
            boxes.append(_rest_box(rig, vid, sizes, v["shift"]))
            views_seen.setdefault(vid, {"label": v["label"], "thumb": None})
        acts = {}
        for gid, gait in (rig.get("gaits") or {}).items():
            m = measure_gait(rig, gait, sizes)
            out["gaits"][gid].update({"advance": m["advance"], "drop": m["drop"], "stride": m["stride"], "slide": m["slide"]})
            acts[gid] = {"advance": m["advance"], "drop": m["drop"], "stride": m["stride"], "measured": len(m["advance"]),
                         "slide": m["slide"]}
            if m["slide"] > 0:
                warnings.append(f"{cid}: the {gid} is smoothed: the stance foot slides up to {m['slide']} units a cycle")
        for aid, a in lib["actions"].items():
            if "pose" in a and a["pose"] not in (rig.get("poses") or {}):
                warnings.append(f"{cid}: has no pose {a['pose']!r}, so it cannot {aid}")
            if "gait" in a and a["gait"] not in (rig.get("gaits") or {}):
                raise RigError(f"{lid}: {cid} has no {a['gait']} gait (actions.{aid})")
            for vid, pv in ((rig.get("poses") or {}).get(a.get("pose"), {}).get("views") or {}).items():
                if pv.get("show") and vid in out["views"]:
                    pose_boxes.setdefault(aid, []).append(_pose_box(rig, vid, sizes, pv, out["views"][vid]["shift"]))
        out["default_view"] = c.get("default_view", next(iter(rig["views"])))
        thumbs = {v: t for v, t in c["thumbs"].items()}
        for vid, t in thumbs.items():
            if views_seen[vid]["thumb"] is None:
                views_seen[vid]["thumb"] = t
        chars[cid] = {"name": c["label"], "file": thumbs.get(out["default_view"], next(iter(thumbs.values()))), "family": RIG_FAMILY,
                      "thumbs": thumbs, "views": list(rig["views"]), "rig": out, "actions": acts,
                      "expressions": rig_expressions(rig)}
        files.extend(thumbs.values())
    u = _union([list(b) for b in boxes])
    pad = 30
    x0, y0 = math.floor(u[0] - pad), math.floor(u[1] - pad)
    vw, vh = math.ceil(u[2] + pad) - x0, math.ceil(max(u[3], ground) + pad) - y0
    fam = {"label": "Character", "anchors": {}, "lean": 0, "ground": round(ground, 2), "view": [x0, y0, vw, vh],
           "drawn": [round(v, 1) for v in u]}
    actions = {}
    for aid, a in lib["actions"].items():
        e = {"label": a["label"], "fps": 30 if "gait" in a else 0, "loop": bool(a.get("loop") or "gait" in a)}
        for k in ("pose", "gait"):
            if k in a:
                e[k] = a[k]
        if a.get("hop"):            # a hop (the planner lifts the whole figure) that also holds a pose (an animal's tucked legs)
            e["hop"] = True
        if a.get("travel"):         # a custom action that moves across the stage while it holds (riding): move {do: action, to}
            e["travel"] = True
        if aid in pose_boxes:       # its props reach past the character's box: [left, right, top] as parts of the view's size
            b = _union([list(x) for x in pose_boxes[aid]])
            reach = [max(0.0, x0 - b[0]) / vw, max(0.0, b[2] - (x0 + vw)) / vw, max(0.0, y0 - b[1]) / vh]
            if max(reach) > 0.005:
                e["reach"] = [round(r, 3) for r in reach]
        actions[aid] = e
    for aid, a in BUILTIN_ACTIONS.items():
        if aid not in actions:
            actions[aid] = {"label": a["label"], "fps": 0, "loop": False, "hop": True}
    view_parts = {vid: {"name": v["label"], "file": v["thumb"] or next(iter(chars.values()))["file"], "family": RIG_FAMILY}
                  for vid, v in views_seen.items()}
    expressions = []
    for c in chars.values():
        for e in c["expressions"]:
            if e not in expressions:
                expressions.append(e)
    manifest = {
        "version": 2,
        "kind": "rig",
        "library": lid,
        "generated_by": GENERATED_BY,
        "name": lib["name"], "credit": lib["credit"], "license": lib["license"], "source": lib["source"],
        "art_style": lib["art_style"], "views": lib["views"],
        "parser": "rig",
        "facing": lib["facing"],
        "families": {RIG_FAMILY: fam},
        "mix_families": False,
        "types": [{"id": FRAMES_TYPE, "label": "Character", "root": True, "optional": False, "poseable": False,
                   "offset": {RIG_FAMILY: [0, 0]}},
                  {"id": "view", "label": "View", "root": False, "optional": False, "poseable": False,
                   "offset": {RIG_FAMILY: [0, 0]}}],
        "draw_order": list(RIG_TYPES),
        "sway": None,
        "tint": lib.get("tint"),
        "face": None,
        "expressions": expressions,
        "actions": actions,
        "roles": lib["roles"],
        **({"body": lib["body"]} if lib.get("body") in ("biped", "quadruped") else {}),
        # hub batch 5: a library of generic background people (crowds, passers-by): found by this flag, never by name
        **({"extras": True} if lib.get("extras") is True else {}),
        "defaults": lib["defaults"],
        "silhouette": lib["silhouette"],
        "parts": {FRAMES_TYPE: chars, "view": view_parts},
        "files": sorted(set(files)),
    }
    _check_refs(manifest)
    manifest["warnings"] = warnings
    return manifest


def _rig_index(m):
    """A rig library in the catalog: its characters (a thumbnail per view), views, actions, expressions and every file."""
    lid = m["library"]
    roles = m["roles"]
    gait = {roles["walk"]: "walk", roles["run"]: "run"}
    chars = []
    for cid, c in m["parts"][FRAMES_TYPE].items():
        chars.append({"id": cid, "name": c["name"], "thumb": f"{lid}/{c['file']}", "family": RIG_FAMILY,
                      "views": {v: f"{lid}/{t}" for v, t in c["thumbs"].items()},
                      "default_view": c["rig"]["default_view"], "expressions": c["expressions"],
                      "actions": {aid: f"{lid}/{c['file']}" for aid in m["actions"]}})
    views = [{"id": vid, "name": v["name"], "thumb": f"{lid}/{v['file']}", "family": RIG_FAMILY} for vid, v in m["parts"]["view"].items()]
    actions = []
    for aid, a in m["actions"].items():
        e = {"id": aid, "label": a["label"], "frames": 1, "fps": a["fps"], "loop": a["loop"]}
        for k in ("hop", "pose"):
            if a.get(k):
                e[k] = a[k]
        if aid in gait:
            e["gait"] = gait[aid]
        role = next((r for r, x in roles.items() if x == aid), None)
        if role:
            e["role"] = role
        actions.append(e)
    tint = m.get("tint")
    return {
        "id": lid, "kind": "rig", "name": m["name"], "credit": m["credit"], "license": m["license"],
        "art_style": m["art_style"], "views": m["views"], "facing": m["facing"],
        "families": {RIG_FAMILY: {"label": "Character"}}, "mix_families": False,
        "parts_url": f"{lid}/parts.json",
        "types": [{"id": FRAMES_TYPE, "label": "Character", "root": True, "optional": False, "poseable": False, "face": False, "parts": chars},
                  {"id": "view", "label": "View", "root": False, "optional": False, "poseable": False, "face": False, "parts": views}],
        "actions": actions,
        "roles": roles,
        "files": [f"{lid}/{f}" for f in m["files"]],
        "supports": {
            "blink": True, "talk": True, "talk_mode": "mouth",
            "tint": {"label": tint["label"], "presets": tint.get("presets", []), "mode": "wash"} if tint else None,
            "sway": True, "walk": "cycle", "run": "cycle", "views": True, "lip_sync": True,
        },
        "expressions": m["expressions"],
        "defaults": m["defaults"],
        "silhouette": m["silhouette"],
        "part_count": len(chars),
        "piece_count": sum(len(c["rig"]["pieces"]) for c in m["parts"][FRAMES_TYPE].values()),
    }


def _rig_report(m):
    fam = m["families"][RIG_FAMILY]
    lines = [f"{m['name']} ({m['library']}): rig, facing {m['facing']}, ground {fam['ground']}, view {fam['view']}",
             "roles: " + ", ".join(f"{r} = {a}" for r, a in m["roles"].items()),
             "actions: " + ", ".join(f"{aid}{' (' + a['pose'] + ')' if a.get('pose') else ''}{' (gait)' if a.get('gait') else ''}"
                                     for aid, a in m["actions"].items()),
             "expressions: " + ", ".join(m["expressions"])]
    for cid, c in m["parts"][FRAMES_TYPE].items():
        r = c["rig"]
        bits = [f"{len(r['pieces'])} pieces", "views " + ", ".join(f"{v} ({len(r['views'][v]['bones'])} bones, shift {r['views'][v]['shift']})" for v in r["views"])]
        for gid, g in r.get("gaits", {}).items():
            bits.append(f"{gid}: {g['frames']} frames, stride {g['stride']} units/cycle, drop {min(g['drop'])}..{max(g['drop'])}, slide {g['slide']}")
        bits.append("poses " + ", ".join(r.get("poses", {})))
        lines.append(f"{cid}: " + "; ".join(bits))
    lines += [f"WARNING {w}" for w in m.get("warnings", [])]
    return "\n".join(lines)


def _check_refs(m):
    lid = m["library"]
    if m.get("kind") == "parts":
        for aid, a in m.get("actions", {}).items():
            for tid, ids in a.get("poses", {}).items():
                for pid in ids:
                    if pid not in m["parts"][tid]:
                        raise RigError(f"{lid}/library.json actions.{aid}.poses.{tid} names an unknown part {pid!r}")
    face = m.get("face")
    if face:
        faces = m["parts"][face["type"]]

        def f(fid, where, region=None):
            if fid not in faces:
                raise RigError(f"{lid}/library.json {where} names an unknown face {fid!r}")
            if region and not faces[fid][region]:
                raise RigError(f"{lid}/library.json {where} names {fid!r}, which has no {region}")
        for expr, fid in face["expressions"].items():
            f(fid, f"face.expressions.{expr}")
        f(face["blink"]["face"], "face.blink.face", "eyes")
        for fid in face["blink"].get("skip", []):
            f(fid, "face.blink.skip")
        talk = face["talk"]
        if "default" not in talk.get("groups", {}):
            raise RigError(f"{lid}/library.json face.talk.groups needs a default group")
        for group, seq in talk["groups"].items():
            if len(seq) < 2 or "own" not in seq:
                raise RigError(f"{lid}/library.json face.talk.groups.{group}: 2-3 mouths including \"own\" (the face's closed mouth)")
            for fid in seq:
                if fid != "own":
                    f(fid, f"face.talk.groups.{group}", "mouth")
        for fid, group in talk.get("face_group", {}).items():
            f(fid, "face.talk.face_group")
            if group not in talk["groups"]:
                raise RigError(f"{lid}/library.json face.talk.face_group.{fid} names an unknown group {group!r}")
        for fid, closed in talk.get("closed", {}).items():
            f(fid, "face.talk.closed")
            f(closed, f"face.talk.closed.{fid}", "mouth")
    for k in ("defaults", "silhouette"):
        try:
            resolve_character(m, {"parts": m[k]}, exact=True)
        except RigError as e:
            raise RigError(f"{lid}/library.json {k}: {e}")


def build_index(manifests):
    """The catalog the Hub's Character Builder reads: every library, its part types and parts with thumbnails."""
    libs = []
    for m in manifests:
        if m.get("kind") == "frames":
            libs.append(_frames_index(m))
            continue
        if m.get("kind") == "rig":
            libs.append(_rig_index(m))
            continue
        lid = m["library"]
        face = m.get("face")
        types = []
        for t in m["types"]:
            entries = []
            for pid, p in m["parts"][t["id"]].items():
                e = {"id": pid, "name": p["name"], "thumb": f"{lid}/{p['file']}"}
                for k in ("family", "outfit"):
                    if k in p:
                        e[k] = p[k]
                if face and t["id"] == face["type"]:
                    e["blink"] = can_blink(m, pid)
                    e["talk"] = bool(p["mouth"])
                entries.append(e)
            types.append({k: v for k, v in {"id": t["id"], "label": t["label"], "root": t["root"], "optional": t["optional"],
                                             "poseable": t["poseable"], "face": bool(face and t["id"] == face["type"]),
                                             "parts": entries}.items()})
        talks = bool(face) and any(p["mouth"] for p in m["parts"][face["type"]].values())
        libs.append({
            "id": lid, "kind": "parts", "name": m["name"], "credit": m["credit"], "license": m["license"],
            "art_style": m["art_style"],
            "views": m["views"],
            "facing": m.get("facing", "front"),
            "families": {fid: {"label": f.get("label", fid)} for fid, f in m["families"].items()},
            "mix_families": m["mix_families"],
            "parts_url": f"{lid}/parts.json",
            "types": types,
            "actions": [{k: v for k, v in {"id": aid, "label": a["label"], "hop": bool(a.get("hop")) or None,
                                           "poses": a.get("poses"), "family": a.get("family")}.items() if v is not None}
                        for aid, a in m.get("actions", {}).items()],
            "files": [],
            "supports": {
                "blink": bool(face) and any(can_blink(m, fid) for fid in m["parts"][face["type"]]),
                "talk": talks,
                "talk_mode": "mouth" if talks else None,
                "tint": ({"label": m["tint"]["label"], "presets": m["tint"].get("presets", [])} if m.get("tint") else None),
                "sway": True,
                "walk": "bob",
                "run": "bob",
            },
            "expressions": list(face["expressions"]) if face else [],
            "defaults": m["defaults"],
            "silhouette": m["silhouette"],
            "part_count": sum(len(v) for v in m["parts"].values()),
        })
    return {"schema": INDEX_SCHEMA, "generated_by": GENERATED_BY, "libraries": libs}


def frame_files(m):
    """Every picture file a frames or rig library draws, relative to its folder (sorted)."""
    if m.get("kind") == "rig":
        return list(m["files"])
    return sorted({f["file"] for c in m["parts"][FRAMES_TYPE].values() for f in c["frames"].values()})


def _frames_index(m):
    """A frames library in the catalog: its characters, each with a thumbnail per action, and every frame file."""
    lid = m["library"]
    roles = m["roles"]
    entries = []
    for cid, c in m["parts"][FRAMES_TYPE].items():
        entries.append({"id": cid, "name": c["name"], "thumb": f"{lid}/{c['file']}", "family": FRAMES_FAMILY,
                        "actions": {aid: f"{lid}/{c['frames'][a['frames'][0]]['file']}" for aid, a in m["actions"].items()}})
    gait = {roles["walk"]: "walk", roles["run"]: "run"}
    actions = []
    for aid, a in m["actions"].items():
        e = {"id": aid, "label": a["label"], "frames": len(a["frames"]), "fps": a["fps"], "loop": a["loop"]}
        if a.get("hop"):
            e["hop"] = True
        if aid in gait:
            e["gait"] = gait[aid]
        role = next((r for r, x in roles.items() if x == aid), None)
        if role:
            e["role"] = role
        actions.append(e)
    tint = m.get("tint")
    return {
        "id": lid, "kind": "frames", "name": m["name"], "credit": m["credit"], "license": m["license"],
        "art_style": m["art_style"], "views": m["views"], "facing": m["facing"], "canvas": m["canvas"],
        "families": {FRAMES_FAMILY: {"label": "Character"}}, "mix_families": False,
        "parts_url": f"{lid}/parts.json",
        "types": [{"id": FRAMES_TYPE, "label": "Character", "root": True, "optional": False, "poseable": False,
                   "face": False, "parts": entries}],
        "actions": actions,
        "roles": roles,
        "files": [f"{lid}/{f}" for f in frame_files(m)],
        "supports": {
            "blink": False,
            "talk": "talk" in roles,
            "talk_mode": "pose" if "talk" in roles else "bob",
            "tint": {"label": tint["label"], "presets": tint.get("presets", []), "mode": "wash"} if tint else None,
            "sway": True,
            "walk": "cycle",
            "run": "cycle",
        },
        "expressions": [],
        "defaults": m["defaults"],
        "silhouette": m["silhouette"],
        "part_count": len(entries),
        "frame_count": len(frame_files(m)),
    }


def registry_ts(manifests):
    """libraries.generated.ts: the Remotion side's map from library id to its parts.json."""
    lines = ["// Generated by tools/rig_library.py build: every installed library (kits/libraries/<id>/).",
             "// Do not edit; add a library folder and rebuild (ADDING_A_LIBRARY.md).",
             "/// <reference path=\"./assets.d.ts\" />",
             "import type { RigManifest } from './rig-core';"]
    files = {}
    for i, m in enumerate(manifests):
        lines.append(f"import lib{i} from './{m['library']}/parts.json';")
    for i, m in enumerate(manifests):
        if m.get("kind") in ("frames", "rig"):
            files[m["library"]] = []
            for j, f in enumerate(frame_files(m)):
                lines.append(f"import f{i}_{j} from './{m['library']}/{f}';")
                files[m["library"]].append((f, f"f{i}_{j}"))
    lines.append("")
    lines.append("export const LIBRARIES: Record<string, RigManifest> = {")
    for i, m in enumerate(manifests):
        lines.append(f"    {json.dumps(m['library'])}: lib{i} as unknown as RigManifest,")
    lines.append("};")
    lines.append("")
    lines.append("/** A frames library's frame files (path in its folder -> the bundled URL). */")
    lines.append("export const LIBRARY_FILES: Record<string, Record<string, string>> = {")
    for lid, fs in files.items():
        lines.append(f"    {json.dumps(lid)}: {{")
        for f, var in fs:
            lines.append(f"        {json.dumps(f)}: {var},")
        lines.append("    },")
    lines.append("};")
    return "\n".join(lines) + "\n"


def dump(obj, compact=True):
    """One stable text form for build and check."""
    if compact:
        return json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n"
    return json.dumps(obj, indent=1, ensure_ascii=False) + "\n"


def build_all(root=LIBS):
    """-> ([(folder, manifest)], index dict, registry text). Every library is checked; one bad library fails the build."""
    out = []
    for folder in library_dirs(root):
        out.append((folder, build_library(folder)))
    ms = [m for _, m in out]
    return out, build_index(ms), registry_ts(ms)


def generated_files(root=LIBS):
    """{path: text} of every file the build writes."""
    built, index, reg = build_all(root)
    files = {os.path.join(folder, "parts.json"): dump(m) for folder, m in built}
    files[os.path.join(root, "index.json")] = dump(index, compact=False)
    files[os.path.join(root, "libraries.generated.ts")] = reg
    return files, built


def load_manifest(library, root=LIBS):
    path = os.path.join(root, library, "parts.json")
    if not os.path.exists(path):
        known = [os.path.basename(d) for d in library_dirs(root)]
        raise RigError(f"no character library {library!r} is installed (installed: {', '.join(known) or 'none'}); "
                       f"run python3 tools/rig_library.py build after adding it")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_index(path=INDEX):
    if not os.path.exists(path):
        raise RigError(f"{_rel(path)} is missing: run python3 tools/rig_library.py build")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------- resolution

def _types(m):
    return {t["id"]: t for t in m["types"]}


def resolve_part(m, ptype, name):
    """A part name as a person writes it ('Smile Big', 'smile-big', 'standing/walking-1',
    'walking-1' when only one family has it) -> its id. Unknown -> RigError with the closest ids."""
    types = _types(m)
    if ptype not in types:
        raise RigError(f"{m['library']} has no part type {ptype!r} (its types: {', '.join(types)})")
    table = m["parts"][ptype]
    if name is None or name == "":
        if types[ptype]["optional"] and "none" in table:
            return "none"
        if types[ptype]["optional"]:
            return None
        raise RigError(f"{ptype} is required")
    raw = str(name).strip()
    if raw in table:
        return raw
    if types[ptype]["root"] and not any("/" in pid for pid in table):
        if slug(raw) in table:          # a frames library: character ids have no family
            return slug(raw)
    elif types[ptype]["root"]:
        fam, _, rest = raw.rpartition("/")
        key = f"{slug(fam)}/{slug(rest)}" if fam else None
        if key and key in table:
            return key
        hits = [pid for pid in table if pid.split("/", 1)[1] == slug(rest or raw)]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            raise RigError(f"{ptype} {raw!r} is in more than one family: {', '.join(hits)}")
    else:
        s = slug(raw)
        if s in table:
            return s
    close = difflib.get_close_matches(raw if types[ptype]["root"] else slug(raw), list(table), n=3, cutoff=0.5)
    hint = f" Did you mean {', '.join(close)}?" if close else ""
    raise RigError(f"unknown {ptype} {raw!r}.{hint}")


def _color(v, what):
    if v is None:
        return None
    if not isinstance(v, str) or not HEX.match(v):
        raise RigError(f"{what} must be a #RRGGBB color, got {v!r}")
    return v.upper()


def can_blink(m, face_id):
    face = m.get("face")
    if not face:
        return False
    p = m["parts"][face["type"]].get(face_id)
    return bool(p and p["blink_ok"] and face_id not in face["blink"].get("skip", []))


def talk_cycle(m, face_id):
    """The mouths a face cycles through while talking (face ids whose mouth is drawn)."""
    talk = m["face"]["talk"]
    group = talk["groups"][talk.get("face_group", {}).get(face_id, "default")]
    closed = talk.get("closed", {}).get(face_id, face_id)
    return [closed if x == "own" else x for x in group]


def resolve_character(m, spec, exact=False):
    """A character spec ({parts: {type: id}, poses?: {type: [ids]}, expression?, tint?})
    -> what <LibraryRig> draws: exact parts, the poses it may change to (same outfit),
    its families, and whether it can blink and talk. `exact` refuses loose names
    (the Hub stores exact ids, and the rig reads them as written)."""
    if not isinstance(spec, dict):
        raise RigError("a character spec must be an object")
    if m.get("kind") == "rig":
        return _resolve_rig_character(m, spec, exact)
    types = _types(m)
    given = spec.get("parts")
    if not isinstance(given, dict):
        raise RigError("parts must be an object {part type: part id}")
    extra = set(given) - set(types)
    if extra:
        raise RigError(f"{m['library']} has no part type {', '.join(sorted(extra))} (its types: {', '.join(types)})")
    parts = {}
    face = m.get("face")
    expr = spec.get("expression")
    for tid, t in types.items():
        if face and tid == face["type"] and expr is not None and given.get(tid) in (None, ""):
            continue        # the expression picks the face below
        pid = resolve_part(m, tid, given.get(tid))
        if exact and tid in given and given[tid] not in (None, "") and given[tid] != pid:
            raise RigError(f"write {tid} as its exact id {pid!r}, not {given[tid]!r}")
        if pid is not None:
            parts[tid] = pid
    out = {"library": m["library"], "parts": parts}
    if expr is not None:
        if not face:
            raise RigError(f"{m['name']} has no faces, so no expression")
        if expr not in face["expressions"]:
            raise RigError(f"unknown expression {expr!r} (one of {', '.join(face['expressions'])})")
        out["expression"] = expr
        parts[face["type"]] = face["expressions"][expr]
    root = next(t["id"] for t in m["types"] if t["root"])
    poses_in = spec.get("poses") or {}
    if not isinstance(poses_in, dict):
        raise RigError("poses must be an object {poseable part type: [part ids]}")
    poses = {}
    for tid, t in types.items():
        if not t["poseable"]:
            if tid in poses_in:
                raise RigError(f"{tid} is not a pose part in {m['name']} (pose parts: "
                               f"{', '.join(k for k, v in types.items() if v['poseable'])})")
            continue
        want = poses_in.get(tid) or [parts[tid]]
        if not isinstance(want, list):
            raise RigError(f"poses.{tid} must be a list of part ids")
        ids = []
        for p in want:
            pid = resolve_part(m, tid, p)
            if exact and p != pid:
                raise RigError(f"write poses.{tid} as exact ids ({pid!r}, not {p!r})")
            if pid not in ids:
                ids.append(pid)
        if parts[tid] not in ids:
            ids.insert(0, parts[tid])
        outfits = {m["parts"][tid][p]["outfit"] for p in ids}
        if len(outfits) > 1:
            raise RigError(f"its {tid} poses wear different outfits ({', '.join(sorted(outfits))}); "
                           f"a character changes pose, never clothes")
        poses[tid] = ids
    fams = {m["parts"][root][p]["family"] for p in poses.get(root, [parts[root]])}
    if len(fams) > 1 and not m["mix_families"]:
        raise RigError(f"poses {', '.join(poses[root])} mix families {', '.join(sorted(fams))}: keep one family per character")
    out["poses"] = poses
    out["family"] = m["parts"][root][parts[root]]["family"]
    out["families"] = sorted(fams)
    out["tint"] = _color(spec.get("tint"), "tint")
    if out["tint"] and not m.get("tint"):
        raise RigError(f"{m['name']} has no tint")
    if face and face["type"] in parts:
        fid = parts[face["type"]]
        out["can_talk"] = bool(m["parts"][face["type"]][fid]["mouth"])
        out["can_blink"] = can_blink(m, fid)
        out["talk_cycle"] = talk_cycle(m, fid) if out["can_talk"] else []
    else:
        out["can_talk"] = out["can_blink"] = False
        out["talk_cycle"] = []
    # how it shows speech: a moving mouth, a talk pose (frames), or a small bob of the whole figure
    out["talk_mode"] = "mouth" if out["can_talk"] else ("pose" if "talk" in (m.get("roles") or {}) else "bob")
    out["outfits"] = {tid: m["parts"][tid][ids[0]]["outfit"] for tid, ids in poses.items()}
    out["actions"] = sorted(character_actions(m, out))
    return out


def _resolve_rig_character(m, spec, exact):
    """A rig library's character: {parts: {character, view?}, expression?, tint?} (no poses: its
    gestures are its rig's own poses). The view defaults to the character's own default view."""
    given = spec.get("parts")
    if not isinstance(given, dict):
        raise RigError("parts must be an object {part type: part id}")
    extra = set(given) - set(RIG_TYPES)
    if extra:
        raise RigError(f"{m['library']} has no part type {', '.join(sorted(extra))} (its types: {', '.join(RIG_TYPES)})")
    if spec.get("poses"):
        raise RigError(f"{m['name']} characters have no pose parts (their gestures are actions)")
    cid = resolve_part(m, FRAMES_TYPE, given.get(FRAMES_TYPE))
    if exact and given.get(FRAMES_TYPE) != cid:
        raise RigError(f"write {FRAMES_TYPE} as its exact id {cid!r}, not {given.get(FRAMES_TYPE)!r}")
    c = m["parts"][FRAMES_TYPE][cid]
    view = given.get("view") or c["rig"]["default_view"]
    if view not in c["views"]:
        close = difflib.get_close_matches(slug(view), c["views"], n=2, cutoff=0.4)
        raise RigError(f"{c['name']} has no view {view!r} (its views: {', '.join(c['views'])})"
                       + (f". Did you mean {', '.join(close)}?" if close else ""))
    out = {"library": m["library"], "parts": {FRAMES_TYPE: cid, "view": view}, "poses": {}}
    expr = spec.get("expression")
    if expr is not None:
        if expr not in c["expressions"]:
            raise RigError(f"unknown expression {expr!r} (one of {', '.join(c['expressions'])})")
        out["expression"] = expr
    out["family"] = RIG_FAMILY
    out["families"] = [RIG_FAMILY]
    out["tint"] = _color(spec.get("tint"), "tint")
    if out["tint"] and not m.get("tint"):
        raise RigError(f"{m['name']} has no tint")
    out["can_talk"] = out["can_blink"] = True
    out["talk_cycle"] = []
    out["talk_mode"] = "mouth"
    out["outfits"] = {}
    out["views"] = list(c["views"])
    out["expressions"] = list(c["expressions"])
    out["actions"] = sorted(character_actions(m, out))
    return out


def character_actions(m, resolved):
    """{action id: how this character does it} for a resolved character:
    {"frames": [...]} (a frames library), {"pose": {type: id}} (one of its own poses),
    {"hop": True} (the built-in jump). An action whose poses this character does not
    have (another outfit, another family) is left out."""
    acts = m.get("actions") or BUILTIN_ACTIONS
    out = {}
    if m.get("kind") == "rig":
        rig = m["parts"][FRAMES_TYPE][resolved["parts"][FRAMES_TYPE]]["rig"]
        for aid, a in acts.items():
            if a.get("hop"):
                out[aid] = {"hop": True}
            elif a.get("gait") and a["gait"] in rig.get("gaits", {}):
                out[aid] = {"gait": a["gait"]}
            elif a.get("pose") and a["pose"] in rig.get("poses", {}):
                out[aid] = {"pose": a["pose"]}
            elif not a.get("pose") and not a.get("gait"):
                out[aid] = {"idle": True}
        return out
    if m.get("kind") == "frames":
        for aid, a in acts.items():
            out[aid] = {"frames": a["frames"], **({"hop": True} if a.get("hop") else {})}
        return out
    root = next(t["id"] for t in m["types"] if t["root"])
    for aid, a in acts.items():
        if a.get("hop") and "poses" not in a and "family" not in a:
            out[aid] = {"hop": True}
            continue
        pose = None
        for tid, ids in (a.get("poses") or {}).items():
            have = [p for p in resolved["poses"].get(tid, []) if p in ids]
            if have:
                pose = {tid: have[0]}
                break
        if pose is None and a.get("family"):
            have = [p for p in resolved["poses"].get(root, []) if m["parts"][root][p]["family"] == a["family"]]
            if have:
                pose = {root: have[0]}
        if pose is not None:
            out[aid] = {"pose": pose}
    return out


def look_of(resolved):
    """What makes two characters look the same: the library, every part but the face, the outfits and the tint."""
    m_parts = resolved["parts"]
    poseable = set(resolved["poses"])
    # the face (an expression) and a rig's view (which way it is drawn) are not its look
    fixed = tuple(sorted((k, v) for k, v in m_parts.items() if k not in poseable and k not in ("face", "view")))
    return (resolved["library"], fixed, tuple(sorted(resolved["outfits"].items())), resolved["tint"])


# ---------------------------------------------------------------- CLI

def _frames_report(m):
    fam = m["families"][FRAMES_FAMILY]
    lines = [f"{m['name']} ({m['library']}): frames {m['canvas'][0]} x {m['canvas'][1]}, facing {m['facing']}, "
             f"ground {fam['ground']}, drawn {fam['drawn']}",
             f"roles: " + ", ".join(f"{r} = {a}" for r, a in m["roles"].items()),
             f"actions ({len(m['actions'])}): " + ", ".join(
                 f"{aid} [{len(a['frames'])}{' @' + str(a['fps']) + ' fps' if len(a['frames']) > 1 else ''}"
                 f"{', loop' if a['loop'] else ''}{', lock ' + str(a['lock']).lower() if a.get('lock') else ''}{', hop' if a.get('hop') else ''}]"
                 for aid, a in m["actions"].items())]
    for cid, c in m["parts"][FRAMES_TYPE].items():
        bits = []
        for aid, e in c["actions"].items():
            if "stride" in e:
                bits.append(f"{aid} stride {e['stride']} px/cycle (steps {e['advance']}, {e['measured']} measured)")
            if "drop" in e:
                bits.append(f"{aid} drop {e['drop']}")
        lines.append(f"{cid}: {len(c['frames'])} frames; " + "; ".join(bits))
    lines += [f"WARNING {w}" for w in m.get("warnings", [])]
    return "\n".join(lines)


def _report(m):
    if m.get("kind") == "frames":
        return _frames_report(m)
    if m.get("kind") == "rig":
        return _rig_report(m)
    lines = [f"{m['name']} ({m['library']}): parser {m['parser']}, views {', '.join(m['views'])}"]
    for fid, f in m["families"].items():
        root = next(t["id"] for t in m["types"] if t["root"])
        n = sum(1 for p in m["parts"][root].values() if p["family"] == fid)
        lines.append(f"{fid}: {n} {root}, anchors {f['anchors']}, ground {f['ground']}, view {f['view']}")
    for t in m["types"]:
        lines.append(f"{t['id']}: {len(m['parts'][t['id']])}  offset {t['offset']}")
    face = m.get("face")
    if face:
        for fid, f in m["parts"][face["type"]].items():
            lines.append(f"  face {fid:18s} " + "  ".join(
                f"{r} {[round(v) for v in f['bbox'][r]] if f['bbox'][r] else '-'}" for r in FACE_REGIONS))
    lines += [f"WARNING {w}" for w in m.get("warnings", [])]
    return "\n".join(lines)


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    cmd = argv[0]
    try:
        if cmd == "build":
            files, built = generated_files()
            for path, text in files.items():
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text)
            for folder, m in built:
                print(f"{m['library']}: " + ", ".join(f"{len(v)} {k}" for k, v in m["parts"].items())
                      + (f"; {len(m['warnings'])} warnings" if m["warnings"] else ""))
                for w in m["warnings"]:
                    print("  WARNING", w)
            print(f"wrote {len(built)} parts.json, {_rel(INDEX)} and {_rel(REGISTRY)}")
            return 0
        if cmd == "check":
            files, built = generated_files()
            stale = []
            for path, text in files.items():
                have = ""
                if os.path.exists(path):
                    with open(path, encoding="utf-8") as fh:
                        have = fh.read()
                if have != text:
                    stale.append(_rel(path))
            if stale:
                print("out of date: " + ", ".join(stale) + " (run python3 tools/rig_library.py build)")
                return 1
            print(f"ok: {len(built)} libraries ({', '.join(m['library'] for _, m in built)}), every generated file current")
            return 0
        if cmd == "list":
            for lib in load_index()["libraries"]:
                print(f"{lib['id']:14s} {lib['name']:16s} {lib['part_count']:4d} parts  {lib['credit']}")
            return 0
        if cmd == "report":
            if len(argv) < 2:
                raise RigError("report needs a library id")
            folder = os.path.join(LIBS, argv[1])
            if not os.path.isfile(os.path.join(folder, "library.json")):
                raise RigError(f"no library folder kits/libraries/{argv[1]}/ with a library.json")
            print(_report(build_library(folder)))
            return 0
        if cmd == "resolve":
            if len(argv) < 3:
                raise RigError("resolve needs a library id and a JSON spec")
            print(json.dumps(resolve_character(load_manifest(argv[1]), json.loads(argv[2])), indent=1))
            return 0
    except RigError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"unknown command {cmd!r}; see --help", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
