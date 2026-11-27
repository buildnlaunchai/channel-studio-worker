#!/usr/bin/env python3
"""Draws two test parts sheets (layout v3) like the real ChatGPT ones that showed the hand and brow bugs
(DIT channel, 2026-11-22): Claude drew them in code (SVG) for the checks; they are not ChatGPT pictures.

  fenwick  Dr. Ilya Fenwick: curly hair, round glasses (on the blank head too), a white lab coat over a blue
           shirt and a red tie, grey trousers
  gus      Gus Pellerin: bald on top (a shine and forehead wrinkles), grey side hair, a grey moustache, bushy
           grey brows, yellow work gloves with flared cuffs, an olive jacket, brown trousers, boots
  pip      Pip, a boy (a child's proportions as ChatGPT draws a Repertory kid, e.g. Leo): a round lower face, a
           short, wide neck (the collar right under the chin), a blue jacket over a white shirt

As ChatGPT does, the hands row is drawn at about head size (the arms and legs in proportion), and the
expression brows are bushy and drawn taller than the neutral one (a surprised brow is a high arch).

    python3 tools/tests/fixtures/make_human_sheets.py fenwick --svg f.svg --png fenwick-parts-sheet.png
"""
import argparse
import math
import os
import subprocess
import tempfile

W, H = 1024, 1536
O = "#1d1b22"
SW = 5
_ID = [0]

CHARS = {
    "fenwick": {"skin": "#f1c9a5", "skin_dark": "#d9a883", "hair": "#4a2f22", "hair_hl": "#6b4532", "brow": "#3b241a",
                "hair_style": "curly", "glasses": True, "moustache": False, "gloves": False, "wrinkles": False,
                "coat": "#f3f3ef", "coat_shade": "#d9dbe0", "shirt": "#7fa7d8", "tie": "#c23b3b",
                "trousers": "#6d7179", "trousers_dark": "#55585f", "shoe": "#5a3a28", "sole": "#2b211c",
                "iris": "#4b6b3a", "lips": "#b5655a", "brow_bush": 1.0},
    "gus": {"skin": "#e3a983", "skin_dark": "#c78a66", "hair": "#b9b9bd", "hair_hl": "#d8d8db", "brow": "#a4a4a9",
            "hair_style": "bald", "glasses": False, "moustache": True, "gloves": True, "wrinkles": True,
            "coat": "#6f7a45", "coat_shade": "#59623a", "shirt": "#d9c9a3", "tie": None,
            "trousers": "#7a5638", "trousers_dark": "#62452c", "shoe": "#4a3326", "sole": "#241a14",
            "glove": "#e2b33c", "glove_dark": "#c39624",
            "iris": "#5a4a3a", "lips": "#a8584c", "brow_bush": 1.6},
    # a child: neck_w (the drawn neck's width), sh_y (the shoulders' line: 20 = the collar right under the chin) and
    # round (0-1: the lower face rounder) change only this sheet; the others keep their defaults
    "pip": {"skin": "#f1c9a5", "skin_dark": "#d9a883", "hair": "#4a2f22", "hair_hl": "#6b4532", "brow": "#3b241a",
            "hair_style": "curly", "glasses": False, "moustache": False, "gloves": False, "wrinkles": False,
            "coat": "#4f86c6", "coat_shade": "#3d6fa8", "shirt": "#f2f2f2", "tie": None,
            "trousers": "#6d7179", "trousers_dark": "#55585f", "shoe": "#5a3a28", "sole": "#2b211c",
            "iris": "#4b6b3a", "lips": "#b5655a", "brow_bush": 1.0, "neck_w": 82, "sh_y": 20, "round": 1.0},
}


def path(d, fill, stroke=O, sw=SW, extra=""):
    return (f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round" '
            f'stroke-linecap="round" {extra}/>')


def line(d, color=O, sw=3.5):
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"/>'


