#!/usr/bin/env python3
"""Draws the test parts sheet of Pepper, a black cat (Extra Cheese, Extra Fear), in the animal layout of
tools/quadruped.py — what ChatGPT is asked to make with the animal prompt. Claude drew it in code (SVG) for
the checks; it is not a ChatGPT picture.

    python3 tools/tests/fixtures/make_pepper_sheet.py --svg pepper.svg [--png pepper-parts-sheet.png]

--png rasterizes the SVG with headless Chrome (1024 x 1536, white).
"""
import argparse
import os
import subprocess
import tempfile

W, H = 1024, 1536
F, HL, O, L = "#26242c", "#454150", "#0b0a0f", "#a9a5b4"     # fur, its lighter edge, the outline, light lines on fur
PINK, NOSE, IRIS, MOUTH, TONGUE, TEETH, RED, GOLD = "#c97a88", "#d98597", "#cde35a", "#4e1420", "#de7a91", "#f4f1ea", "#c3352d", "#e2b23d"
SW = 5


def lline(d, sw=3.5):
    """A light line on the fur, over a dark under-stroke (so it is ink on the white sheet too)."""
    return (f'<path d="{d}" stroke="{O}" stroke-width="{sw + 3}" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="{d}" stroke="{L}" stroke-width="{sw}" fill="none" stroke-linecap="round" stroke-linejoin="round"/>')


def g(x, y, body):
    return f'<g transform="translate({x:.1f},{y:.1f})">{body}</g>'


def path(d, fill=F, stroke=O, sw=SW, extra=""):
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round" stroke-linecap="round" {extra}/>'


def capsule(w, h, fill=F, hl=True):
    r = w / 2
    s = f'<rect x="{SW/2}" y="{SW/2}" width="{w - SW}" height="{h - SW}" rx="{r - SW/2}" fill="{fill}" stroke="{O}" stroke-width="{SW}"/>'
    if hl:
        s += f'<path d="M {w*0.3:.1f},{r:.1f} L {w*0.3:.1f},{h - r:.1f}" stroke="{HL}" stroke-width="{max(3, w*0.12):.1f}" stroke-linecap="round"/>'
    return s


def whiskers(cx, cy, side, n=3, length=46):
    out = ""
    for i in range(n):
        dy = (i - 1) * 7
        out += f'<path d="M {cx},{cy + dy} q {side*length*0.5:.1f},{dy*0.4 - 4:.1f} {side*length:.1f},{dy*0.9 + (i-1)*3:.1f}" stroke="{L}" stroke-width="2.2" fill="none" stroke-linecap="round"/>'
    return out


# ---------------------------------------------------------------- the parts (each in its own local box)

def body_side():
    d = ("M 30,78 C 28,38 78,22 140,24 C 196,26 238,32 268,30 C 286,28 296,12 312,14 C 330,18 336,48 330,74 "
         "C 326,104 322,132 300,148 C 270,166 122,168 72,160 C 38,152 32,116 30,78 Z")
    hl = "M 52,52 C 80,34 140,30 200,34 C 236,36 262,38 286,30"
    collar = f'<path d="M 296,22 C 312,30 330,40 334,52 L 330,66 C 318,52 302,42 290,38 Z" fill="{RED}" stroke="{O}" stroke-width="3"/>' \
             f'<circle cx="326" cy="70" r="7" fill="{GOLD}" stroke="{O}" stroke-width="2.5"/>'
    return path(d) + f'<path d="{hl}" stroke="{HL}" stroke-width="7" fill="none" stroke-linecap="round"/>' + collar, (340, 172)


def body_3q():
    d = ("M 40,84 C 38,48 76,36 116,38 C 166,40 206,30 240,26 C 272,22 294,42 298,72 C 302,112 288,150 252,162 "
         "C 202,172 112,168 76,152 C 50,142 42,116 40,84 Z")
    hl = "M 60,58 C 96,44 160,44 214,36 C 242,32 266,30 282,40"
    chest = f'<path d="M 262,70 C 280,90 282,124 262,148" stroke="{HL}" stroke-width="5" fill="none" stroke-linecap="round"/>'
    collar = f'<path d="M 236,30 C 254,40 280,42 296,40 L 298,56 C 280,60 252,56 232,46 Z" fill="{RED}" stroke="{O}" stroke-width="3"/>' \
             f'<circle cx="268" cy="62" r="7" fill="{GOLD}" stroke="{O}" stroke-width="2.5"/>'
    return path(d) + f'<path d="{hl}" stroke="{HL}" stroke-width="7" fill="none" stroke-linecap="round"/>' + chest + collar, (304, 176)


