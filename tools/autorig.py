#!/usr/bin/env python3
"""Build a cut-out rig from a character's parts automatically (contract 28: Upload rig, OpenAI, Freestyle).

Every source that makes a character from parts ends here: the parts of tools/parts_sheet.py's
LAYOUT (cut from a sheet, or drawn by Claude in a Freestyle design) -> a rig.json like Mira
Hale's (caparison.rig/1): bones at the neck, shoulders, elbows, wrists, hips and knees, a front
and a three-quarter view (facing right), gestures (point, open palm, fist, wave, hand on hip), a
walk and a run (Mira's leg curves, measured again for this body so the stance foot stays planted),
idle breathing and sway, expressions, a blink and Rhubarb's nine mouth shapes (A-H, X).

Joints: a Freestyle design declares them; for cut parts they are measured from each part's shape
(`measure`): a limb hanging down has its joints at the centers of its rounded ends; a lower leg's
ground contacts are the two ends of its sole; a hand's wrist is the middle of its top edge; the
torso's shoulders are inside its top corners and its neck the middle of its top; the hips carry the
thighs inside their bottom corners. The face (where the eyes, brows and mouth sit on the blank heads)
is found on the face-reference heads by matching the eye, brow and mouth parts (normalized
cross-correlation, several sizes); when that fails the usual cartoon proportions are used. Every
joint can be moved by a person ("Fix this part": `fixes` = {part: {joint: [x, y]}}), and a part can
be replaced by a new picture; the rig is then built again with the same rules.

    python3 tools/autorig.py measure <pieces dir>           # the joints it finds (JSON)
"""
import copy
import json
import math
import os
import sys

import numpy as np
from scipy import ndimage as ndi
from scipy.signal import fftconvolve

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import parts_sheet as ps  # noqa: E402

RIG_SCHEMA = "caparison.rig/1"
EYE_STATES = ("open", "half", "closed", "wide", "happy", "sad", "angry")
BROW_STATES = ("neutral", "raised", "angry", "worried", "happy", "surprised")
HAND_STATES = ("relaxed", "point", "open", "fist")
MOUTH_STATES = ps.MOUTHS + ("smile", "grin", "frown", "shout", "sad", "tight", "tense")   # the nine lip-sync mouths, then the expression mouths
LIMBS = ("upper-arm", "forearm", "thigh")
VISEMES = {**{m.upper(): m for m in ps.MOUTHS},
           "rest": "x", "mbp": "a", "ee": "b", "eh": "c", "ah": "d", "wide": "d", "oh": "e", "oo": "f", "fv": "g"}
# Each expression moves the eyes, the brows and the mouth together, strongly enough to read at a small
# size (a brow piece also sits higher or lower: BROW_LIFT); keys are slots, or bones for one side only.
# Hub batch 5 (Maya, Debtland: "angry" drew a toothy smile, and "worried" and "tired" looked the same):
#   angry   = lowered, pinched brows + angry eyes + a TIGHT closed mouth (never a smile, a grin or teeth)
#   worried = raised inner brows + WIDE eyes + a small TENSE mouth
#   tired   = half-closed lids + flat brows + a relaxed mouth
# (rig-core's EXPRESSION_RULES hold the same for every character at draw time, rigs built before this too.)
EXPRESSIONS = {
    "neutral": {"eye": "open", "brow": "neutral", "mouth": "x"},
    "happy": {"eye": "happy", "brow": "happy", "mouth": "smile"},
    "surprised": {"eye": "wide", "brow": "surprised", "mouth": "shout"},
    "angry": {"eye": "angry", "brow": "angry", "mouth": "tight"},
    "worried": {"eye": "wide", "brow": "worried", "mouth": "tense"},
    "sad": {"eye": "sad", "brow": "worried", "mouth": "frown"},
    "tired": {"eye": "half", "brow": "neutral", "mouth": "x"},
    "suspicious": {"eye": "half", "brow_r": "angry", "brow_l": "raised", "mouth": "frown"},
}
# mouths an angry face may never show (a smile, a grin, teeth)
SMILE_MOUTHS = ("smile", "grin", "b", "d", "shout")
# a state a rig has no piece for (a Freestyle design draws only the first four eyes and brows and the nine
# mouths) falls back to the nearest one it has (a closed mouth, never a smile, for angry and worried)
FACE_FALLBACK = {"eye": {"happy": "closed", "sad": "half", "angry": "half"},
                 "brow": {"happy": "raised", "surprised": "raised"},
                 "mouth": {"smile": "b", "grin": "b", "frown": "a", "shout": "e", "sad": "a", "tight": "a", "tense": "a"}}


def expressions_for(parts):
    """EXPRESSIONS with every state this rig has a piece for (else FACE_FALLBACK)."""
    out = {}
    for eid, ex in EXPRESSIONS.items():
        e = {}
        for key, st in ex.items():
            slot = key.split("_")[0]
            if f"{slot}-{st}" not in parts:
                st = FACE_FALLBACK.get(slot, {}).get(st, st)
            e[key] = st
        out[eid] = e
    return out


# Mira Hale's walk and run (kits/libraries/caparison-rigs/mira-hale/rig.json): angles per bone over a cycle,
# body-independent; tools/rig_library.py build measures advance and drop for each new body.
WALK = {"thigh": [[0, -20], [0.15, -10], [0.3, 2], [0.45, 12], [0.55, 13], [0.65, 9], [0.78, -11], [0.9, -21]],
        "knee": [[0, 2], [0.12, 4], [0.3, 4], [0.45, 6], [0.55, 22], [0.68, 46], [0.8, 26], [0.92, 4]],
        "arm": [[0, 14], [0.25, 2], [0.5, -12], [0.75, 0]], "elbow": [[0, -8], [0.25, -12], [0.5, -26], [0.75, -14]],
        "lean": [[0, 3], [0.25, 4], [0.5, 3], [0.75, 4]], "head": [[0, -2], [0.25, -3], [0.5, -2], [0.75, -3]]}
RUN = {"thigh": [[0, -34], [0.15, -16], [0.3, 8], [0.45, 22], [0.55, 24], [0.68, 10], [0.8, -20], [0.92, -36]],
       "knee": [[0, 6], [0.15, 10], [0.3, 8], [0.45, 16], [0.55, 48], [0.7, 88], [0.82, 58], [0.94, 12]],
       # the arms pump, opposite the legs: the back arm swings well behind the body (its hand at the hip, not in front),
       # the front one comes up to the chest, both bent about 90 degrees; the body leans into the run
       "arm": [[0, 55], [0.25, 5], [0.5, -45], [0.75, 5]], "elbow": [[0, -80], [0.25, -88], [0.5, -100], [0.75, -88]],
       "lean": [[0, 12], [0.25, 14], [0.5, 12], [0.75, 14]], "head": [[0, -7], [0.25, -8], [0.5, -7], [0.75, -8]]}
GAIT_BONES = {"thigh_r": ["thigh", 0], "shin_r": ["knee", 0], "thigh_l": ["thigh", 0.5], "shin_l": ["knee", 0.5],
              "upper_arm_r": ["arm", 0], "forearm_r": ["elbow", 0], "upper_arm_l": ["arm", 0.5], "forearm_l": ["elbow", 0.5],
              "torso": ["lean", 0], "head": ["head", 0]}
JOINTS = {
    "head-front": ("neck", "chin"), "head-side": ("neck", "chin"),
    "torso-front": ("neck", "shoulder_r", "shoulder_l", "waist"), "torso-side": ("neck", "shoulder_r", "shoulder_l", "waist"),
    "hips": ("waist", "hip_r", "hip_l"),
    "upper-arm": ("top", "bottom"), "forearm": ("top", "bottom"), "thigh": ("top", "bottom"),
    "shin-front": ("top", "heel", "toe"), "shin-side": ("top", "heel", "toe"),
    **{f"hand-{s}": ("wrist",) for s in HAND_STATES},
}


# Hub batch 5: optional extra parts a sheet may also have (tools/parts_sheet.py EXTRA_PARTS): a grip hand (a hand
# closed around a handle: the hand that holds things), the lower part of a long coat or skirt (hung from the waist,
# over the thighs, swaying a little), and props the character always carries (a lantern), held by name.
GRIP_HAND = "hand-grip"
COAT_LOWER = "coat-lower"
# 4 Dec 2026: parts sheet B (the pack's extras, tools/parts_sheet.py LAYOUT_EXTRAS): more hands (each its own hand state,
# its name less "hand-"), the back view (head, torso, hips from behind: a "back" view of the rig) and a seated thigh
# seen from the front (a puppet shot swaps it in: states["piece:thigh_r"] = "thigh-sit")
PACK_HANDS = ("hand-side-relaxed", "hand-side-open", "hand-side-grip", "hand-side-pinch", "hand-thumbs-up", "hand-ok",
              "hand-peace", "hand-stop")
BACK_PARTS = ("head-back", "torso-back", "hips-back")
# 7 Dec 2026: the lower leg seen from behind (the shoe's heel); a sheet B without it shows the front one from behind
SHIN_BACK = "shin-back"
SIT_THIGH = "thigh-sit"
PROP_PREFIX = "prop"


def prop_parts(parts):
    """The character's own props among its parts (prop, prop-2, …)."""
    return sorted(p for p in parts if p == PROP_PREFIX or p.startswith(PROP_PREFIX + "-"))



FACE_BONES = {"eyes": ("eye_r", "eye_l"), "brows": ("brow_r", "brow_l"), "mouth": ("mouth",)}
FACE_PARTS = ("eyes", "brows", "nose", "mouth")


def face_off_of(*sources):
    """Snowy Studio: the face parts turned off, from build input / a note ({"face_off": [...]}, or the older
    {"mouth": "none"}); a later source wins for each part it names ({"face_on": [...]} turns one back on)."""
    off = set()
    for src in sources:
        src = src or {}
        if src.get("mouth") == "none":
            off.add("mouth")
        if src.get("mouth") == "shown":
            off.discard("mouth")
        off |= {p for p in (src.get("face_off") or []) if p in FACE_PARTS}
        off -= set(src.get("face_on") or [])
    return sorted(off)


def without_face_parts(rig, off):
    """Snowy Studio: no view draws the turned-off face parts (talking moves the head; blinks and looks skip them)."""
    gone = {b for p in off for b in FACE_BONES.get(p, ())}
    # a bone stays in the view (draw lists every bone) but is a prop no pose shows: never drawn, never sizes
    for v in rig.get("views", {}).values():
        for b in v.get("bones", []):
            if b.get("id") in gone:
                b["prop"] = True
    rig.setdefault("face", {})["off"] = sorted(off)
    if "mouth" in off:
        rig["face"]["mouth"] = "none"
    return rig


class RigBuildError(ValueError):
    """A rig that cannot be built from these parts (the message names the part)."""


# ---------------------------------------------------------------- measuring joints from a part's shape

SHOULDER_COVER = 0.3     # one arm at rest covers at most about this share of the torso's top width (see torso_joints)
SHOULDER_BAND = 0.45     # the shoulders are measured over the torso's upper part down to this share of its height
SHOULDER_TUCK = 0.15     # the sleeve's top sits this share of its cap below the torso's shoulder line
CHIN_WIDEN = 1.12        # the chin starts where the head is this much wider than its neck
CHIN_MARGIN = 0.012      # and the chin line goes this share of the head's height lower (its outline)
NECK_SHOW = 0.5          # the chin clears the collar by this share of the neck's length
NECK_VISIBLE = 0.05      # a neck the rig places (not drawn on the torso): this share of the head's height shows between
                         # chin and collar (ChatGPT's own Rico: 5-8 %; a jacket's collar sits close under the chin)
DRAWN_NECK_SHOW = 0.03   # a neck drawn on the torso: this share of the head's height shows above the collar beside it
NECK_TOP_BAND = 0.06     # a neck drawn on the torso: its top band (this share of the torso's height) is narrow and skin
SIDE_SPREAD = 0.55       # three-quarter: the legs' spacing, of their front spacing
SIDE_SPREAD_MAX = 0.85   # at most this, under a wide torso
SIDE_LEGS_UNDER = 0.75   # the legs' span under the torso: at least this share of its width
NECK_STUB_MIN = 0.10     # a head whose chin is this share of its height above its bottom has a LONG neck stub drawn on it
NECK_STUB_KEEP = 0.10    # of which this share of its height still counts as the head (a short stretch of neck shows)
NECK_OVERLAP_MIN = 0.04  # a drawn neck: the chin always goes at least this share of the head's height below its flat top
NECK_COVER_MIN = 0.98    # and the head covers at least this share of the flat top's width (none of it ever shows)
NECK_SPARE_LOWER = 0.03  # ... when at most this share of the head's height lower is enough
NECK_SPARE = 3          # px each side of the flat top the head covers too (a turned head must still hide it)
NECK_LOWER_MAX = 0.35    # the guard lowers the head at most this share of its height to cover the flat top


def _mask(rgba):
    return np.asarray(rgba)[..., 3] > (0.5 if np.asarray(rgba).dtype != np.uint8 else 127)


def _axis(top, bottom):
    """A limb's drawn direction: degrees from straight down, + = its bottom to the right."""
    return math.degrees(math.atan2(bottom[0] - top[0], bottom[1] - top[1]))


def _rows(m):
    ys = np.where(m.any(axis=1))[0]
    xs = np.where(m.any(axis=0))[0]
    if ys.size == 0:
        raise RigBuildError("a part is empty")
    return int(ys[0]), int(ys[-1]), int(xs[0]), int(xs[-1])


def _cx(m, ya, yb):
    ya, yb = max(0, int(ya)), min(m.shape[0], int(yb) + 1)
    sub = m[ya:yb]
    xs = np.nonzero(sub)[1]
    return float(xs.mean()) if xs.size else float(m.shape[1] / 2)