def capsule(x, y, w, h, fill, sw=SW):
    r = w / 2
    return f'<rect x="{x + sw / 2}" y="{y + sw / 2}" width="{w - sw}" height="{h - sw}" rx="{r - sw / 2}" fill="{fill}" stroke="{O}" stroke-width="{sw}"/>'


def blob(circles, fill, sw=SW):
    """A cloud of circles drawn as one shape: the outlines first (doubled), then the fills over them."""
    return ("".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r + sw / 2:.1f}" fill="{O}"/>' for x, y, r in circles)
            + "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r - sw / 2:.1f}" fill="{fill}"/>' for x, y, r in circles))


# ---------------------------------------------------------------- the face's features (shared by the face
# reference heads and the rows, so the template search finds them as ChatGPT's would be)

def eye_svg(c, state, s=1.0):
    """One eye (the character's right eye: its outer corner on the left), centered on (0, 0), scale s."""
    w, h = 34 * s, 24 * s
    lw = 3 * s
    if state == "closed":
        return line(f"M {-w/2},{-1*s} Q 0,{h*0.45} {w/2},{-1*s}", O, lw * 1.2)
    if state == "happy":
        return line(f"M {-w/2},{h*0.2} Q 0,{-h*0.6} {w/2},{h*0.2}", O, lw * 1.2)
    hh = {"open": h, "wide": h * 1.35, "half": h * 0.62, "sad": h * 0.7, "angry": h * 0.7}[state]
    ww = w * (1.08 if state == "wide" else 1.0)
    out = f'<ellipse cx="0" cy="0" rx="{ww/2:.1f}" ry="{hh/2:.1f}" fill="#fbfaf6" stroke="{O}" stroke-width="{lw:.1f}"/>'
    pr = (7.5 if state != "wide" else 6.5) * s
    out += f'<circle cx="{1*s:.1f}" cy="{0.5*s:.1f}" r="{pr:.1f}" fill="#2a2320"/><circle cx="{3*s:.1f}" cy="{-2*s:.1f}" r="{2*s:.1f}" fill="#fff"/>'
    if state in ("half", "sad", "angry"):
        # the upper lid: flat (half), drooping to the outer corner (sad, left), down to the nose (angry, right)
        ya, yb = {"half": (-hh * 0.1, -hh * 0.1), "sad": (hh * 0.15, -hh * 0.45), "angry": (-hh * 0.45, hh * 0.2)}[state]
        _ID[0] += 1
        cid = f"lid{_ID[0]}"
        out += (f'<clipPath id="{cid}"><ellipse cx="0" cy="0" rx="{ww/2:.1f}" ry="{hh/2:.1f}"/></clipPath>'
                f'<path clip-path="url(#{cid})" d="M {-ww/2-2*s},{-hh} L {ww/2+2*s},{-hh} L {ww/2+2*s},{yb:.1f} L {-ww/2-2*s},{ya:.1f} Z" fill="{c["skin"]}"/>'
                + line(f"M {-ww/2},{ya:.1f} L {ww/2},{yb:.1f}", O, lw * 1.3))
    return out


def brow_svg(c, state, s=1.0):
    """One eyebrow (the right one: its outer end on the left), centered on (0, 0)."""
    b = c["brow_bush"]
    w, t = 40 * s, 7 * s * b
    pts = {"neutral": (0, -3, 0), "raised": (2, -8, -2), "angry": (-4, 0, 7), "worried": (5, -2, -5),
           "happy": (0, -10, 0), "surprised": (0, -16, 0)}[state]
    yl, ym, yr = [v * s * (1.0 + 0.25 * (b - 1)) for v in pts]
    d = (f"M {-w/2},{yl} Q 0,{ym * 2 - (yl + yr) / 2} {w/2},{yr} "
         f"L {w/2 - 2*s},{yr + t*0.6} Q 0,{ym * 2 - (yl + yr) / 2 + t} {-w/2 + 2*s},{yl + t} Z")
    out = path(d, c["brow"], O, 2.5 * s)
    if b > 1.2:                                       # bushy: tufts along the top
        for i in range(5):
            x = -w / 2 + (i + 0.5) * w / 5
            yy = yl + (yr - yl) * (i + 0.5) / 5 + (ym - (yl + yr) / 2) * (1 - (2 * (i + 0.5) / 5 - 1) ** 2) * 2
            out += line(f"M {x:.1f},{yy + t*0.75:.1f} l {2*s:.1f},{-t*0.35:.1f}", c["hair_hl"], 1.6 * s)
    return out