def head_front(face=False):
    d = ("M 85,10 C 130,10 160,36 160,72 C 160,92 170,100 160,110 C 150,122 126,134 85,134 "
         "C 44,134 20,122 10,110 C 0,100 10,92 10,72 C 10,36 40,10 85,10 Z")
    muzzle = f'<ellipse cx="85" cy="96" rx="30" ry="20" fill="#312f39"/>'
    nose = f'<path d="M 77,86 L 93,86 L 85,96 Z" fill="{NOSE}" stroke="{O}" stroke-width="2.5" stroke-linejoin="round"/>'
    hl = f'<path d="M 30,40 C 50,20 110,16 140,40" stroke="{HL}" stroke-width="6" fill="none" stroke-linecap="round"/>'
    s = path(d) + hl + muzzle + whiskers(62, 100, -1) + whiskers(108, 100, 1) + nose
    if face:
        s += place_eye(56, 64, 1) + place_eye(114, 64, 1, mirror=True)
        s += g(36, 36, brow("neutral")[0]) + g(134, 36, f'<g transform="scale(-1,1)">{brow("neutral")[0]}</g>')
        s += g(85 - 22, 96, mouth("x")[0])
    return s, (170, 144)


def head_side(face=False):
    d = ("M 70,10 C 114,8 140,34 146,60 C 150,72 168,78 166,94 C 164,110 146,120 126,124 "
         "C 104,130 70,134 50,128 C 24,120 12,100 14,70 C 16,34 36,12 70,10 Z")
    muzzle = f'<ellipse cx="140" cy="98" rx="22" ry="16" fill="#312f39"/>'
    nose = f'<path d="M 156,86 L 166,88 L 160,97 Z" fill="{NOSE}" stroke="{O}" stroke-width="2.5" stroke-linejoin="round"/>'
    hl = f'<path d="M 30,46 C 44,22 90,14 122,30" stroke="{HL}" stroke-width="6" fill="none" stroke-linecap="round"/>'
    cheek = f'<path d="M 40,108 C 60,124 90,126 110,118" stroke="{HL}" stroke-width="4" fill="none" stroke-linecap="round"/>'
    s = path(d) + hl + cheek + muzzle + whiskers(146, 102, 1, length=40) + nose
    if face:
        s += place_eye(112, 62, 1) + place_eye(144, 58, 0.78)
        s += g(92, 34, brow("neutral")[0]) + g(130, 32, f'<g transform="scale(0.78,1)">{brow("neutral")[0]}</g>')
        s += g(146 - 22, 100, f'<g transform="scale(0.9,1)">{mouth("x")[0]}</g>')
    return s, (172, 140)


def eye(state):
    w, h = 46, 40
    almond = "M 4,20 C 10,6 36,6 42,20 C 36,33 10,33 4,20 Z"
    iris = f'<path d="{almond}" fill="{IRIS}" stroke="{O}" stroke-width="3"/>'
    pupil = f'<ellipse cx="23" cy="20" rx="4.2" ry="11" fill="{O}"/><circle cx="29" cy="14" r="3" fill="#fff"/>'
    clip = f'<clipPath id="ec-{state}"><path d="{almond}"/></clipPath>'
    if state == "open":
        return clip + iris + pupil, (w, h)
    if state == "wide":
        return (f'<circle cx="23" cy="21" r="18" fill="{IRIS}" stroke="{O}" stroke-width="3"/><circle cx="23" cy="21" r="8.5" fill="{O}"/>'
                f'<circle cx="29" cy="15" r="3.5" fill="#fff"/>'), (w, 44)
    if state == "half":
        lid = f'<path d="M 0,0 L 46,0 L 46,20 C 36,24 10,24 0,20 Z" fill="{F}" clip-path="url(#ec-half)"/>'
        line = f'<path d="M 5,21 C 14,25 32,25 41,21" stroke="{L}" stroke-width="2.8" fill="none" stroke-linecap="round"/>'
        return clip + iris + pupil + lid + line, (w, h)
    if state == "closed":
        return lline("M 5,18 C 14,28 32,28 41,18", 3.5), (w, 30)
    if state == "happy":
        return lline("M 6,26 C 14,10 32,10 40,26", 3.8), (w, 32)
    if state == "sad":          # the left eye on screen: the lid droops toward the outer corner (the left)
        lid = f'<path d="M 0,0 L 46,0 L 46,8 C 30,10 12,20 0,26 Z" fill="{F}" clip-path="url(#ec-sad)"/>'
        line = f'<path d="M 3,25 C 14,19 30,11 44,9" stroke="{L}" stroke-width="2.8" fill="none" stroke-linecap="round"/>'
        return clip + iris + pupil + lid + line, (w, h)
    if state == "angry":        # the lid pulled down toward the nose (the right)
        lid = f'<path d="M 0,0 L 46,0 L 46,26 C 34,20 16,10 0,8 Z" fill="{F}" clip-path="url(#ec-angry)"/>'
        line = f'<path d="M 2,9 C 16,11 32,19 44,25" stroke="{L}" stroke-width="2.8" fill="none" stroke-linecap="round"/>'
        return clip + iris + pupil + lid + line, (w, h)
    raise ValueError(state)


