#!/usr/bin/env python3
"""The shared Extras (hub batch 5, phase 6b): generic background people any channel can use for crowds and passers-by.

    python3 tools/extras.py designs --out DIR [--family family.json]       # the Freestyle designs (one JSON each)
    python3 tools/extras.py build --out DIR [--family family.json] [--id <library id>]
                                                                            # one rig library with every Extra
    python3 tools/extras.py library                                         # rebuild kits/libraries/background-people (neutral style)
    python3 tools/extras.py channel <characters.json> --out work/extras     # the Extras in this channel's style (cached)
    python3 tools/extras.py crowd --count 5 [--seed 3] [--library <id>]     # which Extras a crowd uses (distinct)

Ten people of different ages, builds and colors (a kid, a teen, adults slim and heavy, older people, a courier in a
cap, …), drawn in code as Freestyle designs (tools/freestyle.py) — flat shapes on the usual parts, rigged by
tools/autorig.py like any character (walk, run, gestures, blinks, holds), with simple faces (dot eyes, a short mouth:
nobody recognisable). They are never a cast member and never speak: they fill a street, a queue or an office.

Drawn in EACH channel's own style: `channel` (or `build --family`) takes the family style of the channel's approved
characters (tools/freestyle.py family: the outline weight, the ink and the palette) and draws every Extra with that
outline and ink, its clothes in the channel's own colors (the nearest of its palette), skin and hair kept natural. The
result is a built library (`built-extras-<style hash>`, registered like a built character); kits/libraries/background-people is
the same people in the neutral style (the Hub's library list, previews and tests).

A plan uses them with a scene's `crowd` ({"mode": "extras" | "silhouettes", "count": 1-12}); a channel's default is
its Crowds setting (Studio › Guide; get_episode → channel.crowds). In Remotion: cast.ts `extrasActor(extras, i, …)`.
"""
import argparse
import colorsys
import hashlib
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import freestyle  # noqa: E402

LIB_ID = "background-people"   # its folder in kits/libraries (code finds it by the library's `extras` flag)
LIB_DIR = os.path.join(os.path.dirname(HERE), "kits", "libraries", LIB_ID)
NEUTRAL = {"line": 5, "ink": "#2A2420"}

# Each Extra: who (never a named person), age band, build, height (1 = an adult), skin, hair (style, color), clothes.
PEOPLE = [
    {"key": "x01-commuter", "label": "Commuter", "age": "adult", "build": "slim", "height": 1.0, "skin": "#E8B892", "hair": ("short", "#3A2C24"), "top": "#5B7FA6", "bottom": "#2F3440", "shoes": "#2A2420", "jacket": True},
    {"key": "x02-shopper", "label": "Shopper", "age": "adult", "build": "average", "height": 0.96, "skin": "#B9714A", "hair": ("bun", "#1F1612"), "top": "#C0574A", "bottom": "#3A3A46", "shoes": "#4A3226"},
    {"key": "x03-retiree", "label": "Retiree", "age": "older", "build": "heavy", "height": 0.94, "skin": "#F0C8A8", "hair": ("bald", "#C9C3BA"), "top": "#7A8A5A", "bottom": "#4E4A44", "shoes": "#3B2A20", "jacket": True},
    {"key": "x04-student", "label": "Student", "age": "teen", "build": "slim", "height": 0.9, "skin": "#8D5A3B", "hair": ("long", "#2A1A12"), "top": "#E2A93B", "bottom": "#3F5878", "shoes": "#F2F2EE"},
    {"key": "x05-courier", "label": "Courier", "age": "adult", "build": "average", "height": 1.02, "skin": "#C68A63", "hair": ("cap", "#2F7C7A"), "top": "#2F7C7A", "bottom": "#2E2E34", "shoes": "#2A2420"},
    {"key": "x06-office", "label": "Office worker", "age": "adult", "build": "heavy", "height": 1.0, "skin": "#6B4430", "hair": ("short", "#151010"), "top": "#E9E4DA", "bottom": "#33363F", "shoes": "#1F1A16", "jacket": True},
    {"key": "x07-grandma", "label": "Older woman", "age": "older", "build": "average", "height": 0.9, "skin": "#E6B794", "hair": ("bun", "#D8D2CA"), "top": "#8C5A7A", "bottom": "#5A4A5E", "shoes": "#3B2A20"},
    {"key": "x08-kid", "label": "Kid", "age": "kid", "build": "average", "height": 0.68, "skin": "#D49A6E", "hair": ("short", "#4A2E1C"), "top": "#E06A4A", "bottom": "#3E5C8A", "shoes": "#E8E2D6"},
    {"key": "x09-runner", "label": "Jogger", "age": "adult", "build": "slim", "height": 1.03, "skin": "#A86A45", "hair": ("long", "#1A1210"), "top": "#5FA37A", "bottom": "#26262C", "shoes": "#D8D2C6"},
    {"key": "x10-worker", "label": "Worker", "age": "adult", "build": "heavy", "height": 1.05, "skin": "#DDA77E", "hair": ("cap", "#C9A54A"), "top": "#C9A54A", "bottom": "#3B4A5C", "shoes": "#3B2A20", "jacket": True},
]
BUILD_W = {"slim": 0.86, "average": 1.0, "heavy": 1.2}


