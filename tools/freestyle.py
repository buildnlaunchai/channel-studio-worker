#!/usr/bin/env python3
"""Freestyle characters (contract 28): Claude designs a character itself, in code, with no template body.

A Freestyle design (`caparison.freestyle/1`, written by the run, tasks/character-build.md) is
every part of tools/parts_sheet.py's LAYOUT drawn as SVG by Claude for THIS character — its own
silhouette, proportions, face, hair, clothes, hands, the four eyes, four brows and Rhubarb's nine
mouths — plus each part's joints and where the face sits on the two heads. This tool checks it,
writes its pieces, lays it out as a parts sheet (the same sheet an upload gives) and checks the
channel's "family style" for a new character in a script.

    python3 tools/freestyle.py check <design.json> [--family family.json]   # problems, exit 1 when any
    python3 tools/freestyle.py pieces <design.json> --out <dir>            # <dir>/<part>.svg (safe SVG only)
    python3 tools/freestyle.py sheet <design.json> --out <sheet.svg> [--faces]   # the design as a parts sheet
    python3 tools/freestyle.py family <characters.json> --out family.json  # the approved characters' family style

The design:

    {"schema": "caparison.freestyle/1", "key": "gus", "name": "Gus", "attempt": 1,
     "look": "the Look it was drawn from (written back to the Guide's cast when the card had none)",
     "style": {"line": 6, "ink": "#25211E", "palette": ["#…", …], "head_ratio": 0.27},
     "parts": {"<part>": {"size": [w, h], "svg": "<path …/>…", "joints": {…}}, …},
     "face": {"front": {"eyes": [[x, y], [x, y]], "brows": […], "mouth": [x, y], "scale": 1},
              "side": {…}},
     "notes": "what makes this design its own"}

Joints per part are tools/autorig.py JOINTS (head: neck, chin; torso: neck, shoulder_r, shoulder_l,
waist; hips: waist, hip_r, hip_l; upper arm, forearm, thigh: top, bottom; lower legs: top, heel,
toe; hands: wrist), in the part's own pixels. Limbs hang straight down, hands hang with the wrist
at the top, the three-quarter view faces right; the eyes, brows and mouths are drawn once (the
rig mirrors the other side). SVG is checked against an allow-list (shapes, paths, groups, fills,
strokes, transforms; no scripts, links, images, text, styles or external references).
"""
import argparse
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import autorig  # noqa: E402
import parts_sheet as ps  # noqa: E402

SCHEMA = "caparison.freestyle/1"
SVG_NS = "http://www.w3.org/2000/svg"
TAGS = {"g", "path", "circle", "ellipse", "rect", "polygon", "polyline", "line"}
ATTRS = {"d", "fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "opacity",
         "fill-opacity", "stroke-opacity", "fill-rule", "transform", "cx", "cy", "r", "rx", "ry", "x", "y", "width",
         "height", "points", "x1", "y1", "x2", "y2"}
COLOR = re.compile(r"\A(#[0-9a-fA-F]{3}|#[0-9a-fA-F]{6}|none)\Z")
NUMERIC = re.compile(r"\A[-+0-9.eE,\s]*\Z")
PATH_D = re.compile(r"\A[MmLlHhVvCcSsQqTtAaZz0-9.,eE+\-\s]*\Z")
TRANSFORM = re.compile(r"\A(\s*(translate|scale|rotate|matrix)\(\s*[-+0-9.eE,\s]*\)\s*)*\Z")
HEX = re.compile(r"\A#[0-9a-fA-F]{6}\Z")
MAX_SVG = 60_000
FACE_PARTS = ("face-front", "face-side")


class DesignError(ValueError):
    """A design that cannot be used (plain words, naming the part)."""


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def color_distance(a, b):
    """A simple perceptual distance between two #RRGGBB colors (0 = same, ~765 = black vs white)."""
    (r1, g1, b1), (r2, g2, b2) = _hex(a), _hex(b)
    rm = (r1 + r2) / 2
    return math.sqrt((2 + rm / 256) * (r1 - r2) ** 2 + 4 * (g1 - g2) ** 2 + (2 + (255 - rm) / 256) * (b1 - b2) ** 2)