def place_eye(cx, cy, s, mirror=False):
    body, (w, h) = eye("open")
    body = body.replace('id="ec-open"', f'id="ec-open-{cx}-{cy}"').replace("url(#ec-open)", f"url(#ec-open-{cx}-{cy})")
    sx = -s if mirror else s
    return f'<g transform="translate({cx},{cy}) scale({sx},{s}) translate({-w/2},{-h/2})">{body}</g>'


BROWS = {"neutral": "M 3,10 C 12,4 26,4 37,9", "raised": "M 3,13 C 12,1 26,1 37,10", "angry": "M 3,4 C 14,6 26,10 37,15",
         "worried": "M 3,15 C 14,11 26,6 37,4", "happy": "M 3,13 C 10,0 28,0 37,12", "surprised": "M 4,16 C 8,-1 32,-1 36,16"}


def brow(state):
    return f'<g transform="translate(0,3)">{lline(BROWS[state], 5)}</g>', (40, 22)


def mouth(state):
    """A cat's muzzle mouth, about 44 x 34, light lines on the black fur."""
    w = 44
    omega = lline("M 6,8 Q 14,17 22,8 Q 30,17 38,8", 3)
    def opening(d, tongue=True, teeth="none", fangs=False):
        s = f'<path d="{d}" fill="{MOUTH}" stroke="{L}" stroke-width="2.6" stroke-linejoin="round"/>'
        if tongue:
            s += f'<clipPath id="mc-{state}"><path d="{d}"/></clipPath><ellipse cx="22" cy="30" rx="11" ry="7" fill="{TONGUE}" clip-path="url(#mc-{state})"/>'
        if teeth == "top":
            s += f'<path d="M 12,13 L 32,13 L 30,17 L 14,17 Z" fill="{TEETH}"/>'
        if teeth == "both":
            s += f'<path d="M 9,12 L 35,12 L 33,16 L 11,16 Z" fill="{TEETH}"/><path d="M 11,23 L 33,23 L 35,26 L 9,26 Z" fill="{TEETH}"/>'
        if fangs:
            s += f'<path d="M 12,12 L 15,20 L 18,12 Z M 26,12 L 29,20 L 32,12 Z" fill="{TEETH}"/>'
        return s
    shapes = {
        "x": omega,
        "a": lline("M 6,8 Q 14,15 22,10 Q 30,15 38,8 M 22,10 L 22,16 M 12,17 L 32,17", 3),
        "b": opening("M 10,12 C 16,10 28,10 34,12 C 32,22 12,22 10,12 Z", tongue=False, teeth="both"),
        "c": opening("M 9,11 C 16,9 28,9 35,11 C 34,26 10,26 9,11 Z"),
        "d": opening("M 8,10 C 16,8 28,8 36,10 C 36,34 8,34 8,10 Z", fangs=True),
        "e": opening("M 12,10 C 18,7 26,7 32,10 C 36,24 30,32 22,32 C 14,32 8,24 12,10 Z"),
        "f": opening("M 16,12 C 19,9 25,9 28,12 C 30,20 26,24 22,24 C 18,24 14,20 16,12 Z", tongue=False),
        "g": opening("M 9,11 C 16,9 28,9 35,11 C 33,22 11,22 9,11 Z", tongue=False, teeth="top")
             + f'<path d="M 12,20 C 18,23 26,23 32,20" stroke="{PINK}" stroke-width="3" fill="none"/>',
        "h": opening("M 9,10 C 16,8 28,8 35,10 C 34,28 10,28 9,10 Z", tongue=False)
             + f'<path d="M 15,20 C 18,11 26,11 29,20 Z" fill="{TONGUE}"/>',
        "smile": opening("M 4,8 C 14,12 30,12 40,8 C 38,30 6,30 4,8 Z", fangs=True),
        "grin": opening("M 3,9 C 14,13 30,13 41,9 C 38,24 6,24 3,9 Z", tongue=False, teeth="both"),
        "frown": lline("M 6,22 Q 22,6 38,22", 3.4),
        "shout": opening("M 6,6 C 14,3 30,3 38,6 C 42,36 2,36 6,6 Z", fangs=True),
        "sad": lline("M 10,20 Q 16,14 22,17 Q 28,14 34,20", 3),
    }
    return shapes[state], (w, 36)