def _body_width(m):
    y0, y1, _, _ = _rows(m)
    widths = m[y0:y1 + 1].sum(axis=1)
    mid = widths[len(widths) // 4: 3 * len(widths) // 4 + 1]
    return float(np.median(mid if mid.size else widths))


def limb_joints(m, cuff=False):
    """A limb hanging down -> its top and bottom joints: the centers of its rounded ends
    (a forearm's bottom joint is the wrist, just inside its cuff)."""
    y0, y1, _, _ = _rows(m)
    wb = _body_width(m)
    r = min(wb / 2.0, (y1 - y0) / 4.0)
    top = [_cx(m, y0 + 0.3 * r, y0 + 1.2 * r), y0 + r]
    if cuff:
        bottom = [_cx(m, y1 - 0.4 * r, y1), y1 - 0.25 * r]
    else:
        bottom = [_cx(m, y1 - 1.2 * r, y1 - 0.3 * r), y1 - r]
    return {"top": top, "bottom": bottom}


def shin_joints(m):
    y0, y1, _, _ = _rows(m)
    h = y1 - y0
    top_w = float(np.median(m[y0:y0 + max(2, h // 5)].sum(axis=1)))
    r = min(top_w / 2.0, h / 6.0)
    sole = m[max(y0, y1 - max(2, int(0.03 * h))):y1 + 1].any(axis=0)
    xs = np.where(sole)[0]
    if xs.size < 2:
        xs = np.where(m[y1])[0]
    return {"top": [_cx(m, y0 + 0.3 * r, y0 + 1.2 * r), y0 + r], "heel": [float(xs[0]), float(y1)], "toe": [float(xs[-1]), float(y1)]}


def hand_joints(m):
    y0, y1, _, _ = _rows(m)
    h = y1 - y0
    return {"wrist": [_cx(m, y0, y0 + max(2, 0.1 * h)), y0 + 0.07 * h]}


# 4 Dec 2026 (Snowy Studio: "an open palm comes out the wrong way round"): the rig takes every hand piece as the
# character's RIGHT hand hanging at its side seen from the front (the left hand is the same piece mirrored). A palm
# seen from the front then has its thumb on the LEFT of the picture. ChatGPT draws the open hand with its thumb on the
# right (a left hand: Rico, Victor), so a raised palm showed its thumb on the wrong side and the arm looked twisted.
# The palm hands are checked and mirrored when they are left hands; the OK and peace hands (palms too, where the thumb
# is hard to find) go the way the open hand went. The relaxed, pointing and fist hands show the back or the side of
# the hand, where either way reads right, so they are left as drawn.
PALM_HANDS = ("hand-open", "hand-stop")
PALM_FOLLOW = ("hand-ok", "hand-peace")


def thumb_side(rgba):
    """Which side of the picture a hanging open hand's thumb is on: "left", "right" or None (not sure). The
    fingertips are the peaks of the hand's reach around the wrist; the thumb is the outermost one on its side (it
    spreads furthest from the fingers) and the shorter of the two outer ones (the little finger is longer). Both
    must agree, or one say it and the other not tell."""
    m = _mask(rgba)
    if m.sum() < 50:
        return None
    wx, wy = hand_joints(m)["wrist"]
    h, w = m.shape
    angs = np.arange(-120, 121, 2)
    reach = np.zeros(len(angs))
    rmax = int(math.hypot(h, w))
    steps = np.arange(rmax)
    for i, a in enumerate(angs):
        t = math.radians(a)
        xs = np.round(wx + math.sin(t) * steps).astype(int)
        ys = np.round(wy + math.cos(t) * steps).astype(int)
        ok = (xs >= 0) & (ys >= 0) & (xs < w) & (ys < h)
        hit = np.where(m[ys[ok], xs[ok]])[0]
        reach[i] = steps[ok][hit[-1]] if hit.size else 0
    rs = ndi.uniform_filter1d(reach, 3)
    top = rs.max()
    peaks = []
    for i in range(1, len(rs) - 1):
        if rs[i] >= rs[i - 1] and rs[i] >= rs[i + 1] and rs[i] > 0.45 * top:
            if peaks and i - peaks[-1][-1] <= 1:
                peaks[-1].append(i)
            else:
                peaks.append([i])
    if len(peaks) < 2:
        return None
    (al, rl_), (ar, rr) = [(float(np.mean(angs[p])), float(rs[p].max())) for p in (peaks[0], peaks[-1])]
    by_angle = "right" if abs(ar) - abs(al) > 3 else "left" if abs(al) - abs(ar) > 3 else None
    by_length = "right" if rr < 0.96 * rl_ else "left" if rl_ < 0.96 * rr else None
    if by_angle and by_length and by_angle != by_length:
        return None
    return by_angle or by_length


def right_hands(pieces):
    """The palm hands as the character's right hand (see PALM_HANDS): -> ({part: RGBA}, [parts mirrored])."""
    out = dict(pieces)
    flipped = []
    for p in PALM_HANDS:
        if p in out and thumb_side(out[p]) == "right":
            out[p] = np.ascontiguousarray(np.asarray(out[p])[:, ::-1])
            flipped.append(p)
    if "hand-open" in flipped:
        for p in PALM_FOLLOW:
            if p in out:
                out[p] = np.ascontiguousarray(np.asarray(out[p])[:, ::-1])
                flipped.append(p)
    return out, flipped


def skin_chin(rgba, m, skin):
    """Snowy Studio: the chin found on the face's skin, so hair hanging below the chin (long hair, a hood) never moves it.
    -> {"chin": [x, y], "neck": [x, y], "neckless": bool} on the face's own middle, or None (no clear face skin: a mask)."""
    a = _flat(rgba)
    y0, y1, x0, x1 = _rows(m)
    h = max(1, y1 - y0)
    sk = (np.linalg.norm(a[..., :3] - np.asarray(skin, dtype=float), axis=2) < 0.14) & m
    lab, n = ndi.label(sk)
    if n == 0:
        return None
    sizes = ndi.sum(sk, lab, range(1, n + 1))
    comp = lab == (int(np.argmax(sizes)) + 1)
    if comp.sum() < 0.04 * m.sum():
        return None
    rows = np.where(comp.any(axis=1))[0]
    cy0, cy1 = int(rows[0]), int(rows[-1])
    widths = comp.sum(axis=1).astype(float)
    wmax = float(widths[cy0:cy1 + 1].max())
    # a neck drawn on the head: a stretch at the bottom of the skin that is narrow and about as wide all the way
    band = widths[max(cy0, cy1 - int(0.08 * h)):cy1 + 1]
    neck = bool(band.size >= 3 and band.max() < 0.6 * wmax and band.min() > 0.2 * wmax and band.std() < 0.12 * band.mean())
    chin = cy1
    if neck:
        nw = float(np.median(band))
        for y in range(cy1, cy0, -1):
            if widths[y] > CHIN_WIDEN * 1.15 * nw:
                chin = y
                break
    lo = max(cy0, chin - int(0.15 * h))
    cols = np.where(comp[lo:chin + 1].any(axis=0))[0]
    cx = float((cols[0] + cols[-1]) / 2.0) if cols.size else float((x0 + x1) / 2.0)
    chin_y = float(min(y1, chin + CHIN_MARGIN * h))
    return {"chin": [cx, chin_y], "neck": [cx, float(cy1 - 0.07 * h) if neck else chin_y - 0.03 * h], "neckless": not neck}


def head_joints(m, rgba=None, skin=None):
    """Snowy Studio: the chin and neck from the face's skin when there is one (head_joints_shape otherwise)."""
    base = head_joints_shape(m)
    if rgba is None or skin is None:
        return base
    try:
        found = skin_chin(rgba, m, skin)
    except Exception:
        found = None
    y0, y1, _, _ = _rows(m)
    # only when the shape was fooled: the face's skin ends well above the chin it found (hair or a hood hangs below)
    if not found or base["chin"][1] - found["chin"][1] < 0.15 * (y1 - y0):
        return base
    return {"neck": found["neck"], "chin": found["chin"], "neckless": found["neckless"]}


def head_joints_shape(m):
    """The neck point (the middle of the neck's bottom, a little inside it) and the chin line: the tip of
    the chin, where the head first gets wider than its neck (plus its outline), so the whole chin is
    drawn over the collar; only the neck below it goes behind the torso. A head drawn with no neck
    (a separate neck piece, layout v2) has its chin at its bottom."""
    y0, y1, _, _ = _rows(m)
    h = y1 - y0
    widths = m.sum(axis=1)
    # 12 Dec 2026 (Vince): the neck's width a little above its very end (a stub's end tapers or fades in its last
    # rows, and a narrow last row made the chin be found at the stub's end)
    neck_w = float(np.median(widths[max(y0, y1 - int(0.06 * h)):y1 + 1]))
    chin = y1 - 0.18 * h
    for y in range(y1 - int(0.04 * h), y0 + int(0.4 * h), -1):
        if widths[y] > CHIN_WIDEN * neck_w:
            chin = float(min(y1, y + CHIN_MARGIN * h))
            break
    neck = [_cx(m, y1 - 0.08 * h, y1), y1 - 0.07 * h]
    return {"neck": neck, "chin": [neck[0], chin]}


def _top_at(m, x):
    """The silhouette's top row at column x (the nearest filled column)."""
    cols = np.where(m.any(axis=0))[0]
    c = int(cols[np.argmin(np.abs(cols - x))])
    return float(np.argmax(m[:, c]))


def torso_joints(m, arm_w, cap=None):
    """Shoulders inside the top corners (an arm's half width in), the neck at the middle of the top,
    the waist at the middle of the bottom. Thick arms (a puffy jacket's sleeves, as ChatGPT often draws
    them) come out toward the edge, so the two arms hanging at rest never cover more than about 60 %
    of the torso: the shoulder sits at least a tenth of an arm's width inside the edge.
    The shoulder's height comes from the torso's own shoulder line at that column (not its top, which is
    often a tall collar): the pivot goes so far down that the sleeve's top (`cap` above the arm's pivot)
    sits just inside the shoulder line, so the arms never stick up past it (a shrug)."""
    y0, y1, x0, x1 = _rows(m)
    h = y1 - y0
    # the shoulders' width: the widest the upper half gets (a torso drawn with its neck and a high collar is
    # narrow at the top; its round shoulders are lower), so the arms hang from the jacket's real edge and
    # their caps cover its shoulders, never leaving a bulge beside them
    band = m[y0 + int(0.06 * h): y0 + int(SHOULDER_BAND * h) + 1]
    cols = np.where(band.any(axis=0))[0]
    lx, rx = (float(cols[0]), float(cols[-1])) if cols.size else (float(x0), float(x1))
    inset = float(np.clip(SHOULDER_COVER * (rx - lx) - 0.5 * arm_w, 0.1 * arm_w, 0.5 * arm_w))
    xr, xl = lx + inset, rx - inset
    if cap is None:
        sy_r = sy_l = y0 + max(0.5 * arm_w, 0.1 * h)
    else:
        sy_r = _top_at(m, xr) + cap * (1 + SHOULDER_TUCK)
        sy_l = _top_at(m, xl) + cap * (1 + SHOULDER_TUCK)
        sy_r = sy_l = float(np.clip(max(sy_r, sy_l), y0 + 0.1 * h, y0 + 0.4 * h))   # level shoulders
    return {"neck": [_cx(m, y0, y0 + 0.06 * h), y0 + 0.05 * h], "shoulder_r": [xr, sy_r], "shoulder_l": [xl, sy_l],
            "waist": [_cx(m, y1 - 0.1 * h, y1), y1 - 0.08 * h]}


def neck_joints(m):
    """A neck drawn as its own part: the middles of its round top (under the chin) and bottom (in the collar)."""
    y0, y1, _, _ = _rows(m)
    h = y1 - y0
    r = min(_body_width(m) / 2.0, h / 3.0)
    return {"top": [_cx(m, y0, y0 + 0.1 * h), y0 + r], "bottom": [_cx(m, y1 - 0.1 * h, y1), y1 - r]}


def _collar_at(torso_m, cx, width):
    """The collar's top where the neck goes into it: the torso's top over the middle third of the neck's width
    (a collar's back rises at the sides; the neck disappears where the middle meets the collar)."""
    lo, hi = int(cx - width / 6), int(cx + width / 6)
    tops = [float(np.argmax(torso_m[:, c])) for c in range(lo, hi + 1) if 0 <= c < torso_m.shape[1] and torso_m[:, c].any()]
    return float(np.median(tops)) if tops else None


def seat_neck_piece(torso_m, neck_m, head_m, tj, nj, hj, show=None):
    """A neck drawn as its own part goes into the collar so only NECK_VISIBLE of the head's height of it
    shows between the chin and the collar (a long neck piece is mostly hidden, never a giraffe neck), and
    its bottom always stays inside the collar. -> the torso's neck joint (where the neck's bottom goes)."""
    ny0, ny1, nx0, nx1 = _rows(neck_m)
    hy0, _, _, _ = _rows(head_m)
    nw = nx1 - nx0
    cx = tj["neck"][0]
    collar = _collar_at(torso_m, cx, nw)
    if collar is None:
        return tj["neck"]
    length = nj["bottom"][1] - nj["top"][1]                 # the neck's top joint to its bottom joint
    chin_below_pivot = hj["chin"][1] - hj["neck"][1]        # the head hangs from its pivot; its chin is this far below
    show = (NECK_VISIBLE if show is None else show) * (hj["chin"][1] - hy0)
    y = collar - show + length - chin_below_pivot
    y = max(y, collar + 2 - (ny1 - nj["bottom"][1]))        # the neck's bottom end stays inside the collar
    return [cx, float(y)]


def skin_of(head_rgba):
    """A head's skin color (0-1 RGB): the middle of its face."""
    a = _flat(head_rgba)
    m = a[..., 3] > 0.5
    y0, y1, x0, x1 = _rows(m)
    core = a[int(y0 + 0.5 * (y1 - y0)):int(y0 + 0.75 * (y1 - y0)), int(x0 + 0.35 * (x1 - x0)):int(x0 + 0.65 * (x1 - x0))]
    px = core[core[..., 3] > 0.5][:, :3]
    return np.median(px, axis=0) if px.size else np.array([0.9, 0.7, 0.55])


HAND_ON_ARM_NEAR = 0.16   # a pixel this close (0-1 RGB) to the hands' skin is skin
HAND_ON_ARM_MIN = 0.10    # a drawn hand at least this share of the forearm's height is cut off
HAND_ON_ARM_MAX = 0.60    # more than this is a bare forearm (no sleeve): kept whole


def drop_drawn_hand(pieces):
    """13 Dec 2026 (Dr. Fatima, a Gemini sheet A): the forearm was drawn WITH its hand at the wrist, so the rig showed
    two hands, one under the other. The rig puts its own hand at the wrist: a skin-colored block at the bottom of the
    forearm under its sleeve (the hands' own skin, at least a tenth of its height, never most of it: a bare arm is kept)
    is cut off at the cuff. -> (new pieces, {part: share of its height cut} or {})."""
    out = dict(pieces)
    hand = next((pieces[h] for h in ("hand-relaxed", "hand-fist", "hand-point") if h in pieces), None)
    if "forearm" not in pieces or hand is None:
        return out, {}
    ha = _flat(hand)
    hm = ha[..., 3] > 0.5
    if not hm.any():
        return out, {}
    skin = np.median(ha[..., :3][hm], axis=0)
    a = _flat(pieces["forearm"]).copy()
    m = a[..., 3] > 0.5
    if not m.any():
        return out, {}
    y0, y1, _x0, _x1 = _rows(m)
    near = m & (np.linalg.norm(a[..., :3] - skin[None, None, :], axis=2) < HAND_ON_ARM_NEAR)
    share = np.array([near[y].sum() / max(1, m[y].sum()) for y in range(int(y0), int(y1) + 1)])
    # the skin block from the bottom up (the fingertips are partly outline and gaps: a row counts from 20 % skin),
    # with a solid middle (some rows at least half skin), under rows with none (the sleeve)
    h = len(share)
    run = 0
    tip = 0
    while tip < max(2, int(0.04 * h)) and tip < h and share[h - 1 - tip] < 0.2:    # the outline under the fingertips
        tip += 1
    for v in share[: h - tip][::-1]:
        if v < 0.2:
            break
        run += 1
    run += tip if run else 0
    if run < HAND_ON_ARM_MIN * h or run > HAND_ON_ARM_MAX * h or float(share[h - run:].max()) < 0.5:
        return out, {}
    cut = int(y0) + h - run + 2                                             # keep 2 px of skin under the cuff
    out["forearm"] = a[:cut].copy()
    return out, {"forearm": round(run / h, 2)}


DARK = 0.35                # a pixel this dark (0-1, its brightest channel) is a drawn line


def _dark(a):
    return (a[..., 3] > 0.5) & (a[..., :3].max(axis=2) < DARK)


def _align(src, dst, reach=6):
    """The shift (dy, dx) that lays src's outline over dst's best (two drawings of the same head)."""
    ms, md = src[..., 3] > 0.5, dst[..., 3] > 0.5
    h, w = min(ms.shape[0], md.shape[0]), min(ms.shape[1], md.shape[1])
    best, at = -1, (0, 0)
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            a = ms[max(0, dy):h + min(0, dy), max(0, dx):w + min(0, dx)]
            b = md[max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)]
            n = a.shape[0] and a.shape[1] and int((a & b).sum())
            if n > best:
                best, at = n, (dy, dx)
    return at


NOSE_KEEP = 0.35   # a faceless head with under this share of the face's nose lines has lost its nose


FEATURE_DIFF = 0.18   # a face pixel this far (0-1 RGB) from the faceless head's pixel there is a drawn feature


def _feature_diff(face, head, shift):
    f, hd = _flat(face), _flat(head)
    dy, dx = shift
    H, W = f.shape[:2]
    g = np.zeros_like(f)
    ys0, ys1 = max(0, -dy), min(H, hd.shape[0] - dy)
    xs0, xs1 = max(0, -dx), min(W, hd.shape[1] - dx)
    if ys1 <= ys0 or xs1 <= xs0:
        return None, None
    g[ys0:ys1, xs0:xs1] = hd[ys0 + dy:ys1 + dy, xs0 + dx:xs1 + dx]
    both = (f[..., 3] > 0.5) & (g[..., 3] > 0.5)
    return both & (np.linalg.norm(f[..., :3] - g[..., :3], axis=2) > FEATURE_DIFF), g


def _skin_lines(a, skin):
    return (a[..., 3] > 0.5) & (np.linalg.norm(a[..., :3] - skin[None, None, :], axis=2) > FEATURE_DIFF)


NOSE_BAND = (0.40, 0.80)      # the face's middle, top to bottom (share of the head's height) ...
NOSE_COLS = (0.38, 0.62)      # ... and left to right, where a nose is drawn
NOSE_SHADE = 0.04             # a face pixel this far from the faceless head's skin there is part of the nose
NOSE_GAP = 0.18               # the middle strip under the glasses empty this far (share of the head) = no nose
MOUTH_WIDE = 0.20             # a row of lines this wide (share of the head's width) is the mouth: the nose ends above it


def give_back_nose(pieces):
    """13 Dec 2026 (Dr. Fatima, Gemini three times): the faceless front head of row 1 came without its nose, so the rig
    had a face with no nose. Only a faceless head whose middle is EMPTY skin (no line at all under its glasses) is
    touched: the nose of the same head with its face (row 2) is copied onto it, the lines in a narrow middle strip from
    under the glasses down to just above the mouth (where the lines get mouth-wide), laid over its outline.
    -> (new pieces, [heads given a nose])."""
    out, done = dict(pieces), []
    for head, face in (("head-front", "face-front"), ("head-side", "face-side")):
        if head not in pieces or face not in pieces:
            continue
        f, hd = _flat(pieces[face]), _flat(pieces[head]).copy()
        m = hd[..., 3] > 0.5
        if not m.any():
            continue
        y0, y1, x0, x1 = _rows(m)
        H, W = y1 - y0 + 1, x1 - x0 + 1
        cx0, cx1 = x0 + int(NOSE_COLS[0] * W), x0 + int(NOSE_COLS[1] * W)
        skin_px = hd[..., :3][m & (np.arange(hd.shape[1])[None, :] >= cx0) & (np.arange(hd.shape[1])[None, :] < cx1)]
        if head == "head-side":
            cx0, cx1 = x0 + int(0.55 * W), x1 + 1         # a three-quarter nose sits toward the side it faces (right)
        skin = np.median(_flat(pieces[head])[..., :3][m & (np.arange(hd.shape[0])[:, None] > y0 + 0.55 * H)
                                                    & (np.arange(hd.shape[0])[:, None] < y0 + 0.7 * H)
                                                    & (np.arange(hd.shape[1])[None, :] >= x0 + int(0.4 * W))
                                                    & (np.arange(hd.shape[1])[None, :] < x0 + int(0.6 * W))], axis=0) \
            if skin_px.size else None
        if skin is None or not np.all(np.isfinite(skin)):
            continue
        lines_h = _skin_lines(hd, skin)
        # under the head's own lines in the middle (the glasses' bridge, a fringe), down to the end of the band
        cols = np.zeros_like(m)
        cols[:, cx0:cx1] = True
        top = y0 + int(NOSE_BAND[0] * H)
        upper = np.where((lines_h & cols)[y0:y0 + int(0.55 * H)].any(axis=1))[0]
        if upper.size:
            top = max(top, y0 + int(upper[-1]) + 3)
        # the first line under the glasses in the middle strip: close under them it is the nose (kept as drawn);
        # far down it is the chin (the faceless head lost its nose, which sat between)
        below = np.where((lines_h & cols)[top:y0 + int(NOSE_BAND[1] * H)].any(axis=1))[0]
        first = top + int(below[0]) if below.size else y0 + int(NOSE_BAND[1] * H)
        if first - top < NOSE_GAP * H:
            continue                                     # a line right under the glasses: it has its nose
        bot = first - 3
        dy, dx = _align(f, hd)                           # face (y, x) -> head (y - dy, x - dx)
        lines_f = _skin_lines(f, skin)
        rows = []
        for yh in range(top, bot):
            yf = yh + dy
            if not 0 <= yf < f.shape[0]:
                continue
            seg = f[yf, max(0, cx0 + dx):max(0, cx1 + dx)]
            ref = hd[yh, cx0:cx0 + seg.shape[0]]
            differs = (seg[:, 3] > 0.5) & (np.linalg.norm(seg[:, :3] - ref[:, :3], axis=1) > NOSE_SHADE)
            xs = np.where(differs)[0]
            if xs.size and (xs.max() - xs.min()) > MOUTH_WIDE * W:
                break                                    # the mouth (its lines or its shade): the nose is above it
            rows.append(yh)
        rows = rows[:-2] if len(rows) > 4 else rows      # a little air over the mouth
        if not rows:
            continue
        copied = 0
        for yh in rows:                                  # the nose's lines AND its soft shade (Gemini draws it in shade)
            yf = yh + dy
            for xh in range(cx0, cx1):
                xf = xh + dx
                if 0 <= xf < f.shape[1] and m[yh, xh] and f[yf, xf, 3] > 0.5 \
                        and np.linalg.norm(f[yf, xf, :3] - hd[yh, xh, :3]) > NOSE_SHADE:
                    hd[yh, xh] = f[yf, xf]
                    copied += 1
        if copied < 8:
            continue
        out[head] = hd
        done.append(head)
    return out, done


EYE_SKIN_NEAR = 0.14      # a pixel this close (0-1 RGB) to the face's skin is skin
EYE_SKIN_MIN = 0.15       # a skin patch round an eye this share of the piece is the patch Gemini drew (cut away)


def _eye_patch(a, skin):
    """The skin patch of an eye piece that reaches the piece's edge -> (patch mask, piece mask, sides it reaches)."""
    m = a[..., 3] > 0.5
    near = m & (np.linalg.norm(a[..., :3] - skin[None, None, :], axis=2) < EYE_SKIN_NEAR)
    lab, n = ndi.label(near)
    if n == 0:
        return None, m, set()
    edge = ~ndi.binary_erosion(m, iterations=2) & m          # the piece's own outer rim
    touching = np.unique(lab[edge & near])
    patch = np.isin(lab, touching[touching > 0])
    if patch.sum() < EYE_SKIN_MIN * m.sum():
        return None, m, set()
    y0, y1, x0, x1 = _rows(m)
    ys, xs = np.where(patch)
    sides = {s for s, ok in (("l", xs.min() <= x0 + 0.1 * (x1 - x0)), ("r", xs.max() >= x1 - 0.1 * (x1 - x0)),
                              ("t", ys.min() <= y0 + 0.1 * (y1 - y0)), ("b", ys.max() >= y1 - 0.1 * (y1 - y0))) if ok}
    return patch, m, sides


EYE_SHEET_RINGS = 4      # this many eyes of a sheet on a full skin oval: the sheet draws every eye on one


def drop_eye_skin(pieces):
    """13 Dec 2026 (Dr. Fatima, Gemini): every eye was drawn on an oval patch of skin; its edge showed on the face. The
    skin that reaches the edge of an eye piece is taken off (the eye lies on the same skin of the face, so nothing
    changes but the edge); the white of the eye, the iris, the lids and the lashes stay. -> (new pieces, [eyes]).
    A patch must ring the eye (left, right, top and bottom), not be a drawn eyelid; when most eyes of the sheet are on
    such an oval, an eye whose oval is covered at the top (a brow drawn over it) needs only left, right and bottom."""
    out, done = dict(pieces), []
    if "head-front" not in pieces:
        return out, done
    skin = np.asarray(skin_of(pieces.get("face-front", pieces["head-front"])), dtype=np.float64)
    found = {}
    for p in [k for k in pieces if k.startswith("eye-")]:
        a = _flat(pieces[p]).copy()
        patch, m, sides = _eye_patch(a, skin)
        if patch is not None:
            found[p] = (a, patch, m, sides)
    rings = sum(1 for v in found.values() if v[3] == {"l", "r", "t", "b"})
    need = ({"l", "r", "b"},) if rings >= EYE_SHEET_RINGS else ()
    for p, (a, patch, m, sides) in found.items():
        if sides != {"l", "r", "t", "b"} and not any(n <= sides for n in need):
            continue
        # its soft edge too: the ring of blended skin round the patch (not the dark lashes and lid lines, not the white
        # of the eye)
        ring = ndi.binary_dilation(patch, iterations=7) & m & ~patch
        dark = a[..., :3].max(axis=2) < 0.45
        white = a[..., :3].min(axis=2) > 0.80
        seen = a[..., 3] > 0.02                                 # the oval's own outline, at the piece's (soft) edge
        rim = seen & ~ndi.binary_erosion(seen, iterations=6)
        near_patch = ndi.binary_dilation(patch, iterations=9)
        patch = patch | (ring & ~dark & ~white) | (rim & near_patch)
        a[patch] = 0.0
        out[p] = _eye_only(a)
        done.append(p)
    return out, done


EYE_BROW_THICK = 1.3     # and the stroke at least this many times the lid line's thickness
EYE_BROW_OVER = 0.5      # a stroke over at least this share of the white of the eye's columns is a brow drawn on it
EYE_SPECK = 0.004        # bits of the oval's soft edge left over (under this share of the piece) are taken off


def _eye_only(a):
    """An eye piece whose oval was taken off: the specks of the oval's soft edge left over are taken off too."""
    m = a[..., 3] > 0.1
    lab, n = ndi.label(m, structure=np.ones((3, 3)))
    if n > 1:
        sizes = ndi.sum(m, lab, range(1, n + 1))
        for k in range(1, n + 1):
            if sizes[k - 1] < EYE_SPECK * m.sum():
                a[lab == k] = 0.0
    return a


PROP_SKIN = 0.25         # a "prop" this much skin is a hand (Gemini drew the grip hand holding a ring), not an object


def drop_hand_props(pieces):
    """13 Dec 2026 (Dr. Fatima, Gemini): the grip hand was drawn holding a big ring, too big to be read as the grip, so
    it was cut as the character's prop: a hand she would carry. A prop that is mostly skin is left out (the grip comes
    from sheet B's side grip, or the fist). -> (pieces, [left out])."""
    out, gone = dict(pieces), []
    face = pieces.get("face-front", pieces.get("head-front"))
    if face is None:
        return out, gone
    skin = np.asarray(skin_of(face), dtype=np.float64)
    for p in prop_parts(pieces):
        a = _flat(pieces[p])
        m = a[..., 3] > 0.5
        if m.any() and (m & (np.linalg.norm(a[..., :3] - skin[None, None, :], axis=2) < 0.15)).sum() >= PROP_SKIN * m.sum():
            out.pop(p)
            gone.append(p)
    return out, gone


GRIP_PARTS = ("hand-grip", "hand-side-grip")
GRIP_HOLE_MIN = 0.02     # a white blob inside a grip hand at least this share of it is the hole (drawn white, not clear)


def clear_grip_hole(pieces):
    """13 Dec 2026 (Gemini): the hole of a grip hand (where a cup's handle or a phone goes) came filled with white. A
    white blob closed in by the hand (not touching its edge) is made see-through. -> (pieces, [grips])."""
    out, done = dict(pieces), []
    for p in GRIP_PARTS:
        if p not in pieces:
            continue
        a = _flat(pieces[p]).copy()
        m = a[..., 3] > 0.5
        white = m & (a[..., :3].min(axis=2) > 0.85)
        lab, n = ndi.label(white)
        edge = ~ndi.binary_erosion(m, iterations=2) & m
        hit = False
        for k in range(1, n + 1):
            blob = lab == k
            if blob.sum() >= GRIP_HOLE_MIN * m.sum() and not (blob & edge).any():
                a[ndi.binary_dilation(blob, iterations=1) & (a[..., :3].min(axis=2) > 0.7)] = 0.0
                hit = True
        if hit:
            out[p] = a
            done.append(p)
    return out, done


def drop_browed_eyes(pieces, cut):
    """13 Dec 2026 (Dr. Fatima, Gemini): the angry and sad eyes came with a brow drawn over them (the face then showed
    two brows; Officer Reyes' angry eye too, on a sheet with no ovals). Such an eye is left out and face_extras makes it
    from the half-closed eye, as for a sheet that never drew it (`cut`: the eyes that were on ovals). -> (pieces, [left out])."""
    out = dict(pieces)
    # on a sheet of eyes on ovals (Gemini's style) any stroke over the eye is a brow; elsewhere only a thick one
    gone = [p for p in ("eye-sad", "eye-angry") if p in out and "eye-half" in out and brow_on_eye(out[p], p not in cut)]
    for p in gone:
        out.pop(p)
    return out, gone


def brow_on_eye(rgba, thick=True):
    """Is a brow drawn over this eye? (Gemini, Dr. Fatima's angry and sad eyes.) Column by column, above the white of
    the eye: a stroke with a gap under it, before the lid line. A brow spans much of the eye's width; lashes do not."""
    a = _flat(rgba)
    m = a[..., 3] > 0.3
    white = (a[..., :3].min(axis=2) > 0.80) & (a[..., 3] > 0.5)
    lab, n = ndi.label(white)
    if n == 0:
        return False
    sizes = ndi.sum(white, lab, range(1, n + 1))
    big = np.isin(lab, 1 + np.where(sizes >= 0.3 * sizes.max())[0])   # the white each side of the iris (no catchlight)
    cols = np.where(big.any(axis=0))[0]
    hit, lids, strokes = [], [], []
    for x in cols:
        wtop = int(np.where(big[:, x])[0][0])
        col = m[:wtop, x]
        y = wtop - 1
        while y >= 0 and col[y]:                            # up through the lid line
            y -= 1
        lids.append(wtop - 1 - y)
        while y >= 0 and not col[y]:                        # the gap
            y -= 1
        if y >= 0:
            hit.append(x)
            y1 = y
            while y >= 0 and col[y]:                        # the stroke above it
                y -= 1
            strokes.append(y1 - y)
    if len(hit) < EYE_BROW_OVER * len(cols):
        return False
    if not thick:
        return True
    # a brow is a thick stroke (a drawn crease over the lid, like Vince's, is a thin line)
    return float(np.median(strokes)) >= EYE_BROW_THICK * max(1.0, float(np.median(lids)))


NECK_TINT_MIN = 0.06     # a drawn neck this far (0-1 RGB) from the face's skin is brought to it


def match_neck_skin(pieces):
    """12 Dec 2026 (Vince, Gemini): a neck drawn on the torso in a darker or redder skin than the face (Gemini shades the
    three-quarter neck) showed as a second piece under the chin. Its skin is brought to the face's: every pixel of the
    neck patch (skin-like, connected to the torso's top) scaled channel by channel, so its own shading stays.
    -> (new pieces, {torso part: how far its neck was, 0-1})."""
    out, done = dict(pieces), {}
    if "head-front" not in pieces:
        return out, done
    skin = np.asarray(skin_of(pieces["head-front"]), dtype=np.float64)
    for p in ("torso-front", "torso-side", "torso-back"):
        if p not in pieces:
            continue
        neck = torso_neck(pieces[p], skin, relaxed=True)
        if not neck:
            continue
        a = _flat(pieces[p]).copy()
        m = a[..., 3] > 0.5
        y0, y1, _, _ = _rows(m)
        rgb = a[..., :3]
        nx, ny = neck["top"]
        half = neck["width"] / 2.0
        band = rgb[int(ny):int(ny + max(3, NECK_TOP_BAND * (y1 - y0))), int(max(0, nx - half * 0.6)):int(nx + half * 0.6) + 1]
        bm = m[int(ny):int(ny + max(3, NECK_TOP_BAND * (y1 - y0))), int(max(0, nx - half * 0.6)):int(nx + half * 0.6) + 1]
        if not bm.any():
            continue
        med = np.median(band[bm], axis=0)
        far = float(np.linalg.norm(med - skin))
        if far < NECK_TINT_MIN or far > 0.45:
            continue
        near = m & (np.linalg.norm(rgb - med[None, None, :], axis=2) < 0.2)
        near[int(y0 + 0.4 * (y1 - y0)):] = False
        lab, _ = ndi.label(near)
        seeds = np.unique(lab[int(ny):int(ny) + 3, int(max(0, nx - half * 0.5)):int(nx + half * 0.5) + 1])
        patch = np.isin(lab, seeds[seeds > 0])
        if not patch.any():
            continue
        k = skin / np.maximum(med, 1e-3)
        a[..., :3] = np.where(patch[..., None], np.clip(rgb * k[None, None, :], 0.0, 1.0), rgb)
        out[p] = a
        done[p] = round(far, 3)
    return out, done


def torso_neck(torso_rgba, skin, relaxed=False):
    """A neck drawn on the torso (layout v3, as Mira's cut-out: the torso with its neck and collar, cut flat
    under the chin): its top band is narrow (under half the torso) and skin colored. -> {"top": [x, y] the
    middle of the flat cut, "width": px} or None (no neck drawn: the rig places one, see seat_neck*). `relaxed`: a
    person said the torso has its neck (Upload rig's torso picture, often drawn in another chat, its skin a little
    different from the sheet's head): a wider tolerance for the skin color and the neck's width."""
    a = _flat(torso_rgba)
    m = a[..., 3] > 0.5
    y0, y1, x0, x1 = _rows(m)
    h = y1 - y0
    band = m[y0:int(y0 + max(3, NECK_TOP_BAND * h)) + 1]
    widths = band.sum(axis=1)
    width = float(np.median(widths))
    if width <= 2 or width > (0.6 if relaxed else 0.5) * _body_width(m):
        return neck_in_collar(a, m, skin, relaxed)
    cx = _cx(m, y0, y0 + NECK_TOP_BAND * h)
    if abs(cx - (x0 + x1) / 2.0) > 0.2 * (x1 - x0):
        return neck_in_collar(a, m, skin, relaxed)
    inner = ndi.binary_erosion(m, iterations=2)[y0:int(y0 + max(3, NECK_TOP_BAND * h)) + 1]
    px = a[y0:int(y0 + max(3, NECK_TOP_BAND * h)) + 1][..., :3][inner]
    if px.size == 0 or float(np.linalg.norm(np.median(px, axis=0) - np.asarray(skin))) > (0.35 if relaxed else 0.2):
        return neck_in_collar(a, m, skin, relaxed)
    return {"top": [float(cx), float(y0 + 1)], "width": width}


NECK_HIGH_COLLAR = 0.12   # a neck inside a hood or a high collar: its flat top within this share of the torso's height of the top
NECK_SKIN_TOL = 0.2       # how near the skin color a neck pixel is (0.3 relaxed)


def neck_in_collar(a, m, skin, relaxed=False):
    """4 Dec 2026 (Victor): a neck drawn on the torso whose hood or high collar rises as high as the neck (in
    three-quarter the hood stands behind it), so the torso's top band is not just the neck. The neck is then the
    skin-colored patch at the top: the skin pixels in the torso's top quarter, the patch among them whose top is
    nearest the torso's top (within NECK_HIGH_COLLAR of its height), narrow (under half the torso) and tall
    enough to be a neck (not a button or a hand). -> as torso_neck, or None."""
    y0, y1, x0, x1 = _rows(m)
    h = y1 - y0
    tol = 0.3 if relaxed else NECK_SKIN_TOL
    near = np.linalg.norm(a[..., :3] - np.asarray(skin)[None, None, :], axis=2) < tol
    sk = near & ndi.binary_erosion(m, iterations=1)
    sk[int(y0 + 0.25 * h):] = False
    lab, n = ndi.label(sk)
    best = None
    for i in range(1, n + 1):
        ys, xs = np.nonzero(lab == i)
        top = int(ys.min())
        if top - y0 > NECK_HIGH_COLLAR * h or ys.max() - top < 0.05 * h or xs.size < 30:
            continue
        if best is None or top < best[0]:
            best = (top, ys, xs)
    if best is None:
        return None
    top, ys, xs = best
    band = ys <= top + max(3, NECK_TOP_BAND * h)
    # each row's skin span (a shaded side of the neck can fall outside the skin color: the span, not the count),
    # plus the outline the skin stops at (a pixel on each side)
    rows = [xs[ys == y] for y in range(top, int(top + max(3, NECK_TOP_BAND * h)) + 1)]
    width = float(np.median([r.max() - r.min() + 3 for r in rows if r.size] or [0]))
    if width <= 2 or width > (0.6 if relaxed else 0.5) * _body_width(m):
        return None
    cx = float(xs[band].mean())
    if abs(cx - (x0 + x1) / 2.0) > 0.25 * (x1 - x0):
        return None
    # a neck stands up out of the collar: beside its top, on one side at least, there is nothing (a hood may stand on
    # the other). A bit of neck skin inside a collar (a neck cut off at the collar) has the collar on both sides.
    # (the band's own edges, not each row's: a three-quarter neck's flat top is cut on a slant)
    free = []
    for edge, d in ((xs[band].min() - 6, -1), (xs[band].max() + 6, 1)):
        hits = []
        for y in range(top, top + len(rows)):
            out = [int(edge + d * k) for k in (0, 3)]
            hits.append(all(not (0 <= x < m.shape[1]) or not m[y, x] for x in out))
        free.append(float(np.mean(hits)) if hits else 0.0)
    if max(free) < 0.6:
        return None
    return {"top": [cx, float(top + 1)], "width": width}


def seat_on_drawn_neck(torso_m, head_m, neck, seat, show=None):
    """Where the head sits on a neck drawn on the torso (the torso's neck joint): on the neck's flat top, or
    lower, so only DRAWN_NECK_SHOW of the head's height of neck shows above the collar beside the neck
    (ChatGPT's own Rico: the collar comes almost up to the jaw); the jaw then covers more of the neck, its
    flat top always hidden. The head is never raised above the neck's top."""
    nx, ny = neck["top"]
    half = neck["width"] / 2.0
    tops = [float(np.argmax(torso_m[:, c])) for side in (-1, 1) for k in range(3, 10)
            for c in [int(round(nx + side * (half + k)))] if 0 <= c < torso_m.shape[1] and torso_m[:, c].any()]
    if not tops:
        return [nx, ny]
    collar = float(np.median(tops))
    y0, y1, _, _ = _rows(head_m)
    hang = y1 - seat[1]                                   # the chin below the head's seat
    want = collar - (DRAWN_NECK_SHOW if show is None else show) * (y1 - y0) - hang
    return [float(nx), float(max(ny, want))]


LONG_HAIR = 0.15         # 9 Dec 2026: hair (or a hood) hanging this share of the head's height below the face's chin


def long_hair_chin(head_rgba, head_m, skin):
    """The face's chin row when long hair hangs well below it (the head's mask ends in hair, not the chin), else None."""
    try:
        sc = skin_chin(head_rgba, head_m, skin)
    except Exception:
        return None
    if not sc:
        return None
    y0, y1, x0, x1 = _rows(head_m)
    if y1 - sc["chin"][1] <= LONG_HAIR * (y1 - y0):
        return None
    # 16 Dec 2026 (Rowan Hale, Torvin Ashby): a beard goes on below the skin's chin; the face's cut there drew a straight
    # line across the beard (the drawn neck covered what was under it). The chin is the bottom of what hangs right
    # under the face's middle: the beard, down to where only the gap between the long hair is left.
    cx, cy = sc["chin"]
    half = max(2, int(0.06 * (x1 - x0)))
    y = int(round(cy))
    while y + 1 <= y1 and head_m[y + 1, max(0, int(cx) - half):int(cx) + half + 1].mean() >= 0.6:
        y += 1
    if y >= y1 - 0.03 * (y1 - y0):
        return float(cy)            # hair drawn solid behind the face, down to its ends: no beard, the skin's chin
    return float(min(y, cy + 0.12 * (y1 - y0)))


def chin_cut(head_m, chin_y):
    """The head's mask down to its chin only (the hair hanging below it left out), for seating the jaw on the neck."""
    if chin_y is None:
        return head_m
    m = head_m.copy()
    m[int(round(chin_y)) + 1:, :] = False
    return m


def head_seat(head_m, neck_width):
    """Where a head with no neck sits on a drawn neck: the lowest row (from the chin up) where the head
    covers the neck's whole width around the chin's middle, so the chin hangs in front of the neck and the
    jaw hides the neck's flat top on both sides (in three-quarter too, where hair widens the row)."""
    y0, y1, _, _ = _rows(head_m)
    h = y1 - y0
    sx = _cx(head_m, y1 - 0.04 * h, y1)                  # the chin's middle
    half = neck_width / 2.0
    lo, hi = int(round(sx - half)), int(round(sx + half))
    for y in range(y1, y0 + int(0.5 * h), -1):
        row = head_m[y, max(0, lo):hi + 1]
        if row.size and row.mean() >= 0.97 and lo >= 0 and hi < head_m.shape[1]:
            return [float(sx), float(y)]
    return [float(sx), float(y1 - 0.05 * h)]


def seat_neck(torso_m, head_m, tj, hj):
    """Where the head's neck goes into the torso (the torso's neck joint, moved up when needed): the chin
    clears the collar by NECK_SHOW of the neck's length (a jacket's high collar never reaches the chin),
    and the neck's bottom still goes in under the collar."""
    hy0, hy1, _, _ = _rows(head_m)
    neck_len = hy1 - hj["chin"][1]
    if neck_len <= 2:
        return tj["neck"]
    widths = head_m.sum(axis=1)
    nw = float(np.median(widths[max(hy0, hy1 - int(0.06 * (hy1 - hy0))):hy1 + 1]))
    cx = tj["neck"][0]
    collar = _collar_at(torso_m, cx, nw)
    if collar is None:
        return tj["neck"]
    above = hj["neck"][1] - hj["chin"][1]                 # pivot -> chin
    below = hy1 - hj["neck"][1]                           # pivot -> the neck's bottom
    head_h = hj["chin"][1] - hy0
    if hj.get("neckless") or neck_len < 0.06 * head_h:      # Snowy Studio: a head drawn with no neck: the chin onto the collar, never above it
        return [tj["neck"][0], float(collar + NECK_OVERLAP_MIN * head_h + above)]
    gap = max(min(NECK_SHOW * neck_len, NECK_VISIBLE * head_h), 0.03 * head_h)
    y = min(tj["neck"][1], collar - gap + above)
    y = max(y, collar + 3 - below)
    return [tj["neck"][0], float(y)]


VIEW_WORDS = {"torso-front": "front", "torso-side": "three-quarter"}
NECK_PAIRS = (("torso-front", "head-front"), ("torso-side", "head-side"))


def neck_cover(torso_m, head_m, top, width, neck_joint, seat):
    """A neck drawn on the torso with the head's seat on the torso's neck joint: how the head covers the neck's
    flat top. -> {"overlap": px the chin goes below the flat top, "covered": share of the flat top's columns whose
    top three rows lie under the head (1.0 = none of it shows)}."""
    dx, dy = neck_joint[0] - seat[0], neck_joint[1] - seat[1]          # head px + (dx, dy) = torso px
    _, hy1, _, _ = _rows(head_m)
    half = width / 2.0
    hits = n = 0
    for c in range(int(math.floor(top[0] - half + 1)), int(math.ceil(top[0] + half - 1)) + 1):
        if not (0 <= c < torso_m.shape[1]) or not torso_m[:, c].any():
            continue
        y = int(np.argmax(torso_m[:, c]))
        n += 1
        hx = int(round(c - dx))
        under = all(0 <= hx < head_m.shape[1] and 0 <= int(round(r - dy)) < head_m.shape[0] and head_m[int(round(r - dy)), hx]
                    for r in (y, y + 1, y + 2))
        hits += bool(under)
    return {"overlap": round(float(hy1 + dy - top[1]), 1), "covered": round(hits / max(1, n), 3)}


def secure_drawn_neck(parts, pieces):
    """The rule for a neck drawn on the torso, after every measure and every person's fix: the chin overlaps
    the neck's flat top (at least NECK_OVERLAP_MIN of the head's height) and the head hides the whole flat top.
    When it does not (a moved joint, a head drawn narrow at the chin, rounding), the head goes lower (and onto
    the neck's middle) until it does. -> (parts, {view: {"overlap", "covered", "lowered" px, "ok"}}); {} when the
    torsos have no drawn neck."""
    if not all(parts.get(t, {}).get("neck_top") for t, _ in NECK_PAIRS):
        return parts, {}
    rep = {}
    for t, hd in NECK_PAIRS:
        tm, hm = _mask(pieces[t]), chin_cut(_mask(pieces[hd]), parts[hd].get("long_hair"))
        top, width = parts[t]["neck_top"], parts[t]["neck_drawn"]
        seat = parts[hd]["joints"].get("seat") or head_seat(hm, width)
        parts[hd]["joints"]["seat"] = seat
        nj = list(parts[t]["joints"]["neck"])
        y0, y1, _, _ = _rows(hm)
        hh = y1 - y0
        need = NECK_OVERLAP_MIN * hh

        def good(c):
            return c["covered"] >= 1.0 and c["overlap"] >= need          # aim: all of the flat top under the head

        def cover(nj_):
            return neck_cover(tm, hm, top, width, nj_, seat)

        c = cover(nj)
        lowered = 0.0
        if not good(c):
            best = None
            lowest = max(nj[1], top[1] + need - (y1 - seat[1]))        # the chin at least `need` below the flat top
            for x in (nj[0], top[0]):                                # as placed, then on the neck's middle
                for k in range(0, int(NECK_LOWER_MAX * hh) + 1):
                    cand = [x, lowest + k]
                    cc = cover(cand)
                    if best is None or (good(cc), cc["covered"]) > (good(best[1]), best[1]["covered"]):
                        best = (cand, cc)
                    if good(cc):
                        break
                if good(best[1]):
                    break
            lowered = round(best[0][1] - nj[1], 1)
            nj, c = [float(best[0][0]), float(best[0][1])], best[1]
            parts[t]["joints"]["neck"] = nj
        # 13 Dec 2026 (Officer Reyes): covered exactly at rest, the head turned in a shrug, a walk or a run showed an
        # edge of the flat top (93-97 %). When a few px lower also covers it NECK_SPARE px wider each side, the head
        # goes there; when it would take more, it stays (a narrow chin, Rico: the head would sink into the collar)
        if good(c):
            for k in range(0, int(NECK_SPARE_LOWER * hh) + 1):
                cand = [nj[0], nj[1] + k]
                if neck_cover(tm, hm, top, width + 2 * NECK_SPARE, cand, seat)["covered"] >= 1.0:
                    if k:
                        nj = [float(cand[0]), float(cand[1])]
                        c = cover(nj)
                        lowered = round(lowered + k, 1)
                        parts[t]["joints"]["neck"] = nj
                    break
        rep[VIEW_WORDS[t]] = {**c, "lowered": lowered, "ok": c["covered"] >= NECK_COVER_MIN and c["overlap"] >= need,
                              "head_h": int(hh)}
    return parts, rep


EDGE_SOFT_PX = 2.0       # a piece's soft edge (anti-aliasing) reaches at most this far out of its solid outline


def bleed(rgba, soft=0.5):
    """A piece ready to draw: (1) faint marks detached from its outline are dropped (alpha more than EDGE_SOFT_PX
    out of the solid part: a ChatGPT picture's ringing around strong lines, cut as faint ink, shows as a dotted
    lavender or blue halo on any background); (2) its soft and hidden pixels (alpha under `soft`) carry the color
    of its nearest solid pixel (its outline's ink): the paper's tint left in a faint edge pixel is never drawn,
    and a renderer that filters a picture without premultiplying (some GPU paths scale or rotate that way) mixes
    only the piece's own colors into the outline, so no dark, white or colored rim can appear."""
    a = _flat(rgba)
    al = a[..., 3]
    solid = al >= 0.5
    if not solid.any() or solid.all():
        return a
    dist, (iy, ix) = ndi.distance_transform_edt(~solid, return_indices=True)
    al[dist > EDGE_SOFT_PX] = 0.0
    hidden = al < soft
    a[..., :3][hidden] = a[..., :3][iy[hidden], ix[hidden]]
    return a


def _hue_sat(rgb):
    mx, mn = rgb.max(axis=-1), rgb.min(axis=-1)
    d = np.maximum(mx - mn, 1e-9)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60.0
    return h, (mx - mn) / np.maximum(mx, 1e-9), mx


PALETTE_MIN_V = 0.08      # a piece's own colors include its dark ink (a navy outline is a hue too)


def foreign_colors(rgba, palette=None, sat=0.35, tol=30.0):
    """Pixels of a piece (or a picture of pieces) whose color is in none of `palette`'s hues: a rim or glow a
    renderer or a resize added (cyan, purple, …). `palette`: the hues (degrees) of the source's own saturated
    colors (default: this picture's solid pixels). Grays and dark ink never count. -> how many such pixels."""
    a = _flat(rgba)
    rgb, al = a[..., :3], a[..., 3] if a.shape[-1] == 4 else np.ones(a.shape[:2])
    h, s, v = _hue_sat(rgb)
    if palette is None:
        solid = (al >= 0.99) & (s >= 0.25) & (v >= PALETTE_MIN_V)
        palette = palette_hues(h[solid], share=0.0005)
    pal = np.asarray(list(palette), dtype=np.float64)
    look = (al > 0.02) & (s >= sat) & (v >= 0.35)
    if not look.any():
        return 0
    if pal.size == 0:
        return int(look.sum())
    dh = np.abs(((h[look][:, None] - pal[None, :]) + 180.0) % 360.0 - 180.0).min(axis=1)
    return int((dh > tol).sum())


def halo_pixels(rgba, reach=EDGE_SOFT_PX):
    """Faint pixels detached from a picture's solid shapes (more than `reach` px out): a halo or dotted rim around
    the outlines. -> how many."""
    a = _flat(rgba)
    al = a[..., 3]
    solid = al >= 0.5
    if not solid.any():
        return 0
    return int(((al > 2.0 / 255.0) & (ndi.distance_transform_edt(~solid) > reach)).sum())


def palette_hues(hues, share=0.002):
    """The hues (10-degree bins, their middles) that hold at least `share` of these pixels."""
    hues = np.asarray(hues, dtype=np.float64).ravel()
    if hues.size == 0:
        return []
    counts, edges = np.histogram(hues % 360.0, bins=36, range=(0.0, 360.0))
    return [float(edges[i] + 5.0) for i in np.where(counts >= max(1, share * hues.size))[0]]


def hips_joints(m, thigh_w):
    """The waist, the two hip joints and the crotch: the lowest row the middle of the hips still covers
    (shorts' leg openings hang below it; the rig ends the hips there, see build_rig)."""
    y0, y1, x0, x1 = _rows(m)
    h = y1 - y0
    cx = _cx(m, y0, y1)
    half = max(0.0, (x1 - x0) / 2.0 - 0.5 * thigh_w * 1.05)
    hy = y0 + 0.6 * h
    out = {"waist": [cx, y0 + 0.22 * h], "hip_r": [cx - half, hy], "hip_l": [cx + half, hy]}
    mid = m[:, int(round(cx)) - 1:int(round(cx)) + 2].any(axis=1)
    below = np.where(~mid[int(y0 + 0.4 * h):y1 + 1])[0]
    if below.size:                                   # the middle opens between the legs: that is the crotch
        crotch = y0 + 0.4 * h + below[0]
        if crotch < y1 - 0.03 * h and crotch > hy:
            out["crotch"] = float(crotch + max(2.0, 0.02 * h))
    return out


def drawn_size(rgba):
    """[w, h] of what is drawn in a piece (its opaque pixels), without the cut margin around it."""
    m = _mask(rgba)
    if not m.any():
        return [int(np.asarray(rgba).shape[1]), int(np.asarray(rgba).shape[0])]
    y0, y1, x0, x1 = _rows(m)
    return [int(x1 - x0 + 1), int(y1 - y0 + 1)]


def drawn_edges(mask, step=8):
    """12 Dec 2026: a piece's drawn span per row band -> [[y, x0, x1], …] (px; rows with nothing drawn left out), so
    rig-core ends the hips exactly at the legs' real outer edges (rig-core thighSpan)."""
    m = np.asarray(mask) > 0.5
    out = []
    for y in range(0, m.shape[0], step):
        xs = np.flatnonzero(m[y])
        if xs.size:
            out.append([int(y), int(xs[0]), int(xs[-1])])
    return out


def measure(pieces, drawn_neck=False, neck_show=None):
    """{part: RGBA} (cut from a sheet) -> {part: {"size": [w, h], "joints": {…}}} for the parts that have joints.
    `drawn_neck`: a person gave the torsos WITH their necks (Upload rig's torso picture): the neck is always the
    drawn one (found with a wider tolerance), or the build stops and says which torso has none. `neck_show`: the
    share of the head's height of neck that shows above the collar (None = the defaults; a person's note)."""
    need = [p for p in JOINTS if p not in pieces]
    if need:
        raise RigBuildError(f"missing parts: {', '.join(need)}")
    masks = {p: _mask(v) for p, v in pieces.items()}
    out = {}
    for p in pieces:
        out[p] = {"size": [int(np.asarray(pieces[p]).shape[1]), int(np.asarray(pieces[p]).shape[0])], "joints": {}}
        if p.startswith(("eye-", "brow-")):
            out[p]["drawn"] = drawn_size(pieces[p])          # the drawing inside the piece's margin (brows sit by it)
    for p in ("upper-arm", "thigh"):
        out[p]["joints"] = limb_joints(masks[p])
    out["thigh"]["edges"] = drawn_edges(masks["thigh"])     # 12 Dec 2026: where the leg is drawn (the hips' V ends there)
    out["forearm"]["joints"] = limb_joints(masks["forearm"], cuff=True)
    for p in ("shin-front", "shin-side", SHIN_BACK):
        if p in pieces:
            out[p]["joints"] = shin_joints(masks[p])
    for s in HAND_STATES:
        out[f"hand-{s}"]["joints"] = hand_joints(masks[f"hand-{s}"])
    if GRIP_HAND in pieces:
        out[GRIP_HAND]["joints"] = hand_joints(masks[GRIP_HAND])
    for p in PACK_HANDS:
        if p in pieces:
            out[p]["joints"] = hand_joints(masks[p])
    if SIT_THIGH in pieces:
        out[SIT_THIGH]["joints"] = limb_joints(masks[SIT_THIGH])
    for p in [COAT_LOWER] + prop_parts(pieces):
        if p in pieces:
            # the coat's top middle hangs from the waist; a prop is held at its top middle (a lantern's handle)
            rows = np.where(masks[p].any(axis=1))[0]
            cols = np.where(masks[p][rows[0]])[0] if rows.size else np.array([masks[p].shape[1] / 2])
            top = [round(float(cols.mean()), 1), round(float(rows[0] if rows.size else 0) + (3 if p == COAT_LOWER else 0), 1)]
            out[p]["joints"] = {"waist" if p == COAT_LOWER else "grip": top}
    for p in ("head-front", "head-side"):
        out[p]["joints"] = head_joints(masks[p], pieces[p], skin_of(pieces["head-front"]))
    arm_w = _body_width(masks["upper-arm"])
    cap = out["upper-arm"]["joints"]["top"][1] - _rows(masks["upper-arm"])[0]       # the sleeve's top above its pivot
    for p, hd in (("torso-front", "head-front"), ("torso-side", "head-side")):
        out[p]["joints"] = torso_joints(masks[p], arm_w, cap)
        out[p]["joints"]["neck"] = seat_neck(masks[p], masks[hd], out[p]["joints"], out[hd]["joints"])
    out["hips"]["joints"] = hips_joints(masks["hips"], _body_width(masks["thigh"]))
    if all(p in pieces for p in BACK_PARTS):
        # from behind: the head's neck is the middle of its lowest row (no face, no chin to find), the torso and the
        # hips are measured as the front ones (their r/l joints are swapped where the back view is built)
        hb = masks["head-back"]
        rows = np.where(hb.any(axis=1))[0]
        cols = np.where(hb[rows[-1] - max(1, int(0.04 * (rows[-1] - rows[0])))])[0] if rows.size else np.array([hb.shape[1] / 2])
        nk = [round(float(cols.mean()), 1), round(float(rows[-1] if rows.size else hb.shape[0]) - 2, 1)]
        out["head-back"]["joints"] = {"neck": nk, "chin": nk}
        out["torso-back"]["joints"] = torso_joints(masks["torso-back"], arm_w, cap)
        tb = out["torso-back"]["joints"]
        rows_t = np.where(masks["torso-back"].any(axis=1))[0]
        cols_t = np.where(masks["torso-back"][rows_t[0] + 2])[0] if rows_t.size else np.array([masks["torso-back"].shape[1] / 2])
        tb.setdefault("neck", [round(float(cols_t.mean()), 1), round(float(rows_t[0] if rows_t.size else 0) + 4, 1)])
        back_neck = torso_neck(pieces["torso-back"], skin_of(pieces["head-front"]), relaxed=True)
        if back_neck:
            # the back of the neck drawn on the torso: the head's nape a little below its flat top (the top never shows)
            hb_h = rows[-1] - rows[0] if rows.size else hb.shape[0]
            tb["neck"] = [round(back_neck["top"][0], 1), round(back_neck["top"][1] + max(4.0, NECK_OVERLAP_MIN * hb_h), 1)]
        out["hips-back"]["joints"] = hips_joints(masks["hips-back"], _body_width(masks["thigh"]))
    # the neck, three ways: drawn on the torso (v3, as Mira's cut-out: the head goes on top, its jaw on the
    # neck's flat top; never a neck added, stretched or sunk); a separate piece (v2: a short stretch shows
    # behind the collar); or part of the head (v1: seat_neck above)
    skin = skin_of(pieces["head-front"])
    drawn = {p: torso_neck(pieces[p], skin) for p in ("torso-front", "torso-side")}
    if drawn_neck or any(drawn.values()):
        # 12 Dec 2026 (Vince): one torso's neck found, the other's shaded darker (a three-quarter neck in shadow): both
        # torsos of one sheet are drawn the same way, so the other is looked for with the wider tolerance; before, the
        # head sat on top of the whole drawn neck and the neck showed twice as long as on the model sheet
        drawn = {p: v or torso_neck(pieces[p], skin, relaxed=True) for p, v in drawn.items()}
    if drawn_neck:
        drawn = {p: v or torso_neck(pieces[p], skin, relaxed=True) for p, v in drawn.items()}
        missing = [VIEW_WORDS[p] for p, v in drawn.items() if not v]
        if missing:
            raise RigBuildError(f"the torso picture: no neck found on the {' and '.join(missing)} torso (a narrow skin-colored "
                                "neck on top, as wide as the neck, cut flat under the chin)")
    if all(drawn.values()):
        long_stub = False
        for p, hd in (("torso-front", "head-front"), ("torso-side", "head-side")):
            out[p]["neck_drawn"] = round(drawn[p]["width"], 1)          # the drawn neck's width (not a joint)
            out[p]["neck_top"] = [round(v, 2) for v in drawn[p]["top"]]  # the middle of its flat top (not a joint)
            # 9 Dec 2026: long hair hanging below the chin: the jaw (not the hair's ends) sits on the neck
            lh = long_hair_chin(pieces[hd], masks[hd], skin)
            if lh is not None:
                out[hd]["long_hair"] = round(lh, 1)
            if lh is None:
                # 12 Dec 2026 (Vince): a head drawn WITH a long stub of neck under the chin (the prompt asks for none)
                # on a torso that has its own neck: the stub stood on the torso's neck and the neck showed twice as
                # long as on the model sheet. The front head decides (its chin is the surest); then the front head
                # keeps NECK_STUB_KEEP of its stub and the three-quarter head sits by its chin (its turned jaw covers
                # the neck's top in every pose)
                y0h, y1h, _, _ = _rows(masks[hd])
                cy = out[hd]["joints"]["chin"][1]
                if p == "torso-front":
                    yf0, yf1, _, _ = _rows(masks["head-front"])
                    long_stub = yf1 - out["head-front"]["joints"]["chin"][1] > NECK_STUB_MIN * (yf1 - yf0)
                if long_stub:
                    lh = float(min(y1h, cy + (NECK_STUB_KEEP * (y1h - y0h) if p == "torso-front" else 0.0)))
            hm_c = chin_cut(masks[hd], lh)
            out[hd]["joints"]["seat"] = head_seat(hm_c, drawn[p]["width"])
            out[p]["joints"]["neck"] = seat_on_drawn_neck(masks[p], hm_c, drawn[p], out[hd]["joints"]["seat"], neck_show)
    elif "neck" in masks:                   # layout v2: the neck is its own part (the heads end at the chin)
        out["neck"]["joints"] = neck_joints(masks["neck"])
        for p, hd in (("torso-front", "head-front"), ("torso-side", "head-side")):
            out[p]["joints"]["neck"] = seat_neck_piece(masks[p], masks["neck"], masks[hd], out[p]["joints"],
                                                       out["neck"]["joints"], out[hd]["joints"], neck_show)
    return out


# ---------------------------------------------------------------- the face: where the features sit


# ---------------------------------------------------------------- proportions (an uploaded sheet's rows at one scale)

# ChatGPT draws each row of a parts sheet at its own scale: on a real sheet (Rico) the limbs and
# hands rows came out ~30 % larger than the body, so at rest the wrists hung at the knees and a hand
# was nearly head-sized. normalise() measures the parts against the body (torso, hips, head) and
# scales a limb only when it is outside a broad band; a sheet drawn in proportion (Desmond) is left
# exactly as it is.
ARM_BAND = (0.8, 1.12)    # shoulder → wrist (upper arm + forearm) over shoulder → hip line: at rest the wrist sits near the crotch
ARM_TARGET = 1.0
# Hands: their size comes from the FACE, never from how big ChatGPT drew them (it draws hands about head size)
# nor from the arm's scale or the head's crown (curly hair or a bald dome make crown → chin vary by a third).
# The face's height (hairline → chin) is twice the eyes → chin distance (the eyes sit halfway down a face).
HAND_FACE_BAND = (0.58, 0.8)  # a hand (wrist → fingertips) over the face's height; Rico 0.66, Desmond 0.60 (left as they are)
HAND_FACE_TARGET = 0.7        # a hand outside the band is brought to this (live Ilya Fenwick was 1.16, Gus Pellerin 1.13)
HAND_POSE_MAX = 1.05          # and no hand pose (an open palm's spread fingers too) is longer or wider than this share of the face
FACE_OF_HEAD = (0.45, 0.85)   # the face's height is kept inside this share of crown → chin (a face search gone wrong)
FACE_OF_HEAD_DEFAULT = 0.65   # no face found: this share of crown → chin
CUFF_MAX = 1.3            # a hand's wrist at most this much wider than its sleeve's cuff (Rico 0.8, Desmond 1.28 as drawn):
CUFF_SQUEEZE_MIN = 0.8    # a wider one (a glove's flared cuff) is narrowed across, at most to this share; its length stays
LEG_BAND = (1.25, 2.1)    # hip → sole (thigh + lower leg) over the torso's height (neck → waist)
LEG_TARGET = 1.6
LEG_SPLAY = 3.0           # 4 Dec 2026: front and back views, each thigh splayed out this many degrees (its shin back to upright),
                          # so the legs stand a little apart instead of glued together
ARM_PARTS = ("upper-arm", "forearm")
LEG_PARTS = ("thigh", "shin-front", "shin-side")


def resize_rgba(rgba, k):
    """Float RGBA (0-1) scaled by k (premultiplied, so no dark or white fringe; smoothed first when
    shrinking, so outlines do not alias). k == 1 returns the same array."""
    a = np.asarray(rgba, dtype=np.float64)
    if a.dtype != np.float64 or a.max() > 1.0 + 1e-6:
        a = a / 255.0
    if abs(k - 1.0) < 1e-6:
        return rgba
    h, w = a.shape[:2]
    nh, nw = max(1, int(round(h * k))), max(1, int(round(w * k)))
    pre = np.concatenate([a[..., :3] * a[..., 3:4], a[..., 3:4]], axis=2)
    if k < 1:
        sig = 0.5 * (1.0 / k - 1.0)
        pre = ndi.gaussian_filter(pre, sigma=(sig, sig, 0))
    out = np.stack([ndi.zoom(pre[..., c], (nh / h, nw / w), order=1, mode="nearest", grid_mode=True) for c in range(4)], axis=2)
    out = np.clip(out, 0.0, 1.0)
    al = out[..., 3:4]
    col = np.where(al > 1e-4, out[..., :3] / np.maximum(al, 1e-4), 0.0)
    return np.concatenate([np.clip(col, 0.0, 1.0), al], axis=2)


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _edge_width(m, top=True, frac=0.08):
    y0, y1, _, _ = _rows(m)
    n = max(2, int(frac * (y1 - y0)))
    rows = m[y0:y0 + n] if top else m[y1 - n + 1:y1 + 1]
    return float(np.median(rows.sum(axis=1)))


def face_height(pieces, face=None):
    """The face's height (hairline → chin) on the front head, in its pixels: twice the eyes → chin distance, found
    on the face reference (find_face). Hair, a hat, a bald dome, glasses or a moustache never change it."""
    hm = _mask(pieces["head-front"])
    y0 = _rows(hm)[0]
    chin = head_joints(hm, pieces["head-front"], skin_of(pieces["head-front"]))["chin"][1]
    head = chin - y0
    if face is None:
        try:
            face = find_face(pieces["face-front"], pieces["head-front"], pieces["eye-open"], pieces["brow-neutral"],
                             pieces["mouth-x"], "front")
        except (KeyError, RigBuildError, ValueError):
            face = {"found": False}
    if not face.get("found"):
        return FACE_OF_HEAD_DEFAULT * head
    ey = (face["eyes"][0][1] + face["eyes"][1][1]) / 2.0
    return float(np.clip(2.0 * (chin - ey), FACE_OF_HEAD[0] * head, FACE_OF_HEAD[1] * head))


def _hand_box(rgba):
    """A hand piece's drawn size: the longest side of its drawing."""
    m = _mask(rgba)
    y0, y1, x0, x1 = _rows(m)
    return max(x1 - x0, y1 - y0)


def resize_rgba_xy(rgba, kx, ky):
    """resize_rgba with its own factor across (kx) and down (ky)."""
    a = np.asarray(rgba, dtype=np.float64)
    if a.max() > 1.0 + 1e-6:
        a = a / 255.0
    if abs(kx - 1.0) < 1e-6 and abs(ky - 1.0) < 1e-6:
        return rgba
    h, w = a.shape[:2]
    nh, nw = max(1, int(round(h * ky))), max(1, int(round(w * kx)))
    pre = np.concatenate([a[..., :3] * a[..., 3:4], a[..., 3:4]], axis=2)
    sig = (0.5 * (1.0 / ky - 1.0) if ky < 1 else 0.0, 0.5 * (1.0 / kx - 1.0) if kx < 1 else 0.0)
    if max(sig) > 0:
        pre = ndi.gaussian_filter(pre, sigma=(sig[0], sig[1], 0))
    out = np.stack([ndi.zoom(pre[..., c], (nh / h, nw / w), order=1, mode="nearest", grid_mode=True) for c in range(4)], axis=2)
    out = np.clip(out, 0.0, 1.0)
    al = out[..., 3:4]
    col = np.where(al > 1e-4, out[..., :3] / np.maximum(al, 1e-4), 0.0)
    return np.concatenate([np.clip(col, 0.0, 1.0), al], axis=2)


def proportions(pieces, face=None):
    """The measures normalise() works from, in the parts' pixels (also reported in build.json).
    `face`: the face's height (face_height), when already known."""
    P = measure(pieces)
    J = {p: v["joints"] for p, v in P.items()}
    m = {p: _mask(pieces[p]) for p in ("head-front", "hand-relaxed", "forearm")}
    tj, hj = J["torso-front"], J["hips"]
    head = J["head-front"]["chin"][1] - _rows(m["head-front"])[0]
    # the arm hangs from the torso's own shoulder line (its silhouette at the shoulder), not from its pivot,
    # which sits lower by the sleeve's cap: so scaling the arm does not move what it is measured against
    tm = _mask(pieces["torso-front"])
    line = _top_at(tm, tj["shoulder_r"][0])
    cap = J["upper-arm"]["top"][1] - _rows(_mask(pieces["upper-arm"]))[0]
    return {
        "head": head,                                                         # crown → chin
        "torso": tj["waist"][1] - tj["neck"][1],                              # neck → waist
        "shoulder_hip": (tj["waist"][1] - line) + (hj["hip_r"][1] - hj["waist"][1]),
        "arm": cap * (1 + SHOULDER_TUCK) + _dist(J["upper-arm"]["top"], J["upper-arm"]["bottom"])
               + _dist(J["forearm"]["top"], J["forearm"]["bottom"]),
        "leg": _dist(J["thigh"]["top"], J["thigh"]["bottom"]) + (J["shin-front"]["heel"][1] - J["shin-front"]["top"][1]),
        "hand": _rows(m["hand-relaxed"])[1] - J["hand-relaxed"]["wrist"][1],  # wrist → fingertips
        "wrist": _edge_width(m["hand-relaxed"], top=True),
        "cuff": _edge_width(m["forearm"], top=False),
        "face": face if face is not None else face_height(pieces),                   # hairline → chin
    }


def _into(v, band, target):
    """1.0 when v is inside band, else the factor that brings it to target."""
    return 1.0 if band[0] <= v <= band[1] else target / max(v, 1e-6)


ARM_LEG_BAND = (0.62, 0.8)    # shoulder → wrist over hip → sole, for a body whose torso cannot be measured (a long coat)
ARM_LEG_TARGET = 0.7
LONG_COAT_TORSO = 1.8   # a torso (neck to its hem) over this many heads tall wears the whole long coat: not a body measure
SHOE_SHARE = 0.36        # the bottom of a lower-leg piece that is the shoe (and the ankle): never stretched


def lengthen_leg(rgba, k, shoe=False):
    """12 Dec 2026 (Vince, Gemini draws the legs short): a leg drawn too SHORT is made longer, not bigger: its width
    was drawn to fit the hips (scaling it up made thick trousers and clown shoes). A thigh is stretched down its
    length; a lower leg only above its shoe, so the shoe keeps its size."""
    a = np.asarray(rgba, dtype=np.float64)
    if a.max() > 1.0 + 1e-6:
        a = a / 255.0
    h = a.shape[0]
    if not shoe:
        return resize_rgba_xy(a, 1.0, k)
    keep = int(round(SHOE_SHARE * h))
    top, bottom = a[:h - keep], a[h - keep:]
    want = int(round(h * k)) - keep
    top = resize_rgba_xy(top, 1.0, want / max(1, top.shape[0]))
    return np.concatenate([np.asarray(top, dtype=np.float64), bottom], axis=0)


def normalise(pieces):
    """{part: RGBA} cut from a sheet -> ({part: RGBA} with the arms, hands and legs at the body's scale, report).

    The body (head, torso, hips) is the reference and never changes. Arms: upper arm + forearm are
    scaled together so the wrist hangs near the hip line (ARM_BAND). Hands: their length (wrist →
    fingertips) is measured against the FACE's height (face_height), never the sheet, the arm or the
    crown: they keep the arm's scale while that leaves them inside HAND_FACE_BAND, else they are brought
    to HAND_FACE_TARGET; every hand pose stays within HAND_POSE_MAX of the face; a wrist much wider than
    its cuff (a glove's flare) is narrowed across only (CUFF_MAX), so its length stays. Legs: thigh +
    lower leg against the torso (LEG_BAND). Each limb is scaled as a whole picture (width with length),
    so it keeps its drawing."""
    face = face_height(pieces)
    pr = proportions(pieces, face)
    s_arm = _into(pr["arm"] / pr["shoulder_hip"], ARM_BAND, ARM_TARGET)
    s_hand = s_arm
    if not HAND_FACE_BAND[0] <= pr["hand"] * s_hand / face <= HAND_FACE_BAND[1]:
        s_hand = HAND_FACE_TARGET * face / pr["hand"]
    wrist_cuff = (pr["wrist"] * s_hand) / max(pr["cuff"] * s_arm, 1e-6)
    s_across = max(CUFF_SQUEEZE_MIN, CUFF_MAX / wrist_cuff) if wrist_cuff > CUFF_MAX else 1.0
    s_leg = _into(pr["leg"] / pr["torso"], LEG_BAND, LEG_TARGET)
    if pr["torso"] > LONG_COAT_TORSO * pr["head"]:
        # 13 Dec 2026 (Dr. Fatima): a torso drawn with the whole long coat on it reaches the thighs, so its "waist" is
        # the coat's hem: the arms were shrunk and the legs stretched to it. The arms and legs stay as drawn.
        s_arm = s_leg = 1.0
        # 16 Dec 2026 (Rowan Hale's cape and tunic): the legs still say how long the arms may be. Shoulder → wrist is
        # about seven tenths of hip → sole; Rowan's arms were drawn LONGER than his legs (1.09) and hung to mid-thigh.
        s_arm = _into(pr["arm"] / max(pr["leg"], 1e-6), ARM_LEG_BAND, ARM_LEG_TARGET)
    scales = {"arm": round(s_arm, 4), "hand": round(s_hand, 4), "leg": round(s_leg, 4)}
    if s_across != 1.0:
        scales["hand_across"] = round(s_across, 4)
    out = dict(pieces)
    for parts, k in ((ARM_PARTS, s_arm), (LEG_PARTS + tuple(p for p in (SIT_THIGH, SHIN_BACK) if p in pieces), s_leg)):
        if abs(k - 1.0) > 1e-3:
            for p in parts:
                if k > 1.0 and parts is not ARM_PARTS and p != SIT_THIGH:
                    out[p] = lengthen_leg(pieces[p], k, shoe=p.startswith("shin"))
                else:
                    out[p] = resize_rgba(pieces[p], k)
    poses = {}
    for p in [p for p in pieces if p.startswith("hand-")]:
        k = s_hand
        big = _hand_box(pieces[p]) * k / face          # a pose drawn bigger than the others (or spread wide) is capped too
        if big > HAND_POSE_MAX:
            k *= HAND_POSE_MAX / big
            poses[p] = round(k, 4)
        if abs(k - 1.0) > 1e-3 or s_across != 1.0:
            out[p] = resize_rgba_xy(pieces[p], k * s_across, k)
    if poses:
        scales["hand_poses"] = poses
    changed = any(abs(v - 1.0) > 1e-3 for v in (s_arm, s_hand, s_leg, s_across)) or poses
    after = proportions(out, face) if changed else pr
    rnd = lambda d: {k: round(float(v), 1) for k, v in d.items()}          # noqa: E731
    report = {"scales": scales, "measured": rnd(pr), "after": rnd(after),
              "ratios": {"arm/shoulder-hip": round(after["arm"] / after["shoulder_hip"], 3),
                         "hand/head": round(after["hand"] / after["head"], 3),
                         "hand/face": round(after["hand"] / max(after["face"], 1e-6), 3),
                         "wrist/cuff": round(after["wrist"] / max(after["cuff"], 1e-6), 3),
                         "leg/torso": round(after["leg"] / after["torso"], 3)}}
    return out, report


# ---------------------------------------------------------------- round joint caps

# Which end of which limb turns around a joint: (part, joint, the end beyond it is "top" or "bottom").
# A parent's end and its child's end become the same disc around the shared pivot, so at any bend
# the two overlap fully: no square corner pokes out and no wedge of background shows at a knee or
# an elbow, only the parent's round outline (drawn on top) as the joint's line.
CAP_ENDS = (("upper-arm", "top", "top"), ("upper-arm", "bottom", "bottom"), ("forearm", "top", "top"),
            ("thigh", "top", "top"), ("thigh", "bottom", "bottom"), ("shin-front", "top", "top"), ("shin-side", "top", "top"),
            ("shin-back", "top", "top"))
# the ends drawn ON TOP of the next part (the upper arm over the forearm at the elbow, the thigh over the
# lower leg at the knee): their outline is taken off the end, so a straight limb shows no line across the
# joint; the part underneath keeps its round, outlined end, which draws the joint's edge when it bends
OVER_ENDS = {("upper-arm", "bottom"), ("thigh", "bottom")}


def _ink_and_line(rgba):
    """A piece's outline ink (its darkest opaque pixels) and the outline's thickness in pixels."""
    a = np.asarray(rgba, dtype=np.float64)
    op = a[..., 3] > 0.5
    lum = a[..., :3].mean(axis=2)
    if op.sum() < 20:
        return np.array([0.12, 0.1, 0.1]), 2
    cut = np.percentile(lum[op], 5)
    ink = np.median(a[..., :3][op & (lum <= cut + 1e-6)], axis=0)
    # the outline is darker than the piece's own fill (dark trousers too): halfway from the ink to the median
    dark = op & (lum < min(0.45, cut + 0.5 * (float(np.median(lum[op])) - cut)))
    runs = []
    for y in range(0, a.shape[0], max(1, a.shape[0] // 40)):
        xs = np.where(op[y])[0]
        if xs.size < 6:
            continue
        for x0, step in ((xs[0], 1), (xs[-1], -1)):
            n, x = 0, x0
            while 0 <= x < a.shape[1] and dark[y, x] and n < 20:
                n += 1
                x += step
            if n:
                runs.append(n)
    line = int(np.clip(np.median(runs) if runs else 2, 2, 10))
    return ink, line


def round_end(rgba, joint, end, over=False):
    """One limb end made round around `joint`: the end's pixels outside a disc (radius = half the limb's
    width at the joint) go, and the outline is drawn again along the new round edge. -> new RGBA."""
    a = np.array(rgba, dtype=np.float64, copy=True)
    if a.max() > 1.0 + 1e-6:
        a /= 255.0
    h, w = a.shape[:2]
    jx, jy = float(joint[0]), float(joint[1])
    op = a[..., 3] > 0.5
    row = op[int(np.clip(round(jy), 0, h - 1))]
    xs = np.where(row)[0]
    if xs.size < 4:
        return rgba
    r = (xs[-1] - xs[0] + 1) / 2.0
    cx = (xs[-1] + xs[0]) / 2.0                       # the disc sits on the limb's middle at that row
    yy, xx = np.mgrid[0:h, 0:w]
    beyond = (yy < jy) if end == "top" else (yy > jy)
    d = np.hypot(xx - cx, yy - jy)
    keep = np.clip(r - d + 0.5, 0.0, 1.0)             # 1 inside the disc, a soft pixel at its edge
    m = beyond & (a[..., 3] > 0)
    if over:
        # drawn on top of the next part: the end keeps only its fill, inside the outline (no seam line)
        _ink, line = _ink_and_line(a)
        inner = r - 1.2 * line
        a[..., 3] = np.where(m, a[..., 3] * np.clip(inner - d + 0.5, 0.0, 1.0), a[..., 3])
        return a
    cutaway = beyond & (a[..., 3] > 0.5) & (d > r + 1.0)      # clearly outside the disc: real corners to cut
    if cutaway.sum() < max(6, 0.01 * math.pi * r * r):
        return a                                      # the end was drawn round already: left exactly as it is
    ink, line = _ink_and_line(a)
    a[..., 3] = np.where(m, a[..., 3] * keep, a[..., 3])
    # the new edge's outline: a band `line` (the piece's own outline width) inside the cap's edge, all along
    # the arc (an end cut open on the sheet gets its outline too; where one was drawn it is drawn again)
    band = m & (d > r - line - 0.5) & (a[..., 3] > 0)
    t = np.clip(d - (r - line) + 0.5, 0.0, 1.0)[..., None]
    a[..., :3] = np.where(band[..., None], a[..., :3] * (1 - t) + ink * t, a[..., :3])
    return a


# 4 Dec 2026: an AI parts sheet often draws a light grey disc on the cut ends of the limbs (a mannequin's ball joint).
# Kept, it shows at every elbow, knee and shoulder and the character reads as a toy robot (Victor in The Elseverse).
# The disc takes the limb's own colour; the outline stays. Only the joint ends of the limb pieces are looked at, so a
# grey sleeve, a bracer or a shoe's sole elsewhere is left alone.
JOINT_ENDS = {"upper-arm": ("top", "bottom"), "forearm": ("top", "bottom"), "thigh": ("top", "bottom"),
              "shin-front": ("top",), "shin-side": ("top",), "shin-back": ("top",)}
JOINT_ZONE = 0.3          # how far into the piece an end reaches (of its height)
JOINT_GREY_SPREAD = 0.10  # a disc pixel: its channels this close together (no colour) ...
JOINT_GREY_LIGHT = 0.55   # ... and this light (0-1)
JOINT_INK = 0.25          # darker than this: the outline, never painted over


def _box_mean(m, r):
    """The mean of a 0/1 mask over a (2r+1) square around each pixel (summed-area table)."""
    h, w = m.shape
    p = np.pad(m.astype(np.float64), r + 1, mode="constant")
    c = p.cumsum(0).cumsum(1)
    y0, x0 = np.arange(h)[:, None], np.arange(w)[None, :]
    y1, x1 = y0 + 2 * r + 1, x0 + 2 * r + 1
    tot = c[y1, x1] - c[y0, x1] - c[y1, x0] + c[y0, x0]
    return tot / float((2 * r + 1) ** 2)


def plain_joint_disc(rgba, ends=("top", "bottom")):
    """One limb piece: a light grey disc at its joint ends painted in the limb's own colour. -> (new RGBA, pixels)."""
    a = _flat(rgba)
    h, w = a.shape[:2]
    op = a[..., 3] > 0.5
    if op.sum() < 50:
        return a, 0
    rgb = a[..., :3]
    mx, mn = rgb.max(-1), rgb.min(-1)
    grey = op & ((mx - mn) < JOINT_GREY_SPREAD) & (mx > JOINT_GREY_LIGHT)
    rows = np.where(op.any(1))[0]
    y0, y1 = rows[0], rows[-1]
    ph = y1 - y0 + 1
    yy = np.arange(h)[:, None] + np.zeros((1, w), dtype=int)
    zone = np.zeros((h, w), bool)
    if "top" in ends:
        zone |= yy <= y0 + JOINT_ZONE * ph
    if "bottom" in ends:
        zone |= yy >= y1 - JOINT_ZONE * ph
    r = max(2, int(round(0.02 * max(h, w))))
    disc = (_box_mean(grey, r) > 0.45) & op & zone
    if disc.sum() < 0.004 * op.sum():
        return a, 0
    # 12 Dec 2026 (Vince): a WHITE or light grey limb (a white shirt sleeve) is itself "grey": its commonest colour away
    # from the ends, greys included, is light and colourless, so there is no disc to paint (before, its ends were
    # painted the colour of the sleeve's grey shading: grey bands at the shoulder, the elbow and the cuff)
    allc = op & (mx > JOINT_INK) & ~zone
    if allc.sum() >= 20:
        q0 = np.round(rgb[allc] * 15).astype(int)
        k0 = q0[:, 0] * 256 + q0[:, 1] * 16 + q0[:, 2]
        c0 = rgb[allc][k0 == np.bincount(k0).argmax()].mean(0)
        if c0.max() - c0.min() < JOINT_GREY_SPREAD and c0.max() > JOINT_GREY_LIGHT:
            return a, 0
    # the limb's own colour: the commonest coloured, not-outline colour away from the ends (16 levels a channel)
    body = op & ~grey & (mx > JOINT_INK)
    core = body & ~zone if (body & ~zone).sum() >= 20 else body
    if core.sum() < 20:
        return a, 0
    q = np.round(rgb[core] * 15).astype(int)
    key = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
    top = np.bincount(key).argmax()
    col = rgb[core][key == top].mean(0)
    if col.max() - col.min() < JOINT_GREY_SPREAD and col.max() > JOINT_GREY_LIGHT:
        return a, 0                                   # a light grey limb: its disc already is its colour
    paint = disc & (mx >= JOINT_INK)
    a = a.copy()
    a[..., :3] = np.where(paint[..., None], col[None, None, :], rgb)
    return a, int(paint.sum())


def plain_joints(pieces):
    """Every limb piece's joint ends without a grey ball joint (JOINT_ENDS). -> (new {part: RGBA}, {part: pixels})."""
    out, done = dict(pieces), {}
    for part, ends in JOINT_ENDS.items():
        if part in out:
            out[part], n = plain_joint_disc(out[part], ends)
            if n:
                done[part] = n
    return out, done


# 4 Dec 2026: the gestures a character talks with (rig-core TALK_GESTURES picks from these while a line is said; a plan
# can name them too). Angles on top of the rest pose, degrees; the three-quarter view faces right ('r' = the near arm,
# forward = minus), the front view's 'r' arm is on screen left (out = plus) and 'l' on screen right (out = minus).
_FR = ["forearm_r", "hand_r"]
_FL = ["forearm_l", "hand_l"]
TALK_POSES = {
    "small_open": {"label": "Small open hand", "views": {
        "front": {"angles": {"upper_arm_l": -20, "forearm_l": -62}, "slots": {"hand_l": "open"}, "front_of": _FL},
        "three-quarter": {"angles": {"upper_arm_r": -14, "forearm_r": -52}, "slots": {"hand_r": "open"}, "front_of": _FR}}},
    "explain": {"label": "Explain (both hands)", "views": {
        "front": {"angles": {"upper_arm_r": 20, "forearm_r": 62, "upper_arm_l": -20, "forearm_l": -62},
                  "slots": {"hand_r": "open", "hand_l": "open"}, "front_of": _FR + _FL},
        "three-quarter": {"angles": {"upper_arm_r": -30, "forearm_r": -58, "upper_arm_l": -22, "forearm_l": -52, "torso": 1},
                          "slots": {"hand_r": "open", "hand_l": "open"}, "front_of": _FR}}},
    "count": {"label": "Count (one finger up)", "views": {
        "front": {"angles": {"upper_arm_l": -18, "forearm_l": -140}, "slots": {"hand_l": "point"}, "front_of": _FL},
        "three-quarter": {"angles": {"upper_arm_r": -48, "forearm_r": -86}, "slots": {"hand_r": "point"}, "front_of": _FR}}},
    "hand_on_chest": {"label": "Hand on chest (me, honestly)", "views": {
        "front": {"angles": {"upper_arm_l": 4, "forearm_l": 100}, "slots": {"hand_l": "open"}, "front_of": _FL},
        "three-quarter": {"angles": {"upper_arm_r": -4, "forearm_r": -118}, "slots": {"hand_r": "open"}, "front_of": _FR}}},
    "shrug": {"label": "Shrug", "views": {
        "front": {"angles": {"upper_arm_r": 30, "forearm_r": 62, "upper_arm_l": -30, "forearm_l": -62},
                  "slots": {"hand_r": "open", "hand_l": "open"}, "front_of": _FR + _FL},
        "three-quarter": {"angles": {"upper_arm_r": 4, "forearm_r": -78, "upper_arm_l": 6, "forearm_l": -72, "head": -7, "torso": -2},
                          "slots": {"hand_r": "open", "hand_l": "open"}, "front_of": _FR}}},
    "lean_in": {"label": "Lean in", "views": {
        "front": {"angles": {"upper_arm_l": -40, "forearm_l": -45}, "slots": {"hand_l": "open"}},
        "three-quarter": {"angles": {"torso": 4, "upper_arm_r": -8, "forearm_r": -34}, "slots": {"hand_r": "open"}}}},
    "think": {"label": "Think (hand to chin)", "views": {
        "front": {"angles": {"upper_arm_l": 14, "forearm_l": 150}, "slots": {"hand_l": "fist"}, "front_of": _FL},
        "three-quarter": {"angles": {"upper_arm_r": -14, "forearm_r": -148}, "slots": {"hand_r": "fist"}, "front_of": _FR}}},
    "both_up": {"label": "Both hands up (whoa)", "views": {
        "front": {"angles": {"upper_arm_r": 55, "forearm_r": 70, "upper_arm_l": -55, "forearm_l": -70},
                  "slots": {"hand_r": "open", "hand_l": "open"}, "front_of": _FR + _FL},
        "three-quarter": {"angles": {"upper_arm_r": -62, "forearm_r": -72, "upper_arm_l": -55, "forearm_l": -70, "torso": -3, "head": -3},
                          "slots": {"hand_r": "open", "hand_l": "open"}, "front_of": _FR}}},
}


def add_talk_poses(manifest):
    """A built character's manifest (parts.json) with every TALK_POSES gesture its rig lacks (and its action). -> names added."""
    import copy
    added = []
    for ch in (manifest.get("parts", {}).get("character") or {}).values():
        rig = ch.get("rig")
        if not rig:
            continue
        rig.setdefault("poses", {})
        for k, pose in TALK_POSES.items():
            if k not in rig["poses"]:
                rig["poses"][k] = copy.deepcopy(pose)
                added.append(k)
    acts = manifest.setdefault("actions", {})
    for k, pose in TALK_POSES.items():
        acts.setdefault(k, {"label": pose["label"], "fps": 0, "loop": False, "pose": k})
    return sorted(set(added))


def round_joints(pieces, parts):
    """Every limb's joint ends made round (CAP_ENDS), from the measured joints. -> new {part: RGBA}."""
    out = dict(pieces)
    for part, joint, end in CAP_ENDS:
        if part in out and joint in parts.get(part, {}).get("joints", {}):
            out[part] = round_end(out[part], parts[part]["joints"][joint], end, over=(part, joint) in OVER_ENDS)
    return out


# ---------------------------------------------------------------- the face: more eyes, brows and mouths

# A sheet made with the current prompt (layout v2) draws every face part; an older one (v1: four eyes,
# four brows, the nine lip-sync mouths) gets the others made from its own parts, in its own colors:
#   eye-happy  = the closed eye turned into an upward arc (a happy squint)
#   eye-sad, eye-angry = the half-closed eye (the brows and the mouth carry the rest)
#   brow-happy, brow-surprised = the raised brow (set higher on the face by BROW_LIFT)
#   mouth-smile (a big open smile), mouth-grin (teeth), mouth-frown, mouth-sad: drawn here, sized from
#   the character's own mouths, with their ink, inside, teeth and tongue colors; mouth-shout = mouth D, bigger.
EXTRA_EYES = ("happy", "sad", "angry")
EXTRA_BROWS = ("happy", "surprised")
EXPRESSION_MOUTHS = ("smile", "grin", "frown", "shout", "sad")
# hub batch 5: always made here (no sheet row draws them): tight = angry's pressed lips, tense = worried's small mouth
MADE_MOUTHS = ("tight", "tense")
# how far a brow state sits above (-) or below (+) the neutral brow, in the EYE's height (not the brow piece's:
# a bushy or high-arched brow piece is tall, and a lift in its own height put Gus Pellerin's brows on his bald
# scalp); every state keeps the neutral brow's bottom line, then moves by this, at most BROW_LIFT_MAX up
BROW_LIFT = {"raised": -0.25, "happy": -0.3, "surprised": -0.45, "angry": 0.12, "worried": -0.08}
BROW_LIFT_MAX = 0.5       # (eye heights) the most any brow state goes above the neutral brow's line
BROW_TOP_MAX = 1.6        # (eye heights) a state's top never above this over the neutral brow's bottom line
# where a brow sits: its bottom this far (eye heights) above the eye's top; a brow found outside the band (in the
# hair, on a bald scalp, a forehead wrinkle, a glasses rim, a moustache) is put at BROW_GAP over its eye
BROW_GAP_BAND = (-0.15, 0.9)
BROW_GAP = 0.3
BROW_ACROSS = 0.5         # (eye widths) and its middle at most this far across from its eye's
EYE_SHIFT = {"angry": 0.08, "happy": -0.05}         # and an eye state, in the eye piece's height
EYE_TILT = {"sad": 14.0, "angry": -12.0}            # a made sad / angry eye: the half-closed eye turned (degrees)


def _flat(rgba):
    a = np.array(rgba, dtype=np.float64, copy=True)
    return a / 255.0 if a.max() > 1.0 + 1e-6 else a


def rotate_rgba(rgba, deg):
    """Float RGBA turned by deg (+ = its right end up), premultiplied, grown to fit."""
    a = _flat(rgba)
    pre = np.concatenate([a[..., :3] * a[..., 3:4], a[..., 3:4]], axis=2)
    out = np.stack([ndi.rotate(pre[..., c], deg, reshape=True, order=1, mode="constant", cval=0.0) for c in range(4)], axis=2)
    out = np.clip(out, 0.0, 1.0)
    al = out[..., 3:4]
    return np.concatenate([np.where(al > 1e-4, out[..., :3] / np.maximum(al, 1e-4), 0.0), al], axis=2)


def _arc_middle_low(rgba):
    """Is a curved line's middle lower than its ends (a U), from its alpha?"""
    a = _flat(rgba)[..., 3] > 0.5
    cols = np.where(a.any(axis=0))[0]
    if cols.size < 6:
        return False
    ys = np.arange(a.shape[0])[:, None]
    mid = lambda cs: float((ys * a[:, cs]).sum() / max(1, a[:, cs].sum()))   # noqa: E731
    k = max(2, cols.size // 6)
    ends = (mid(cols[:k]) + mid(cols[-k:])) / 2
    centre = mid(cols[cols.size // 2 - k // 2: cols.size // 2 + k // 2 + 1])
    return centre > ends + 1.0


def _mouth_colors(pieces):
    """The character's mouth colors: ink (lines), inside (the dark of an open mouth), teeth, tongue."""
    ink, _ = _ink_and_line(pieces.get("mouth-x", pieces["mouth-a"]))
    d = _flat(pieces["mouth-d"])
    op = d[..., 3] > 0.6
    px = d[..., :3][op]
    lum = px.mean(axis=1)
    teeth = np.median(px[lum >= np.percentile(lum, 92)], axis=0) if px.size else np.array([0.97, 0.95, 0.92])
    r, g, b = px[:, 0], px[:, 1], px[:, 2]
    pinkish = (r > 0.6) & (g > 0.25) & (g < 0.7) & (b > 0.25) & (b < 0.75) & (r - g > 0.15)
    tongue = np.median(px[pinkish], axis=0) if pinkish.sum() > 10 else np.array([0.88, 0.45, 0.5])
    darkred = (lum > float(np.mean(ink)) + 0.06) & (lum < 0.45) & (r > b)
    inside = np.median(px[darkred], axis=0) if darkred.sum() > 10 else np.array([0.42, 0.1, 0.14])
    return {"ink": np.asarray(ink, float), "inside": inside, "teeth": teeth, "tongue": tongue}


def _line_thickness(rgba):
    a = _flat(rgba)[..., 3] > 0.5
    runs = [int(a[:, x].sum()) for x in range(a.shape[1]) if a[:, x].any()]
    return float(np.median(runs)) if runs else 3.0


def _draw_mouth(kind, hw, colors, line, ss=3):
    """A drawn expression mouth, hw = half its width in px, line = the outline's width -> float RGBA."""
    H = int(np.ceil(hw * (1.25 if kind in ("smile", "grin") else 0.75))) + 2 * line + 4
    W = int(np.ceil(2 * hw)) + 2 * line + 4
    hs, ws = H * ss, W * ss
    yy, xx = np.mgrid[0:hs, 0:ws].astype(np.float64)
    x = (xx - ws / 2) / (hw * ss)
    lw = line * ss
    rgb = np.zeros((hs, ws, 3))
    alpha = np.zeros((hs, ws))
    if kind in ("smile", "grin"):
        top0, depth = 0.3, (1.0 if kind == "smile" else 0.55)
        oy = top0 * hw * ss + lw + 2 * ss
        y = (yy - oy) / (hw * ss)
        inside = (np.abs(x) <= 1) & (y >= -top0 + 0.1 * (1 - x ** 2)) & (y <= -top0 + depth * (1 - x ** 2))
        edt = ndi.distance_transform_edt(np.pad(inside, 1))[1:-1, 1:-1]
        alpha[inside] = 1.0
        if kind == "smile":
            rgb[inside] = colors["inside"]
            teeth = inside & (y <= -top0 + 0.1 * (1 - x ** 2) + 0.2)
            rgb[teeth] = colors["teeth"]
            tongue = inside & (((x / 0.5) ** 2 + ((y - (-top0 + 0.78)) / 0.22) ** 2) <= 1)
            rgb[tongue] = colors["tongue"]
        else:
            rgb[inside] = colors["teeth"]
            mid = -top0 + 0.1 * (1 - x ** 2) + 0.5 * (depth - 0.1) * (1 - x ** 2)
            rgb[inside & (np.abs(y - mid) * hw * ss < 0.35 * lw)] = colors["ink"]
        rgb[inside & (edt <= lw)] = colors["ink"]
    elif kind in ("tight", "tense"):
        # tight: pressed lips, a flat line whose corners turn down; tense: a small line with a little wobble
        oy = 0.5 * hw * ss + lw + 2 * ss
        y = (yy - oy) / (hw * ss)
        centre = (0.16 * x ** 4) if kind == "tight" else (0.09 * np.sin(2.5 * np.pi * x))
        thick = lw * (1.35 if kind == "tight" else 1.0)
        line_px = (np.abs(x) <= 1) & (np.abs(y - centre) * hw * ss <= thick / 2)
        cy = 0.16 if kind == "tight" else 0.09 * np.sin(2.5 * np.pi)
        ends = ((np.hypot(x - 1, y - cy) * hw * ss <= thick / 2) | (np.hypot(x + 1, y - (0.16 if kind == "tight" else -cy)) * hw * ss <= thick / 2))
        mask = line_px | ends
        alpha[mask] = 1.0
        rgb[mask] = colors["ink"]
    else:                                                       # frown / sad: a line arching up in the middle
        bow = 0.42 if kind == "frown" else 0.6
        oy = bow * hw * ss + lw + 2 * ss
        y = (yy - oy) / (hw * ss)
        centre = -bow * (1 - x ** 2)
        line_px = (np.abs(x) <= 1) & (np.abs(y - centre) * hw * ss <= lw / 2)
        ends = ((np.hypot(x - 1, y) * hw * ss <= lw / 2) | (np.hypot(x + 1, y) * hw * ss <= lw / 2))
        mask = line_px | ends
        alpha[mask] = 1.0
        rgb[mask] = colors["ink"]
    out = np.concatenate([rgb, alpha[..., None]], axis=2)
    ys, xs = np.nonzero(alpha)
    out = out[max(0, ys.min() - 2 * ss): ys.max() + 2 * ss, max(0, xs.min() - 2 * ss): xs.max() + 2 * ss]
    return resize_rgba(out, 1.0 / ss)


def face_extras(pieces):
    """The face parts a sheet did not draw, made from the ones it did (see the block comment above).
    -> (pieces with every eye, brow and mouth state, the list of parts made here)."""
    out = dict(pieces)
    made = []

    def put(name, rgba):
        if name not in out:
            out[name] = rgba
            made.append(name)

    closed = _flat(pieces["eye-closed"])
    put("eye-happy", closed[::-1].copy() if _arc_middle_low(closed) else closed)
    # the eye piece is the right eye (screen left; the left one is drawn mirrored): its outer corner is on the left
    put("eye-sad", rotate_rgba(pieces["eye-half"], EYE_TILT["sad"]))        # the outer corner droops
    put("eye-angry", rotate_rgba(pieces["eye-half"], EYE_TILT["angry"]))    # the inner corner pulls down
    put("brow-happy", _flat(pieces["brow-raised"]))
    put("brow-surprised", _flat(pieces["brow-raised"]))
    if any(f"mouth-{m}" not in out for m in EXPRESSION_MOUTHS):
        colors = _mouth_colors(pieces)
        wd = float(np.asarray(pieces["mouth-d"]).shape[1])
        wx = float(np.asarray(pieces["mouth-x"]).shape[1])
        line = max(2, int(round(_line_thickness(pieces["mouth-x"]) * 0.9)))
        put("mouth-smile", _draw_mouth("smile", 1.0 * wd, colors, line))          # twice mouth D's width
        put("mouth-grin", _draw_mouth("grin", 0.85 * wd, colors, line))
        put("mouth-frown", _draw_mouth("frown", 0.6 * wx, colors, line))
        put("mouth-sad", _draw_mouth("sad", 0.45 * wx, colors, line))
        put("mouth-shout", resize_rgba(_flat(pieces["mouth-d"]), 1.45))
    if any(f"mouth-{m}" not in out for m in MADE_MOUTHS):
        colors = _mouth_colors(pieces)
        wx = float(np.asarray(pieces["mouth-x"]).shape[1])
        line = max(2, int(round(_line_thickness(pieces["mouth-x"]) * 0.9)))
        put("mouth-tight", _draw_mouth("tight", 0.42 * wx, colors, line))
        put("mouth-tense", _draw_mouth("tense", 0.3 * wx, colors, line))
    return out, made


def _gray(rgba, under=(255.0, 255.0, 255.0)):
    a = np.asarray(rgba, dtype=np.float64)
    if a.max() > 1.5:
        a = a / 255.0
    rgb = a[..., :3] * a[..., 3:4] + np.asarray(under)[None, None, :] / 255.0 * (1 - a[..., 3:4])
    return rgb @ np.array([0.299, 0.587, 0.114])


def _ncc(img, tpl):
    """Normalized cross-correlation of a template over an image ('valid' positions)."""
    th, tw = tpl.shape
    if th >= img.shape[0] or tw >= img.shape[1] or th < 3 or tw < 3:
        return None
    t = tpl - tpl.mean()
    tn = math.sqrt(float((t * t).sum()))
    if tn < 1e-6:
        return None
    num = fftconvolve(img, t[::-1, ::-1], mode="valid")
    ones = np.ones_like(tpl)
    s1 = fftconvolve(img, ones, mode="valid")
    s2 = fftconvolve(img * img, ones, mode="valid")
    var = np.maximum(s2 - s1 * s1 / tpl.size, 1e-9)
    return num / (np.sqrt(var) * tn)


def _best(img, tpl_rgba, region, under, scales, mirror=False, allow=None):
    """The best match of a part whose CENTER lies in a region [x0, y0, x1, y1] of the face (and, with
    `allow`, on a True pixel of it: where the face was drawn): (score, center x, center y, scale)."""
    a = np.asarray(tpl_rgba, dtype=np.float64)
    if mirror:
        a = a[:, ::-1]
    best = (-1.0, 0.0, 0.0, 1.0)
    for s in scales:
        sy, sx = (s, s) if not isinstance(s, tuple) else s       # (sy, sx): a far eye in three-quarter is narrower
        t = ndi.zoom(a, (sy, sx, 1), order=1)
        th, tw = t.shape[:2]
        x0 = max(0, int(round(region[0] - tw / 2)))
        y0 = max(0, int(round(region[1] - th / 2)))
        x1 = min(img.shape[1], int(round(region[2] + tw / 2)))
        y1 = min(img.shape[0], int(round(region[3] + th / 2)))
        r = _ncc(img[y0:y1, x0:x1], _gray(t, under))
        if r is None:
            continue
        if allow is not None:
            cy0, cx0 = y0 + th // 2, x0 + tw // 2
            ok = np.zeros(r.shape, bool)
            sub = allow[cy0:cy0 + r.shape[0], cx0:cx0 + r.shape[1]]
            ok[:sub.shape[0], :sub.shape[1]] = sub
            if not ok.any():
                continue
            r = np.where(ok, r, -1.0)
        k = int(np.argmax(r))
        yy, xx = divmod(k, r.shape[1])
        if r.flat[k] > best[0]:
            best = (float(r.flat[k]), x0 + xx + tw / 2.0, y0 + yy + th / 2.0, float(sy))
    return best


def face_drawn(face_ref, head, grow=0.05):
    """Where the face was drawn on the reference head: the head with its face minus the blank head (the
    same drawing, aligned within a few pixels), so hair, ears, a helmet are never mistaken for an eye.
    -> a bool map in face_ref's pixels (grown by `grow` of its width), or None when the two do not line up."""
    f, h = _flat(face_ref), _flat(head)
    fm, hm = f[..., 3] > 0.5, h[..., 3] > 0.5
    fy0, fy1, fx0, fx1 = _rows(fm)
    hy0, hy1, hx0, hx1 = _rows(hm)
    fc, hc = f[fy0:fy1 + 1, fx0:fx1 + 1], h[hy0:hy1 + 1, hx0:hx1 + 1]
    H, W = min(fc.shape[0], hc.shape[0]), min(fc.shape[1], hc.shape[1])
    if abs(fc.shape[0] - hc.shape[0]) > 0.08 * H or abs(fc.shape[1] - hc.shape[1]) > 0.08 * W:
        return None                                        # drawn at another size: not the same drawing
    best = None
    for dy in range(-6, 7):
        for dx in range(-6, 7):
            a = fc[max(0, dy):H + min(0, dy), max(0, dx):W + min(0, dx)]
            b = hc[max(0, -dy):H + min(0, -dy), max(0, -dx):W + min(0, -dx)]
            n, m = min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1])
            a, b = a[:n, :m], b[:n, :m]
            both = (a[..., 3] > 0.5) & (b[..., 3] > 0.5)
            if not both.any():
                continue
            err = float(np.abs(a[..., :3] - b[..., :3]).max(axis=2)[both].mean() + ((a[..., 3] > 0.5) ^ (b[..., 3] > 0.5)).mean())
            if best is None or err < best[0]:
                best = (err, dy, dx, a, b)
    if best is None or best[0] > 0.2:
        return None
    _err, dy, dx, a, b = best
    d = np.abs(a[..., :3] - b[..., :3]).max(axis=2) * ((a[..., 3] > 0.5) & (b[..., 3] > 0.5))
    feat = ndi.binary_opening(d > 0.3, iterations=1)
    if feat.sum() < 0.004 * feat.size:
        return None
    feat = ndi.binary_dilation(feat, iterations=max(2, int(grow * W)))
    out = np.zeros(fm.shape, bool)
    oy, ox = fy0 + max(0, dy), fx0 + max(0, dx)
    out[oy:oy + feat.shape[0], ox:ox + feat.shape[1]] = feat[:out.shape[0] - oy, :out.shape[1] - ox]
    return out


def _runs(cols, gap=3):
    """Runs of filled columns (a profile > 0) joined over gaps of up to `gap`: [(x0, x1, weight)]."""
    xs = np.where(cols > 0)[0]
    out = []
    for x in xs:
        if out and x - out[-1][1] <= gap:
            out[-1][1] = x
            out[-1][2] += cols[x]
        else:
            out.append([x, x, float(cols[x])])
    return [tuple(r) for r in out]


def side_from_front(face_ref, head, near):
    """The three-quarter face from the front one: the two reference heads are drawn at one size, so the
    eyes, brows and mouth sit at the front's heights (near["y"], near["brow_y"], near["mouth_y"]); across,
    they are where the face was drawn on this head at those heights (face_drawn: the face minus the blank
    head, so a three-quarter eye that looks nothing like the front one is still found, and hair, an ear
    or a helmet never are). -> find_face's answer, or None (then the usual search runs)."""
    feat = face_drawn(face_ref, head, grow=0.0)
    if feat is None:
        return None
    fm, hm = _mask(face_ref), _mask(head)
    fy0, fy1, fx0, fx1 = _rows(fm)
    hy0, hy1, hx0, hx1 = _rows(hm)
    fw, fh = fx1 - fx0, fy1 - fy0
    eh = max(3.0, near.get("eye_h", 0.06) * fh)

    def band(yf, half):
        y = fy0 + yf * fh
        rows = feat[int(max(0, y - half)):int(min(feat.shape[0], y + half + 1))]
        return y, rows.sum(axis=0)

    ey, cols = band(near["y"], 0.5 * eh)
    runs = sorted(_runs(cols), key=lambda r: -r[2])[:2]
    if len(runs) < 2 or min(r[1] - r[0] for r in runs) < 0.03 * fw:
        return None
    eyes = sorted(((r[0] + r[1]) / 2.0, ey) for r in runs)
    by, bcols = band(near.get("brow_y", near["y"] - 0.1), 0.35 * eh)
    bruns = _runs(bcols)
    brows = []
    for ex, _ in eyes:
        near_runs = [r for r in bruns if r[0] - 0.6 * fw * near.get("eye_w", 0.17) <= ex <= r[1] + 0.6 * fw * near.get("eye_w", 0.17)]
        brows.append(((min(near_runs, key=lambda r: abs((r[0] + r[1]) / 2 - ex))[0] + min(near_runs, key=lambda r: abs((r[0] + r[1]) / 2 - ex))[1]) / 2.0
                       if near_runs else ex, by))
    my, mcols = band(near.get("mouth_y", near["y"] + 0.2), 0.45 * eh)
    mruns = _runs(mcols)
    mx = eyes[0][0] + 0.6 * (eyes[1][0] - eyes[0][0])
    if mruns:
        best = max(mruns, key=lambda r: r[2])
        mx = (best[0] + best[1]) / 2.0

    def to_head(x, y):
        return [round(hx0 + (x - fx0) / max(1, fw) * (hx1 - hx0), 1), round(hy0 + (y - fy0) / max(1, fh) * (hy1 - hy0), 1)]

    k = (hx1 - hx0) / max(1, fw)
    return {"eyes": [to_head(*e) for e in eyes], "brows": [to_head(*b) for b in brows], "mouth": to_head(mx, my),
            "scale": round(near["s"] * k, 4), "found": True, "method": "from the front face and where this face was drawn",
            **({"mouth_scale": near["mouth_k"]} if near.get("mouth_k") else {}),
            **{k_: near[k_] for k_ in ("brow_k", "lips_k") if near.get(k_)}}


def find_face(face_ref, head, eye, brow, mouth, view="front", min_score=0.45, near=None):
    """Where the eyes, brows and mouth go on a blank head, from the same head drawn with its face.
    -> ({"eyes": [[x, y], [x, y]], "brows": [...], "mouth": [x, y], "scale": s, "found": bool}) in the
    blank head's pixels; `found` False = the usual proportions were used.
    `near` (the front view's result["ref"]: its eyes' height on the head and their size on the sheet)
    narrows the three-quarter search to the same band and size: the two reference heads are drawn
    at one scale, so a side eye is never matched in the hair or under a hat."""
    fm, hm = _mask(face_ref), _mask(head)
    fy0, fy1, fx0, fx1 = _rows(fm)
    hy0, hy1, hx0, hx1 = _rows(hm)
    img = _gray(face_ref)
    fa = np.asarray(face_ref, dtype=np.float64)
    if fa.max() > 1.5:
        fa = fa / 255.0
    core = fa[int(fy0 + 0.45 * (fy1 - fy0)):int(fy0 + 0.6 * (fy1 - fy0)), int(fx0 + 0.35 * (fx1 - fx0)):int(fx0 + 0.65 * (fx1 - fx0))]
    skin = tuple(np.median(core[core[..., 3] > 0.5][:, :3], axis=0) * 255.0) if core.size and (core[..., 3] > 0.5).any() else (230, 190, 160)
    fw, fh = fx1 - fx0, fy1 - fy0
    ew = _rows(_mask(eye))[3] - _rows(_mask(eye))[2]
    target = 0.17 * fw
    base = target / max(1.0, ew)
    if near and view != "front":
        side = side_from_front(face_ref, head, near)
        if side is not None:
            return side
    scales = [base * f for f in np.geomspace(0.55, 1.8, 11)]
    band = [fx0, fy0 + 0.2 * fh, fx1, fy0 + 0.75 * fh]
    if near:
        scales = [near["s"] * f for f in np.geomspace(0.78, 1.28, 7)]
        band = [fx0, fy0 + (near["y"] - 0.12) * fh, fx1, fy0 + (near["y"] + 0.12) * fh]
    e1 = _best(img, eye, band, skin, scales)
    found = e1[0] >= min_score
    if found:
        s = e1[3]
        tw = s * np.asarray(eye).shape[1]
        # the other eye: same height, not where the first one is
        if view == "front":
            left = e1[1] < fx0 + fw / 2
            reg = [e1[1] + 0.8 * tw, e1[2] - 0.5 * tw, fx1, e1[2] + 0.5 * tw] if left else [fx0, e1[2] - 0.5 * tw, e1[1] - 0.8 * tw, e1[2] + 0.5 * tw]
            e2 = _best(img, eye, reg, skin, [s * 0.9, s, s * 1.1], mirror=True)
        else:
            reg = [e1[1] + 0.45 * tw, e1[2] - 0.5 * tw, fx1, e1[2] + 0.5 * tw]
            far = [(s, s * 0.78), (s, s * 0.9), (s * 0.92, s * 0.7), (s, s)]
            e2 = _best(img, eye, reg, skin, far)
            if e2[0] < min_score * 0.7:
                reg = [fx0, e1[2] - 0.5 * tw, e1[1] - 0.45 * tw, e1[2] + 0.5 * tw]
                e2 = _best(img, eye, reg, skin, far)
        if e2[0] < min_score * 0.6:
            found = False
    if not found:
        if near and view != "front":
            return _side_from_near(hm, near, (hx1 - hx0) / max(1, fw))   # Snowy Studio
        return _proportional(hm, view)
    eyes = sorted([e1, e2], key=lambda e: e[1])
    sizes = {}
    if view == "front":
        fixed = _eyes_on_skin(img, fa, eye, skin, eyes, min_score, brow, mouth)
        if fixed is not None:
            eyes, s, sizes = fixed
            tw = s * np.asarray(eye).shape[1]
    eh = s * np.asarray(eye).shape[0]
    brows = []
    for i, e in enumerate(eyes):
        # just above the eye (a forehead wrinkle, the hair or a bald scalp's shine higher up is never a brow)
        reg = [e[1] - 0.5 * tw, e[2] - 2.0 * eh, e[1] + 0.5 * tw, e[2] - 0.2 * eh]
        sc = [s * 0.8, s, s * 1.2] if (view == "front" or i == 0) else [(s, s * 0.78), (s, s * 0.9), s]
        b = _best(img, brow, reg, skin, sc, mirror=(i == 1 and view == "front"))
        brows.append(b if b[0] >= min_score * 0.6 else (0, e[1], e[2] - 1.3 * eh, s))
    if view == "front" and abs(brows[0][2] - brows[1][2]) > 0.4 * eh:
        # a face is level: a brow matched lower or higher than its pair takes the better match's height
        good = max(brows, key=lambda b: b[0])
        brows = [(b[0], b[1], good[2], b[3]) for b in brows]
    mx = (eyes[0][1] + eyes[1][1]) / 2 if view == "front" else eyes[0][1] + 0.6 * (eyes[1][1] - eyes[0][1])
    reg = [mx - 0.8 * tw, eyes[0][2] + 1.2 * eh, mx + 0.8 * tw, fy0 + 0.97 * fh]
    mo = _best(img, mouth, reg, skin, [s * 0.8, s, s * 1.25] + ([(s, s * 0.9)] if view != "front" else []))
    mk = 1.0
    if view == "front" and "lips_k" not in sizes:      # lips measured on the face: their size is known
        # 15 Dec 2026 (Rowan Hale): an image tool may draw the mouths as the lower face with its beard, zoomed far more
        # than the eyes. At the eyes' size such a mouth matched only the chin (0.34) and was drawn tiny there; at its
        # own size it matches the beard (0.54). A clearly better match at a bigger size gives the mouth its own scale.
        wide = _best(img, mouth, [mx - 1.0 * tw, eyes[0][2] + 1.2 * eh, mx + 1.0 * tw, fy0 + 0.97 * fh], skin,
                     [s * f for f in (2.5, 3.0, 3.5, 4.0, 4.5)])   # only a whole lower face: plain lips keep the eyes' size
        if wide[0] >= max(min_score, mo[0] + 0.12):
            mo, mk = wide, wide[3] / s
    if mo[0] < min_score * 0.6:
        mo = (0, mx, eyes[0][2] + 0.55 * (fy1 - eyes[0][2]) * 0.6, s)

    def to_head(x, y):
        return [round(hx0 + (x - fx0) / max(1, fw) * (hx1 - hx0), 1), round(hy0 + (y - fy0) / max(1, fh) * (hy1 - hy0), 1)]

    k = (hx1 - hx0) / max(1, fw)
    return {"eyes": [to_head(e[1], e[2]) for e in eyes], "brows": [to_head(b[1], b[2]) for b in brows],
            "mouth": to_head(mo[1], mo[2]), "scale": round(s * k, 4), "found": True,
            **({"mouth_scale": round(float(mk), 3)} if mk != 1.0 else {}),
            **{k_: round(v_, 3) for k_, v_ in sizes.items()},
            "ref": {**{k_: round(v_, 3) for k_, v_ in sizes.items()},"s": round(float(s), 5), "y": round(float(((eyes[0][2] + eyes[1][2]) / 2 - fy0) / max(1, fh)), 4),
                    "brow_y": round(float(((brows[0][2] + brows[1][2]) / 2 - fy0) / max(1, fh)), 4),
                    "mouth_y": round(float((mo[2] - fy0) / max(1, fh)), 4),
                    "eye_h": round(float(eh / max(1, fh)), 4), "eye_w": round(float(tw / max(1, fw)), 4),
                    **({"mouth_k": round(float(mk), 3)} if mk != 1.0 else {})},
            "scores": {"eyes": [round(eyes[0][0], 2), round(eyes[1][0], 2)], "mouth": round(mo[0], 2)}}


def _eyes_on_skin(img, fa, eye, skin, eyes, min_score, brow=None, mouth=None):
    """16 Dec 2026 (Ysolde Ashmere, Gemini): the sheet's eyes were drawn big with heavy lashes and the reference face's
    eyes small and plain, so the best "eye" was the nose and the other one landed in the hair: one eye in the middle of
    the face. A front face is symmetric: when the two eyes are not either side of the face's own skin (its centre, at one
    height), each eye is looked for again in its own half of the skin, in the skin's upper half. -> (eyes, scale) or None
    (the eyes were fine, or the search found no better pair)."""
    rgb = fa[..., :3] * 255.0
    on = (fa[..., 3] > 0.5) & (np.abs(rgb - np.asarray(skin)).max(axis=2) < 28)
    ys, xs = np.nonzero(on)
    if len(xs) < 200:
        return None
    sx0, sx1 = np.percentile(xs, 3), np.percentile(xs, 97)
    sy0, sy1 = np.percentile(ys, 2), np.percentile(ys, 98)
    sw, sh = sx1 - sx0, sy1 - sy0
    cx = (sx0 + sx1) / 2
    (_, xa, ya, _), (_, xb, yb, _) = eyes
    sym = xa < cx - 0.1 * sw and xb > cx + 0.1 * sw and abs((xa + xb) / 2 - cx) < 0.12 * sw and abs(ya - yb) < 0.1 * sw
    if sym:
        return None
    # the eyes are the two holes in the skin either side of its centre, at one height, in its upper half (an eye and
    # its brow touching are one hole: the eye is its lower part)
    holes = ndi.binary_fill_holes(on) & ~on
    lab, n = ndi.label(holes)
    found = []
    for k, sl in enumerate(ndi.find_objects(lab)):
        m = lab[sl] == k + 1
        if m.sum() < max(20, 0.0005 * sw * sh):
            continue
        rows = np.nonzero(m.any(axis=1))[0]
        lo = m[int(rows[0] + 0.4 * (rows[-1] - rows[0] + 1)):]
        yy, xx = np.nonzero(lo)
        if not len(xx):
            continue
        y0 = sl[0].start + int(rows[0] + 0.4 * (rows[-1] - rows[0] + 1))
        # its width is the dark lash line and iris, never the eyeshadow round it (that made every face part 1.7x big)
        sub = rgb[sl][int(rows[0] + 0.4 * (rows[-1] - rows[0] + 1)):]
        dark = lo & (sub.mean(axis=2) < 120)
        dx = np.nonzero(dark)[1]
        wid = (np.percentile(dx, 98) - np.percentile(dx, 2) + 1) if len(dx) >= 8 else xx.max() - xx.min() + 1
        up = m[:int(rows[0] + 0.4 * (rows[-1] - rows[0] + 1))] & (rgb[sl][:int(rows[0] + 0.4 * (rows[-1] - rows[0] + 1))].mean(axis=2) < 120)
        ux = np.nonzero(up)[1]
        bw_ = (np.percentile(ux, 98) - np.percentile(ux, 2) + 1) if len(ux) >= 8 else 0.0
        found.append((sl[1].start + xx.mean(), y0 + yy.mean(), wid, bw_, sl))
    best = None
    for a_ in found:
        for b_ in found:
            if not (a_[0] < cx - 0.08 * sw and b_[0] > cx + 0.08 * sw):
                continue
            if abs(a_[1] - b_[1]) > 0.06 * sw or abs((a_[0] + b_[0]) / 2 - cx) > 0.08 * sw:
                continue
            if not (sy0 + 0.1 * sh < (a_[1] + b_[1]) / 2 < sy0 + 0.6 * sh) or not 0.6 <= a_[2] / max(1, b_[2]) <= 1.6:
                continue
            if best is None or (a_[1] + b_[1]) < (best[0][1] + best[1][1]):
                best = (a_, b_)
    if best is None:
        return None
    ew = max(1.0, _rows(_mask(eye))[3] - _rows(_mask(eye))[2])
    d = best[1][0] - best[0][0]
    w = float(np.clip(np.mean([best[0][2], best[1][2]]), 0.45 * d, 0.75 * d))   # an eye is about half the gap between eyes
    s = w / ew
    pair = [(min_score, best[0][0], best[0][1], s), (min_score, best[1][0], best[1][1], s)]
    # the brows and the lips measured on the same face: an image tool draws them at another size than the eyes
    sizes = {}
    bwm = np.mean([best[0][3], best[1][3]])
    if bwm >= 0.4 * d and brow is not None:
        sizes["brow_k"] = float(np.clip(bwm / (s * max(1.0, _rows(_mask(brow))[3] - _rows(_mask(brow))[2])), 0.7, 2.0))
    ey = (best[0][1] + best[1][1]) / 2
    lips = [f for f in found if abs(f[0] - cx) < 0.1 * sw and f[1] > ey + 0.9 * d and f[1] < ey + 2.2 * d]
    if lips and mouth is not None:
        lw = max(f[2] for f in lips)
        if 0.6 * d <= lw <= 1.6 * d:
            sizes["lips_k"] = float(np.clip(lw / (s * max(1.0, _rows(_mask(mouth))[3] - _rows(_mask(mouth))[2])), 0.7, 2.0))
    return pair, s, sizes


def _side_from_near(hm, near, k):
    """Snowy Studio: the three-quarter face from the front one when it is not found on its reference head: the
    front's eye, brow and mouth heights and its feature size, across where a face sits in three-quarter."""
    y0, y1, x0, x1 = _rows(hm)
    h, w = y1 - y0, x1 - x0
    ey = y0 + near["y"] * h
    by = y0 + near.get("brow_y", near["y"] - 0.07) * h
    my = y0 + near.get("mouth_y", near["y"] + 0.14) * h
    ex = [x0 + 0.48 * w, x0 + 0.76 * w]
    return {"eyes": [[ex[0], ey], [ex[1], ey]], "brows": [[ex[0], by], [ex[1], by]], "mouth": [x0 + 0.66 * w, my],
            "scale": round(float(near["s"]) * k, 4), "found": False, "method": "the front face's heights and size"}


def _proportional(hm, view):
    """The usual cartoon proportions on the head's skull (the head without its neck)."""
    y0, y1, x0, x1 = _rows(hm)
    hj = head_joints(hm)
    chin = hj["chin"][1]
    sk = chin - y0
    w = x1 - x0
    if view == "front":
        ex = [x0 + 0.36 * w, x0 + 0.64 * w]
        mx = x0 + 0.5 * w
    else:
        ex = [x0 + 0.52 * w, x0 + 0.78 * w]
        mx = x0 + 0.68 * w
    ey = y0 + 0.52 * sk
    return {"eyes": [[ex[0], ey], [ex[1], ey]], "brows": [[ex[0], ey - 0.13 * sk], [ex[1], ey - 0.13 * sk]],
            "mouth": [mx, y0 + 0.82 * sk], "scale": None, "found": False}


# ---------------------------------------------------------------- the rig

def _r(p):
    return [round(float(p[0]), 1), round(float(p[1]), 1)]


HIP_REACH = (0.72, 0.8)   # hand on hip: the fist's target at least this share of the arm's reach from the shoulder (else lowered to the second)


def hand_on_hip_target(J, size):
    """Where the fist goes for Hand on hip (torso-front coordinates): under the shoulder at the waist. When
    that is so close to the shoulder that the arm must fold flat (a long arm, a big fist: the elbow comes up
    level with the shoulder and the arm lies across the chest), the target moves down the body's side
    until it is HIP_REACH[1] of the reach away, never below the hip joint, so the elbow points out and down."""
    tj = J["torso-front"]
    tw, th = size["torso-front"]
    sx, sy = tj["shoulder_r"]
    x, y = sx - 0.02 * tw, tj["waist"][1] - 0.04 * th
    fist = size["hand-fist"]
    reach = (math.hypot(*np.subtract(J["upper-arm"]["top"], J["upper-arm"]["bottom"]))
             + math.hypot(*np.subtract(J["forearm"]["top"], J["forearm"]["bottom"]))
             + math.hypot(fist[0] / 2 - J["hand-fist"]["wrist"][0], fist[1] / 2 - J["hand-fist"]["wrist"][1]))
    if math.hypot(x - sx, y - sy) < HIP_REACH[0] * reach:
        want = HIP_REACH[1] * reach
        hip_line = tj["waist"][1] + (J["hips"]["hip_r"][1] - J["hips"]["waist"][1])
        y = min(sy + math.sqrt(max(0.0, want * want - (x - sx) ** 2)), hip_line)
    return [round(x, 1), round(y, 1)]


def brow_offset(state, h, size):
    """How far a brow state's piece is drawn below (+) or above (-) the brow bone, in the face parts' own pixels
    (the eye, brow and mouth pieces share one scale): its bottom on the neutral brow's bottom line, then
    BROW_LIFT eye heights (at most BROW_LIFT_MAX up); its top never more than BROW_TOP_MAX over that line (a very
    tall arch comes down instead: never up on the scalp). `h` and `size` are the DRAWN heights (drawn_size; a
    piece's margin is the same on every side)."""
    eh = float((size.get("eye-open") or [0, h])[1])
    hn = float((size.get("brow-neutral") or [0, h])[1])
    lift = max(-BROW_LIFT_MAX, float(BROW_LIFT.get(state, 0.0))) * eh
    d = (hn - h) / 2.0 + lift                      # the same bottom line, then the lift
    top_over_line = h - lift                       # its top's height above the neutral bottom line
    if top_over_line > BROW_TOP_MAX * eh:          # a very tall arch: lowered until its top is at the limit
        d += top_over_line - BROW_TOP_MAX * eh
    return d


def seat_brows(face_v, size):
    """`size`: the DRAWN [w, h] of "eye-open" and "brow-neutral" (drawn_size).
    The brows of one view (find_face's answer, in the head's pixels) put just above their eyes: a brow whose
    bottom is not within BROW_GAP_BAND eye heights of its eye's top, or that is more than BROW_ACROSS eye widths
    across from it, sits BROW_GAP over the eye instead (hair, a bald scalp's wrinkles, glasses or a moustache
    never move a brow). -> (face_v with brows, the list of brows moved: "r", "l")."""
    if not face_v or not face_v.get("eyes") or not face_v.get("brows"):
        return face_v, []
    s = float(face_v.get("scale") or 0.0)
    if s <= 0 or "eye-open" not in size or "brow-neutral" not in size:
        return face_v, []
    ew, eh = size["eye-open"][0] * s, size["eye-open"][1] * s
    bh = size["brow-neutral"][1] * s
    out, moved = [], []
    for side, (ex, ey), (bx, by) in zip(("r", "l"), face_v["eyes"], face_v["brows"]):
        gap = (ey - eh / 2.0) - (by + bh / 2.0)
        ok_y = BROW_GAP_BAND[0] * eh <= gap <= BROW_GAP_BAND[1] * eh
        ok_x = abs(bx - ex) <= BROW_ACROSS * ew
        if not ok_y:
            by = ey - eh / 2.0 - BROW_GAP * eh - bh / 2.0
        if not ok_x:
            bx = ex
        if not (ok_x and ok_y):
            moved.append(side)
        out.append([round(float(bx), 1), round(float(by), 1)])
    # 16 Dec 2026 (Torvin Ashby): both brows found toward the middle of the face (38 px apart over eyes 72 px apart)
    # overlapped as one bar on the forehead: brows much closer together than the eyes sit right over their eyes
    if len(out) == 2 and len(face_v["eyes"]) == 2:
        ed = abs(face_v["eyes"][1][0] - face_v["eyes"][0][0])
        if ed > 0 and abs(out[1][0] - out[0][0]) < 0.8 * ed:
            out = [[round(float(face_v["eyes"][i][0]), 1), out[i][1]] for i in range(2)]
            moved = sorted(set(moved) | {"r", "l"})
        # brows drawn about as wide as the eyes are apart meet in the middle: narrower, to 88 % of the eyes' distance
        bw = size["brow-neutral"][0] * s
        if ed > 0 and bw > 0.94 * ed:
            return {**face_v, "brows": _level(out, eh), "brow_scale": round(0.88 * ed / bw, 3)}, moved
    return {**face_v, "brows": _level(out, eh)}, moved


def _level(out, eh):
    if len(out) == 2 and abs(out[0][1] - out[1][1]) > 0.25 * eh:
        y = max(out[0][1], out[1][1])                  # level: the one nearer its eye
        out = [[out[0][0], y], [out[1][0], y]]
    return out



def feather_mouths(pieces, inner=0.65, outer=1.0):
    """16 Dec 2026 (Rowan Hale): mouths drawn as the lower face with its beard (find_face's mouth_scale) are pasted over
    the head's own beard and chin; their straight edges showed as a box (a line under the nose, one down the cheek in
    three-quarter). Each one fades out toward its edges (an oval: whole inside `inner`, gone at `outer`), so only the
    lips and the beard right round them are drawn and the head's own beard shows around them."""
    out = dict(pieces)
    for p, rgba in pieces.items():
        if not p.startswith("mouth-"):
            continue
        a = np.asarray(rgba, dtype=np.float64)
        if a.max() > 1.0 + 1e-6:
            a = a / 255.0
        a = a.copy()
        al = a[..., 3]
        ys, xs = np.nonzero(al > 0.5)
        if ys.size < 20:
            continue
        cy, cx = (ys.min() + ys.max()) / 2.0, (xs.min() + xs.max()) / 2.0
        ry, rx = max(1.0, (ys.max() - ys.min()) / 2.0), max(1.0, (xs.max() - xs.min()) / 2.0)
        yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
        d = np.sqrt(((yy - cy) / ry) ** 2 + ((xx - cx) / rx) ** 2)
        t = np.clip((outer - d) / (outer - inner), 0.0, 1.0)
        a[..., 3] = al * (t * t * (3 - 2 * t))
        out[p] = a
    return out


def _brow_scale(f):
    """A brow drawn wider than its place (seat_brows' brow_scale): narrower, so the two brows never meet. brow_k: the
    brows drawn at another size than the eyes (measured on the face, find_face)."""
    k = float(f.get("brow_scale") or 1.0)
    b = float(f.get("brow_k") or 1.0)
    return {} if k == 1.0 and b == 1.0 else {"scale": [round(k * b, 3), round(b, 3)]}


def _lips_scale(view, k):
    """Lips drawn at another size than the eyes (measured on the face): the mouth bone at their size."""
    k = float(k)
    return {"scale": [round(k, 3), round(k, 3)]} if view == "front" else {"scale": [round(0.9 * k, 3), round(k, 3)]}


def _mouth_scale(view, mk):
    """The mouth bone's scale: its own size when the mouths were drawn at another zoom than the eyes (find_face)."""
    k = float(mk or 1.0)
    if view == "front":
        return {} if k == 1.0 else {"scale": [round(k, 3), round(k, 3)]}
    # a mouth drawn as the lower face (k > 1) is a front view: in three-quarter it is narrowed more, to the face's width
    return {"scale": [round((0.72 if k != 1.0 else 0.9) * k, 3), round(k, 3)]}


def build_rig(parts, face, name="Character", feature_scale=None, about=None):
    """parts: {part: {"size": [w, h], "joints": {…}}} (measure(), or a Freestyle design's own joints);
    face: {"front": find_face(…), "side": find_face(…)}; feature_scale: the eyes', brows' and mouth's
    scale when the face search did not give one. -> a caparison.rig/1 dict (pieces named by part)."""
    for p in JOINTS:
        if p not in parts:
            raise RigBuildError(f"missing part {p}")
        for j in JOINTS[p]:
            if j not in parts[p].get("joints", {}):
                raise RigBuildError(f"{p}: no {j} joint")
    J = {p: parts[p]["joints"] for p in parts}
    size = {p: parts[p]["size"] for p in parts}
    fscale = {}
    for v in ("front", "side"):
        fs = (face.get(v) or {}).get("scale")
        fscale[v] = float(fs or feature_scale or 1.0)

    pieces = {}
    for p in parts:
        if p.startswith("face-"):
            continue
        e = {}
        if p.startswith("hand-"):
            e = {"pivot": _r(J[p]["wrist"]), "aim": 90}
        if p.startswith("shin-"):
            e = {"contacts": [_r(J[p]["heel"]), _r(J[p]["toe"])]}
        if p == "thigh" and parts[p].get("edges"):
            e = {**e, "edges": parts[p]["edges"]}
        pieces[p] = e
    hpj = J["hips"]
    if hpj.get("crotch") and hpj["crotch"] < size["hips"][1] - 2:
        # the hips end just below the crotch (drawn as shorts, their leg hems would cross the thighs); `fade` is the
        # band above that cut where, facing away, rig-core ends them in an opaque V over the legs (12 Dec 2026: no
        # see-through fade any more; the name is kept for older builds)
        pieces["hips"] = {"clip": [0, 0, size["hips"][0], round(hpj["crotch"], 1)],
                          "fade": round(max(3.0, 0.12 * size["hips"][1]), 1)}
    for p in parts:
        if p.startswith(("eye-", "brow-", "mouth-")):
            pieces[p] = {"scale": round(fscale["front"], 4)}
            st = p.split("-", 1)[1]
            w, h = size[p]
            if p.startswith("brow-"):
                drawn = {q: parts[q].get("drawn") or size[q] for q in ("eye-open", "brow-neutral") if q in parts}
                d = brow_offset(st, (parts[p].get("drawn") or size[p])[1], drawn)
                if abs(d) > 0.05:                      # this state sits higher or lower on the face (piece px, + = down)
                    pieces[p]["pivot"] = [round(w / 2, 1), round(h / 2 - d, 1)]
            elif p.startswith("eye-") and EYE_SHIFT.get(st):
                pieces[p]["pivot"] = [round(w / 2, 1), round(h / 2 - EYE_SHIFT[st] * h, 1)]

    # a child on a mirrored piece (the left arm and leg reuse the right one, mirrored about its pivot):
    # its `at` is mirrored about the parent's pivot x, because rig_pose mirrors only the picture
    def legs(view):
        hp = J["hips"]
        shin = "shin-front" if view == "front" else "shin-side"
        bones = []
        for side, hip in (("r", hp["hip_r"]), ("l", hp["hip_l"])):
            at = list(hip)
            if view != "front":
                c = hp["waist"][0]
                at = [c + (hip[0] - c) * side_spread, hip[1]]
            flip = side == "l" and view == "front"
            lean = _axis(J["thigh"]["top"], J["thigh"]["bottom"])            # a thigh drawn leaning hangs straight at rest
            # facing us the legs stand a little apart (they read as glued together straight): each thigh splayed out by
            # LEG_SPLAY (screen left is + for the leg on screen left), its shin turned back so the foot stays flat
            out = (LEG_SPLAY if side == "r" else -LEG_SPLAY) if view == "front" else 0.0
            rot = (-lean if flip else lean) + out
            bones.append({"id": f"thigh_{side}", "parent": "pelvis", "at": _r(at), "piece": "thigh", "pivot": _r(J["thigh"]["top"]),
                          **({"rot": round(rot, 2)} if abs(rot) > 0.5 else {}),
                          **({"mirror": True} if flip else {})})
            kb = J["thigh"]["bottom"]
            if flip:
                kb = [2 * J["thigh"]["top"][0] - kb[0], kb[1]]
            bones.append({"id": f"shin_{side}", "parent": f"thigh_{side}", "at": _r(kb), "piece": shin, "pivot": _r(J[shin]["top"]),
                          **({"rot": round(-out, 2)} if out else {}), **({"mirror": True} if flip else {})})
        return bones

    def arms(torso, side, view):
        sh = J[torso]["shoulder_r" if side == "r" else "shoulder_l"]
        flip = side == "l"
        ua, fa = J["upper-arm"], J["forearm"]
        el = ua["bottom"] if not flip else [2 * ua["top"][0] - ua["bottom"][0], ua["bottom"][1]]
        wr = fa["bottom"] if not flip else [2 * fa["top"][0] - fa["bottom"][0], fa["bottom"][1]]
        # the rest pose: the upper arm splayed 5 degrees out, the forearm 3 degrees back in, whatever angle the
        # pieces were drawn at on the sheet (ChatGPT often draws an arm leaning): every pose's angles then
        # start from the same straight-hanging arm, so a bend always folds the elbow the same way
        a_u, a_f = _axis(ua["top"], ua["bottom"]), _axis(fa["top"], fa["bottom"])
        rot_u, rot_f = 5 + a_u, -3 + (a_f - a_u)
        if flip:
            rot_u, rot_f = -rot_u, -rot_f
        m = {"mirror": True} if flip else {}
        return [
            {"id": f"upper_arm_{side}", "parent": "torso", "at": _r(sh), "piece": "upper-arm", "pivot": _r(ua["top"]), "rot": round(rot_u, 2), **m},
            {"id": f"forearm_{side}", "parent": f"upper_arm_{side}", "at": _r(el), "piece": "forearm", "pivot": _r(fa["top"]),
             "rot": round(rot_f, 2), **m},
            {"id": f"hand_{side}", "parent": f"forearm_{side}", "at": _r(wr), "slot": "hand", **m},
        ]

    def face_bones(head, v):
        f = face.get(v) or {}
        hj = J[head]
        w, h = size[head]
        lh = parts[head].get("long_hair") if drawn_neck else None
        clip_h = round(lh + CHIN_MARGIN * h, 1) if lh is not None else (h if drawn_neck else round(hj["chin"][1], 1))
        bones = [{"id": "face", "parent": "head", "at": _r(hj["neck"]), "piece": head, "pivot": _r(hj["neck"]),
                  "clip": [0, 0, w, clip_h]}]
        eyes, brows, mouth = f["eyes"], f["brows"], f["mouth"]
        far = {} if v == "front" else {"scale": [0.78, 1]}
        bones += [{"id": "eye_r", "parent": "head", "at": _r(eyes[0]), "slot": "eye"},
                  {"id": "eye_l", "parent": "head", "at": _r(eyes[1]), "slot": "eye", **({"mirror": True} if v == "front" else far)},
                  {"id": "brow_r", "parent": "head", "at": _r(brows[0]), "slot": "brow", **_brow_scale(f)},
                  {"id": "brow_l", "parent": "head", "at": _r(brows[1]), "slot": "brow", **({"mirror": True} if v == "front" else far), **_brow_scale(f)},
                  {"id": "mouth", "parent": "head", "at": _r(mouth), "slot": "mouth", **(_mouth_scale(v, f.get("mouth_scale")) if f.get("mouth_scale") or not f.get("lips_k") else _lips_scale(v, f["lips_k"]))}]
        if v == "side":
            for b in bones[1:]:
                b.setdefault("scale", [1, 1])
                b["scale"] = [round(b["scale"][0] * fscale["side"] / fscale["front"], 4), round(b["scale"][1] * fscale["side"] / fscale["front"], 4)]
        return bones

    _thigh_top_w = max(4.0, size["thigh"][0] - 2 * ps.rc.PAD)   # the thigh's width (its piece less the cut margin)
    # 12 Dec 2026 (Vince): in three-quarter the legs stand SIDE_SPREAD of their front spacing apart; under a torso much
    # wider than that (a loose shirt) they are spread further, so the trousers below the hem are not a pinched waist
    side_spread = SIDE_SPREAD
    _half = abs(J["hips"]["hip_r"][0] - J["hips"]["waist"][0])
    _tw = max(4.0, size["torso-side"][0] - 2 * ps.rc.PAD)
    for _ in range(3):
        _psx = float(np.clip((2 * side_spread * _half + _thigh_top_w) / max(1.0, size["hips"][0]), 0.55, 0.8))
        need = (SIDE_LEGS_UNDER * _tw - _thigh_top_w) / max(1.0, 2 * _half * _psx)
        side_spread = float(np.clip(need, SIDE_SPREAD, SIDE_SPREAD_MAX))
    drawn_neck = bool(parts["torso-front"].get("neck_drawn")) and "seat" in J["head-front"] and "seat" in J["head-side"]
    neck_piece = not drawn_neck and "top" in J.get("neck", {})
    views = {}
    for v, torso, head in (("front", "torso-front", "head-front"), ("three-quarter", "torso-side", "head-side")):
        fv = "front" if v == "front" else "side"
        hp = J["hips"]
        pel = {"id": "pelvis", "piece": "hips", "pivot": _r([hp["waist"][0], (hp["hip_r"][1] + hp["hip_l"][1]) / 2])}
        if v == "front" and "clip" in pieces.get("hips", {}):
            # facing us the legs can stand apart (nothing under the crotch to fade into): the clip, without the fade
            pel["clip"] = list(pieces["hips"]["clip"])
        if v != "front":
            # the hips are drawn facing the camera: in three-quarter they are narrowed to the legs' outer
            # span there (never wider than 0.8), so their bottom edge always lies over the thighs (no ledge).
            # Hub batch 6: rig-core hipWiden draws the piece back out to the torso's width for that view (the
            # legs' joints stay here), so the shorts never hang narrower than the jacket
            half = abs(hp["hip_r"][0] - hp["waist"][0])
            span = 2 * side_spread * half + _thigh_top_w
            pel["scale"] = [round(float(np.clip(span / max(1.0, size["hips"][0]), 0.55, 0.8)), 3), 1]
        bones = [pel] + legs(v)
        bones.append({"id": "torso", "parent": "pelvis", "at": _r(hp["waist"]), "piece": torso, "pivot": _r(J[torso]["waist"])})
        if drawn_neck:      # the neck drawn on the torso: the head on top of it, its jaw on the neck's flat top
            bones.append({"id": "head", "parent": "torso", "at": _r(J[torso]["neck"]), "piece": head, "pivot": _r(J[head]["seat"])})
        elif neck_piece:    # neck behind the torso's collar, the head on top of the neck
            bones.append({"id": "neck", "parent": "torso", "at": _r(J[torso]["neck"]), "piece": "neck", "pivot": _r(J["neck"]["bottom"])})
            bones.append({"id": "head", "parent": "neck", "at": _r(J["neck"]["top"]), "piece": head, "pivot": _r(J[head]["neck"])})
        else:
            bones.append({"id": "head", "parent": "torso", "at": _r(J[torso]["neck"]), "piece": head, "pivot": _r(J[head]["neck"])})
        bones += face_bones(head, fv)
        bones += arms(torso, "r", v) + arms(torso, "l", v)
        coat = []
        if COAT_LOWER in parts:
            # hub batch 5: the lower part of a long coat or skirt hangs from the waist over the thighs (narrowed side-on)
            bones.append({"id": "coat", "parent": "pelvis", "at": _r(hp["waist"]), "piece": COAT_LOWER, "pivot": _r(J[COAT_LOWER]["waist"]),
                          **({} if v == "front" else {"scale": [0.88, 1]})})
            coat = ["coat"]
        feat = ["face", "eye_r", "eye_l", "brow_r", "brow_l", "mouth"]
        neck = ["neck"] if neck_piece else []
        # a drawn neck: the whole head (it has no neck) goes ABOVE the torso; else it goes behind and "face"
        # draws it again above its chin line
        # 9 Dec 2026: long hair on a drawn neck: the head goes behind the torso (the hair's ends hang behind the
        # shoulders) and "face" draws it again down to the chin, over the neck
        mid = (["head", "torso"] if parts[head].get("long_hair") is not None else ["torso", "head"]) if drawn_neck \
            else neck + ["head", "torso"]
        if v == "front":
            draw = ["shin_r", "shin_l", "thigh_r", "thigh_l", "pelvis"] + coat + mid + feat + \
                   ["hand_r", "forearm_r", "upper_arm_r", "hand_l", "forearm_l", "upper_arm_l"]
        else:
            draw = ["hand_l", "forearm_l", "upper_arm_l", "shin_l", "thigh_l", "shin_r", "thigh_r", "pelvis"] + coat + mid + feat + \
                   ["hand_r", "forearm_r", "upper_arm_r"]
        # the layers, back to front: the far limbs, the legs, the pelvis, the neck and the head (behind the collar),
        # the torso, then the face: the head again above its chin line ("face"), so the collar is always behind
        # the chin, and the eyes, brows and mouth; the near arm last
        views[v] = {"label": "Front" if v == "front" else "Three-quarter", "faces": "camera" if v == "front" else "side",
                    "root": [0, 600], "bones": bones, "draw": draw}

    if all(p in parts for p in BACK_PARTS) and all("neck" in J[p] for p in ("head-back", "torso-back")):
        # 4 Dec 2026: seen from behind (sheet B). The character's right side is on screen right: the r limbs hang from the
        # torso's and hips' right-hand joints and are the mirrored pieces; no face; the arms over the back
        hb, tbj = J["hips-back"], J["torso-back"]
        pel = {"id": "pelvis", "piece": "hips-back", "pivot": _r([hb["waist"][0], (hb["hip_r"][1] + hb["hip_l"][1]) / 2])}
        bones = [pel]
        for side, hip in (("r", hb["hip_l"]), ("l", hb["hip_r"])):
            flip = side == "r"
            lean = _axis(J["thigh"]["top"], J["thigh"]["bottom"])
            out = -LEG_SPLAY if flip else LEG_SPLAY                 # the r leg is on screen right from behind
            rot = (-lean if flip else lean) + out
            bones.append({"id": f"thigh_{side}", "parent": "pelvis", "at": _r(hip), "piece": "thigh", "pivot": _r(J["thigh"]["top"]),
                          **({"rot": round(rot, 2)} if abs(rot) > 0.5 else {}), **({"mirror": True} if flip else {})})
            kb = J["thigh"]["bottom"]
            if flip:
                kb = [2 * J["thigh"]["top"][0] - kb[0], kb[1]]
            shin = SHIN_BACK if SHIN_BACK in parts and "top" in J.get(SHIN_BACK, {}) else "shin-front"
            bones.append({"id": f"shin_{side}", "parent": f"thigh_{side}", "at": _r(kb), "piece": shin, "pivot": _r(J[shin]["top"]),
                          "rot": round(-out, 2), **({"mirror": True} if flip else {})})
        bones.append({"id": "torso", "parent": "pelvis", "at": _r(hb["waist"]), "piece": "torso-back", "pivot": _r(tbj["waist"])})
        bones.append({"id": "head", "parent": "torso", "at": _r(tbj["neck"]), "piece": "head-back", "pivot": _r(J["head-back"]["neck"])})
        swap = {"shoulder_r": tbj["shoulder_l"], "shoulder_l": tbj["shoulder_r"], "neck": tbj["neck"], "waist": tbj["waist"]}
        J["torso-back-swapped"] = swap
        for side in ("r", "l"):
            arm = arms("torso-back-swapped", side, "front")
            for b in arm:                       # the right arm is the mirrored one from behind
                b.pop("mirror", None)
                if side == "r":
                    b["mirror"] = True
                if b["id"].startswith("upper_arm"):
                    b["parent"] = "torso"
                    b["rot"] = -b.get("rot", 0)
                elif b["id"].startswith("forearm"):
                    b["rot"] = -b.get("rot", 0)
            ua, fa = J["upper-arm"], J["forearm"]
            if side == "r":
                arm[1]["at"] = _r([2 * ua["top"][0] - ua["bottom"][0], ua["bottom"][1]])
                arm[2]["at"] = _r([2 * fa["top"][0] - fa["bottom"][0], fa["bottom"][1]])
            else:
                arm[1]["at"] = _r(ua["bottom"])
                arm[2]["at"] = _r(fa["bottom"])
            bones += arm
        coat = []
        if COAT_LOWER in parts:
            bones.append({"id": "coat", "parent": "pelvis", "at": _r(hb["waist"]), "piece": COAT_LOWER, "pivot": _r(J[COAT_LOWER]["waist"])})
            coat = ["coat"]
        views["back"] = {"label": "Back", "faces": "camera", "away": True, "root": [0, 600], "bones": bones,
                         # the head over the torso: the back of the neck is drawn on the torso, the hair's nape over its top
                         "draw": ["shin_r", "shin_l", "thigh_r", "thigh_l", "pelvis"] + coat + ["torso", "head"] +
                                 ["hand_r", "forearm_r", "upper_arm_r", "hand_l", "forearm_l", "upper_arm_l"]}

    tw = size["torso-front"][0]
    th = size["torso-front"][1]
    tj = J["torso-front"]
    fist = size["hand-fist"]
    hip_at = hand_on_hip_target(J, size)
    poses = {
        **{k: copy.deepcopy(v) for k, v in TALK_POSES.items()},
        "point": {"label": "Point", "views": {
            "front": {"angles": {"upper_arm_l": -72, "forearm_l": -8, "head": -3}, "slots": {"hand_l": "point"}},
            "three-quarter": {"angles": {"upper_arm_r": -78, "forearm_r": -6, "torso": 2}, "slots": {"hand_r": "point"}}}},
        "open_palm": {"label": "Open palm", "views": {
            "front": {"angles": {"upper_arm_l": -24, "forearm_l": -120}, "slots": {"hand_l": "open"}, "front_of": ["forearm_l", "hand_l"]},
            "three-quarter": {"angles": {"upper_arm_r": -30, "forearm_r": -90}, "slots": {"hand_r": "open"}, "front_of": ["forearm_r", "hand_r"]}}},
        "fist": {"label": "Fist", "views": {
            "front": {"angles": {"upper_arm_l": -22, "forearm_l": -138, "torso": -1}, "slots": {"hand_l": "fist"}, "front_of": ["forearm_l", "hand_l"]},
            "three-quarter": {"angles": {"upper_arm_r": -25, "forearm_r": -105}, "slots": {"hand_r": "fist"}, "front_of": ["forearm_r", "hand_r"]}}},
        "wave": {"label": "Wave", "views": {
            "front": {"angles": {"upper_arm_l": -128, "forearm_l": -38, "head": -2}, "slots": {"hand_l": "open"},
                      "wiggle": {"forearm_l": [16, 14]}, "front_of": ["forearm_l", "hand_l"]},
            # 16 Dec 2026 (Rowan Hale): the near arm thrown up BEHIND the head read as an arm bent the wrong way; the far
            # arm raised in front of him, the elbow bent forward, reads as a wave (it stays behind the shoulder's fur)
            "three-quarter": {"angles": {"upper_arm_l": -130, "forearm_l": -40}, "slots": {"hand_l": "open"},
                              "wiggle": {"forearm_l": [14, 14]}}}},
        "hand_on_hip": {"label": "Hand on hip", "views": {
            "front": {"angles": {"upper_arm_r": 34, "forearm_r": -112}, "slots": {"hand_r": "fist"},
                      "reach": {"bones": ["upper_arm_r", "forearm_r"], "end": "hand_r", "tip": _r([fist[0] / 2, fist[1] / 2]),
                                "to": "torso", "at": hip_at, "bend": 1}},
            "three-quarter": {"angles": {"upper_arm_r": 30, "forearm_r": -104}, "slots": {"hand_r": "fist"}}}},
    }
    gait_bones = dict(GAIT_BONES)
    if COAT_LOWER in parts:
        gait_bones["coat"] = ["arm", 0.25, 0.18]         # the coat swings a little with the steps, a beat behind
    rig = {
        "schema": RIG_SCHEMA,
        "about": about or f"{name}'s cut-out rig, built by tools/autorig.py from its parts (contract 28). Units: the parts' pixels. "
                          "The three-quarter view faces right; 'r' = the character's right (screen left; the near side in three-quarter).",
        "pieces": pieces,
        "slots": {
            "eye": {"pattern": "eye-{state}", "states": [s for s in EYE_STATES if f"eye-{s}" in parts], "default": "open"},
            "brow": {"pattern": "brow-{state}", "states": [s for s in BROW_STATES if f"brow-{s}" in parts], "default": "neutral"},
            "mouth": {"pattern": "mouth-{state}", "states": [s for s in MOUTH_STATES if f"mouth-{s}" in parts], "default": "x"},
            "hand": {"pattern": "hand-{state}", "states": list(HAND_STATES) + (["grip"] if GRIP_HAND in parts else [])
                     + [p[len("hand-"):] for p in PACK_HANDS if p in parts], "default": "relaxed"},
        },
        "views": views,
        "poses": poses,
        "gaits": {"walk": {"view": "three-quarter", "frames": 32, "curves": WALK, "bones": gait_bones},
                  "run": {"view": "three-quarter", "frames": 20, "curves": RUN, "bones": gait_bones}},
        "idle": {"breathe": {"torso": 0.012, "period": 120}, "sway": {"torso": 0.8, "head": 1.2, "upper_arm_r": 1.0, "upper_arm_l": -1.0,
                                                                  **({"coat": 0.6} if COAT_LOWER in parts else {})}},
        "face": {"expressions": expressions_for(parts), "blink": ["half", "closed", "closed", "half"], "visemes": VISEMES},
    }
    # hub batch 5: the props this character always carries (a lantern): held by name in a plan's hold move, drawn from
    # its own piece (rig-core uses rig.props when the video passes no HeldProp of that name); size in rig units
    props = {}
    for p in prop_parts(parts):
        w, h = size[p]
        g = J[p].get("grip") or [w / 2, 0]
        props[p] = {"piece": p, "size": [round(w, 1), round(h, 1)], "grip": [round(g[0] / max(1, w), 3), round(min(0.4, g[1] / max(1, h) + 0.04), 3)]}
    if props:
        rig["props"] = props
    return rig


def fix_point(pt):
    """A saved joint as [x, y], or None when it is not a point (14 Dec 2026: a resized head or hips sent its `neckless`
    and `crotch` (a yes/no and a height, not points) as empty points [null, null], and the build stopped on them)."""
    if not isinstance(pt, (list, tuple)) or len(pt) != 2:
        return None
    try:
        x, y = float(pt[0]), float(pt[1])
    except (TypeError, ValueError):
        return None
    return [x, y] if np.isfinite(x) and np.isfinite(y) else None


def apply_fixes(parts, face, fixes):
    """A person's nudges ("Fix this part"): {part: {joint: [x, y]}} and {"face-front"|"face-side": {"eyes": …}}.
    A joint that is not a point (an empty one, or one whose built value is not a point: crotch, neckless) is skipped."""
    for p, js in (fixes or {}).items():
        if p in ("face-front", "face-side"):
            v = "front" if p == "face-front" else "side"
            for k, val in js.items():
                if k in ("eyes", "brows", "mouth", "scale"):
                    face.setdefault(v, {})[k] = val
            continue
        if p not in parts:
            raise RigBuildError(f"Fix this part: {p} is not a part of the rig")
        w, h = parts[p]["size"]
        for j, pt in js.items():
            if j not in parts[p]["joints"]:
                raise RigBuildError(f"Fix this part: {p} has no {j} joint")
            q = fix_point(pt)
            if q is None or fix_point(parts[p]["joints"][j]) is None:
                continue
            x, y = q
            if not (-0.25 * w <= x <= 1.25 * w and -0.25 * h <= y <= 1.25 * h):
                raise RigBuildError(f"Fix this part: the {j} of {p} is outside the part")
            parts[p]["joints"][j] = [x, y]
    return parts, face


def main(argv=None):
    import png_io
    argv = argv if argv is not None else sys.argv[1:]
    if len(argv) == 2 and argv[0] == "add-poses":
        # a built character's parts.json: the talk gestures its rig lacks (TALK_POSES) added in place
        with open(argv[1], encoding="utf-8") as fh:
            man = json.load(fh)
        added = add_talk_poses(man)
        with open(argv[1], "w", encoding="utf-8") as fh:
            json.dump(man, fh, indent=1)
        print(json.dumps({"added": added}))
        return 0
    if len(argv) == 2 and argv[0] == "plain-joints":
        # a built character's folder (…/<id>/pieces): its limb pieces rewritten without grey ball joints
        d = argv[1]
        pieces = {p: png_io.read_rgba(os.path.join(d, f"{p}.png")) for p in JOINT_ENDS if os.path.isfile(os.path.join(d, f"{p}.png"))}
        new, done = plain_joints(pieces)
        for p in done:
            png_io.write_png(os.path.join(d, f"{p}.png"), (np.clip(new[p], 0, 1) * 255).round().astype(np.uint8))
        print(json.dumps({"painted": done}))
        return 0
    if len(argv) != 2 or argv[0] != "measure":
        print(__doc__)
        return 2
    d = argv[1]
    pieces = {f[:-4]: png_io.read_rgba(os.path.join(d, f)) for f in os.listdir(d) if f.endswith(".png")}
    print(json.dumps(measure(pieces), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())


# ---------------------------------------------------------------- the back view's feet (13 Dec 2026)

HEEL_TOE_OUT = 0.25      # a back shin whose shoe reaches this share of the leg's width out on ONE side shows its toe
HEEL_SPARE = 0.20        # the heel kept: the leg's span and this share of its width (a little toe shows, pointing out)
HEEL_INK_PX = 3          # the new edge of the shoe is inked this wide


def heel_only(rgba):
    """13 Dec 2026 (Gemini: Officer Reyes, Dr. Fatima, Vince): the lower leg seen from behind was drawn with its shoe
    turned to one side (the toe out past the leg), so from behind both feet pointed at each other. The toe is turned to
    point OUT (screen left: this picture is the screen-left leg, its mirror the other): the heels meet in the middle,
    as people stand. 14 Dec 2026: the shoe is never cut any more. Cutting it back to the heel cut the front of every
    wide shoe (a sneaker seen from behind is wider than a skinny leg: Sofia and the rest), so it stays whole.
    -> (rgba, changed)."""
    a = _flat(rgba).copy()
    m = a[..., 3] > 0.5
    if not m.any():
        return a, False
    h, w = m.shape
    rows = np.where(m.any(axis=1))[0]
    y0, y1 = rows[0], rows[-1]
    H = y1 - y0 + 1
    lefts = [np.argmax(m[y]) for y in range(y0 + int(0.25 * H), y0 + int(0.6 * H))]
    rights = [w - 1 - np.argmax(m[y][::-1]) for y in range(y0 + int(0.25 * H), y0 + int(0.6 * H))]
    ll, lr = float(np.median(lefts)), float(np.median(rights))
    lw = lr - ll
    shoe = range(y0 + int(0.75 * H), y1 + 1)
    sl = min(np.argmax(m[y]) for y in shoe if m[y].any())
    sr = max(w - 1 - np.argmax(m[y][::-1]) for y in shoe if m[y].any())
    out_r, out_l = sr - lr, ll - sl
    if out_r >= HEEL_TOE_OUT * lw and out_l < 0.5 * out_r:
        # the toe drawn to the right: turned so it points out (left); the whole shoe kept
        return a[:, ::-1].copy(), True
    return a, False