def mouth_svg(c, state, s=1.0):
    w = 30 * s
    lw = 3 * s
    inside, teeth, tongue = "#5a1f22", "#fbf8f0", "#d9706e"
    if state in ("x", "a"):
        return line(f"M {-w/2},0 Q 0,{(4 if state == 'x' else 1)*s} {w/2},0", O, lw * (1 if state == "x" else 1.5))
    if state == "frown":
        return line(f"M {-w/2},{4*s} Q 0,{-7*s} {w/2},{4*s}", O, lw * 1.2)
    if state == "sad":
        return line(f"M {-w*0.35},{3*s} Q {-w*0.15},{-4*s} 0,{-1*s} Q {w*0.15},{-4*s} {w*0.35},{3*s}", O, lw * 1.2)
    if state == "f":
        return f'<ellipse cx="0" cy="0" rx="{6*s}" ry="{7*s}" fill="{inside}" stroke="{O}" stroke-width="{lw}"/>'
    if state in ("b", "g", "grin"):
        ww = w * (1.4 if state == "grin" else 1.0)
        out = f'<rect x="{-ww/2}" y="{-6*s}" width="{ww}" height="{12*s}" rx="{6*s}" fill="{teeth}" stroke="{O}" stroke-width="{lw}"/>'
        out += line(f"M {-ww/2+3*s},0 L {ww/2-3*s},0", "#9a948a", 1.5 * s)
        return out
    hh = {"c": 10, "d": 16, "e": 14, "h": 14, "smile": 18, "shout": 24}[state] * s
    ww = {"c": w, "d": w * 1.05, "e": w * 0.7, "h": w * 0.9, "smile": w * 1.5, "shout": w * 1.3}[state]
    if state == "smile":
        d = f"M {-ww/2},{-hh*0.3} Q 0,{-hh*0.1} {ww/2},{-hh*0.3} Q {ww*0.3},{hh} 0,{hh*0.8} Q {-ww*0.3},{hh} {-ww/2},{-hh*0.3} Z"
        return path(d, inside, O, lw) + f'<path d="M {-ww*0.4},{-hh*0.22} Q 0,{-hh*0.02} {ww*0.4},{-hh*0.22} L {ww*0.36},{hh*0.08} Q 0,{hh*0.18} {-ww*0.36},{hh*0.08} Z" fill="{teeth}"/>'
    out = f'<ellipse cx="0" cy="0" rx="{ww/2:.1f}" ry="{hh/2:.1f}" fill="{inside}" stroke="{O}" stroke-width="{lw}"/>'
    out += f'<ellipse cx="0" cy="{hh*0.25:.1f}" rx="{ww*0.3:.1f}" ry="{hh*0.18:.1f}" fill="{tongue}"/>'
    if state in ("d", "shout", "c"):
        out += f'<rect x="{-ww*0.36:.1f}" y="{-hh/2+lw/2:.1f}" width="{ww*0.72:.1f}" height="{hh*0.2:.1f}" fill="{teeth}"/>'
    if state == "h":
        out += f'<ellipse cx="0" cy="{-hh*0.15:.1f}" rx="{ww*0.2:.1f}" ry="{hh*0.2:.1f}" fill="{tongue}" stroke="{O}" stroke-width="{1.5*s}"/>'
    return out


# ---------------------------------------------------------------- the heads (front: 220 x 270 box)