def check_svg(svg, where):
    """The SVG fragment of one part -> the problem in words, or None. Only shapes, paths and groups with
    fills, strokes and transforms; colors are #hex or none."""
    if not isinstance(svg, str) or not svg.strip():
        return f"{where}: no drawing"
    if len(svg) > MAX_SVG:
        return f"{where}: the drawing is too long ({len(svg)} characters, at most {MAX_SVG})"
    try:
        root = ET.fromstring(f'<svg xmlns="{SVG_NS}">{svg}</svg>')
    except ET.ParseError as e:
        return f"{where}: the drawing is not valid SVG ({e})"
    n = 0
    for el in root.iter():
        if el is root:
            continue
        tag = el.tag.split("}")[-1]
        n += 1
        if tag not in TAGS:
            return f"{where}: <{tag}> is not allowed (only shapes, paths and groups)"
        if (el.text or "").strip():
            return f"{where}: no text in a drawing"
        for k, v in el.attrib.items():
            k = k.split("}")[-1]
            if k not in ATTRS:
                return f"{where}: the attribute {k} is not allowed"
            if k in ("fill", "stroke") and not COLOR.match(v):
                return f"{where}: {k}={v!r}: colors are #RRGGBB or none"
            if k == "d" and not PATH_D.match(v):
                return f"{where}: a path has characters a path cannot have"
            if k == "transform" and not TRANSFORM.match(v):
                return f"{where}: transform {v!r} is not allowed"
            if k in ("points", "cx", "cy", "r", "rx", "ry", "x", "y", "width", "height", "x1", "y1", "x2", "y2", "stroke-width",
                     "opacity", "fill-opacity", "stroke-opacity", "stroke-miterlimit") and not NUMERIC.match(v):
                return f"{where}: {k}={v!r} must be a number"
    if n == 0:
        return f"{where}: no drawing"
    return None


