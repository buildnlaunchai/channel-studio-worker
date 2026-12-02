#!/usr/bin/env python3
"""A channel's family style (outline weight, ink, palette), used to draw Repertory characters in the channel's own
style (tools/repertory.py). Taken from the old shared Extras, which are gone (only Caparison rigs and Claude's own
designs draw people now)."""
import colorsys
import hashlib
import json

NEUTRAL = {"line": 5, "ink": "#2A2420"}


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
    """The drawing style: the channel family's outline and ink and its palette (None = neutral)."""
    if not family:
        return {"line": NEUTRAL["line"], "ink": NEUTRAL["ink"], "palette": None}
    return {"line": float(family.get("line") or NEUTRAL["line"]), "ink": family.get("ink") or NEUTRAL["ink"], "palette": family.get("palette")}


def style_hash(style):
    raw = json.dumps({"v": 1, "line": round(style["line"], 2), "ink": style["ink"].upper(), "pal": [c.upper() for c in style["palette"] or []]},
                     sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:10]