def head(c, view, face=False):
    """The head (view 'front' or 'side'), down to the chin, no neck; face=True adds the neutral face."""
    out = ""
    side = view == "side"
    cx, crown, chin, hw = (110, 62, 252, 76)
    rd = c.get("round", 0.0)                                # 0 = an adult's jaw; 1 = a child's round lower face
    if side:
        cx = 106
    # the skull: front symmetric; three-quarter with the jaw and the nose toward the right
    if not side:
        skull = (f"M {cx},{crown} C {cx+hw*0.72},{crown} {cx+hw},{crown+40} {cx+hw},{crown+92} "
                 + (f"C {cx+hw},{chin-50} {cx+hw*0.6},{chin-8} {cx},{chin} C {cx-hw*0.6},{chin-8} {cx-hw},{chin-50} {cx-hw},{crown+92} "
                    if not rd else
                    f"C {cx+hw},{chin-50+30*rd} {cx+hw*(0.6+0.3*rd)},{chin-8+6*rd} {cx},{chin} "
                    f"C {cx-hw*(0.6+0.3*rd)},{chin-8+6*rd} {cx-hw},{chin-50+30*rd} {cx-hw},{crown+92} ")
                 + f"C {cx-hw},{crown+40} {cx-hw*0.72},{crown} {cx},{crown} Z")
    else:
        skull = (f"M {cx-6},{crown} C {cx+hw*0.8},{crown} {cx+hw+6},{crown+44} {cx+hw+4},{crown+96} "
                 f"L {cx+hw+14},{crown+118} L {cx+hw+2},{crown+124} "
                 + (f"C {cx+hw},{chin-40} {cx+hw*0.6},{chin-4} {cx+hw*0.2},{chin} C {cx-hw*0.4},{chin-6} {cx-hw*0.9},{chin-50} {cx-hw},{crown+92} "
                    if not rd else
                    f"C {cx+hw},{chin-40+30*rd} {cx+hw*(0.6+0.3*rd)},{chin-4} {cx+hw*0.2},{chin} "
                    f"C {cx-hw*(0.4+0.4*rd)},{chin-6+4*rd} {cx-hw*0.9},{chin-50+30*rd} {cx-hw},{crown+92} ")
                 + f"C {cx-hw},{crown+36} {cx-hw*0.7},{crown} {cx-6},{crown} Z")
    ears = []
    if not side:
        ears = [(cx - hw - 4, crown + 110), (cx + hw + 4, crown + 110)]
    else:
        ears = [(cx - hw * 0.55, crown + 112)]
    ear_svg = "".join(f'<ellipse cx="{x}" cy="{y}" rx="13" ry="22" fill="{c["skin"]}" stroke="{O}" stroke-width="{SW}"/>'
                      + line(f"M {x - 3},{y - 10} Q {x + 4},{y} {x - 2},{y + 10}", c["skin_dark"], 3) for x, y in ears)
    # behind the skull: curly hair's back and side volume
    if c["hair_style"] == "curly":
        back = []
        for i in range(13):
            a = math.radians(180 + i * 15)
            back.append((cx + (hw + 14) * math.cos(a), crown + 70 + (hw + 22) * math.sin(a) * 0.95, 24))
        for y in (crown + 70, crown + 100):
            back += [(cx - hw - 6, y, 20), (cx + hw + (2 if side else 6), y, 20)] if not side else [(cx - hw - 6, y, 22), (cx - hw + 10, y + 30, 18)]
        out += blob(back, c["hair"])
    out += ear_svg
    out += path(skull, c["skin"])
    if c["hair_style"] == "bald":
        # grey side hair above the ears, a shine on the dome, wrinkles on the forehead
        tufts = []
        sides = (-1, 1) if not side else (-1,)
        for sgn in sides:
            x0 = cx + sgn * (hw - 4) if not side else cx - hw * 0.62
            for k in range(4):
                tufts.append((x0 + sgn * (6 if k % 2 else 0) - (0 if not side else 4), crown + 70 + k * 16, 13 - k * 0.8))
        out += blob(tufts, c["hair"], sw=4)
        out += f'<path d="M {cx-38},{crown+26} Q {cx-10},{crown+8} {cx+22},{crown+18}" stroke="#f6d6bd" stroke-width="9" fill="none" stroke-linecap="round"/>'
    if c["wrinkles"]:
        for k, yy in enumerate((crown + 52, crown + 64)):
            out += line(f"M {cx - 30 + (12 if side else 0) + 4 * k},{yy} Q {cx + (12 if side else 0)},{yy - 4} {cx + 30 + (12 if side else 0) - 4 * k},{yy}", c["skin_dark"], 3)
    if c["hair_style"] == "curly":
        top = []
        for i in range(9):
            a = math.radians(196 + i * 18.5)
            top.append((cx + (hw - 4) * math.cos(a) + (8 if side else 0), crown + 56 + (hw - 10) * math.sin(a) * 0.95, 21))
        top += [(cx - 40 + (10 if side else 0), crown + 30, 20), (cx + (10 if side else 0), crown + 22, 22), (cx + 40 + (10 if side else 0), crown + 30, 20)]
        out += blob(top, c["hair"])
        for x, y, r in top[::2]:
            out += line(f"M {x - r*0.5:.1f},{y:.1f} q {r*0.5:.1f},{-r*0.5:.1f} {r*0.7:.1f},{r*0.1:.1f}", c["hair_hl"], 3)
    # the nose (kept on the blank head, as the prompt asks)
    nx = cx if not side else cx + hw * 0.62
    ey = crown + 108                                       # the eyes' line
    if not side:
        out += line(f"M {nx - 2},{ey + 12} Q {nx - 9},{ey + 34} {nx + 2},{ey + 38}", c["skin_dark"], 3.5)
    if c["moustache"]:
        mx = cx if not side else cx + hw * 0.55
        mw = 34 if not side else 28
        d = (f"M {mx},{ey + 46} C {mx + mw*0.5},{ey + 38} {mx + mw},{ey + 44} {mx + mw*1.05},{ey + 60} "
             f"C {mx + mw*0.6},{ey + 58} {mx + mw*0.3},{ey + 56} {mx},{ey + 54} C {mx - mw*0.3},{ey + 56} {mx - mw*0.6},{ey + 58} {mx - mw*1.05},{ey + 60} "
             f"C {mx - mw},{ey + 44} {mx - mw*0.5},{ey + 38} {mx},{ey + 46} Z")
        out += path(d, c["hair"], O, 4)
    eyes = [(cx - 30, ey), (cx + 30, ey)] if not side else [(cx + 4, ey), (cx + hw * 0.88, ey)]
    if face:
        ss = 1.0
        for i, (x, y) in enumerate(eyes):
            fl = ' transform="scale(-1,1)"' if i == 1 and not side else ""
            sx = 0.8 if side and i == 1 else 1.0
            out += f'<g transform="translate({x},{y}) scale({sx},1)"><g{fl}>{eye_svg(c, "open", ss)}</g></g>'
            by = y - 26 - (3 if c["brow_bush"] > 1.2 else 0) - (6 if c["glasses"] else 0)
            out += f'<g transform="translate({x},{by}) scale({sx},1)"><g{fl}>{brow_svg(c, "neutral", ss)}</g></g>'
        mx = cx if not side else cx + hw * 0.55
        out += f'<g transform="translate({mx},{ey + 70})">{mouth_svg(c, "x", 1.0)}</g>'
    if c["glasses"]:
        for x, y in eyes:
            rx = 25 if not side or x < cx + 20 else 20
            out += f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="22" fill="#cfe4f2" fill-opacity="0.25" stroke="{O}" stroke-width="4.5"/>'
        if not side:
            out += line(f"M {eyes[0][0] + 25},{ey - 4} Q {cx},{ey - 12} {eyes[1][0] - 25},{ey - 4}", O, 4.5)
            out += line(f"M {eyes[0][0] - 25},{ey - 6} L {cx - hw - 2},{ey - 12}", O, 4)
            out += line(f"M {eyes[1][0] + 25},{ey - 6} L {cx + hw + 2},{ey - 12}", O, 4)
        else:
            out += line(f"M {eyes[0][0] + 25},{ey - 4} L {eyes[1][0] - 20},{ey - 4}", O, 4.5)
            out += line(f"M {eyes[0][0] - 25},{ey - 6} L {cx - hw * 0.5},{ey - 10}", O, 4)
    return out, (220 if not side else 226, 266)