def piece_svg(part):
    """A part -> a standalone SVG file (its size in px, its own coordinates)."""
    w, h = part["size"]
    return (f'<svg xmlns="{SVG_NS}" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'{part["svg"]}</svg>\n')


def load(path):
    with open(path, encoding="utf-8") as fh:
        try:
            return json.load(fh)
        except json.JSONDecodeError as e:
            raise DesignError(f"{os.path.basename(path)} is not valid JSON ({e.msg}, line {e.lineno})")


def problems(design, family=None):
    """Everything wrong with a design, in plain words ([] = usable)."""
    out = []
    if not isinstance(design, dict) or design.get("schema") != SCHEMA:
        return [f'schema must be "{SCHEMA}"']
    for k in ("key", "name", "look"):
        if not isinstance(design.get(k), str) or not design[k].strip():
            out.append(f"{k} is missing")
    st = design.get("style") or {}
    if not isinstance(st.get("line"), (int, float)) or not 1 <= st["line"] <= 30:
        out.append("style.line: the outline weight in px (1-30)")
    if not isinstance(st.get("ink"), str) or not HEX.match(st["ink"]):
        out.append("style.ink: the outline color (#RRGGBB)")
    pal = st.get("palette")
    if not isinstance(pal, list) or not 3 <= len(pal) <= 16 or any(not (isinstance(c, str) and HEX.match(c)) for c in pal):
        out.append("style.palette: 3-16 #RRGGBB colors the design uses")
    parts = design.get("parts")
    if not isinstance(parts, dict):
        return out + ["parts: every part of the parts sheet"]
    need = [p for p in ps.CORE_PARTS if p not in FACE_PARTS and p not in parts]      # the rest of ps.PARTS is optional
    if need:
        out.append(f"parts missing: {', '.join(need)}")
    for p, part in parts.items():
        if p not in ps.ALL_PARTS:
            out.append(f"parts.{p}: not a part of the sheet")
            continue
        size = part.get("size") if isinstance(part, dict) else None
        if not (isinstance(size, list) and len(size) == 2 and all(isinstance(v, (int, float)) and 4 <= v <= 2000 for v in size)):
            out.append(f"parts.{p}.size: [width, height] in px (4-2000)")
            continue
        prob = check_svg(part.get("svg"), f"parts.{p}")
        if prob:
            out.append(prob)
        w, h = size
        for j in autorig.JOINTS.get(p, ()):
            pt = (part.get("joints") or {}).get(j)
            if not (isinstance(pt, list) and len(pt) == 2 and all(isinstance(v, (int, float)) for v in pt)):
                out.append(f"parts.{p}.joints.{j}: [x, y] in the part's pixels")
            elif not (-0.1 * w <= pt[0] <= 1.1 * w and -0.1 * h <= pt[1] <= 1.1 * h):
                out.append(f"parts.{p}.joints.{j} is outside the part")
    face = design.get("face") or {}
    for v in ("front", "side"):
        f = face.get(v)
        if not isinstance(f, dict):
            out.append(f"face.{v}: where the eyes, brows and mouth sit on the head")
            continue
        for k, n in (("eyes", 2), ("brows", 2)):
            if not (isinstance(f.get(k), list) and len(f[k]) == n and all(isinstance(q, list) and len(q) == 2 for q in f[k])):
                out.append(f"face.{v}.{k}: two [x, y] points on the head")
        if not (isinstance(f.get("mouth"), list) and len(f["mouth"]) == 2):
            out.append(f"face.{v}.mouth: an [x, y] point on the head")
        if "scale" in f and not (isinstance(f["scale"], (int, float)) and 0.1 <= f["scale"] <= 5):
            out.append(f"face.{v}.scale: 0.1-5")
    if not out and family:
        out += family_problems(design, family)
    return out


def proportions(parts):
    """A body's proportions from its parts: the head's share of the standing height, the shoulders' width
    to the height, the legs' share."""
    hh = parts["head-front"]["joints"]["neck"][1] - 0.0
    tj = parts["torso-front"]["joints"]
    torso = tj["waist"][1] - tj["neck"][1]
    thigh = parts["thigh"]["joints"]["bottom"][1] - parts["thigh"]["joints"]["top"][1]
    shin = parts["shin-front"]["joints"]["heel"][1] - parts["shin-front"]["joints"]["top"][1]
    hips = parts["hips"]["joints"]
    height = hh + torso + (hips["hip_r"][1] - hips["waist"][1]) + thigh + shin
    return {"head_ratio": round(hh / height, 3), "shoulders": round((tj["shoulder_l"][0] - tj["shoulder_r"][0]) / height, 3),
            "legs": round((thigh + shin) / height, 3), "height": round(height, 1)}


def family_of(designs):
    """The family style of a channel's approved characters (Freestyle designs or built rigs' style):
    the outline weight, the ink, the palette, and the range of head ratios."""
    if not designs:
        return None
    lines = [d["style"]["line"] for d in designs]
    inks = [d["style"]["ink"] for d in designs]
    pal = []
    for d in designs:
        for c in d["style"]["palette"]:
            if all(color_distance(c, q) > 40 for q in pal):
                pal.append(c)
    ratios = [proportions(d["parts"])["head_ratio"] for d in designs if "parts" in d]
    return {"schema": "caparison.family/1", "line": round(sum(lines) / len(lines), 2), "ink": inks[0], "palette": pal[:24],
            "head_ratio": [round(min(ratios), 3), round(max(ratios), 3)] if ratios else None,
            "members": [d.get("key") for d in designs]}


def family_problems(design, family):
    """A new character drawn for a script must look like it belongs: the same line weight (±25 %), the same
    ink, most of its colors near the family's palette, the head ratio near the family's."""
    out = []
    st = design["style"]
    if abs(st["line"] - family["line"]) > 0.25 * family["line"]:
        out.append(f"family style: the outline is {st['line']} px; the channel's characters use {family['line']} px")
    if color_distance(st["ink"], family["ink"]) > 90:
        out.append(f"family style: the outline color {st['ink']} is not the channel's {family['ink']}")
    far = [c for c in st["palette"] if min(color_distance(c, q) for q in family["palette"]) > 160]
    if len(far) > max(2, len(st["palette"]) // 2):
        out.append(f"family style: {len(far)} of its {len(st['palette'])} colors are far from the channel's palette ({', '.join(far[:4])})")
    if family.get("head_ratio") and "parts" in design:
        lo, hi = family["head_ratio"]
        r = proportions(design["parts"])["head_ratio"]
        if not lo * 0.8 <= r <= hi * 1.2:
            out.append(f"family style: its head is {r:.0%} of its height; the channel's are {lo:.0%}-{hi:.0%}")
    return out


# Hub batch 5: the face parts a design did not draw, made from its own (as autorig.face_extras does for a sheet), so
# every expression reads on a Freestyle character too: an angry eye (the half-closed eye, its inner corner pulled
# down) and a sad one (its outer corner drooping), the happy and surprised brows (the raised one; BROW_LIFT moves
# them), and the angry and worried mouths (a tight pressed line, a small tense one) in the design's own ink.
EXTRA_EYE_TILT = {"eye-angry": 12.0, "eye-sad": -14.0}       # SVG degrees (+ = clockwise: the piece's right end down)


def face_extra_parts(design):
    """{part: {size, svg}} for the expression face parts the design did not draw."""
    parts, out = design["parts"], {}
    for name, deg in EXTRA_EYE_TILT.items():
        if name not in parts and "eye-half" in parts:
            w, h = parts["eye-half"]["size"]
            pad = int(math.ceil(0.12 * max(w, h)))
            out[name] = {"size": [w + 2 * pad, h + 2 * pad],
                         "svg": f'<g transform="translate({pad} {pad}) rotate({deg} {w / 2:.1f} {h / 2:.1f})">{parts["eye-half"]["svg"]}</g>'}
    for name in ("brow-happy", "brow-surprised"):
        if name not in parts and "brow-raised" in parts:
            out[name] = {"size": list(parts["brow-raised"]["size"]), "svg": parts["brow-raised"]["svg"]}
    if "mouth-x" in parts:
        w, h = parts["mouth-x"]["size"]
        ink = (design.get("style") or {}).get("ink", "#2A2420")
        lw = max(2.5, 0.8 * float((design.get("style") or {}).get("line", 5)))
        cx, cy = w / 2, h / 2
        tight_l, tense_l = 0.24 * w, 0.15 * w
        shapes = {
            # pressed lips: a flat line whose corners turn down
            "mouth-tight": f'<path d="M{cx - tight_l:.1f} {cy + 0.09 * h:.1f} Q{cx - tight_l * 0.7:.1f} {cy:.1f} {cx:.1f} {cy:.1f} '
                           f'Q{cx + tight_l * 0.7:.1f} {cy:.1f} {cx + tight_l:.1f} {cy + 0.09 * h:.1f}" fill="none" stroke="{ink}" '
                           f'stroke-width="{lw * 1.3:.1f}" stroke-linecap="round" stroke-linejoin="round"/>',
            # a small tense mouth: a short line with a little wobble
            "mouth-tense": f'<path d="M{cx - tense_l:.1f} {cy:.1f} Q{cx - tense_l / 2:.1f} {cy - 0.06 * h:.1f} {cx:.1f} {cy:.1f} '
                           f'T{cx + tense_l:.1f} {cy:.1f}" fill="none" stroke="{ink}" stroke-width="{lw:.1f}" stroke-linecap="round" stroke-linejoin="round"/>',
        }
        for name, svg in shapes.items():
            if name not in parts:
                out[name] = {"size": [w, h], "svg": svg}
    return out


def rig_parts(design):
    """-> (parts for autorig.build_rig, face) from a design (with its made expression face parts)."""
    every = {**face_extra_parts(design), **design["parts"]}
    parts = {p: {"size": list(v["size"]), "joints": {k: list(map(float, q)) for k, q in (v.get("joints") or {}).items()}}
             for p, v in every.items() if p not in FACE_PARTS}
    return parts, {"front": dict(design["face"]["front"]), "side": dict(design["face"]["side"])}


def write_pieces(design, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    every = {**face_extra_parts(design), **design["parts"]}
    for p, part in every.items():
        if p in FACE_PARTS:
            continue
        with open(os.path.join(out_dir, f"{p}.svg"), "w", encoding="utf-8") as fh:
            fh.write(piece_svg(part))
    return sorted(p for p in every if p not in FACE_PARTS)


def _face_ref(design, view):
    """The head with its face drawn on (for the sheet's face-reference row)."""
    head = design["parts"]["head-front" if view == "front" else "head-side"]
    f = design["face"][view]
    s = float(f.get("scale", 1))
    out = [head["svg"]]

    def put(part, at, mirror=False, sx=1.0):
        p = design["parts"][part]
        w, h = p["size"]
        k = -s * sx if mirror else s * sx
        out.append(f'<g transform="translate({at[0]:.1f} {at[1]:.1f}) scale({k:.4f} {s:.4f}) translate({-w / 2:.1f} {-h / 2:.1f})">{p["svg"]}</g>')

    far = 0.78 if view == "side" else 1.0
    put("eye-open", f["eyes"][0])
    put("eye-open", f["eyes"][1], mirror=(view == "front"), sx=far)
    put("brow-neutral", f["brows"][0])
    put("brow-neutral", f["brows"][1], mirror=(view == "front"), sx=far)
    put("mouth-x", f["mouth"], sx=0.9 if view == "side" else 1.0)
    return {"size": head["size"], "svg": "".join(out)}


def sheet_svg(design, width=1024, height=1536, faces=True):
    """The design laid out as a parts sheet (tools/parts_sheet.py LAYOUT): white background, the rows
    top to bottom, every part scaled by one factor so the widest row fits, white space between parts."""
    parts = dict(design["parts"])
    if faces:
        parts["face-front"] = _face_ref(design, "front")
        parts["face-side"] = _face_ref(design, "side")
    rows = [[p for p in names if p in parts] for _r, names in ps.LAYOUT]
    gap = 24
    k = min((width - gap * (len(r) + 1)) / sum(parts[p]["size"][0] for p in r) for r in rows if r)
    total_h = sum(max(parts[p]["size"][1] for p in r) for r in rows if r)
    k = min(k, (height - gap * (len(rows) + 1)) / total_h)
    y = gap
    out = [f'<svg xmlns="{SVG_NS}" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           f'<rect width="{width}" height="{height}" fill="#FFFFFF"/>']
    for r in rows:
        if not r:
            continue
        rh = max(parts[p]["size"][1] for p in r) * k
        rw = sum(parts[p]["size"][0] for p in r) * k
        space = (width - rw) / (len(r) + 1)
        x = space
        for p in r:
            w, h = parts[p]["size"]
            out.append(f'<g transform="translate({x:.1f} {y + (rh - h * k) / 2:.1f}) scale({k:.4f})">{parts[p]["svg"]}</g>')
            x += w * k + space
        y += rh + gap
    out.append("</svg>")
    return "\n".join(out), k


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("design")
    c.add_argument("--family")
    p = sub.add_parser("pieces")
    p.add_argument("design")
    p.add_argument("--out", required=True)
    s = sub.add_parser("sheet")
    s.add_argument("design")
    s.add_argument("--out", required=True)
    s.add_argument("--no-faces", dest="faces", action="store_false")
    f = sub.add_parser("family")
    f.add_argument("designs", nargs="+")
    f.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "family":
            fam = family_of([load(x) for x in a.designs])
            with open(a.out, "w", encoding="utf-8") as fh:
                json.dump(fam, fh, indent=1)
            print(json.dumps(fam))
            return 0
        d = load(a.design)
        if a.cmd == "check":
            probs = problems(d, load(a.family) if a.family else None)
            print(json.dumps({"ok": not probs, "problems": probs,
                              "proportions": proportions(d["parts"]) if not probs else None}, indent=1))
            return 0 if not probs else 1
        probs = problems(d)
        if probs:
            print(json.dumps({"ok": False, "problems": probs}, indent=1))
            return 1
        if a.cmd == "pieces":
            print(json.dumps({"pieces": write_pieces(d, a.out)}))
            return 0
        svg, k = sheet_svg(d, faces=a.faces)
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(svg)
        print(json.dumps({"sheet": a.out, "scale": round(k, 4)}))
        return 0
    except DesignError as e:
        print(json.dumps({"ok": False, "problems": [str(e)]}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