def _shade(hex_, k):
    r, g, b = (int(hex_[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(v * k)))) for v in (r, g, b))


def _nearest(hex_, palette):
    """The palette color nearest in hue and lightness (skin-like and near-black/white colors are not clothes)."""
    def hls(h):
        return colorsys.rgb_to_hls(*(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    th, tl, ts = hls(hex_)
    best, bd = hex_, 9.0
    for c in palette or []:
        h, l, s = hls(c)
        if l < 0.12 or l > 0.93:
            continue
        dh = min(abs(h - th), 1 - abs(h - th))
        d = 2.0 * dh + abs(l - tl) + 0.5 * abs(s - ts)
        if d < bd:
            best, bd = c, d
    return best


def style_of(family):
    """The drawing style for the Extras: the channel family's outline and ink and its palette (None = neutral)."""
    if not family:
        return {"line": NEUTRAL["line"], "ink": NEUTRAL["ink"], "palette": None}
    return {"line": float(family.get("line") or NEUTRAL["line"]), "ink": family.get("ink") or NEUTRAL["ink"], "palette": family.get("palette")}


def style_hash(style):
    raw = json.dumps({"v": 1, "line": round(style["line"], 2), "ink": style["ink"].upper(), "pal": [c.upper() for c in style["palette"] or []]},
                     sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:10]


def _p(d, fill, ink, lw, extra=""):
    return f'<path d="{d}" fill="{fill}" stroke="{ink}" stroke-width="{lw}" stroke-linejoin="round" stroke-linecap="round"{extra}/>'


def _capsule(w, h, fill, ink, lw, top_r=None, bot_r=None):
    """A limb hanging down: round at both ends (w wide, h tall)."""
    r = w / 2 - lw
    return (f'<rect x="{lw:.1f}" y="{lw:.1f}" width="{w - 2 * lw:.1f}" height="{h - 2 * lw:.1f}" rx="{r:.1f}" ry="{r:.1f}" '
            f'fill="{fill}" stroke="{ink}" stroke-width="{lw}"/>')


def design(person, style=None):
    """One Extra as a Freestyle design (caparison.freestyle/1) in a style (None = neutral)."""
    st = style or style_of(None)
    ink, lw = st["ink"], round(max(2.0, float(st["line"])), 1)
    pal = st["palette"]
    top = _nearest(person["top"], pal) if pal else person["top"]
    bottom = _nearest(person["bottom"], pal) if pal else person["bottom"]
    skin, (hair_style, hair) = person["skin"], person["hair"]
    shoes = person["shoes"]
    bw = BUILD_W[person["build"]]
    kid = person["age"] == "kid"
    ht = person["height"]
    hs = 0.9 if kid else (0.95 if person["age"] == "teen" else 1.0)      # head size
    limb = 0.62 + 0.38 * ht if not kid else 0.62                          # limb lengths
    parts = {}

    # ---- head (front / three-quarter): a neck at the bottom, ears, the face, the hair
    HW, HH = 240, 300
    cx, cy, rx, ry = 120, 150, 92 * hs, 104 * hs
    neck = _p(f"M{cx - 30:.1f} {cy + ry * 0.6:.1f} L{cx - 32:.1f} 292 L{cx + 32:.1f} 292 L{cx + 30:.1f} {cy + ry * 0.6:.1f} Z", skin, ink, lw)
    ears = "".join(f'<ellipse cx="{cx + s * rx * 0.98:.1f}" cy="{cy + 6:.1f}" rx="{13 * hs:.1f}" ry="{20 * hs:.1f}" fill="{skin}" stroke="{ink}" stroke-width="{lw}"/>'
                   for s in (-1, 1))
    face = f'<ellipse cx="{cx}" cy="{cy}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{skin}" stroke="{ink}" stroke-width="{lw}"/>'

    def hair_front():
        if hair_style == "bald":
            return (_p(f"M{cx - rx:.1f} {cy + 4:.1f} Q{cx - rx - 6:.1f} {cy - 40:.1f} {cx - rx * 0.7:.1f} {cy - 46:.1f} L{cx - rx * 0.62:.1f} {cy + 2:.1f} Z", hair, ink, lw * 0.8)
                    + _p(f"M{cx + rx:.1f} {cy + 4:.1f} Q{cx + rx + 6:.1f} {cy - 40:.1f} {cx + rx * 0.7:.1f} {cy - 46:.1f} L{cx + rx * 0.62:.1f} {cy + 2:.1f} Z", hair, ink, lw * 0.8))
        cap = _p(f"M{cx - rx - 4:.1f} {cy - 4:.1f} C{cx - rx:.1f} {cy - ry - 30:.1f} {cx + rx:.1f} {cy - ry - 30:.1f} {cx + rx + 4:.1f} {cy - 4:.1f} "
                 f"C{cx + rx * 0.7:.1f} {cy - ry * 0.55:.1f} {cx - rx * 0.7:.1f} {cy - ry * 0.55:.1f} {cx - rx - 4:.1f} {cy - 4:.1f} Z", hair, ink, lw)
        if hair_style == "bun":
            return f'<circle cx="{cx}" cy="{cy - ry - 18:.1f}" r="{30 * hs:.1f}" fill="{hair}" stroke="{ink}" stroke-width="{lw}"/>' + cap
        if hair_style == "cap":     # a baseball cap in its color, the brim to the front
            return (_p(f"M{cx - rx - 2:.1f} {cy - 18:.1f} C{cx - rx:.1f} {cy - ry - 34:.1f} {cx + rx:.1f} {cy - ry - 34:.1f} {cx + rx + 2:.1f} {cy - 18:.1f} Z", hair, ink, lw)
                    + _p(f"M{cx - rx * 0.9:.1f} {cy - 18:.1f} Q{cx:.1f} {cy - 4:.1f} {cx + rx * 1.25:.1f} {cy - 14:.1f} L{cx + rx * 1.2:.1f} {cy - 24:.1f} Q{cx:.1f} {cy - 30:.1f} {cx - rx * 0.9:.1f} {cy - 26:.1f} Z", _shade(hair, 0.8), ink, lw))
        return cap

    back = ""
    if hair_style == "long":
        back = _p(f"M{cx - rx - 10:.1f} {cy - 10:.1f} L{cx - rx - 14:.1f} {cy + ry * 0.95:.1f} L{cx + rx + 14:.1f} {cy + ry * 0.95:.1f} L{cx + rx + 10:.1f} {cy - 10:.1f} Z", hair, ink, lw)
    nose_f = _p(f"M{cx + 2:.1f} {cy + 6:.1f} Q{cx + 9:.1f} {cy + 22:.1f} {cx:.1f} {cy + 26:.1f}", "none", ink, lw * 0.6)
    parts["head-front"] = {"size": [HW, HH], "svg": back + neck + ears + face + nose_f + hair_front(),
                           "joints": {"neck": [cx, 284.0], "chin": [cx, round(cy + ry * 0.96, 1)]}}
    # three-quarter facing right: the face to the right, one ear at the back, a nose bump
    sx = cx - 6
    ear_s = f'<ellipse cx="{sx - rx * 0.45:.1f}" cy="{cy + 8:.1f}" rx="{13 * hs:.1f}" ry="{20 * hs:.1f}" fill="{skin}" stroke="{ink}" stroke-width="{lw}"/>'
    face_s = (f'<ellipse cx="{sx}" cy="{cy}" rx="{rx * 0.96:.1f}" ry="{ry:.1f}" fill="{skin}" stroke="{ink}" stroke-width="{lw}"/>'
              + _p(f"M{sx + rx * 0.9:.1f} {cy - 8:.1f} Q{sx + rx * 1.12:.1f} {cy + 14:.1f} {sx + rx * 0.9:.1f} {cy + 22:.1f}", skin, ink, lw * 0.8))
    neck_s = _p(f"M{sx - 34:.1f} {cy + ry * 0.6:.1f} L{sx - 36:.1f} 292 L{sx + 26:.1f} 292 L{sx + 24:.1f} {cy + ry * 0.6:.1f} Z", skin, ink, lw)
    hair_s = hair_front().replace(f"{cx}", f"{sx}") if hair_style in ("bun",) else ""
    if hair_style not in ("bun",):
        if hair_style == "bald":     # a thin crescent of hair round the back, above the ear
            hair_s = _p(f"M{sx - rx * 0.93:.1f} {cy + 12:.1f} Q{sx - rx * 1.02:.1f} {cy - 28:.1f} {sx - rx * 0.72:.1f} {cy - 46:.1f} "
                        f"Q{sx - rx * 0.8:.1f} {cy - 16:.1f} {sx - rx * 0.66:.1f} {cy + 14:.1f} Z", hair, ink, lw * 0.8)
        else:
            hair_s = _p(f"M{sx - rx - 4:.1f} {cy + 10:.1f} C{sx - rx:.1f} {cy - ry - 30:.1f} {sx + rx:.1f} {cy - ry - 24:.1f} {sx + rx + 2:.1f} {cy - 14:.1f} "
                        f"C{sx + rx * 0.5:.1f} {cy - ry * 0.5:.1f} {sx - rx * 0.4:.1f} {cy - ry * 0.4:.1f} {sx - rx * 0.55:.1f} {cy + 10:.1f} Z", hair, ink, lw)
            if hair_style == "cap":
                hair_s += _p(f"M{sx + rx * 0.2:.1f} {cy - 22:.1f} Q{sx + rx * 1.0:.1f} {cy - 12:.1f} {sx + rx * 1.45:.1f} {cy - 16:.1f} L{sx + rx * 1.38:.1f} {cy - 28:.1f} Q{sx + rx * 0.8:.1f} {cy - 32:.1f} {sx + rx * 0.2:.1f} {cy - 30:.1f} Z", _shade(hair, 0.8), ink, lw)
    back_s = back.replace(f"{cx - rx - 10:.1f}", f"{sx - rx - 12:.1f}") if back else ""
    parts["head-side"] = {"size": [HW, HH], "svg": back_s + neck_s + ear_s + face_s + hair_s,
                          "joints": {"neck": [round(sx - 5, 1), 284.0], "chin": [round(sx + 6, 1), round(cy + ry * 0.96, 1)]}}

    # ---- torso and hips
    TW, TH = round(300 * bw * (0.8 if kid else 1)), round(320 * (0.72 if kid else 1) * (0.95 + 0.05 * ht))
    sh = TW * 0.15
    torso_d = (f"M{TW / 2 - 40:.1f} 22 Q{TW / 2:.1f} 34 {TW / 2 + 40:.1f} 22 C{TW - sh * 0.4:.1f} 22 {TW - lw:.1f} 40 {TW - lw:.1f} 96 "
               f"L{TW - sh * 0.55:.1f} {TH - lw:.1f} L{sh * 0.55:.1f} {TH - lw:.1f} L{lw:.1f} 96 C{lw:.1f} 40 {sh * 0.4:.1f} 22 {TW / 2 - 40:.1f} 22 Z")
    collar = _p(f"M{TW / 2 - 38:.1f} 24 L{TW / 2:.1f} 70 L{TW / 2 + 38:.1f} 24", "none", ink, lw * 0.8)
    jacket = (_p(f"M{TW / 2:.1f} 70 L{TW / 2:.1f} {TH - lw:.1f}", "none", ink, lw * 0.7) if person.get("jacket") else "")
    parts["torso-front"] = {"size": [TW, TH], "svg": _p(torso_d, top, ink, lw) + collar + jacket,
                            "joints": {"neck": [TW / 2, 26.0], "shoulder_r": [round(sh * 1.05, 1), 64.0], "shoulder_l": [round(TW - sh * 1.05, 1), 64.0], "waist": [TW / 2, float(TH - 22)]}}
    SW = round(TW * 0.82)
    sd = (f"M{SW / 2 - 30:.1f} 22 Q{SW / 2 + 6:.1f} 34 {SW / 2 + 36:.1f} 22 C{SW - lw:.1f} 30 {SW - lw:.1f} 60 {SW - lw:.1f} 110 "
          f"L{SW - sh * 0.4:.1f} {TH - lw:.1f} L{sh * 0.4:.1f} {TH - lw:.1f} L{lw:.1f} 110 C{lw:.1f} 50 {sh * 0.3:.1f} 22 {SW / 2 - 30:.1f} 22 Z")
    parts["torso-side"] = {"size": [SW, TH], "svg": _p(sd, top, ink, lw) + _p(f"M{SW / 2 - 26:.1f} 24 L{SW / 2 + 12:.1f} 66 L{SW / 2 + 34:.1f} 24", "none", ink, lw * 0.8),
                           "joints": {"neck": [round(SW / 2 + 4, 1), 26.0], "shoulder_r": [round(sh * 0.9, 1), 64.0], "shoulder_l": [round(SW - sh * 1.1, 1), 64.0], "waist": [round(SW / 2, 1), float(TH - 22)]}}
    PW, PH = round(TW * 0.86), 130
    parts["hips"] = {"size": [PW, PH], "svg": _p(f"M{lw:.1f} {lw:.1f} L{PW - lw:.1f} {lw:.1f} L{PW - lw * 2:.1f} {PH - 10:.1f} L{PW / 2 + 6:.1f} {PH - 10:.1f} L{PW / 2:.1f} {PH - 30:.1f} L{PW / 2 - 6:.1f} {PH - 10:.1f} L{lw * 2:.1f} {PH - 10:.1f} Z", bottom, ink, lw),
                     "joints": {"waist": [PW / 2, 22.0], "hip_r": [round(PW * 0.27, 1), 84.0], "hip_l": [round(PW * 0.73, 1), 84.0]}}

    # ---- limbs (each hangs straight down, round at both ends)
    aw, al = round(64 * (0.85 + 0.15 * bw) * (0.8 if kid else 1)), round(190 * limb)
    parts["upper-arm"] = {"size": [aw, al], "svg": _capsule(aw, al, top, ink, lw), "joints": {"top": [aw / 2, aw / 2], "bottom": [aw / 2, al - aw / 2]}}
    fw, fl = round(aw * 0.9), round(180 * limb)
    cuff = f'<rect x="{lw:.1f}" y="{fl * 0.62:.1f}" width="{fw - 2 * lw:.1f}" height="{fl * 0.1:.1f}" fill="{_shade(top, 0.8)}" stroke="{ink}" stroke-width="{lw * 0.7}"/>'
    parts["forearm"] = {"size": [fw, fl], "svg": _capsule(fw, fl, top, ink, lw) + cuff, "joints": {"top": [fw / 2, fw / 2], "bottom": [fw / 2, fl - fw / 2]}}
    tw_, tl = round(80 * (0.85 + 0.15 * bw) * (0.8 if kid else 1)), round(220 * limb)
    parts["thigh"] = {"size": [tw_, tl], "svg": _capsule(tw_, tl, bottom, ink, lw), "joints": {"top": [tw_ / 2, tw_ / 2], "bottom": [tw_ / 2, tl - tw_ / 2]}}
    sw_, sl = round(tw_ * 0.9), round(250 * limb)
    shoe_h = 34
    for p, toe in (("shin-front", 0.45), ("shin-side", 0.95)):
        W = round(sw_ + toe * 100)
        x0 = 10 if p == "shin-side" else (W - sw_) / 2
        leg = (f'<rect x="{x0 + lw:.1f}" y="{lw:.1f}" width="{sw_ - 2 * lw:.1f}" height="{sl - shoe_h:.1f}" rx="{sw_ / 2 - lw:.1f}" '
               f'fill="{bottom}" stroke="{ink}" stroke-width="{lw}"/>')
        if p == "shin-side":
            shoe = _p(f"M{x0:.1f} {sl - shoe_h - 6:.1f} L{x0 + sw_:.1f} {sl - shoe_h - 6:.1f} Q{W - 6:.1f} {sl - shoe_h:.1f} {W - 4:.1f} {sl - 8:.1f} L{x0 + 2:.1f} {sl - 8:.1f} Z", shoes, ink, lw)
            heel, toe_pt = [x0 + 4, sl - 8], [W - 6, sl - 8]
        else:
            shoe = f'<ellipse cx="{W / 2:.1f}" cy="{sl - shoe_h / 2 - 6:.1f}" rx="{W / 2 - lw:.1f}" ry="{shoe_h / 2:.1f}" fill="{shoes}" stroke="{ink}" stroke-width="{lw}"/>'
            heel, toe_pt = [lw + 4, sl - 8], [W - lw - 4, sl - 8]
        parts[p] = {"size": [W, sl], "svg": leg + shoe,
                    "joints": {"top": [round(x0 + sw_ / 2, 1), round(sw_ / 2, 1)], "heel": [round(heel[0], 1), round(heel[1], 1)], "toe": [round(toe_pt[0], 1), round(toe_pt[1], 1)]}}

    # ---- hands (the wrist at the top)
    hw = round(aw * 1.1)
    def hand(kind):
        H = round(hw * (1.35 if kind == "point" else 1.15))
        palm = f'<ellipse cx="{hw / 2:.1f}" cy="{hw * 0.55:.1f}" rx="{hw * 0.42:.1f}" ry="{hw * 0.44:.1f}" fill="{skin}" stroke="{ink}" stroke-width="{lw}"/>'
        extra = ""
        if kind == "point":
            extra = f'<rect x="{hw / 2 - hw * 0.1:.1f}" y="{hw * 0.7:.1f}" width="{hw * 0.2:.1f}" height="{H - hw * 0.7 - lw:.1f}" rx="{hw * 0.1:.1f}" fill="{skin}" stroke="{ink}" stroke-width="{lw}"/>'
        if kind == "open":
            extra = "".join(_p(f"M{hw / 2 + dx:.1f} {hw * 0.75:.1f} L{hw / 2 + dx * 1.3:.1f} {H - lw:.1f}", "none", ink, lw) for dx in (-hw * 0.22, -hw * 0.07, hw * 0.07, hw * 0.22))
        if kind == "fist":
            extra = _p(f"M{hw * 0.22:.1f} {hw * 0.6:.1f} Q{hw / 2:.1f} {hw * 0.72:.1f} {hw * 0.78:.1f} {hw * 0.6:.1f}", "none", ink, lw * 0.7)
        return {"size": [hw, H], "svg": palm + extra, "joints": {"wrist": [hw / 2, round(hw * 0.14, 1)]}}
    for k in ("relaxed", "point", "open", "fist"):
        parts[f"hand-{k}"] = hand(k)

    # ---- the face: generic and simple (nobody recognisable): dot eyes, short brows, a small mouth
    E = 36
    parts["eye-open"] = {"size": [E, E], "svg": f'<circle cx="{E / 2}" cy="{E / 2}" r="7" fill="{ink}"/>'}
    parts["eye-wide"] = {"size": [E, E], "svg": f'<circle cx="{E / 2}" cy="{E / 2}" r="10" fill="#FBF8F2" stroke="{ink}" stroke-width="{lw * 0.6}"/><circle cx="{E / 2}" cy="{E / 2}" r="5.5" fill="{ink}"/>'}
    parts["eye-half"] = {"size": [E, E], "svg": f'<path d="M{E / 2 - 8} {E / 2} A8 8 0 0 0 {E / 2 + 8} {E / 2} Z" fill="{ink}"/>' + _p(f"M{E / 2 - 10} {E / 2} L{E / 2 + 10} {E / 2}", "none", ink, lw * 0.6)}
    parts["eye-closed"] = {"size": [E, E], "svg": _p(f"M{E / 2 - 9} {E / 2 - 1} Q{E / 2} {E / 2 + 6} {E / 2 + 9} {E / 2 - 1}", "none", ink, lw * 0.7)}
    B = 44
    brow = lambda y0, y1, curve: _p(f"M{6} {y0} Q{B / 2} {curve} {B - 6} {y1}", "none", hair if hair_style != "bald" else ink, lw * 0.9)  # noqa: E731
    parts["brow-neutral"] = {"size": [B, 24], "svg": brow(13, 13, 9)}
    parts["brow-raised"] = {"size": [B, 24], "svg": brow(14, 14, 4)}
    parts["brow-angry"] = {"size": [B, 24], "svg": brow(8, 17, 11)}          # down toward the nose (the right end)
    parts["brow-worried"] = {"size": [B, 24], "svg": brow(16, 8, 11)}        # up toward the nose
    M = 46
    def mouth(svg):
        return {"size": [M, 30], "svg": svg}
    line = lambda x0, x1, cy0, ctrl: _p(f"M{x0} {cy0} Q{M / 2} {ctrl} {x1} {cy0}", "none", ink, lw * 0.7)  # noqa: E731
    dark = "#5A1E22"
    parts["mouth-a"] = mouth(line(14, 32, 15, 15))
    parts["mouth-b"] = mouth(f'<rect x="13" y="11" width="20" height="8" rx="3" fill="#FBF8F2" stroke="{ink}" stroke-width="{lw * 0.6}"/>')
    parts["mouth-c"] = mouth(f'<ellipse cx="{M / 2}" cy="15" rx="9" ry="5" fill="{dark}" stroke="{ink}" stroke-width="{lw * 0.6}"/>')
    parts["mouth-d"] = mouth(f'<ellipse cx="{M / 2}" cy="15" rx="11" ry="9" fill="{dark}" stroke="{ink}" stroke-width="{lw * 0.6}"/>')
    parts["mouth-e"] = mouth(f'<ellipse cx="{M / 2}" cy="15" rx="8" ry="9" fill="{dark}" stroke="{ink}" stroke-width="{lw * 0.6}"/>')
    parts["mouth-f"] = mouth(f'<ellipse cx="{M / 2}" cy="15" rx="5" ry="5" fill="{dark}" stroke="{ink}" stroke-width="{lw * 0.6}"/>')
    parts["mouth-g"] = mouth(f'<rect x="14" y="11" width="18" height="7" fill="#FBF8F2" stroke="{ink}" stroke-width="{lw * 0.6}"/>' + line(13, 33, 19, 21))
    parts["mouth-h"] = mouth(f'<ellipse cx="{M / 2}" cy="15" rx="9" ry="7" fill="{dark}" stroke="{ink}" stroke-width="{lw * 0.6}"/><ellipse cx="{M / 2}" cy="12" rx="5" ry="3" fill="#D97A7A"/>')
    parts["mouth-x"] = mouth(line(15, 31, 14, 18))
    ey = cy - 2 * hs
    face = {"front": {"eyes": [[cx - 34 * hs, ey], [cx + 34 * hs, ey]], "brows": [[cx - 34 * hs, ey - 30], [cx + 34 * hs, ey - 30]], "mouth": [cx, cy + 50 * hs], "scale": 1},
            "side": {"eyes": [[sx + 4, ey], [sx + 56 * hs, ey - 2]], "brows": [[sx + 4, ey - 30], [sx + 56 * hs, ey - 31]], "mouth": [sx + 40 * hs, cy + 50 * hs], "scale": 1}}
    for v in face.values():
        for k in ("eyes", "brows"):
            v[k] = [[round(x, 1), round(y, 1)] for x, y in v[k]]
        v["mouth"] = [round(v["mouth"][0], 1), round(v["mouth"][1], 1)]
    colors = sorted({c for c in (skin, hair, top, bottom, shoes, ink, _shade(top, 0.8), _shade(hair, 0.8), "#FBF8F2", dark)})
    return {"schema": freestyle.SCHEMA, "key": person["key"], "name": person["label"], "attempt": 1,
            "look": f"An extra: {person['label'].lower()} ({person['age']}, {person['build']} build), drawn simply, no recognisable face.",
            "style": {"line": lw, "ink": ink, "palette": colors[:16]}, "parts": parts, "face": face,
            "notes": "Hub batch 5 Extras: a generic background person (tools/extras.py), never a cast member."}


def designs(style=None):
    return [design(p, style) for p in PEOPLE]


def build(out_dir, style=None, lib_id=None, log=print):
    """Every Extra built (tools/character_build.py from_design) and merged into ONE rig library -> its folder."""
    import character_build as cb
    import rig_library as rl
    lib_id = lib_id or LIB_ID
    tmp = tempfile.mkdtemp(prefix="extras-")
    try:
        chars, first = {}, None
        folder = os.path.join(out_dir, lib_id)
        if os.path.isdir(folder):
            shutil.rmtree(folder)
        os.makedirs(folder)
        for d in designs(style):
            built = cb.from_design(d, tmp, None, None, None, log=lambda *_: None)
            lib = json.load(open(os.path.join(built, "library.json"), encoding="utf-8"))
            cid, c = next(iter(lib["characters"].items()))
            shutil.copytree(os.path.join(built, cid), os.path.join(folder, cid))
            chars[cid] = dict(c, label=d["name"])
            first = first or lib
        lib = dict(first)
        lib.update({"id": lib_id, "name": "Extras" if lib_id == LIB_ID else "Extras (this channel's style)",
                    "credit": "Characters: Caparison's own (generic extras)",
                    "art_style": "Generic background people (hub batch 5): flat shapes, simple faces (dot eyes), rigged at the neck, shoulders, "
                                 "elbows, wrists, hips and knees; front and three-quarter views; walk, run, gestures and holds.",
                    "source": "tools/extras.py (Freestyle designs drawn in code; never a cast member).",
                    "characters": chars, "defaults": {"character": next(iter(chars)), "view": "three-quarter"},
                    "silhouette": {"character": next(iter(chars)), "view": "three-quarter"}, "extras": True})
        with open(os.path.join(folder, "library.json"), "w", encoding="utf-8") as fh:
            json.dump(lib, fh, indent=1)
        with open(os.path.join(folder, "LICENSE.md"), "w", encoding="utf-8") as fh:
            fh.write("# Extras: license\n\nGeneric background people drawn in code for Caparison's channels (tools/extras.py). "
                     "Caparison may use them in any video, thumbnail or promotion.\n")
        manifest = rl.build_rig_library(folder, rl.load_library(folder))
        with open(os.path.join(folder, "parts.json"), "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, separators=(",", ":"))
        log(f"extras: {len(chars)} people in {folder}")
        return folder
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def thumbs(folder):
    """Every Extra's thumbnails (front, three-quarter), drawn with the preview renderer, then parts.json again."""
    import character_build as cb
    import rig_library as rl
    with open(os.path.join(folder, "parts.json"), encoding="utf-8") as fh:
        m = json.load(fh)
    tag = os.path.basename(folder)
    stills = []
    for cid in m["parts"][m["types"][0]["id"]]:
        for v in ("front", "three-quarter"):
            stills.append({"id": "CharacterThumb", "props": {"manifest": m, "parts": {"character": cid, "view": v}, "view": v, "height": 512},
                           "files": folder, "base": tag, "out": os.path.join(folder, cid, "thumbs", f"{v}.png")})
    cb.render_stills(stills)
    manifest = rl.build_rig_library(folder, rl.load_library(folder))
    with open(os.path.join(folder, "parts.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, separators=(",", ":"))
    return len(stills)


def channel(characters_json, out_dir):
    """The Extras in a channel's style (the family style of its approved characters), built once per style."""
    fam = None
    try:
        data = json.load(open(characters_json, encoding="utf-8"))
        ds = []
        for m in (data.get("characters") or data.get("cast") or []):
            st = (m.get("design") or {}).get("style") or m.get("style")
            if isinstance(st, dict) and st.get("ink"):
                ds.append({"key": m.get("key", "?"), "style": {"line": st.get("line", 5), "ink": st["ink"], "palette": st.get("palette") or []}})
        fam = freestyle.family_of(ds) if ds else None
    except (OSError, ValueError, KeyError, TypeError):
        fam = None
    style = style_of(fam)
    lib_id = f"built-extras-{style_hash(style)}"
    folder = os.path.join(out_dir, lib_id)
    if not os.path.exists(os.path.join(folder, "parts.json")):
        build(out_dir, style, lib_id, log=lambda *_: None)
    return {"library": lib_id, "folder": folder, "people": [p["key"] for p in PEOPLE], "style": style}


def crowd(count, seed=0, people=None):
    """`count` distinct Extras for a crowd, the same for the same seed (more than there are: they repeat, flipped)."""
    keys = list(people or [p["key"] for p in PEOPLE])
    order = sorted(keys, key=lambda k: hashlib.sha256(f"{seed}:{k}".encode()).hexdigest())
    return [{"key": order[i % len(order)], "flip": i >= len(order)} for i in range(max(0, int(count)))]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("designs"); d.add_argument("--out", required=True); d.add_argument("--family")
    b = sub.add_parser("build"); b.add_argument("--out", required=True); b.add_argument("--family"); b.add_argument("--id")
    sub.add_parser("library")
    c = sub.add_parser("channel"); c.add_argument("characters"); c.add_argument("--out", required=True)
    cr = sub.add_parser("crowd"); cr.add_argument("--count", type=int, required=True); cr.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    fam = None
    if getattr(a, "family", None):
        fam = json.load(open(a.family, encoding="utf-8"))
    if a.cmd == "designs":
        os.makedirs(a.out, exist_ok=True)
        for x in designs(style_of(fam)):
            with open(os.path.join(a.out, f"{x['key']}.json"), "w", encoding="utf-8") as fh:
                json.dump(x, fh, indent=1)
        print(json.dumps({"designs": [p["key"] for p in PEOPLE], "out": a.out}))
    elif a.cmd == "build":
        style = style_of(fam)
        print(json.dumps({"folder": build(a.out, style, a.id or (f"built-extras-{style_hash(style)}" if fam else LIB_ID))}))
    elif a.cmd == "library":
        folder = build(os.path.dirname(LIB_DIR), None, LIB_ID)
        print(json.dumps({"folder": folder, "thumbs": thumbs(folder)}))
    elif a.cmd == "channel":
        print(json.dumps(channel(a.characters, a.out), indent=1))
    elif a.cmd == "crowd":
        print(json.dumps(crowd(a.count, a.seed)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