# ---------------------------------------------------------------- the body

def torso(c, view):
    side = view == "side"
    w = 214 if not side else 190
    h = 262
    cx = w / 2 if not side else w * 0.56
    neck_w = c.get("neck_w", 46)
    out = ""
    # the neck in front of the collar's inside, cut flat at the top
    out += f'<rect x="{cx - neck_w/2}" y="2" width="{neck_w}" height="66" fill="{c["skin"]}" stroke="{O}" stroke-width="{SW}"/>'
    out += f'<rect x="{cx - neck_w/2 + 2.5}" y="0" width="{neck_w - 5}" height="8" fill="{c["skin"]}"/>'
    sh_y = 40
    l, r = 8, w - 8
    lift = c.get("sh_y", sh_y) - sh_y                       # a child's short neck: the body (not the neck) moves up
    if lift:
        out += f'<g transform="translate(0,{lift})">'
    body = (f"M {l},{sh_y + 52} C {l},{sh_y + 14} {l + 26},{sh_y} {cx - 30},{sh_y - 4} L {cx + 30},{sh_y - 4} "
            f"C {r - 26},{sh_y} {r},{sh_y + 14} {r},{sh_y + 52} L {r - 10},{h - 4} L {l + 10},{h - 4} Z")
    out += path(body, c["coat"])
    # the shirt in the V and the tie
    out += path(f"M {cx - 30},{sh_y - 4} L {cx},{sh_y + 78} L {cx + 30},{sh_y - 4} Z", c["shirt"], O, 4)
    out += path(f"M {cx - 24},{sh_y - 6} L {cx - 6},{sh_y + 14} L {cx},{sh_y - 2} L {cx + 6},{sh_y + 14} L {cx + 24},{sh_y - 6} Z", c["shirt"], O, 4)
    if c["tie"]:
        out += path(f"M {cx - 7},{sh_y + 6} L {cx + 7},{sh_y + 6} L {cx + 9},{sh_y + 62} L {cx},{sh_y + 74} L {cx - 9},{sh_y + 62} Z", c["tie"], O, 3.5)
    # lapels and the coat's edges
    out += path(f"M {cx - 30},{sh_y - 4} L {cx - 44},{sh_y + 30} L {cx - 30},{sh_y + 40} L {cx - 4},{sh_y + 96} L {cx - 6},{h - 4}", "none", O, 4)
    out += path(f"M {cx + 30},{sh_y - 4} L {cx + 44},{sh_y + 30} L {cx + 30},{sh_y + 40} L {cx + 4},{sh_y + 96} L {cx + 6},{h - 4}", "none", O, 4)
    out += line(f"M {l + 30},{h - 70} L {l + 70},{h - 70}", c["coat_shade"], 4) + line(f"M {r - 70},{h - 70} L {r - 30},{h - 70}", c["coat_shade"], 4)
    out += f'<rect x="{cx - 70}" y="{h - 76}" width="40" height="30" rx="4" fill="none" stroke="{O}" stroke-width="3.5"/>'
    if lift:
        out += "</g>"
    return out, (w, h)