def leg(kind, part):
    if part == "upper":
        if kind == "front":
            return capsule(42, 76), (42, 76)
        d = "M 8,34 C 4,10 66,6 66,34 C 66,52 52,70 48,84 C 46,96 24,96 22,84 C 18,70 10,52 8,34 Z"     # the haunch
        hl = f'<path d="M 20,24 C 30,16 48,16 56,26" stroke="{HL}" stroke-width="6" fill="none" stroke-linecap="round"/>'
        return path(d) + hl, (72, 98)
    w = 36 if kind == "front" else 32
    hgt = 74 if kind == "front" else 78
    paw = f'<ellipse cx="{w/2 + 9}" cy="{hgt - 6}" rx="{w/2 + 9}" ry="13" fill="{F}" stroke="{O}" stroke-width="{SW}"/>'
    toes = "".join(f'<path d="M {w/2 + 8 + k*8},{hgt - 12} L {w/2 + 8 + k*8},{hgt - 3}" stroke="{HL}" stroke-width="2.5" stroke-linecap="round"/>' for k in range(3))
    shaft = (f'<rect x="{SW/2}" y="{SW/2}" width="{w - SW}" height="{hgt - 8}" rx="{w/2 - SW/2}" fill="{F}" stroke="{O}" stroke-width="{SW}"/>'
             f'<path d="M {w*0.3:.1f},{w/2} L {w*0.3:.1f},{hgt - 18}" stroke="{HL}" stroke-width="4" stroke-linecap="round"/>')
    cover = f'<rect x="{SW}" y="{hgt - 24}" width="{w - 2*SW}" height="14" fill="{F}"/>'
    return shaft + paw + cover + toes, (w + 20, hgt + 8)


def tail(i):
    w, h = ((30, 92), (26, 84), (24, 76))[i - 1]
    s = capsule(w, h)
    if i == 3:
        s += f'<path d="M {w/2},{8} L {w/2},{22}" stroke="{HL}" stroke-width="3" stroke-linecap="round"/>'
    return s, (w, h)


def ear(view):
    if view == "front":
        d = "M 6,70 C 8,46 18,20 30,6 C 34,2 38,2 42,6 C 54,22 62,46 62,70 C 46,78 22,78 6,70 Z"
        inner = "M 18,64 C 20,46 26,28 34,16 C 42,30 48,46 50,64 C 40,68 28,68 18,64 Z"
        return path(d) + f'<path d="{inner}" fill="{PINK}" opacity="0.85"/>', (68, 80)
    d = "M 6,70 C 8,46 14,22 24,6 C 28,2 32,2 34,8 C 42,26 48,48 48,70 C 34,77 18,77 6,70 Z"
    inner = "M 26,62 C 28,46 30,30 30,18 C 36,32 40,46 40,62 Z"
    return path(d) + f'<path d="{inner}" fill="{PINK}" opacity="0.7"/>', (54, 80)


# ---------------------------------------------------------------- the sheet

ROWS = [
    [body_side(), body_3q()],
    [head_front(), head_side()],
    [head_front(True), head_side(True)],
    [leg("front", "upper"), leg("front", "lower"), leg("back", "upper"), leg("back", "lower")],
    [tail(1), tail(2), tail(3), ear("front"), ear("side")],
    [eye(s) for s in ("open", "half", "closed", "wide", "happy", "sad", "angry")],
    [brow(s) for s in ("neutral", "raised", "angry", "worried", "happy", "surprised")],
    [mouth(s) for s in ("a", "b", "c", "d", "e", "f", "g", "h", "x")],
    [mouth(s) for s in ("smile", "grin", "frown", "shout", "sad")],
]


def sheet(scale=1.18):
    out, y = [], 70
    gap_y = 58
    for row in ROWS:
        ws = [s[1][0] * scale for s in row]
        hs = [s[1][1] * scale for s in row]
        free = W - sum(ws)
        gap = free / (len(row) + 1)
        x = gap
        rh = max(hs)
        for (body, (w, h)), sw, sh in zip(row, ws, hs):
            out.append(f'<g transform="translate({x:.1f},{y + (rh - sh) / 2:.1f}) scale({scale})">{body}</g>')
            x += sw + gap
        y += rh + gap_y
    if y > H:
        raise SystemExit(f"the sheet is {y:.0f} px tall; lower the scale")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
            f'<rect width="{W}" height="{H}" fill="#fff"/>{"".join(out)}</svg>')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--svg", required=True)
    ap.add_argument("--png")
    ap.add_argument("--scale", type=float, default=1.18)
    a = ap.parse_args()
    with open(a.svg, "w") as fh:
        fh.write(sheet(a.scale))
    if a.png:
        chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}",
                            f"--window-size={W},{H}", "--default-background-color=ffffffff",
                            f"--screenshot={os.path.abspath(a.png)}", "file://" + os.path.abspath(a.svg)],
                           check=True, capture_output=True)


if __name__ == "__main__":
    main()