def hips(c):
    w, h = 176, 96
    d = f"M 6,4 L {w - 6},4 L {w - 2},{h - 4} L {w/2 + 10},{h - 4} L {w/2},{h - 30} L {w/2 - 10},{h - 4} L 2,{h - 4} Z"
    out = path(d, c["trousers"])
    out += f'<rect x="6" y="4" width="{w - 12}" height="18" fill="{c["trousers_dark"]}" stroke="{O}" stroke-width="4"/>'
    out += f'<circle cx="{w/2}" cy="13" r="4" fill="#c9c2b5" stroke="{O}" stroke-width="2"/>'
    return out, (w, h)


def limb(c, part):
    if part == "upper-arm":
        w, h = 54, 140
        return capsule(0, 0, w, h, c["coat"]) + line(f"M {w*0.3},{30} L {w*0.3},{h - 30}", c["coat_shade"], 5), (w, h)
    if part == "forearm":
        w, h = 50, 136
        out = capsule(0, 0, w, h, c["coat"])
        out += f'<rect x="3" y="{h - 34}" width="{w - 6}" height="12" fill="{c["coat_shade"]}" stroke="{O}" stroke-width="3"/>'
        return out, (w, h)
    if part == "thigh":
        w, h = 72, 168
        return capsule(0, 0, w, h, c["trousers"]) + line(f"M {w*0.35},{34} L {w*0.4},{h - 34}", c["trousers_dark"], 4), (w, h)
    if part == "shin-front":
        w, h = 92, 200
        out = capsule(14, 0, 64, 170, c["trousers"])
        shoe = f"M 6,{h - 6} C 2,{h - 40} 22,{h - 52} 46,{h - 52} C 70,{h - 52} 90,{h - 40} 86,{h - 6} Z"
        out += path(shoe, c["shoe"]) + f'<rect x="6" y="{h - 14}" width="80" height="10" rx="4" fill="{c["sole"]}"/>'
        return out, (w, h)
    w, h = 118, 200                                     # shin-side, the toe to the right
    out = capsule(14, 0, 64, 170, c["trousers"])
    shoe = f"M 10,{h - 6} C 6,{h - 44} 30,{h - 54} 56,{h - 50} C 86,{h - 46} 112,{h - 34} 114,{h - 6} Z"
    out += path(shoe, c["shoe"]) + f'<rect x="10" y="{h - 14}" width="104" height="10" rx="4" fill="{c["sole"]}"/>'
    return out, (w, h)


def hand(c, state):
    """A hand drawn at about head size, as ChatGPT does: the wrist at the top (round), the fingers down."""
    gl = c["gloves"]
    fill = c["glove"] if gl else c["skin"]
    dark = c["glove_dark"] if gl else c["skin_dark"]
    out = ""
    w = 176 if state == "open" else 150
    cx = w / 2
    palm_y0, palm_y1 = 40, 118
    pw = 112
    fingers = ""
    if state == "relaxed":
        for i, (dx, ln) in enumerate(((-39, 62), (-13, 74), (13, 72), (39, 60))):
            fingers += capsule(cx + dx - 13, palm_y1 - 30, 26, ln + 30, fill)
        thumb = capsule(cx - pw / 2 - 14, palm_y0 + 10, 24, 70, fill)
        h = palm_y1 + 80
    elif state == "point":
        fingers += capsule(cx - 40, palm_y1 - 26, 26, 40, fill)
        fingers += capsule(cx - 14, palm_y1 - 30, 28, 120, fill)          # the index finger, pointing down
        fingers += capsule(cx + 12, palm_y1 - 26, 26, 38, fill) + capsule(cx + 34, palm_y1 - 28, 24, 34, fill)
        thumb = capsule(cx - pw / 2 - 12, palm_y0 + 14, 24, 64, fill)
        h = palm_y1 + 96
    elif state == "open":
        for ang, ln in ((-38, 70), (-14, 82), (6, 84), (26, 74), (48, 58)):
            a = math.radians(ang)
            x, y = cx + 60 * math.sin(a), palm_y1 - 10
            fingers += f'<g transform="translate({x:.1f},{y:.1f}) rotate({-ang})">{capsule(-13, -20, 26, ln + 20, fill)}</g>'
        thumb = ""
        h = palm_y1 + 92
    else:                                                # fist
        for i in range(4):
            fingers += capsule(cx - 54 + i * 27, palm_y1 - 34, 28, 50, fill)
        thumb = capsule(cx - pw / 2 - 10, palm_y0 + 18, 24, 56, fill)
        h = palm_y1 + 22
    out += thumb
    out += path(f"M {cx - pw/2},{palm_y0 + 12} Q {cx - pw/2},{palm_y0} {cx - pw/2 + 14},{palm_y0} L {cx + pw/2 - 14},{palm_y0} "
                f"Q {cx + pw/2},{palm_y0} {cx + pw/2},{palm_y0 + 12} L {cx + pw/2 - 4},{palm_y1} Q {cx},{palm_y1 + 14} {cx - pw/2 + 4},{palm_y1} Z", fill)
    out += fingers
    if gl:     # the glove's flared cuff, wider than the wrist
        out += path(f"M {cx - 46},4 L {cx + 46},4 L {cx + 40},{palm_y0 + 14} L {cx - 40},{palm_y0 + 14} Z", c["glove_dark"])
    else:      # the round wrist
        out += f'<rect x="{cx - 30}" y="2" width="60" height="{palm_y0 + 14}" rx="28" fill="{fill}" stroke="{O}" stroke-width="{SW}"/>'
        out += f'<rect x="{cx - 27}" y="{palm_y0 - 2}" width="54" height="18" fill="{fill}"/>'
    out += line(f"M {cx - 20},{palm_y0 + 40} Q {cx},{palm_y0 + 50} {cx + 18},{palm_y0 + 38}", dark, 3)
    return out, (w, h)


def sheet(c, scale=1.0):
    eyes = [eye_svg(c, s, 2.4) for s in ("open", "half", "closed", "wide", "happy", "sad", "angry")]
    brows = [brow_svg(c, s, 2.4) for s in ("neutral", "raised", "angry", "worried", "happy", "surprised")]
    mouths = [mouth_svg(c, s, 2.2) for s in ("a", "b", "c", "d", "e", "f", "g", "h", "x")]
    exprs = [mouth_svg(c, s, 2.2) for s in ("smile", "grin", "frown", "shout", "sad")]
    centred = lambda items, w, h: [(f'<g transform="translate({w/2},{h/2})">{s}</g>', (w, h)) for s in items]   # noqa: E731
    rows = [
        [head(c, "front"), head(c, "side"), torso(c, "front"), torso(c, "side"), hips(c)],
        [head(c, "front", True), head(c, "side", True)],
        [limb(c, p) for p in ("upper-arm", "forearm", "thigh", "shin-front", "shin-side")],
        [hand(c, s) for s in ("relaxed", "point", "open", "fist")],
        centred(eyes, 100, 80),
        centred(brows, 110, 90),
        centred(mouths, 96, 76),
        centred(exprs, 130, 90),
    ]
    out, y = [], 20
    for row in rows:
        ws = [s[1][0] * scale for s in row]
        hs = [s[1][1] * scale for s in row]
        gap = (W - sum(ws)) / (len(row) + 1)
        if gap < 30:
            raise SystemExit(f"a row is too wide (gap {gap:.0f} px)")
        x, rh = gap, max(hs)
        for (body, _), sw, sh in zip(row, ws, hs):
            out.append(f'<g transform="translate({x:.1f},{y + (rh - sh) / 2:.1f}) scale({scale})">{body}</g>')
            x += sw + gap
        y += rh + 40
    if y > H:
        raise SystemExit(f"the sheet is {y:.0f} px tall; lower the scale")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
            f'<rect width="{W}" height="{H}" fill="#fff"/>{"".join(out)}</svg>')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("who", choices=sorted(CHARS))
    ap.add_argument("--svg", required=True)
    ap.add_argument("--png")
    ap.add_argument("--scale", type=float, default=0.8)
    a = ap.parse_args()
    with open(a.svg, "w") as fh:
        fh.write(sheet(CHARS[a.who], a.scale))
    if a.png:
        chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}",
                            f"--window-size={W},{H}", "--default-background-color=ffffffff",
                            f"--screenshot={os.path.abspath(a.png)}", "file://" + os.path.abspath(a.svg)],
                           check=True, capture_output=True)


if __name__ == "__main__":
    main()
