#!/usr/bin/env python3
"""The character parts sheet (contract 28): one picture with every body part of a character, cut
into rig pieces automatically. Used by "Upload rig" (a person makes the sheet in ChatGPT with the
prompt the Hub shows) and "Use OpenAI API" (the Hub makes it); tools/character_build.py rigs it.

    python3 tools/parts_sheet.py prompt [--name "Desmond"] [--look "…"] [--style "…"]   # the prompt to paste into ChatGPT
    python3 tools/parts_sheet.py cut <sheet.png> --out <dir>      # every part -> <dir>/<part>.png + <dir>/cut.json
    python3 tools/parts_sheet.py part <picture> <part> --out <dir> # one part again ("Fix this part": a new picture of it)
    python3 tools/parts_sheet.py json --out kits/libraries/parts-sheet.json   # the layout and prompts for the Hub (npm run sync-libraries)

The sheet (LAYOUT): portrait, white background, seven rows of separate parts, top to bottom:
body (2 heads with no eyes, brows or mouth; 2 torsos; hips), face reference (the 2 heads with
their face), limbs (upper arm, forearm, thigh, lower leg front, lower leg side), hands (relaxed,
point, open, fist; wrist at the top), eyes (open, half, closed, wide), brows (neutral, raised,
angry, worried) and the nine Rhubarb mouths (A-H, X). Cutting is deterministic, and made for real
ChatGPT sheets (parts drawn close or touching, uneven spacing, soft edges, cream or grey paper):

  1. off-white paper is white-balanced to white (whiten); the background is the white touching the
     border (white inside the art stays);
  2. the drawing is grouped into pieces: only pixels a pixel or two apart are one piece (a broken
     outline); everything farther apart stays apart for now;
  3. pieces are put into rows by their height on the sheet (a piece joins the band it mostly shares
     its height with): the split into the 7 rows that best matches the expected count per row wins (a
     row drawn in two lines still counts as one). Too few rows because a part of one row touches a
     part of the next (a shoe on a hand): that piece is split at the white gap between the rows;
  4. each row is made to have exactly its count (resolve_row), left to right: too many pieces → a
     far-away speck is dropped, else the two closest pieces are one part broken in two and are joined
     (an extra mark farther away is dropped); too few → the piece widest for its share of the row holds
     two parts drawn touching and is split where the drawing is thinnest between them (split_part:
     erosion to two cores side by side, then a watershed; else the emptiest column);
  5. each part is cut out with rig_cutout's un-matting (the dark outline kept, no white halo); a
     neighbour drawn close is never part of it, not even its soft edge.

A row with too few parts is refused with a plain message that names the row and what it needs,
so the person can make the sheet again or fix that part alone (`part`).
"""
import re
import argparse
import json
import os
import sys

import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import png_io  # noqa: E402
import rig_cutout as rc  # noqa: E402

SCHEMA = "caparison.parts_sheet/1"
MOUTHS = ("a", "b", "c", "d", "e", "f", "g", "h", "x")          # Rhubarb's A-H and X, lowercase (piece ids)
EXPRESSION_MOUTHS = ("smile", "grin", "frown", "shout", "sad")      # mouths for expressions, besides the nine lip-sync ones
# Layout v3 (the current prompt): eight rows, 43 parts; the torsos carry the neck and collar exactly as
# drawn (cut flat just under the chin) and the heads end at the chin, as Mira's cut-out. Layout v2: the same
# with a separate neck in row 2 (44 parts). Layout v1 (the first prompt): seven rows, 33 parts. Every one
# still cuts and builds (the face parts a sheet has no row for are made from its own: autorig.face_extras).
LAYOUT_V3 = (
    ("body", ("head-front", "head-side", "torso-front", "torso-side", "hips")),
    ("faces", ("face-front", "face-side")),
    ("limbs", ("upper-arm", "forearm", "thigh", "shin-front", "shin-side")),
    ("hands", ("hand-relaxed", "hand-point", "hand-open", "hand-fist")),
    ("eyes", ("eye-open", "eye-half", "eye-closed", "eye-wide", "eye-happy", "eye-sad", "eye-angry")),
    ("brows", ("brow-neutral", "brow-raised", "brow-angry", "brow-worried", "brow-happy", "brow-surprised")),
    ("mouths", tuple(f"mouth-{m}" for m in MOUTHS)),
    ("expressions", tuple(f"mouth-{m}" for m in EXPRESSION_MOUTHS)),
)
LAYOUT_V2 = (
    ("body", ("head-front", "head-side", "torso-front", "torso-side", "hips")),
    ("faces", ("face-front", "face-side", "neck")),
    ("limbs", ("upper-arm", "forearm", "thigh", "shin-front", "shin-side")),
    ("hands", ("hand-relaxed", "hand-point", "hand-open", "hand-fist")),
    ("eyes", ("eye-open", "eye-half", "eye-closed", "eye-wide", "eye-happy", "eye-sad", "eye-angry")),
    ("brows", ("brow-neutral", "brow-raised", "brow-angry", "brow-worried", "brow-happy", "brow-surprised")),
    ("mouths", tuple(f"mouth-{m}" for m in MOUTHS)),
    ("expressions", tuple(f"mouth-{m}" for m in EXPRESSION_MOUTHS)),
)
LAYOUT_V1 = (
    ("body", ("head-front", "head-side", "torso-front", "torso-side", "hips")),
    ("faces", ("face-front", "face-side")),
    ("limbs", ("upper-arm", "forearm", "thigh", "shin-front", "shin-side")),
    ("hands", ("hand-relaxed", "hand-point", "hand-open", "hand-fist")),
    ("eyes", ("eye-open", "eye-half", "eye-closed", "eye-wide")),
    ("brows", ("brow-neutral", "brow-raised", "brow-angry", "brow-worried")),
    ("mouths", tuple(f"mouth-{m}" for m in MOUTHS)),
)
# Hub batch 5: OPTIONAL extra parts a sheet may also have, never required (a sheet without them cuts as before):
#   hand-grip   a hand closed around a handle (the hand that holds things) — a 5th part of the hands row, or extras
#   coat-lower  the lower part of a long coat or skirt, front view, from the waist down (hangs over the thighs)
#   prop        an object the character always carries (a lantern): prop, prop-2, … in the order drawn
# They are drawn in the hands row (the grip hand) or in an optional row of extras after the last row; each extra is
# recognised by what it looks like (the hands' size and colors; the torso's colors and width), never by position.
EXTRA_PARTS = ("hand-grip", "coat-lower", "prop")
COAT_PART = "coat-lower"
_COAT_WORDS = re.compile(r"\b(coat|trench ?coat|overcoat|greatcoat|skirt|dress|gown|robe|cloak|cape|kilt|tunic|frock|habit|kimono|sari|apron|lab ?coat|duster|poncho|abaya|cassock)s?\b", re.I)


LONG_TORSO_HEADS = 1.6    # a torso this many heads tall ...
LONG_TORSO_SHAPE = 1.75   # ... and this much taller than wide hangs below the waist: it wears the whole long coat


def long_torso(pieces):
    """13 Dec 2026: the front torso was drawn with the whole long coat on it (Gemini), not cut at the waist."""
    t, h = pieces.get("torso-front"), pieces.get("head-front")
    if t is None or h is None:
        return False
    def size(a):
        m = np.asarray(a)[..., 3] > (0.5 if np.asarray(a).max() <= 1.0 else 127)
        ys, xs = np.where(m.any(axis=1))[0], np.where(m.any(axis=0))[0]
        return (ys[-1] - ys[0] + 1, xs[-1] - xs[0] + 1) if ys.size and xs.size else (0, 1)
    th, tw = size(t)
    hh, _ = size(h)
    return hh > 0 and th / hh >= LONG_TORSO_HEADS and th / max(1, tw) >= LONG_TORSO_SHAPE


def wears_coat(text):
    """True when a character's look names something that hangs below the waist (a long coat, a skirt, a dress, a robe)."""
    return bool(_COAT_WORDS.search(text or ""))
MAX_EXTRAS = 4
# 4 Dec 2026: a character is made as ONE PACK in one chat (or one OpenAI run): a model sheet (the character turned
# around), parts sheet A (PROMPT, above) and parts sheet B (EXTRAS_PROMPT: the back, the profile, more hands, a seated
# thigh), each drawn with the ones before attached, so nothing is drawn weeks later from memory and comes out different.
LAYOUT_EXTRAS = (
    ("back", ("head-back", "torso-back", "hips-back", "shin-back")),
    ("profile", ("head-profile", "face-profile")),
    ("hands-side", ("hand-side-relaxed", "hand-side-open", "hand-side-grip", "hand-side-pinch")),
    ("hands-more", ("hand-thumbs-up", "hand-ok", "hand-peace", "hand-stop")),
    ("sitting", ("thigh-sit",)),
)
EXTRAS_PARTS = tuple(p for _row, ps in LAYOUT_EXTRAS for p in ps)
# a sheet B made before 7 Dec 2026 has no lower leg from behind in its back row: cut with this one (the back view
# then shows the front lower leg, its laces and toe, as before)
LAYOUT_EXTRAS_V1 = (("back", ("head-back", "torso-back", "hips-back")),) + LAYOUT_EXTRAS[1:]
EXTRAS_ROW_WORDS = {
    "back": "row 1 (back view): head from the back, torso from the back, hips from the back, a lower leg from the back",
    "profile": "row 2 (profile): the head in side view without a face, the same with its face",
    "hands-side": "row 3 (hands from the side): relaxed, open, empty grip, pinch",
    "hands-more": "row 4 (more hands): thumbs up, OK, peace, palm out",
    "sitting": "row 5 (sitting): a thigh seen from the front while sitting",
}
LAYOUT = LAYOUT_V3
LAYOUTS = (("v3", LAYOUT_V3), ("v2", LAYOUT_V2), ("v1", LAYOUT_V1))   # a sheet is cut with the one it matches (newest first)
PARTS = tuple(p for _row, ps in LAYOUT_V3 for p in ps)          # the parts the current prompt asks for
ALL_PARTS = PARTS + ("neck",) + EXTRA_PARTS + EXTRAS_PARTS                     # every part any sheet can hold (v2's neck, hub batch 5's extras)
CORE_PARTS = tuple(p for _row, ps in LAYOUT_V1 for p in ps)     # the parts every rig needs (the rest are made when missing)
ROW_WORDS_V1 = {
    "body": "row 1 (body): head front, head three-quarter, torso front, torso three-quarter, hips",
    "faces": "row 2 (face reference): the two heads again with their face",
    "limbs": "row 3 (limbs): upper arm, forearm, thigh, lower leg front, lower leg side",
    "hands": "row 4 (hands): relaxed, pointing, open, fist",
    "eyes": "row 5 (eyes): open, half closed, closed, wide",
    "brows": "row 6 (eyebrows): neutral, raised, angry, worried",
    "mouths": "row 7 (mouths): A, B, C, D, E, F, G, H, X",
}
ROW_WORDS_V2 = {
    **ROW_WORDS_V1,
    "faces": "row 2 (face reference and neck): the two heads again with their face, and the neck",
    "eyes": "row 5 (eyes): open, half closed, closed, wide, happy, sad, angry",
    "brows": "row 6 (eyebrows): neutral, raised, angry, worried, happy, surprised",
    "expressions": "row 8 (expression mouths): big smile, grin, frown, shout, sad",
}
ROW_WORDS = {
    **ROW_WORDS_V1,
    "body": "row 1 (body): head front, head three-quarter, torso front and three-quarter (with the neck and collar), hips",
    "eyes": "row 5 (eyes): open, half closed, closed, wide, happy, sad, angry",
    "brows": "row 6 (eyebrows): neutral, raised, angry, worried, happy, surprised",
    "expressions": "row 8 (expression mouths): big smile, grin, frown, shout, sad",
}
LAYOUT_WORDS = {"v3": ROW_WORDS, "v2": ROW_WORDS_V2, "v1": ROW_WORDS_V1}
PART_WORDS = {
    # sheet B (4 Dec 2026)
    "head-back": "the head seen from the BACK (hair, ears, no face), down to the jaw line, no neck",
    "torso-back": "the torso seen from the BACK, shoulders to waist, with the back of the neck and the collar: the BACK of the clothes, with NO buttons, laces, buckles, pockets or straps crossing the chest (those are on the front only), NO SLEEVES on the torso: it ends at the shoulder seam with a smooth rounded armhole (the sleeves are drawn ONLY on the upper arms), no head, no arms, no legs",
    "hips-back": "the hips seen from the BACK, a short piece from the waistband to just below the seat",
    "shin-back": "one lower leg with its shoe seen from the BACK (the HEEL of the shoe toward the camera, no laces and no toe showing), the knee end ROUND, the same size as the front lower leg",
    "head-profile": "the head in SIDE VIEW (profile) facing RIGHT, down to the chin, no neck: only its eye, eyebrow and mouth taken away (they are separate parts); its face shows the NOSE (its tip pointing right) exactly as on the model sheet, with the hair, the ear and any hat",
    "face-profile": "the same profile head WITH its neutral face (one eye, one eyebrow, closed mouth)",
    "hand-side-relaxed": "a relaxed hand seen from the SIDE, the wrist at the top",
    "hand-side-open": "an open hand seen from the SIDE, the fingers together and straight, the wrist at the top",
    "hand-side-grip": "a hand seen from the SIDE closed in a grip around a round handle that is NOT drawn (a round hole through the fist), the wrist at the top",
    "hand-side-pinch": "a hand seen from the SIDE, the thumb and index finger pinched together as if holding a pen that is NOT drawn, the wrist at the top",
    "hand-thumbs-up": "a fist with the thumb up, the wrist at the top",
    "hand-ok": "an OK sign (the thumb and index finger in a ring, the other fingers up), the wrist at the top",
    "hand-peace": "two fingers up in a V (peace), the wrist at the top",
    "hand-stop": "an open palm facing out, the fingers together (stop, or a wave), the wrist at the top, the thumb on the LEFT side of the picture",
    "thigh-sit": "one thigh seen from the FRONT while sitting: bent toward the camera, so it looks SHORT (about a third of its standing length), both ends round, in the same trousers",
    "head-front": "the head facing the camera, down to the chin and jaw, no neck: the head of the model sheet with ONLY its eyes, eyebrows and mouth taken away (they are separate parts); its face shows one feature, the NOSE, drawn exactly as on the model sheet, with the hair, both ears and any hat",
    "head-side": "the same head in three-quarter view facing right, down to the chin (no neck): only its eyes, eyebrows and mouth taken away; its NOSE (pointing right) drawn on the face, with the ears, hair and any hat",
    "torso-front": "the torso facing the camera, shoulders to waist WITH the neck drawn IN FRONT of the collar's inside (the back of the collar shows behind the neck) and the collar exactly as on the character, NO SLEEVES on the torso: it ends at the shoulder seam with a smooth rounded armhole (the sleeves are drawn ONLY on the upper arms), no head (the neck cut flat just under the chin), no arms, no legs",
    "torso-side": "the torso in three-quarter view facing right, the same way: its neck in front of the collar's inside, cut flat just under the chin, no sleeves",
    "hips": "the hips facing the camera: a short piece from the waistband to just below the crotch (not shorts, no legs)",
    "face-front": "the front head again WITH its neutral face (eyes, eyebrows, closed mouth), same size",
    "face-side": "the three-quarter head again WITH its neutral face, same size",
    "neck": "the neck alone, a short tube in the skin color, both ends ROUND (the top goes under the chin, the bottom inside the collar)",
    "upper-arm": "one upper arm hanging straight down, shoulder to elbow, BOTH ends ROUND, with the WHOLE sleeve on it (a short sleeve covers its top and its round shoulder end)",
    "forearm": "one forearm hanging straight down, elbow to wrist, the elbow end ROUND, the sleeve cuff at the round wrist end",
    "thigh": "one thigh hanging straight down, hip to knee, BOTH ends ROUND",
    "shin-front": "one lower leg with its shoe, facing the camera, the knee end ROUND",
    "shin-side": "one lower leg with its shoe in side view, the toe pointing right, the knee end ROUND",
    "hand-relaxed": "a relaxed hand hanging down, the wrist at the top, ROUND",
    "hand-point": "a pointing hand, the wrist at the top, the index finger pointing down",
    "hand-open": "an open hand (the character's right hand), the PALM toward the viewer, fingers spread, the wrist at the top, the thumb on the LEFT side of the picture",
    "hand-fist": "a fist, the wrist at the top",
    "eye-open": "one open eye", "eye-half": "one half-closed eye", "eye-closed": "one closed eye (a curved line)",
    "eye-wide": "one wide-open eye", "eye-happy": "one happy squinting eye (an upward arc, like ^)",
    "eye-sad": "one sad eye (the upper lid drooping toward the outer corner)", "eye-angry": "one angry eye (the upper lid pulled down toward the nose)",
    "brow-neutral": "one neutral eyebrow", "brow-raised": "one raised eyebrow",
    "brow-angry": "one angry eyebrow (slanting down toward the nose)", "brow-worried": "one worried eyebrow (slanting up toward the nose)",
    "brow-happy": "one happy eyebrow (a soft high arch)", "brow-surprised": "one surprised eyebrow (a high round arch)",
    "mouth-a": "mouth A: closed lips pressed together (M, B, P)",
    "mouth-b": "mouth B: slightly open, teeth together (S, T, EE)",
    "mouth-c": "mouth C: open (EH)", "mouth-d": "mouth D: wide open (AA)", "mouth-e": "mouth E: rounded open (OH)",
    "mouth-f": "mouth F: puckered, a small O (OO, W)", "mouth-g": "mouth G: upper teeth on the lower lip (F, V)",
    "mouth-h": "mouth H: open, tongue up behind the teeth (L)", "mouth-x": "mouth X: relaxed and closed, at rest",
    "mouth-smile": "a big open smile (teeth and tongue showing, the corners up)", "mouth-grin": "a wide grin with the teeth together",
    "mouth-frown": "a frown (closed, the corners down)", "mouth-shout": "a shout (wide open, bigger than mouth D)",
    "mouth-sad": "a small sad mouth (closed, wobbly, the corners down)",
    "hand-grip": "a hand closed in a grip around a round handle that is NOT drawn (an empty curled hand, a round hole through the fist: the video draws what it holds), the wrist at the top",
    "coat-lower": "the lower part of the long coat or skirt, front view, from the waist down",
    "prop": "the object the character always carries, alone",
}

# 4 Dec 2026: every prompt of the pack starts with this, so it works with or without a picture of the character
REFERENCE = """REFERENCE: if a picture of this character is attached (a drawing, a photo or a model sheet), draw THAT character exactly: the same face, hair, body shape, clothes, colors and proportions, only cleaned up into this flat 2D animation style. If no picture is attached, design the character from the words above."""


# 12 Dec 2026: the head is copied, never redrawn (a nose left out of the sheet's heads, a hat that grew or shrank from one
# head to the next, cost hours of rigging): every prompt of the pack says so
SAME_HEAD = """SAME HEAD EVERY TIME (important, the heads are swapped while the character moves): the nose, the ears, the hair and any hat, cap, helmet or headscarf are copied from the model sheet at exactly the same shape, size and position on EVERY head in every picture (front, three-quarter, side, back and the heads with faces). A hat or cap is never bigger or smaller on one head than on another, and it sits at the same height on the head. Every head has its nose. Glasses, if the character wears them, are drawn ON every head that shows the face side (the same frames, size and place), never on the eye parts."""

PROMPT = """Create a CHARACTER PARTS SHEET for a 2D cut-out animation rig.

Character: {who}
Look: {look}
Art style: {style}

""" + REFERENCE + """ If the character's model sheet is attached, every part matches it exactly.
""" + SAME_HEAD + """

Canvas: portrait (1024 x 1536). Plain pure white background. No text, no labels, no numbers, no letters, no grid, no borders, no shadows on the background.

Draw every part SEPARATELY, all at the SAME SCALE as the whole character, in one consistent style: the same dark outline weight and the same flat colors everywhere. Every part has its dark outline ALL the way around, also where a white or light part (a white shirt sleeve, a white collar) meets the white background.
SPACING (important, the sheet is cut apart by a program): leave a clear gap of plain white, at least 30 pixels wide, between every two parts and between the rows. No part may touch or overlap another part, not even with a strand of hair, a fingertip, the tip of a shoe or an outline. Spread each row evenly across the whole width of the canvas, and keep every row on its own line.
JOINTS (important, the parts turn around them): every limb end that meets another part is drawn ROUND, a full half-circle the width of the limb, so two parts overlap smoothly when the joint bends: the shoulder and elbow ends of the upper arm, the elbow end of the forearm, the wrist (the forearm's cuff end and the top of each hand), the hip and knee ends of the thigh, and the knee end of each lower leg. The ankle stays inside the shoe. No flat or square cut ends.
COVERED JOINTS (important, bare skin makes every joint show): each round joint end is drawn in the SAME clothing as the rest of that limb, never as bare skin: the sleeve continues over the round shoulder and elbow ends of the upper arm and the elbow end of the forearm, and the trousers (or skirt lining, armor) continue over the round hip and knee ends of the thigh and the knee end of each lower leg. Only where this character truly wears no sleeve or trouser leg is that end skin. Never draw a grey or white disc, ball or circle on a joint end (no mannequin ball joints): the end is the limb's own clothing color. Each forearm ends in a cuff a little wider than the wrist, so the top of each hand tucks inside it and no wrist skin shows.
SLEEVES LIVE ON THE ARMS (important, a sleeve drawn on the torso tears away from the arm when it swings): every torso (front, three-quarter and back) is drawn WITHOUT sleeves, ending at the shoulder seam; the whole sleeve, short or long, is drawn on the upper arm, covering its round shoulder end, so the upper arm alone shows the full sleeve.
Eight rows (and an optional ninth), each read left to right:

Row 1, BODY (5 parts): 1) the head facing the camera, down to the chin and jaw, no neck: it is the row 2 head with ONLY its eyes, eyebrows and mouth taken away (those are separate parts in rows 5 to 8). Its face shows ONE feature: the NOSE, drawn in the middle of the face with the same outline, shape, size and shading as on the model sheet and in row 2. The hair, both ears and any hat stay too; 2) the same head in three-quarter view facing RIGHT, made the same way: the row 2 three-quarter head with only its eyes, eyebrows and mouth taken away, its NOSE drawn on the face (pointing right) with the ears, hair and any hat, no neck; 3) the torso facing the camera, shoulders to waist WITH the neck and collar exactly as on the character: the neck drawn IN FRONT of the collar's inside (the back of the collar shows behind the neck, the front of the collar stands around it), NO SLEEVES (the shirt body ends at the shoulder seam with a smooth rounded armhole), no head (the neck cut flat just under the chin), no arms, no legs; 4) the torso in three-quarter view facing right, the same way: its neck in front of the collar's inside, cut flat just under the chin, no sleeves; 5) the hips facing the camera: a SHORT piece from the waistband to just below the crotch (not shorts, no legs: the thighs are separate parts in row 3).
Row 2, FACE REFERENCE (2 parts): the two heads from row 1 again, the same size, now WITH their neutral face (eyes, eyebrows, the same nose, closed mouth).
Row 3, LIMBS (5 parts), each hanging straight down, each as long as on the standing character of the model sheet (the thigh about as long as the torso from the armpits to the waist, the lower leg with its shoe a little longer than the thigh): 1) one upper arm, shoulder to elbow, both ends round; 2) one forearm, elbow to wrist, the elbow end round, the sleeve cuff at the bottom and NO hand (the hands are row 4); 3) one thigh, hip to knee, both ends round; 4) one lower leg with its shoe, facing the camera, the knee end round; 5) one lower leg with its shoe in side view, the toe pointing right, the knee end round.
Row 4, HANDS (4 parts), each the character's RIGHT hand hanging beside the body as seen from the front, the wrist at the TOP (round) and the fingers toward the bottom: 1) relaxed, the back of the hand toward the viewer, the thumb on the RIGHT side of the picture; 2) pointing, the index finger pointing down, the back of the hand toward the viewer; 3) open hand, the PALM toward the viewer, fingers spread, the THUMB on the LEFT side of the picture; 4) fist.
Row 5, EYES (7 parts), ONE single eye each (never a pair of eyes), just the eye with its lids and lashes: no eyebrow, no glasses frame and no patch of skin around it, all the same size: 1) open; 2) half closed; 3) closed (a curved line); 4) wide open; 5) happy, squinting (an upward arc, like ^); 6) sad, the upper lid drooping toward the outer corner; 7) angry, the upper lid pulled down toward the nose.
Row 6, EYEBROWS (6 parts), ONE single eyebrow each (never a pair, not even for the angry and worried ones): 1) neutral; 2) raised; 3) angry, slanting down toward the nose; 4) worried, slanting up toward the nose; 5) happy, a soft high arch; 6) surprised, a high round arch.
Row 7, MOUTHS (9 parts) for lip sync, all the same size, in this order: A) closed lips pressed together (M, B, P); B) slightly open, teeth together (S, T, EE); C) open (EH); D) wide open (AA); E) rounded open (OH); F) puckered, a small O (OO, W); G) upper teeth on the lower lip (F, V); H) open with the tongue up behind the teeth (L); X) relaxed closed mouth at rest.
Row 8, EXPRESSION MOUTHS (5 parts), the same scale as row 7: 1) a big open smile, teeth and tongue showing, the corners up; 2) a wide grin, teeth together; 3) a frown, closed, the corners down; 4) a shout, wide open, bigger than mouth D; 5) a small sad mouth, closed, the corners down.
Row 9, EXTRAS (OPTIONAL: only what this character has, otherwise leave this row out): a hand closed in a grip around a round handle that is NOT drawn (an empty curled hand, a round hole through the fist: the video draws what it holds), the wrist at the top; the lower part of a long coat or skirt, front view, from the waist down, if the character wears one (only its cloth: where it is open, the gap is empty white, no trousers or legs inside); and the object the character always carries (for example a lantern), alone, at the same scale.

Nothing may be cut off by the edge of the canvas.
LAST CHECK before you finish (the rig has no other nose): look at the two heads in row 1. Each one shows its NOSE in the middle of the face, exactly like the nose of the row 2 head beside it; only the eyes, eyebrows and mouth are missing. If a row 1 head has a plain face with no nose, draw its nose on it now."""

MODEL_PROMPT = """Create a CHARACTER MODEL SHEET (a turnaround) for a 2D cut-out animated YouTube channel.

Character: {who}
Look: {look}
Art style: {style}

""" + REFERENCE + """

Canvas: landscape (1536 x 1024). Plain pure white background. No text, no labels, no numbers, no grid, no borders, no shadows.
Row 1, FULL BODY (4 drawings, all the same height, standing straight, the arms relaxed a little away from the body, the feet slightly apart): 1) facing the camera; 2) three-quarter view facing RIGHT; 3) side view (profile) facing RIGHT; 4) seen from the BACK.
Row 2, FACES (5 heads facing the camera, all the same size): neutral, happy (an open smile), surprised, angry, sad.
Every view and every face has the same nose, ears, hair and the same hat (if any) at the same size: decide them once and copy them.
The same dark outline weight and the same flat colors everywhere, and a clear gap of white between all the drawings.
This sheet is the character's look from now on: the two parts sheets that follow are drawn from it."""

EXTRAS_PROMPT = """Create a SECOND CHARACTER PARTS SHEET (the extras) for the same 2D cut-out animation rig.

Character: {who}
Match the attached pictures EXACTLY (the model sheet and the first parts sheet): the same character, the same style, colors and outline weight, and the SAME SCALE as the parts on the first parts sheet (a hand here is the size of a hand there). Nothing new about the character: only new views and new hands.
""" + SAME_HEAD + """
SIZE (important, the parts are fitted onto the first sheet's parts): draw every part at EXACTLY the size it has on the first parts sheet, never bigger: the back of the head exactly as tall as the front head there, the back of the torso exactly as wide as the front torso there, the back of the hips as wide as the hips there, the lower leg from behind as long as the lower leg there, the profile head as tall as the three-quarter head there, each hand the size of a hand there. This sheet has fewer parts, so the rows will NOT fill the canvas: leave the extra space plain white and never enlarge the parts to fill it.

Canvas: portrait (1024 x 1536). Plain pure white background. No text, no labels, no numbers, no letters, no grid, no borders, no shadows on the background.
SPACING (important, the sheet is cut apart by a program): leave a clear gap of plain white, at least 30 pixels wide, between every two parts and between the rows. No part may touch or overlap another part. Spread each row evenly across the whole width of the canvas, and keep every row on its own line.
JOINTS: every end that meets another part is drawn ROUND and in the limb's own clothing (never a grey or white disc, never bare skin unless the character wears no sleeve or trouser there); each hand's wrist is round at the top.
Five rows, each read left to right:

Row 1, BACK VIEW (4 parts): 1) """ + "{head_back}" + """; 2) {torso_back}; 3) {hips_back}; 4) {shin_back}.
Row 2, PROFILE (2 parts): 1) {head_profile}; 2) {face_profile}.
Row 3, HANDS FROM THE SIDE (4 parts): 1) {hand_side_relaxed}; 2) {hand_side_open}; 3) {hand_side_grip}; 4) {hand_side_pinch}.
Row 4, MORE HANDS (4 parts), each the character's RIGHT hand drawn HANGING like the hands on the first sheet: the wrist at the TOP and the fingers (and the thumb) pointing DOWN, the rig turns them the right way up; the OK, peace and palm-out hands show the PALM with the THUMB on the LEFT side of the picture: 1) {hand_thumbs_up}; 2) {hand_ok}; 3) {hand_peace}; 4) {hand_stop}.
Row 5, SITTING (1 part): {thigh_sit}.

Nothing may be cut off by the edge of the canvas."""

PART_PROMPT = """Redraw ONE part of the character in the attached parts sheet, in exactly the same style, colors, outline weight and scale: {what}.
Plain pure white background, the part alone and centered with a wide margin of white all around it (nothing touches the edge), no text, no shadow."""

TORSO_PROMPT = """Redraw the TWO TORSOS of the character in the attached parts sheet ({who}), in exactly the same style, colors, outline weight and scale, side by side on one picture, left to right:
1) the torso facing the camera, shoulders to waist, WITH the neck drawn IN FRONT of the collar's inside (the back of the collar shows behind the neck, the front of the collar stands around it), the neck cut flat just under the chin, NO SLEEVES (it ends at the shoulder seam with a smooth rounded armhole), no head, no arms, no legs;
2) the same torso in three-quarter view facing RIGHT, the same way: its neck in front of the collar's inside, cut flat just under the chin, no sleeves.
The neck is the same width and skin color as on the character, long enough to reach under the jaw. The collar is exactly as on the character.
Plain pure white background, a clear gap of white at least 30 pixels wide between the two torsos and around them (nothing touches the edge), no text, no labels, no shadow."""

CONCEPT_PROMPT = """Full-body character design for a 2D animated YouTube channel: {who}. {look}
Art style: {style}. Standing in a relaxed neutral pose, facing the camera, the whole body visible from head to shoes, on a plain white background, no text."""

GROUP_FRAC = 0.002      # pixels closer than about twice this fraction of the width are one piece (a broken outline)
MIN_AREA_FRAC = 0.00003  # smaller marks are specks (dust, JPEG noise)
JOIN_FRAC = 0.02        # in a row with too many pieces, pieces this close (fraction of the width) may be one part
SPECK_FRAC = 0.05       # a piece under this share of the row's typical part, away from everything, is a speck
SPLIT_MIN_FRAC = 0.15   # each half of a split keeps at least this share of the piece
VALLEY_FRAC = 0.35      # a column this empty (share of the lower of the two sides' tallest columns) between two touching parts is a cut
SPLIT_WIDE = 1.4        # only a piece this many times wider than the row's other parts may hold two parts
SPLIT_PART_AREA = 0.35  # each half of a split is at least this share of the row's typical part area
SPLIT_PART_WIDTH = 0.45  # and this share of its typical width (a split never makes a sliver to fill a count)
PAPER_MIN = 170         # paper lighter than this (darkest channel) is white-balanced to pure white


class SheetError(ValueError):
    """A sheet that cannot be cut: the message names the row or part and what to do (plain words)."""


def prompt(name=None, look=None, style=None):
    who = (name or "the character").strip()
    return PROMPT.format(who=who, look=(look or "as described by the channel's cast card").strip(),
                         style=(style or "flat 2D cartoon with clean dark outlines, matching the channel's style images").strip())


def model_prompt(name=None, look=None, style=None):
    """The pack's first picture: the character turned around (front, three-quarter, profile, back) and five faces."""
    return MODEL_PROMPT.format(who=(name or "the character").strip(), look=(look or "as described by the channel's cast card").strip(),
                               style=(style or "flat 2D cartoon with clean dark outlines, matching the channel's style images").strip())



# ---------------------------------------------------------------- the same pack for Gemini (12 Dec 2026)
# Google's own advice for Gemini image prompts (docs.cloud.google.com › Gemini image generation best practices): say what
# the picture is FOR and the camera / framing first; describe what you want rather than what you do not ("an empty white
# background", not "no labels"); name each earlier picture ("Image 1 is …"); keep-clauses for what must not change; set
# the aspect ratio. OpenAI's (learn.chatgpt.com › image generation): purpose and constraints, refer to references by order,
# repeat what must stay fixed. The ChatGPT texts above already do the second; these turn them into the first.
GEMINI_LEAD = {
    "model": ("Purpose: the reference model sheet of an ORIGINAL cartoon character for a 2D cut-out animated YouTube channel. "
              "Format: one flat 2D vector-style illustration, landscape 3:2 (choose 3:2 if the tool asks), seen straight on like a "
              "technical drawing, even studio light with no cast shadows.\n\n"),
    "sheet": ("Purpose: a PRODUCTION parts sheet for a 2D cut-out animation rig; a program cuts every drawing out of it, so the "
              "layout, the order of the parts and the white space between them must be exact. Format: one flat 2D vector-style "
              "illustration, portrait 2:3 (choose 2:3 if the tool asks), seen straight on, even light with no cast shadows. "
              "Image 1 is the model sheet made earlier in this chat: copy the character from it.\n\n"),
    "extras": ("Purpose: the second PRODUCTION parts sheet of the same rig; a program cuts every drawing out of it. Format: one "
               "flat 2D vector-style illustration, portrait 2:3 (choose 2:3 if the tool asks), seen straight on, even light with "
               "no cast shadows. Image 1 is the model sheet and Image 2 is the first parts sheet, both made earlier in this chat.\n\n"),
}
GEMINI_SWAPS = [
    ("Plain pure white background. No text, no labels, no numbers, no letters, no grid, no borders, no shadows on the background.",
     "The background is plain pure white and empty: the canvas holds only the drawings, with no writing of any kind, no frames and no grid lines."),
    ("Plain pure white background. No text, no labels, no numbers, no grid, no borders, no shadows.",
     "The background is plain pure white and empty: the canvas holds only the drawings, with no writing of any kind, no frames and no grid lines."),
    ("Match the attached pictures EXACTLY (the model sheet and the first parts sheet)", "Match Image 1 and Image 2 EXACTLY"),
    ("the SAME SCALE as the parts on the first parts sheet", "the SAME SCALE as the parts on Image 2"),
    ("If the character's model sheet is attached, every part matches it exactly.", "Every part matches Image 1 exactly."),
    ("No flat or square cut ends.", "Every one of these ends is a smooth half-circle."),
]
GEMINI_KEEP = {
    "model": "\nKeep these the same in every drawing: the face, the NOSE, the ears, the hair, the headscarf or hat (same size), the glasses, the clothes, the colors and the outline weight.",
    "sheet": "\nKeep from Image 1, unchanged: the face shape, the NOSE, the ears, the hair, the hat (same size and height), the clothes, the colors, the outline weight and the proportions. Check before you finish: every head has its nose (the row 1 heads too: only their eyes, eyebrows and mouth are left off), and the hat is the same size on every head.",
    "extras": "\nKeep from Image 1 and Image 2, unchanged: the NOSE, the ears, the hair, the hat (same size and height), the clothes, the colors, the outline weight and the size of every part. Check before you finish: every head has its nose, and the hat is the same size on every head.",
}


# 13 Dec 2026 (Dr. Fatima): Gemini lost the details of the long ChatGPT text: the heads in a 2 x 2 block beside the
# torsos, a hand drawn on the forearm, glasses on the heads AND around every eye, no nose on a row 1 head, sheet B's hands
# twice the size and its thumbs up lying on its side. Its sheets get their own prompts: short lines, every row with its
# count and what it must NOT hold, and a check list it goes through before it shows the picture.
GEMINI_SHEET = """Purpose: a PRODUCTION parts sheet for a 2D cut-out animation rig. A program cuts every drawing out of it, so the layout, the order of the drawings and the white space between them must be exactly as written here. Format: one flat 2D vector-style illustration, portrait 2:3 (choose 2:3 if the tool asks), seen straight on, even light, no cast shadows.

Image 1 is the model sheet made earlier in this chat. Copy the character from it: the same face, NOSE, ears, hair, headscarf or hat, glasses, clothes, colors, outline weight and proportions.
Character: {who}. Look: {look}. Art style: {style}.

THE LAYOUT
- Exactly 9 rows, one under the other, top to bottom.
- Each row is ONE straight line of drawings, left to right. Never stack two drawings inside a row. Never put drawings in a 2 x 2 block. Never put two rows side by side.
- At least 30 pixels of empty white between any two drawings and between the rows. Nothing touches anything.
- Every drawing at the same scale as the character in Image 1 (a hand here is as big as her or his hand there).
- Every drawing has its dark outline all the way round, white clothes too.
- The background is plain pure white and empty: only the drawings, no writing, no frames, no grid.

ROW BY ROW (draw exactly this many drawings in each row)
Row 1, 5 drawings in one line:
 1. The head from the front, down to the chin, no neck. Copy the front head of row 2 and erase ONLY its eyes, eyebrows and mouth. Everything else stays exactly where it is: the NOSE in the middle of the face (the same nose lines as in row 2, never erased), the hair, headscarf or hat, the ears (only where they show: never on top of a headscarf or hat) and the glasses if the character wears them. The face is skin with only the nose (and the glasses) on it.
 2. The same head in three-quarter view facing right, made the same way: the row 2 three-quarter head with only its eyes, eyebrows and mouth erased; its NOSE (pointing right) stays.
 3. The torso from the front: shoulders to waist, the neck on top cut flat just under the chin. NO sleeves (it ends at the shoulder seam), no arms, no head, no legs. A long coat, dress or robe is cut at the waist here too: its lower part is drawn alone in row 9.
 4. The same torso in three-quarter view facing right, no sleeves. The armholes are the color of the clothes: no grey or white disc, ball or circle at the shoulders.
 5. The hips from the front: a short piece from the waistband to just below the crotch, no legs.
Row 2, 2 drawings: the two heads of row 1 again at the same size, now with their full neutral face.
Row 3, 5 drawings, each hanging straight down, every round end in the clothing color:
 1. Upper arm, shoulder to elbow, with the whole sleeve, both ends round.
 2. Forearm, elbow to wrist, ending in the sleeve cuff. NO hand on it: the cuff is the end.
 3. Thigh, hip to knee, both ends round.
 4. Lower leg with its shoe, from the front. Its TOP (the knee end) is a full round half-circle of trouser cloth, never cut flat.
 5. Lower leg with its shoe from the side, the toe pointing right. Its TOP is a full round half-circle too.
Row 4, 4 drawings: the character's RIGHT hand alone (no sleeve, no arm), the wrist round at the TOP, the fingers pointing DOWN:
 1. relaxed, the back of the hand toward us, the thumb on the right;  2. pointing down with the index finger;  3. open, the PALM toward us, the thumb on the left;  4. a fist.
Row 5, 7 drawings: ONE single eye each, the bare eye only (the eyelids, lashes and eyeball): no glasses frame, NO eyebrow and no line above the eye, no skin around it, all the same size. The feeling is shown by the eyelid alone: open; half closed; closed (a curved line); wide open; happy (an upward arc like ^); sad (the upper lid sloping down toward the outer corner); angry (the upper lid sloping down toward the nose).
Row 6, 6 drawings: ONE single eyebrow each, never a pair, not even for angry and worried: neutral; raised; angry (slanting down toward the nose); worried (slanting up toward the nose); happy (a soft high arch); surprised (a high round arch). Exactly 6 eyebrow strokes in this row, no small marks beside them.
Row 7, 9 drawings: mouths for lip sync, all the same size, in this order: A closed lips pressed together; B slightly open, teeth together; C open; D wide open; E rounded open (OH); F puckered small O; G upper teeth on the lower lip; H open, tongue up behind the teeth; X relaxed and closed.
Row 8, 5 drawings: expression mouths at the same scale: a big open smile; a wide grin with the teeth together; a frown; a shout, wider than D; a small sad mouth.
Row 9, 1 to 3 drawings: 1. a hand closed around a round handle that is NOT drawn: the fingers curl around an EMPTY round hole you can see through (white inside), like a hand holding an invisible broom stick, the wrist at the top (always); 2. only if the character wears a long coat, skirt, dress or robe: its lower part alone, from the waist down, front view. Draw ONLY the cloth of the coat (or skirt): where the coat is open, the gap between its two sides is empty white. NO trousers, legs or shirt inside it; 3. only if the character always carries an object: that object alone.

CHECK BEFORE YOU SHOW THE PICTURE (go through every line; if one is not true, fix the picture first):
- The rows have 5, 2, 5, 4, 7, 6, 9 and 5 drawings, then row 9, each row one straight line, no 2 x 2 block anywhere.
- A long coat, dress or robe: the torsos stop at the waist and its lower part is in row 9.
- Count the noses in row 1: there are TWO, one on each head. Neither head has eyes, eyebrows or a mouth.
- The forearm in row 3 ends at the cuff with NO hand.
- The torsos have no sleeves; the sleeves are only on the arm drawings.
- Glasses are only on the heads; the eyes in row 5 have no frames and no eyebrow lines.
- Row 6 has 6 single eyebrows, no pair.
- The lower legs in row 3 have round tops.
- The grip hand in row 9 has a round empty hole you can see through.
- The coat piece in row 9 (if any) has nothing inside its opening: no trousers.
- No grey or white balls on any joint end.
- No drawing touches another, and nothing is cut off by the edge."""

GEMINI_EXTRAS = """Purpose: the SECOND production parts sheet of the same rig. A program cuts every drawing out of it and fits it onto the first parts sheet. Format: one flat 2D vector-style illustration, portrait 2:3 (choose 2:3 if the tool asks), seen straight on, even light, no cast shadows.

Image 1 is the model sheet and Image 2 is the first parts sheet, both made earlier in this chat. Character: {who}. Copy everything from them: the same NOSE, ears, hair, headscarf or hat, glasses, clothes, colors and outline weight. Nothing new about the character, only new views and new hands.

SIZE (the most important rule of this sheet)
- Every drawing is EXACTLY as big as the same thing in Image 2, never bigger. A hand here is as big as a hand in row 4 of Image 2. The back of the head is as tall as the front head in Image 2. The back of the torso is as wide as the front torso there.
- This sheet has fewer drawings, so it will have a lot of empty white: leave it empty. Never make the drawings bigger to fill the page.

THE LAYOUT
- Exactly 5 rows, one under the other. Each row is ONE straight line of drawings, left to right. Never stack drawings inside a row.
- At least 30 pixels of empty white between any two drawings. Nothing touches anything.
- Every drawing has its dark outline all the way round. The background is plain pure white and empty: no writing, no frames, no grid.

ROW BY ROW
Row 1, 4 drawings: 1. the head from the BACK (hair, headscarf or hat, the ears only where they show, no face), down to the jaw line, no neck; 2. the torso from the BACK, shoulders to waist with the back of the neck and the collar, NO sleeves. It is the BACK of the clothes: NO buttons, laces, zips, buckles, pockets, badges or straps crossing the chest (those are on the front only); straps only where they really go over the back; 3. the hips from the BACK, a short piece from the waistband to just below the seat; 4. one lower leg with its shoe from the BACK (the heel toward us), the knee end round.
Row 2, 2 drawings: 1. the head in SIDE view facing right, down to the chin, no neck, WITH its nose (and glasses if worn), NO eye, NO eyebrow, NO mouth; 2. the same side head with its neutral face.
Row 3, 4 drawings, hands seen from the SIDE (the little finger side toward us), the wrist at the TOP and the fingers pointing DOWN: 1. relaxed, the fingers softly curved; 2. open, the fingers together and STRAIGHT, flat like a blade (clearly different from drawing 1); 3. closed around a round handle that is NOT drawn: the fingers curl around an EMPTY round hole you can see through (white inside), like holding an invisible broom stick; 4. pinching, the thumb and index finger tips touching.
EVERY hand on this sheet wears exactly what the hands in Image 2 wear (the same full gloves, the same bare fingers, the same rings): never fingerless gloves if Image 2's gloves cover the fingers.\nRow 4, 4 drawings, the character's RIGHT hand HANGING like the hands in Image 2: the wrist at the TOP and the fingers AND the thumb pointing DOWN (upside down: the program turns them the right way up): 1. thumbs up (here the thumb points DOWN); 2. OK sign; 3. peace (two fingers in a V); 4. open palm facing out, the thumb on the left.
Row 5, 1 drawing: one thigh of a person sitting on a chair, seen from the FRONT, the knee pointing straight at us. Because it points at us it looks very SHORT: a rounded piece of trouser cloth about a third as long as the standing thigh, as wide as the thigh, both ends round. NOT a bent leg seen from the side, no lower leg, no shoe.

CHECK BEFORE YOU SHOW THE PICTURE (if one is not true, fix the picture first):
- Each hand is the size of a hand in Image 2, not bigger.
- In row 4 every wrist is at the TOP, the thumb of the thumbs up points DOWN, nothing lies on its side.
- The grip hand in row 3 has a round empty hole you can see through.
- Drawings 1 and 2 of row 3 look different: 2 is flat and straight.
- The sitting thigh in row 5 is a short front view, not a bent leg from the side.
- The lower leg from the back in row 1 has a round top.
- The side head in row 2, drawing 1, has its nose and no eye, eyebrow or mouth.
- The torso from the back has no sleeves.
- No drawing touches another, nothing is cut off by the edge."""


def for_gemini(text, kind):
    """A ChatGPT prompt of the pack (model | sheet | extras) as Gemini reads it best (see GEMINI_LEAD)."""
    out = text
    for a, b in GEMINI_SWAPS:
        out = out.replace(a, b)
    return GEMINI_LEAD[kind] + out + GEMINI_KEEP[kind]

def extras_prompt(name=None):
    """The pack's third picture: parts sheet B (LAYOUT_EXTRAS), drawn with the model sheet and sheet A attached."""
    words = {p.replace("-", "_"): PART_WORDS[p] for p in EXTRAS_PARTS}
    return EXTRAS_PROMPT.format(who=(name or "the character").strip(), **words)


def part_prompt(part):
    if part not in PART_WORDS:
        raise SheetError(f"{part} is not a part of the sheet")
    return PART_PROMPT.format(what=PART_WORDS[part])


def torso_prompt(name=None):
    """Upload rig's optional "torso with neck" picture (cut_torsos reads it): the prompt for ChatGPT."""
    return TORSO_PROMPT.format(who=(name or "the character").strip())


def concept_prompt(name=None, look=None, style=None):
    return CONCEPT_PROMPT.format(who=(name or "a character").strip(), look=(look or "").strip(),
                                 style=(style or "flat 2D cartoon with clean dark outlines").strip())


# ---------------------------------------------------------------- finding the parts

def paper_color(rgb, strip=4):
    """The sheet's paper: the median color of a thin strip along the border."""
    s = max(1, min(strip, rgb.shape[0] // 4, rgb.shape[1] // 4))
    edge = np.concatenate([rgb[:s].reshape(-1, 3), rgb[-s:].reshape(-1, 3), rgb[:, :s].reshape(-1, 3), rgb[:, -s:].reshape(-1, 3)])
    return np.median(edge, axis=0)


def whiten(rgb):
    """Off-white paper (cream, light grey, a warm cast: ChatGPT often draws on one) -> pure white, every color
    scaled with it (a white balance). Dark paper is left as it is (the sheet is refused later)."""
    paper = paper_color(rgb)
    if paper.min() < PAPER_MIN or paper.min() >= 254:
        return rgb
    out = rgb.astype(np.float64) * (255.0 / np.maximum(paper, 1.0))
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


PAPER_CLEAN = 249        # 12 Dec 2026: paper whose darkest channel is at least this almost everywhere is clean white
PAPER_MARGIN = 4         # and then anything this much darker than the paper is art


def paper_bg_min(rgb):
    """The darkest channel value that still counts as the paper on this sheet. rig_cutout's BG_MIN (236) takes an
    off-white fill for paper: Gemini draws white sleeves at 240-247 and leaves their outline off where the sleeve
    meets the paper (Vince, 12 Dec 2026), so the sleeve was cut away and the arm came out hollow. On a sheet whose
    paper is clean (as an image tool's always is, once whitened) the threshold goes up to just under the paper;
    on a scanned or noisy one it stays BG_MIN."""
    mn = rgb.min(axis=2)
    s = max(4, min(24, mn.shape[0] // 20, mn.shape[1] // 20))           # the frame along the border: paper only
    frame = np.concatenate([mn[:s].ravel(), mn[-s:].ravel(), mn[:, :s].ravel(), mn[:, -s:].ravel()])
    floor = float(np.percentile(frame, 0.5))
    if floor < PAPER_CLEAN:
        return rc.BG_MIN
    return int(min(252, floor - PAPER_MARGIN))


FILL_CORE = 3            # an off-white fill is at least this thick (px) everywhere it counts; a soft edge is thinner
FILL_MIN_AREA = 300      # and covers at least this many pixels
FILL_CLOSE = 6           # its highlights (paper-white spots up to about twice this across) are filled in


def paper(rgb, bg_min=None):
    """bool [h, w]: the paper. As rig_cutout.background (every near-white pixel touching the border), except that a
    THICK off-white area (darker than this sheet's clean paper, paper_bg_min) is art, not paper: a white sleeve whose
    outline was left off. Thin near-white rims (soft edges, a halo) stay paper as before."""
    bg = rc.background(rgb)
    if bg_min is None or bg_min <= rc.BG_MIN:
        return bg
    fill = bg & (rgb.min(axis=2) < bg_min)
    core = ndi.binary_erosion(fill, iterations=FILL_CORE)
    if not core.any():
        return bg
    lab, n = ndi.label(core)
    sizes = ndi.sum(np.ones_like(lab), lab, range(1, n + 1))
    core = np.isin(lab, np.where(sizes >= FILL_MIN_AREA)[0] + 1)
    if not core.any():
        return bg
    art = ndi.binary_propagation(core, mask=fill)
    # the fill's own light spots (a highlight as white as the paper) are part of it too
    # and so are the paper-white slivers between the fill and its outline: near the fill, whatever the fill and the
    # drawing together close in is art (only there: a gap between fingers elsewhere stays open)
    solid = ndi.binary_fill_holes(ndi.binary_closing(art | ~bg, iterations=FILL_CLOSE))
    art = art | (solid & ndi.binary_dilation(art, iterations=FILL_CLOSE + 2))
    return bg & ~art


def foreground(rgb, bg_min=None):
    """bool [h, w]: everything that is not the white paper touching the border, without specks."""
    bg = paper(rgb, paper_bg_min(rgb) if bg_min is None else bg_min)
    fg = ~bg
    lab, n = ndi.label(fg)
    if n:
        sizes = ndi.sum(np.ones_like(lab), lab, range(1, n + 1))
        tiny = np.where(sizes < max(12, MIN_AREA_FRAC * fg.size))[0] + 1
        fg[np.isin(lab, tiny)] = False
    return fg


def _blob(lab, labels, box=None):
    """A part: {box: [x0, y0, x1, y1), area, labels} measured from the label image (inside `box` if given)."""
    if box is None:
        m = np.isin(lab, labels)
        ox, oy = 0, 0
    else:
        x0, y0, x1, y1 = box
        m = np.isin(lab[y0:y1, x0:x1], labels)
        ox, oy = x0, y0
    ys, xs = np.nonzero(m)
    if not xs.size:
        return None
    return {"box": [int(xs.min()) + ox, int(ys.min()) + oy, int(xs.max()) + 1 + ox, int(ys.max()) + 1 + oy],
            "area": int(xs.size), "labels": list(labels)}


def blobs(fg, group_px):
    """The pieces on a sheet: [{box: [x0, y0, x1, y1), area, labels}] and the label image. Pieces closer than
    about 2 * group_px are one (an anti-aliased outline broken by a pixel or two); everything farther apart
    stays apart here, and each row then joins or splits its pieces to the count it needs (resolve_row)."""
    st = ndi.generate_binary_structure(2, 1)
    grown = ndi.binary_dilation(fg, structure=st, iterations=max(1, int(group_px)))
    lab, n = ndi.label(grown)
    lab = np.where(fg, lab, 0)
    out = []
    for i, sl in enumerate(ndi.find_objects(lab)):
        if sl is None:
            continue
        area = int((lab[sl] == i + 1).sum())
        if area == 0:
            continue
        out.append({"box": [sl[1].start, sl[0].start, sl[1].stop, sl[0].stop], "area": area, "labels": [i + 1]})
    return out, lab


def _vspan(b):
    return b["box"][1], b["box"][3]


def _bands(items):
    """Pieces -> horizontal bands (pieces that mostly share their height), top to bottom: [{y0, y1, items}].
    A piece joins the band it overlaps by at least half of the shorter of the two, so a shoe that reaches
    down past the top of the next row, or rows of slightly different heights, do not fuse two rows."""
    bands = []
    for b in sorted(items, key=lambda b: (b["box"][1] + b["box"][3]) / 2):
        y0, y1 = _vspan(b)
        best, best_ov = None, 0.0
        for bd in bands:
            ov = min(y1, bd["y1"]) - max(y0, bd["y0"])
            need = 0.5 * min(y1 - y0, bd["y1"] - bd["y0"])
            if ov >= need and ov > best_ov:
                best, best_ov = bd, ov
        if best is None:
            bands.append({"y0": y0, "y1": y1, "items": [b]})
        else:
            best["items"].append(b)
            best["y0"], best["y1"] = min(best["y0"], y0), max(best["y1"], y1)
    bands.sort(key=lambda bd: (bd["y0"] + bd["y1"]) / 2)
    # bands that still overlap a lot (a piece bridged them) are one band
    out = []
    for bd in bands:
        if out:
            p = out[-1]
            ov = min(p["y1"], bd["y1"]) - max(p["y0"], bd["y0"])
            if ov >= 0.5 * min(p["y1"] - p["y0"], bd["y1"] - bd["y0"]):
                p["items"] += bd["items"]
                p["y0"], p["y1"] = min(p["y0"], bd["y0"]), max(p["y1"], bd["y1"])
                continue
        out.append(bd)
    return out


def _split_late(bands):
    """16 Dec 2026 (Torvin Ashby, Gemini): the tall boots of row 3 reached down past most of row 4's hands, so the hands
    overlapped the limbs' band by more than half their height and joined it; every row after it was read one row off
    (eyes cut as hands, brows as eyes, mouths as brows). The pieces that START below where most of the band's leading
    pieces (those starting near its top) already ENDED are a row of their own under it."""
    out = []
    for bd in bands:
        items = bd["items"]
        if len(items) < 3:
            out.append(bd)
            continue
        top, h = bd["y0"], bd["y1"] - bd["y0"]
        lead = [b for b in items if _vspan(b)[0] <= top + 0.25 * h]
        if len(lead) < 2:
            out.append(bd)
            continue
        ends = float(np.median([_vspan(b)[1] for b in lead]))
        late = [b for b in items if _vspan(b)[0] > ends]
        if not late or len(late) == len(items):
            out.append(bd)
            continue
        keep = [b for b in items if b not in late]
        for grp in (keep, late):
            out.append({"y0": min(_vspan(b)[0] for b in grp), "y1": max(_vspan(b)[1] for b in grp), "items": grp})
    return out


def _split_stacked(bands):
    """13 Dec 2026 (Dr. Fatima, a Gemini sheet A): the four heads were drawn as a 2 x 2 block beside the tall torsos,
    so rows 1 and 2 shared one band and every row after it was read one row off ("row 3 needs 5 parts, found 4"). A
    piece that sits right UNDER another piece of its band (they share its width, not its height) starts a band of its
    own below; rows_of may still join the two bands into one row when that fits the layout better."""
    out = []
    for bd in bands:
        items = bd["items"]
        below = []
        for b in items:
            bx0, _by0, bx1, _by1 = b["box"]
            y0, y1 = _vspan(b)
            for a in items:
                if a is b:
                    continue
                ax0, _ay0, ax1, _ay1 = a["box"]
                a0, a1 = _vspan(a)
                xov = min(ax1, bx1) - max(ax0, bx0)
                if xov < 0.5 * min(ax1 - ax0, bx1 - bx0):
                    continue
                # only a like piece under a like piece (a head under a head: about the same size and width),
                # never a hand under a leg in a band two rows were fused into
                if not (0.75 <= b["area"] / max(1.0, a["area"]) <= 1.33 and 0.8 <= (bx1 - bx0) / max(1.0, ax1 - ax0) <= 1.25
                        and 0.85 <= (y1 - y0) / max(1.0, a1 - a0) <= 1.18):
                    continue
                if a1 <= y0 + 0.15 * min(a1 - a0, y1 - y0) and a0 < y0:
                    below.append(b)
                    break
        top = [b for b in items if not any(b is x for x in below)]
        if not below or not top:
            out.append(bd)
            continue
        for grp in (top, below):
            spans = [_vspan(b) for b in grp]
            out.append({"y0": min(v[0] for v in spans), "y1": max(v[1] for v in spans), "items": grp})
    if len(out) != len(bands):
        return _split_stacked(out)
    return out


def _real(items):
    """The pieces of a row that count as parts when choosing the rows: specks (under SPECK_FRAC of the
    biggest piece) do not."""
    if not items:
        return 0
    top = max(b["area"] for b in items)
    return sum(1 for b in items if b["area"] >= SPECK_FRAC * top)


def rows_of(items, expected, join_px=None, with_cost=False):
    """Pieces -> the sheet's rows: the split of the horizontal bands into len(expected) consecutive rows
    whose part counts best match `expected` (fewest missing or extra parts, then the tightest rows).
    A row with too few pieces can still be right (two parts drawn touching are split later), so a
    missing part costs more than an extra one but does not rule the split out."""
    # 16 Dec 2026: the rows read with and without _split_late; the split only when it finds every part of every row
    # and fits better (two parts drawn touching across rows still need the rows read whole, then split_part)
    raw = _bands(items)
    a = _rows_of_bands(_split_stacked(raw), items, expected, join_px)
    b = _rows_of_bands(_split_stacked(_split_late(raw)), items, expected, join_px)
    rows, bands, cost = b if b[2] < min(a[2], 100) else a
    if cost >= 100:
        # 16 Dec 2026 (Ysolde Ashmere, Gemini): the two face heads and the five limbs drawn side by side in ONE line, so
        # rows 2 and 3 shared a band ("row 3 needs 5 parts, found 4"). Only when no reading finds every part: a band is
        # read as two rows side by side (its left pieces the first row, the rest the next), the split that finds them all.
        base = _split_stacked(raw)
        for k, bd in enumerate(base):
            its = sorted(bd["items"], key=lambda x: (x["box"][0] + x["box"][2]) / 2)
            for cut in range(1, len(its)):
                left, right = its[:cut], its[cut:]
                # a clear gap between the two groups, never a cut through overlapping pieces
                if max(x["box"][2] for x in left) > min(x["box"][0] for x in right):
                    continue
                parts = [{"y0": min(_vspan(x)[0] for x in g), "y1": max(_vspan(x)[1] for x in g), "items": g}
                         for g in (left, right)]
                c = _rows_of_bands(base[:k] + parts + base[k + 1:], items, expected, join_px)
                # each side must be a whole row of its own (never one eye lent to the hands row above it)
                whole = c[0] is not None and all(
                    any(len(r) == len(g) and all(any(x is y for y in r) for x in g) for r in c[0]) for g in (left, right))
                if whole and c[2] < 100 and c[2] + 1 < cost:
                    rows, bands, cost = c[0], c[1], c[2] + 1
    return (rows, bands, cost) if with_cost else (rows, bands)


def _rows_of_bands(bands, items, expected, join_px=None):
    nb, nr = len(bands), len(expected)
    if nb < nr:
        return (None, bands, float("inf"))
    cnt = {}

    def count(i, j):
        if (i, j) not in cnt:
            cnt[(i, j)] = _real([b for bd in bands[i:j] for b in bd["items"]])
        return cnt[(i, j)]

    INF = float("inf")
    best = [[INF] * (nb + 1) for _ in range(nr + 1)]
    back = [[0] * (nb + 1) for _ in range(nr + 1)]
    best[0][0] = 0.0
    for r in range(1, nr + 1):
        for j in range(r, nb + 1):
            for i in range(r - 1, j):
                if best[r - 1][i] == INF:
                    continue
                n = count(i, j)
                miss = max(0, expected[r - 1] - n)
                extra = max(0, n - expected[r - 1])
                spread = (bands[j - 1]["y1"] - bands[i]["y0"]) / 1e5
                cost = best[r - 1][i] + miss * 100 + extra * 3 + spread
                if cost < best[r][j]:
                    best[r][j] = cost
                    back[r][j] = i
    if best[nr][nb] == INF:
        return (None, bands, INF)
    cuts, j = [], nb
    for r in range(nr, 0, -1):
        i = back[r][j]
        cuts.append((i, j))
        j = i
    cuts.reverse()
    rows = [[b for bd in bands[i:j] for b in bd["items"]] for i, j in cuts]
    return (rows, bands, best[nr][nb])


def _gaps(parts, lab, reach):
    """Pairwise distances between parts in pixels (the closest two pixels), inf beyond `reach`."""
    k = len(parts)
    d = np.full((k, k), np.inf)
    h, w = lab.shape
    r = int(np.ceil(reach)) + 1
    for i, a in enumerate(parts):
        x0, y0, x1, y1 = a["box"]
        X0, Y0, X1, Y1 = max(0, x0 - r), max(0, y0 - r), min(w, x1 + r), min(h, y1 + r)
        sub = lab[Y0:Y1, X0:X1]
        edt = ndi.distance_transform_edt(~np.isin(sub, a["labels"]))
        for j in range(i + 1, k):
            bx0, by0, bx1, by1 = parts[j]["box"]
            if bx0 >= X1 or bx1 <= X0 or by0 >= Y1 or by1 <= Y0:
                continue
            m = np.isin(sub, parts[j]["labels"])
            if m.any():
                v = float(edt[m].min())
                if v <= reach:
                    d[i, j] = d[j, i] = v
    return d


def _merge(a, b):
    return {"box": [min(a["box"][0], b["box"][0]), min(a["box"][1], b["box"][1]), max(a["box"][2], b["box"][2]), max(a["box"][3], b["box"][3])],
            "area": a["area"] + b["area"], "labels": a["labels"] + b["labels"]}


def _flood(m, dist, markers, top):
    """A watershed by immersion: the two seeds grow together, one distance level at a time from the thick
    of the drawing (`top`) down to its outline, each only into pixels it touches; the two parts meet where
    the drawing is thinnest between them. Pixels no seed reaches (a separate mark) go to the nearest one."""
    lab = markers.copy()
    st = ndi.generate_binary_structure(2, 1)
    for t in range(int(top), -1, -1):
        region = m & (dist > t) if t > 0 else m
        for _ in range(4 * m.shape[0] + 4 * m.shape[1]):
            changed = False
            for k in (1, 2):
                grow = ndi.binary_dilation(lab == k, structure=st) & region & (lab == 0)
                if grow.any():
                    lab[grow] = k
                    changed = True
            if not changed:
                break
    left = m & (lab == 0)
    if left.any():
        _, (iy, ix) = ndi.distance_transform_edt(lab == 0, return_indices=True)
        lab[left] = lab[iy[left], ix[left]]
    return lab


def split_part(lab, part, next_label, min_frac=SPLIT_MIN_FRAC, ok=None):
    """One piece that holds two parts drawn touching (or nearly) -> two pieces side by side, or None.

    The piece is eroded (a distance threshold) until it falls into two big cores side by side; every
    pixel then goes to the core it is reached from along the thick of the drawing (a watershed on the
    distance map, _flood), so the cut runs through the narrow place where the parts touch. When no erosion
    separates them, the cut is the emptiest column in the middle half (a valley in the column
    projection). Two cores one above the other (a head on its neck, a shoe under its leg) are never a
    split: parts of a row stand side by side. The new piece's pixels get `next_label` in `lab`."""
    x0, y0, x1, y1 = part["box"]
    sub = lab[y0:y1, x0:x1]
    m = np.isin(sub, part["labels"])
    area = int(m.sum())
    if area < 50 or m.shape[1] < 8:
        return None
    dist = ndi.distance_transform_edt(np.pad(m, 1))[1:-1, 1:-1]
    side = None
    for r in range(1, int(dist.max())):
        core = dist > r
        cl, n = ndi.label(core)
        if n < 2:
            if n == 0:
                break
            continue
        sizes = ndi.sum(core, cl, range(1, n + 1))
        order = np.argsort(sizes)[::-1]
        a, b = int(order[0]) + 1, int(order[1]) + 1
        if sizes[b - 1] < 0.15 * sizes[a - 1]:
            continue                                   # a small nub came off: erode further
        sa = ndi.find_objects((cl == a).astype(np.int32))[0]
        sb = ndi.find_objects((cl == b).astype(np.int32))[0]
        xo = min(sa[1].stop, sb[1].stop) - max(sa[1].start, sb[1].start)
        yo = min(sa[0].stop, sb[0].stop) - max(sa[0].start, sb[0].start)
        wa, wb = sa[1].stop - sa[1].start, sb[1].stop - sb[1].start
        if xo > 0.3 * min(wa, wb) or yo <= 0:
            continue                                   # one above the other, not side by side
        markers = np.zeros(m.shape, np.int8)
        markers[cl == a] = 1
        markers[cl == b] = 2
        ws = _flood(m, dist, markers, r)
        left_is_a = (sa[1].start + sa[1].stop) < (sb[1].start + sb[1].stop)
        side = m & (ws == (2 if left_is_a else 1))     # the right-hand part
        break
    if side is None:
        cols = m.sum(axis=0).astype(np.float64)
        w = cols.size
        lo, hi = int(0.25 * w), int(np.ceil(0.75 * w))
        if hi - lo < 2:
            return None
        c = lo + int(np.argmin(cols[lo:hi]))
        # a dip between two tall sides (two parts), never a step (a leg with its shoe to one side)
        if cols[c] > VALLEY_FRAC * min(float(cols[:c].max()), float(cols[c + 1:].max())):
            return None
        side = m.copy()
        side[:, :c] = False
    rest = m & ~side
    if side.sum() < min_frac * area or rest.sum() < min_frac * area:
        return None
    if ok is not None:
        def stats(mm):
            xs = np.nonzero(mm.any(axis=0))[0]
            return {"area": int(mm.sum()), "width": int(xs[-1] - xs[0] + 1) if xs.size else 0}
        if not ok(stats(rest), stats(side)):
            return None
    sub[side] = next_label                             # writes into lab (a view)
    left = _blob(lab, part["labels"], part["box"])
    right = _blob(lab, [next_label], part["box"])
    if left is None or right is None:
        return None
    return left, right


def unbridge(items, lab, bands, min_frac=0.1):
    """Two rows fused into one band because a part touches a part of the next row (a shoe resting on a
    hand below it): in such a band, a piece whose height spans a white gap that has other pieces above
    and below it is split there (flooded from both sides, see _flood). -> the new pieces, or None."""
    for bd in sorted(bands, key=lambda bd: bd["y0"] - bd["y1"]):
        its = bd["items"]
        for b in sorted(its, key=lambda b: b["box"][1] - b["box"][3]):
            others = [o for o in its if o is not b]
            if len(others) < 2:
                continue
            y0, y1 = b["box"][1], b["box"][3]
            covered = np.zeros(y1 - y0, bool)
            for o in others:
                covered[max(0, o["box"][1] - y0):max(0, min(y1, o["box"][3]) - y0)] = True
            best = None
            k = 0
            while k < covered.size:
                if covered[k]:
                    k += 1
                    continue
                e = k
                while e < covered.size and not covered[e]:
                    e += 1
                g0, g1 = y0 + k, y0 + e
                above = any(o["box"][3] <= g0 for o in others)
                below = any(o["box"][1] >= g1 for o in others)
                if above and below and k > 0 and e < covered.size and (best is None or e - k > best[1] - best[0]):
                    best = (g0, g1)
                k = e
            if best is None:
                continue
            x0, bx1 = b["box"][0], b["box"][2]
            sub = lab[y0:y1, x0:bx1]
            m = np.isin(sub, b["labels"])
            ys = np.arange(y1 - y0)[:, None]
            markers = np.zeros(m.shape, np.int8)
            markers[m & (ys < best[0] - y0)] = 1
            markers[m & (ys >= best[1] - y0)] = 2
            if not (markers == 1).any() or not (markers == 2).any():
                continue
            dist = ndi.distance_transform_edt(np.pad(m, 1))[1:-1, 1:-1]
            fl = _flood(m, dist, markers, dist.max())
            low = m & (fl == 2)
            if low.sum() < min_frac * m.sum() or (m & ~low).sum() < min_frac * m.sum():
                continue
            new = int(lab.max()) + 1
            sub[low] = new
            up = _blob(lab, b["labels"], b["box"])
            dn = _blob(lab, [new], b["box"])
            if up is None or dn is None:
                continue
            return [o for o in items if o is not b] + [up, dn]
    return None


ORDINALS = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"]


def row_problem(words, want, members, info):
    """A row that did not come out as `want` parts, in words a person can act on (12 Dec 2026): what the row should
    hold, what Claude saw, the piece that looks like two parts drawn touching, and what to do in ChatGPT."""
    found = info["found"]
    head = f"{words[:1].upper()}{words[1:]}: Claude needs {want} separate parts in this row and found {found}."
    if found < want:
        wid = [m["box"][2] - m["box"][0] for m in sorted(members, key=lambda m: m["box"][0])]
        hint = ""
        if len(wid) > 1:
            k = max(range(len(wid)), key=lambda i: wid[i])
            rest = sorted(wid[:k] + wid[k + 1:])
            if wid[k] > 1.25 * rest[len(rest) // 2]:
                hint = f" The {ORDINALS[k] if k < len(ORDINALS) else f'#{k + 1}'} piece from the left looks like two parts drawn touching."
        return (head + (hint or " Two parts are probably touching, or one is missing.")
                + " In the same chat (ChatGPT or Gemini), ask: \"Make the parts sheet again with clear white space around every part,"
                " nothing touching\", then replace Parts sheet A here.")
    return (head + " Something extra is drawn in it (a label, a shadow, a loose piece)."
            " In the same chat (ChatGPT or Gemini), ask: \"Make the parts sheet again with only the parts, no labels or extra marks\","
            " then replace Parts sheet A here.")


def resolve_row(members, want, lab, width):
    """One row's pieces -> exactly `want` parts left to right, or None with what was found.

    Too many pieces: a far-away speck is dropped; otherwise the two closest pieces are one part broken in
    two (an outline with a gap, a detached strand of hair) and are joined, as long as they are closer
    than JOIN_FRAC of the sheet's width; an extra mark farther than that is dropped (the smallest).
    Too few: a piece clearly wider than the row's other parts (SPLIT_WIDE) holds two parts drawn touching
    and is split, only when both halves are the size of a part of this row; a part that is really
    missing is never made up by cutting another one in two.
    -> (parts, info) with info = {found, joined, split, dropped}."""
    parts = [dict(b, labels=list(b["labels"])) for b in members]
    info = {"found": len(parts), "joined": 0, "split": 0, "dropped": []}
    join_px = JOIN_FRAC * width
    while len(parts) > want:
        d = _gaps(parts, lab, join_px)
        areas = np.array([p["area"] for p in parts], np.float64)
        med = float(np.median(areas))
        near = d.min(axis=1)
        specks = [i for i in range(len(parts)) if areas[i] < SPECK_FRAC * med and near[i] > 0.25 * join_px]
        if specks:
            k = min(specks, key=lambda i: areas[i])
            info["dropped"].append(parts.pop(k)["box"])
            continue
        i, j = np.unravel_index(int(np.argmin(d)), d.shape)
        if not np.isfinite(d[i, j]):
            k = int(np.argmin(areas))
            info["dropped"].append(parts.pop(k)["box"])
            continue
        a, b = parts[i], parts[j]
        parts = [p for n, p in enumerate(parts) if n not in (i, j)] + [_merge(a, b)]
        info["joined"] += 1
    tried = set()
    wid = lambda p: p["box"][2] - p["box"][0]                       # noqa: E731
    while len(parts) < want:
        cands = []
        for n, p in enumerate(parts):
            if id(p) in tried:
                continue
            others = [q for q in parts if q is not p]
            if others:
                ref_w = float(np.median([wid(q) for q in others]))
                ref_a = float(np.median([q["area"] for q in others]))
                if wid(p) < SPLIT_WIDE * ref_w:
                    continue                                        # as wide as one part: not two
            else:
                h = p["box"][3] - p["box"][1]
                if wid(p) < SPLIT_WIDE * 0.9 * h:
                    continue                                        # alone in its row and not wide: one part
                ref_w, ref_a = wid(p) / want, p["area"] / want
            cands.append((wid(p) / max(ref_w, 1.0), n, ref_w, ref_a))
        done = False
        for _score, n, ref_w, ref_a in sorted(cands, reverse=True):
            def ok(a, b, ref_w=ref_w, ref_a=ref_a):                 # both halves the size of a part of this row
                return all(x["area"] >= SPLIT_PART_AREA * ref_a and x["width"] >= SPLIT_PART_WIDTH * ref_w for x in (a, b))
            two = split_part(lab, parts[n], int(lab.max()) + 1, ok=ok)
            if two is None:
                tried.add(id(parts[n]))
                continue
            parts = parts[:n] + list(two) + parts[n + 1:]
            info["split"] += 1
            done = True
            break
        if not done:
            info["found"] = len(parts)
            return None, info
    parts.sort(key=lambda p: (p["box"][0] + p["box"][2]) / 2)
    return parts, info


def _fit_layout(items, lab, layout):
    """One layout tried on a sheet's pieces (on copies): -> (rows or None, bands, cost, items, lab)."""
    items = [dict(b, labels=list(b["labels"])) for b in items]
    lab = lab.copy()
    expected = [len(ps) for _r, ps in layout]
    rows, bands, cost = rows_of(items, expected, with_cost=True)
    for _ in range(len(layout)):
        if rows is not None:
            break
        fixed = unbridge(items, lab, bands)
        if fixed is None:
            break
        items = fixed
        rows, bands, cost = rows_of(items, expected, with_cost=True)
    return rows, bands, cost, items, lab


def assign(rgb, layout=None, words=None, bg_min=None):
    """-> ({part: blob}, label image, report): every part of the layout found on the sheet, or SheetError.
    With no layout given, the sheet is tried with each of LAYOUTS (v2, the current prompt, then v1) and
    cut with the one its rows match best (report["layout"])."""
    h, w = rgb.shape[:2]
    if h < 300 or w < 200:
        raise SheetError(f"The sheet is only {w} x {h} pixels; make it at least 1024 x 1536.")
    fg = foreground(rgb, bg_min)
    if fg.mean() < 0.01:
        raise SheetError("The sheet looks empty (almost all white). Upload the parts sheet picture.")
    if fg.mean() > 0.6:
        raise SheetError("The sheet has no white background around the parts. Make it again with a plain white background.")
    items0, lab0 = blobs(fg, max(1, GROUP_FRAC * w))
    tries = ([next(((n, l) for n, l in LAYOUTS if l == layout), ("custom", layout))] if layout is not None
             else list(LAYOUTS))
    fits = [(name, lay) + _fit_layout(items0, lab0, lay) for name, lay in tries]
    # hub batch 5: each layout also with an optional row of extras after its last row (1 to MAX_EXTRAS parts); a sheet
    # without one keeps its plain fit (an empty extras row can never fit better)
    for name, lay in tries:
        for n in range(1, MAX_EXTRAS + 1):
            lay_x = tuple(lay) + (("extras", tuple(f"extra-{i + 1}" for i in range(n))),)
            fits.append((name, lay_x) + _fit_layout(items0, lab0, lay_x))
    name, layout, rows, bands, _cost, items, lab = min(fits, key=lambda f: f[4])     # ties: the first (v3, no extras)
    words = words or LAYOUT_WORDS.get(name, ROW_WORDS)
    want = layout if name == "custom" else LAYOUT
    if rows is None:
        raise SheetError(f"Found {len(bands)} rows of parts; the sheet needs {len(want)} rows "
                         f"({'; '.join(words.get(r, r) for r, _ in want)}). Make the sheet again with the prompt, "
                         "keeping white space between the rows.")
    out, report = {}, {"layout": name, "rows": []}
    extras = []
    for (row, parts), members in zip(layout, rows):
        if row == "extras":
            got, info = resolve_row(members, len(parts), lab, w)
            if got is None:
                raise SheetError(f"The extras row (the last row): found {info['found']} parts that could not be told apart. "
                                 "Leave more white space between them, or leave the extras row out.")
            extras += got
            report["rows"].append({"row": row, "parts": len(parts), "found": len(members), "joined": info["joined"],
                                   "split": info["split"], "dropped": info["dropped"]})
            continue
        if row == "hands" and len(members) > len(parts):
            # a fifth hand drawn in the hands row: the grip hand (only when it is a whole hand, not a broken one)
            got5, info5 = resolve_row(members, len(parts) + 1, lab, w)
            if got5 is not None and not info5["joined"] and not info5["split"]:
                # 15 Dec 2026 (Chef Marco): EVERY one of the five must be a whole hand. A broken-off stroke of one hand
                # (a palm line, a thumb's outline) counted as a hand shifted the row by one: "open" was the stroke, "fist"
                # the open hand and the grip the fist. Then it is a four-hand row with a piece to join (resolve_row).
                areas = [b["area"] for b in got5]
                med = float(np.median(areas))
                if all(0.4 * med <= a <= 2.5 * med for a in areas):
                    for p, b in zip(parts, got5[:-1]):
                        out[p] = b
                    extras.append(dict(got5[-1], hint="hand-grip"))
                    report["rows"].append({"row": row, "parts": len(parts), "found": len(members), "joined": 0, "split": 0,
                                           "dropped": [], "extra": "hand-grip"})
                    continue
        got, info = resolve_row(members, len(parts), lab, w)
        if got is None:
            raise SheetError(row_problem(words.get(row, row), len(parts), members, info))
        for p, b in zip(parts, got):
            out[p] = b
        report["rows"].append({"row": row, "parts": len(parts), "found": len(members), "joined": info["joined"],
                               "split": info["split"], "dropped": info["dropped"]})
    if extras:
        named = name_extras(rgb, lab, out, extras)
        out.update(named)
        report["extras"] = sorted(named)
        report["layout"] = name
    return out, lab, report


def _mean_color(rgb, lab, blob):
    m = np.isin(lab, blob["labels"])
    px = rgb[m].astype(np.float64)
    if px.size == 0:
        return np.zeros(3)
    px = px / 255.0 if px.max() > 1.5 else px
    dark = px.mean(axis=1) < 0.25                      # the outline is the same everywhere: compare the fills
    return (px[~dark] if (~dark).sum() > 10 else px).mean(axis=0)


def name_extras(rgb, lab, found, extras):
    """The extra parts (hub batch 5) -> {part name: blob}: a grip hand is the size and colors of the hands; the lower
    part of a coat or skirt has the torso's colors and is about as wide; anything else is a prop (prop, prop-2, …)."""
    hands = [found[p] for p in ("hand-relaxed", "hand-point", "hand-open", "hand-fist") if p in found]
    torso = found.get("torso-front")
    hand_col = np.mean([_mean_color(rgb, lab, b) for b in hands], axis=0) if hands else None
    hand_area = float(np.median([b["area"] for b in hands])) if hands else None
    torso_col = _mean_color(rgb, lab, torso) if torso else None
    torso_w = (torso["box"][2] - torso["box"][0]) if torso else None
    scores = []
    for i, b in enumerate(extras):
        col = _mean_color(rgb, lab, b)
        bw, bh = b["box"][2] - b["box"][0], b["box"][3] - b["box"][1]
        if b.get("hint") == "hand-grip":
            scores.append((0.0, i, "hand-grip"))
            continue
        if hand_col is not None and hand_area and 0.4 * hand_area <= b["area"] <= 2.5 * hand_area:
            scores.append((float(np.linalg.norm(col - hand_col)), i, "hand-grip"))
        if torso_col is not None and torso_w and bw >= 0.6 * torso_w and bh >= 0.35 * bw:
            scores.append((float(np.linalg.norm(col - torso_col)), i, "coat-lower"))
    out, used = {}, set()
    for dist, i, kind in sorted(scores):
        if i in used or kind in out or dist > 0.22:
            continue
        out[kind] = extras[i]
        used.add(i)
    k = 0
    for i, b in enumerate(extras):
        if i in used:
            continue
        k += 1
        out["prop" if k == 1 else f"prop-{k}"] = b
    return {n: {kk: v for kk, v in b.items() if kk != "hint"} for n, b in out.items()}


def cut_blob(rgb, lab, blob, pad=rc.PAD, bg_min=None):
    """One found part -> float RGBA (0-1), its box on the sheet (with the margin)."""
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = blob["box"]
    x0, y0, x1, y1 = max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad)
    crop = rgb[y0:y1, x0:x1]
    sub = lab[y0:y1, x0:x1]
    own = np.isin(sub, blob["labels"])
    bg = paper(crop, bg_min)
    # what is not this part (another part reaching into the margin) is background
    keep = ndi.binary_fill_holes(ndi.binary_dilation(own, iterations=2))
    other = (sub > 0) & ~own
    theirs = None
    if other.any():
        # a neighbour drawn close (or touching, and split off) keeps its own pixels and its soft edge:
        # whatever is nearer to it than to this part is not this part's, not even as a faint edge
        theirs = ndi.distance_transform_edt(~own) > ndi.distance_transform_edt(~other)
        keep &= ~theirs
    bg = bg | ~keep
    rgba = rc.unmatte(crop, bg)
    if theirs is not None:
        rgba[theirs, 3] = 0.0
    return rgba, [x0, y0, x1, y1]


def _lid_right_lower(rgba):
    """Is an eye's upper edge (its lid) lower on the right than on the left?"""
    a = rgba[..., 3] > 0.5
    cols = np.where(a.any(axis=0))[0]
    if cols.size < 6:
        return None
    k = max(2, cols.size // 4)
    top = lambda cs: float(np.mean([np.argmax(a[:, c]) for c in cs]))      # noqa: E731
    left, right = top(cols[:k]), top(cols[-k:])
    if abs(right - left) < 1.0:
        return None
    return right > left


PAIR_MIN = 0.45          # a second drawing at least this share of the first's size, beside it: a pair
PAIR_GAP = 3             # px: strokes closer than this are one drawing


def one_of_pair(part, rgba):
    """12 Dec 2026 (Gemini): an eye or eyebrow drawn as a PAIR (both eyes, both brows of an angry face) though the
    prompt asks for one -> the drawing on the left of the picture alone (with the small strokes on its side of the
    gap), the left one on screen, as every eye and brow is stored. Anything else is returned as it is."""
    if not (part.startswith("eye-") or part.startswith("brow-")):
        return rgba
    a = np.asarray(rgba)
    m = a[..., 3] > 0.5
    lab, n = ndi.label(ndi.binary_dilation(m, iterations=PAIR_GAP))
    if n < 2:
        return rgba
    sizes = ndi.sum(m, lab, range(1, n + 1))
    order = np.argsort(sizes)[::-1]
    big1, big2 = order[0] + 1, order[1] + 1
    if sizes[order[1]] < PAIR_MIN * sizes[order[0]]:
        return rgba
    cols1, cols2 = np.where((lab == big1).any(0))[0], np.where((lab == big2).any(0))[0]
    if cols1.max() >= cols2.min() and cols2.max() >= cols1.min():
        return rgba                                        # one above the other: a single drawing in parts
    left, right = (cols1, cols2) if cols1.mean() < cols2.mean() else (cols2, cols1)
    cut = (left.max() + right.min()) // 2
    out = a.copy()
    out[:, cut:, 3] = 0.0
    xs = np.where((out[..., 3] > 0.5).any(0))[0]
    ys = np.where((out[..., 3] > 0.5).any(1))[0]
    pad = 4
    x0, x1 = max(0, xs.min() - pad), min(a.shape[1], xs.max() + 1 + pad)
    y0, y1 = max(0, ys.min() - pad), min(a.shape[0], ys.max() + 1 + pad)
    return out[y0:y1, x0:x1]


def orient(part, rgba):
    """Brows are stored as the left brow on screen: angry slants down to the right (toward the nose),
    worried up to the right. Eyes too, as the left eye on screen: an angry eye's lid comes down toward
    the nose (the right), a sad eye's droops toward the outer corner (the left). One drawn the other way
    is mirrored (ChatGPT draws them either way)."""
    if part in ("eye-angry", "eye-sad"):
        rl = _lid_right_lower(rgba)
        if rl is None:
            return rgba
        return rgba[:, ::-1] if rl != (part == "eye-angry") else rgba
    if part not in ("brow-angry", "brow-worried"):
        return rgba
    a = rgba[..., 3] > 0.5
    cols = np.where(a.any(axis=0))[0]
    if cols.size < 6:
        return rgba
    k = max(2, cols.size // 6)
    ys = np.arange(a.shape[0])[:, None]

    def mid(cs):
        m = a[:, cs]
        return float((ys * m).sum() / max(1, m.sum()))

    left, right = mid(cols[:k]), mid(cols[-k:])
    right_lower = right > left
    want_right_lower = part == "brow-angry"
    return rgba[:, ::-1] if right_lower != want_right_lower else rgba


def cut_sheet(rgb, layout=None, words=None):
    """A whole sheet (uint8 RGB) -> ({part: float RGBA}, report). `words`: the rows' names for a custom layout's messages."""
    rgb = whiten(rgb)
    bg_min = paper_bg_min(rgb)
    found, lab, report = assign(rgb, layout, words, bg_min)
    pieces = {}
    report["parts"] = {}
    for part, blob in found.items():
        rgba, box = cut_blob(rgb, lab, blob, bg_min=bg_min)
        rgba = one_of_pair(part, rgba)
        rgba = orient(part, rgba)
        pieces[part] = rgba
        report["parts"][part] = {"box": box, "size": [rgba.shape[1], rgba.shape[0]], "halo": round(rc.halo_score(rgba), 1)}
    return pieces, report


def cut_extras(rgb):
    """Parts sheet B (the pack's extras, LAYOUT_EXTRAS) -> ({part: float RGBA}, report)."""
    try:
        return cut_sheet(rgb, LAYOUT_EXTRAS, EXTRAS_ROW_WORDS)
    except SheetError as new:
        try:
            return cut_sheet(rgb, LAYOUT_EXTRAS_V1, EXTRAS_ROW_WORDS)          # an older sheet B: no lower leg from behind
        except SheetError:
            raise new from None


def _colors(rgba, k=3):
    """A piece's main colors (not its outline): the k commonest of 8 levels a channel, each the mean of its pixels."""
    a = np.asarray(rgba, dtype=np.float64)
    a = a / 255.0 if a.max() > 1.0 + 1e-6 else a
    op = a[..., 3] > 0.5
    rgb = a[..., :3][op]
    if rgb.shape[0] < 20:
        return []
    rgb = rgb[rgb.max(1) > 0.22]                       # not the dark outline
    if rgb.shape[0] < 20:
        return []
    q = np.floor(rgb * 7.999).astype(int)
    key = q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2]
    counts = np.bincount(key)
    out = []
    for kk in np.argsort(counts)[::-1][:k]:
        if counts[kk] < 0.08 * rgb.shape[0]:
            break
        out.append((rgb[key == kk].mean(0), counts[kk] / rgb.shape[0]))
    return out


NEAR_MIN_SHARE = 0.25    # a second main color is compared only when it covers at least this share of the piece


def _near(c1, c2, tol=0.16):
    """Two piece's main colors match: each of the first's main colors has one of the second's within tol (0-1 RGB)."""
    if not c1 or not c2:
        return True
    # 12 Dec 2026 (Vince, Gemini): only the colors that cover a real share of the piece are held against the other
    # sheet (the first always): a white shirt's grey shading (12 %) or a profile's hair (14 %) missing from the front
    # piece's short list left the whole back view out
    main = [a for i, (a, f) in enumerate(c1[:2]) if i == 0 or f >= NEAR_MIN_SHARE]
    return all(min(float(np.linalg.norm(a - b)) for b, _ in c2) <= tol for a in main)


def _size(rgba):
    a = np.asarray(rgba)
    op = (a[..., 3] > (127 if a.dtype == np.uint8 else 0.5))
    rows, cols = np.where(op.any(1))[0], np.where(op.any(0))[0]
    return (cols[-1] - cols[0] + 1, rows[-1] - rows[0] + 1) if rows.size and cols.size else (0, 0)


# sheet B's part, the sheet A part it must match (size and colors), how its size is compared (w, h or area) and how far
PACK_PAIRS = (
    ("head-back", "head-front", "h", 0.15), ("torso-back", "torso-front", "w", 0.15), ("hips-back", "hips", "w", 0.18),
    ("shin-back", "shin-front", "h", 0.18),
    ("head-profile", "head-side", "h", 0.15), ("face-profile", "face-side", "h", 0.15),
    ("hand-side-relaxed", "hand-relaxed", "area", 0.45), ("hand-side-open", "hand-open", "area", 0.45),
    ("hand-side-grip", "hand-fist", "area", 0.45), ("hand-side-pinch", "hand-relaxed", "area", 0.45),
    ("hand-thumbs-up", "hand-fist", "area", 0.45), ("hand-ok", "hand-open", "area", 0.45),
    ("hand-peace", "hand-open", "area", 0.45), ("hand-stop", "hand-open", "area", 0.45),
    ("thigh-sit", "thigh", "w", 0.22),
)


# 5 Dec 2026: the back of a head is mostly hair, the front mostly face: its colors are not compared
NO_COLOR_CHECK = {"head-back"}


def pack_scale(sheet_a, sheet_b):
    """The scale sheet B was drawn at against sheet A, from the body parts (head, torso, hips, profile, seated thigh):
    -> (k, agree). ChatGPT often draws every part of sheet B a little bigger or smaller; when the parts agree on one
    scale (within 25 %), the whole sheet is that scale and can be brought back to sheet A's. k = 1.0 when unknown."""
    rs = []
    for b, a, how, _tol in PACK_PAIRS:
        if how == "area" or b not in sheet_b or a not in sheet_a:
            continue
        (bw, bh), (aw, ah) = _size(sheet_b[b]), _size(sheet_a[a])
        if aw and ah and bw and bh:
            rs.append((bh / float(ah)) if how == "h" else (bw / float(aw)))
    if len(rs) < 2:
        return 1.0, False
    k = float(np.median(rs))
    # 7 Dec 2026: ChatGPT draws sheet B's few big parts bigger to fill the rows, and not all by the same amount (Dr.
    # Fatima: 123 % to 158 %); one drawn at a really different scale (half, twice) still means another sheet
    return k, max(rs) / min(rs) <= PACK_AGREE


PACK_AGREE = 1.6


def _pack_ratio(sheet_a, sheet_b, b, a, how):
    (bw, bh), (aw, ah) = _size(sheet_b[b]), _size(sheet_a[a])
    if not (aw and ah and bw and bh):
        return None
    return (bh / float(ah)) if how == "h" else (bw / float(aw))


def pack_fit(sheet_a, sheet_b):
    """Sheet B brought to sheet A's scale when its parts agree on about one scale: -> (sheet_b, k) with k the scale it
    was drawn at (1.0 = left as it was). Each body part with a partner on sheet A (the back of the head, the back,
    the hips, the lower leg from behind, the profile, the seated thigh) is brought to its partner's own size; the
    hands, which have none, by the sheet's middle scale."""
    k, agree = pack_scale(sheet_a, sheet_b)
    if not agree:
        k = 1.0                              # 8 Dec 2026: no one scale (the hands keep theirs), but each body part
    own = {}                                 # with a partner is still brought to its partner's size
    for b, a, how, _tol in PACK_PAIRS:
        if how != "area" and b in sheet_b and a in sheet_a:
            r = _pack_ratio(sheet_a, sheet_b, b, a, how)
            if r and 0.5 <= r <= 2.0:
                # 13 Dec 2026 (Dr. Fatima): a part ALREADY at its partner's size stays as it is; it used to get the
                # sheet's scale (x1/1.335) and its back view was then left out as too small
                own[b] = r if abs(r - 1.0) > 0.03 else 1.0
    if all(r == 1.0 for r in own.values()) and abs(k - 1.0) <= 0.05:
        return sheet_b, 1.0
    out = {}
    for p, v in sheet_b.items():
        r = own.get(p, k if abs(k - 1.0) > 0.05 else 1.0)
        out[p] = _resize(v, 1.0 / r) if abs(r - 1.0) > 1e-3 else v
    # 13 Dec 2026 (Dr. Fatima, Gemini): three hands drawn 2-3 times the size of the others were left out; a hand
    # still outside the size check after the sheet's scale is brought to sheet A's hands on its own
    a_hands = [_size(sheet_a[h]) for h in ("hand-relaxed", "hand-point", "hand-open", "hand-fist") if h in sheet_a]
    a_hand = float(np.median([w * h for w, h in a_hands])) if a_hands else 0.0
    if a_hand:
        for b, _a, how, _tol in PACK_PAIRS:
            if how == "area" and b in out:
                w, h = _size(out[b])
                r = (w * h) / a_hand if w and h else 1.0
                if not 0.5 <= r <= 2.0 and HAND_REFIT[0] <= r <= HAND_REFIT[1]:
                    out[b] = _resize(out[b], (1.0 / r) ** 0.5)
    return out, round(k, 3)


HAND_REFIT = (0.2, 5.0)  # a sheet B hand this far off is still a hand (refitted); further off is something else


BACK_PARTS = ("head-back", "torso-back", "hips-back", "shin-back")


def _near_back(back, front, tol=0.16):
    """15 Dec 2026 (Marcus's backpack, Hassan's shirt tail): a part seen from BEHIND may show what the front does not
    (a backpack, a shirt hanging out, more hair), so its own main color need not be on the front. It is the same
    character when the front's main color is on the back too (any of its colors), as with every other part."""
    if not back or not front or _near(back, front):     # what passed before still passes
        return True
    a = front[0][0]
    return any(float(np.linalg.norm(np.asarray(a) - np.asarray(c))) <= tol for c, _f in back)


def pack_check(sheet_a, sheet_b):
    """Does parts sheet B belong with sheet A (the same character, scale and colors)? -> list of plain problems
    (empty = it matches)."""
    return [m for _b, m in pack_problems(sheet_a, sheet_b)]


def pack_usable(sheet_a, sheet_b):
    """8 Dec 2026: a part of sheet B that does not match sheet A is left out instead of failing the whole build.
    The back view needs all its parts (head, torso, hips from behind, the lower leg from behind): one of them wrong
    leaves the back view out. -> (the parts to use, {part: problem} left out)"""
    probs = {}
    for b, m in pack_problems(sheet_a, sheet_b):
        probs.setdefault(b, m)
    back = ("head-back", "torso-back", "hips-back", "shin-back")
    if any(p in probs for p in back):
        why = next(probs[p] for p in back if p in probs)
        for p in back:
            if p in sheet_b:
                probs.setdefault(p, f"the back view is left out ({why})")
    return {p: v for p, v in sheet_b.items() if p not in probs}, probs


def pack_problems(sheet_a, sheet_b):
    """-> [(part of sheet B, plain problem)]"""
    probs = []
    # a hand's box depends on its shape (two fingers up, a spread palm): each new hand is held against the middle of
    # sheet A's four hands, loosely; a hand at half or twice that size is drawn at another scale
    a_hands = [_size(sheet_a[h]) for h in ("hand-relaxed", "hand-point", "hand-open", "hand-fist") if h in sheet_a]
    a_hand = float(np.median([w * h for w, h in a_hands])) if a_hands else 0.0
    for b, a, how, tol in PACK_PAIRS:
        if b not in sheet_b or a not in sheet_a:
            continue
        (bw, bh), (aw, ah) = _size(sheet_b[b]), _size(sheet_a[a])
        if not (aw and ah and bw and bh):
            continue
        if how == "area":
            r = (bw * bh) / (a_hand or float(aw * ah))
            lo, hi = 0.5, 2.0
        else:
            r = (bh / float(ah)) if how == "h" else (bw / float(aw))
            lo, hi = 1 - tol, 1 + tol
        if not lo <= r <= hi:
            what = "sheet A's hands" if how == "area" and a_hand else f"{a} on sheet A"
            probs.append((b, f"{b} is {round(100 * r)} % the size of {what}: draw sheet B at the same scale"))
        if b not in NO_COLOR_CHECK and not (_near_back if b in BACK_PARTS else _near)(_colors(sheet_b[b]), _colors(sheet_a[a])):
            probs.append((b, f"{b}'s colors do not match {a} on sheet A: the same clothes and skin colors"))
    return probs


TORSO_LAYOUT = (("torsos", ("torso-front", "torso-side")),)


def cut_torsos(rgb, like=None):
    """A "torso with neck" picture (Upload rig's optional second image): the two torsos, front then three-quarter,
    left to right, each with its neck drawn in front of the collar's inside. `like` = the sheet's own two torsos:
    each new one is scaled to its body width (the jacket, not the neck), so it fits the sheet's arms and legs.
    -> ({"torso-front": RGBA, "torso-side": RGBA}, report) or SheetError."""
    rgb = whiten(rgb)
    bg_min = paper_bg_min(rgb)
    found, lab, rep = assign(rgb, TORSO_LAYOUT, bg_min=bg_min)
    out, scales = {}, {}
    for part, blob in found.items():
        rgba, _box = cut_blob(rgb, lab, blob, bg_min=bg_min)
        if like and part in like:
            k = _body_w(like[part]) / max(1.0, _body_w(rgba))
            if abs(k - 1.0) > 0.01:
                rgba = _resize(rgba, k)
            scales[part] = round(float(k), 4)
        out[part] = rgba
    return out, {"layout": "torsos", "scales": scales}


def _body_w(rgba):
    """A torso's body width: the median row width over its middle half (the jacket, not a neck or a hem)."""
    a = np.asarray(rgba)
    m = a[..., 3] > (0.5 if a.dtype != np.uint8 else 127)
    ys = np.where(m.any(axis=1))[0]
    widths = m[ys[0]:ys[-1] + 1].sum(axis=1)
    mid = widths[len(widths) // 4: 3 * len(widths) // 4 + 1]
    return float(np.median(mid if mid.size else widths))


def _resize(rgba, k):
    a = np.asarray(rgba, dtype=np.float64)
    if a.max() > 1.0 + 1e-6:
        a = a / 255.0
    h, w = a.shape[:2]
    nh, nw = max(1, int(round(h * k))), max(1, int(round(w * k)))
    pre = np.concatenate([a[..., :3] * a[..., 3:4], a[..., 3:4]], axis=2)
    if k < 1:
        pre = ndi.gaussian_filter(pre, sigma=(0.5 * (1 / k - 1), 0.5 * (1 / k - 1), 0))
    o = np.stack([ndi.zoom(pre[..., c], (nh / h, nw / w), order=1, mode="nearest", grid_mode=True) for c in range(4)], axis=2)
    o = np.clip(o, 0, 1)
    al = o[..., 3:4]
    return np.concatenate([np.where(al > 1e-4, o[..., :3] / np.maximum(al, 1e-4), 0.0), al], axis=2)


def cut_single(rgb, part=None):
    """A picture of one part (Fix this part) -> float RGBA of the biggest drawing on it (nearby marks joined)."""
    rgb = whiten(rgb)
    bg_min = paper_bg_min(rgb)
    fg = foreground(rgb, bg_min)
    if fg.mean() < 0.002:
        raise SheetError("The picture looks empty. Upload a picture of the part on a white background.")
    items, lab = blobs(fg, max(3, 0.02 * rgb.shape[1]))
    big = max(items, key=lambda b: b["area"])
    rgba, _ = cut_blob(rgb, lab, big, bg_min=bg_min)
    return orient(part, rgba) if part else rgba


def read_sheet(path):
    """A sheet picture -> uint8 RGB (a transparent picture is put on white)."""
    return png_io.flatten_on_white(png_io.read_rgba(path))


def save_pieces(pieces, out_dir, report=None):
    os.makedirs(out_dir, exist_ok=True)
    for part, rgba in pieces.items():
        png_io.write_png(os.path.join(out_dir, f"{part}.png"), rgba)
    if report is not None:
        with open(os.path.join(out_dir, "cut.json"), "w", encoding="utf-8") as fh:
            json.dump(dict(report, schema=SCHEMA, generated_by="tools/parts_sheet.py cut"), fh, indent=1)
            fh.write("\n")


def sheet_json():
    """The layout and the exact prompts, for the Hub (its Copy prompt button and its OpenAI calls use these texts)."""
    return {"schema": SCHEMA, "generated_by": "tools/parts_sheet.py json (do not edit; edit tools/parts_sheet.py)",
            "size": [1024, 1536], "layout": "v3", "rows": [{"row": r, "words": ROW_WORDS[r], "parts": list(ps)} for r, ps in LAYOUT],
            "parts": {p: PART_WORDS[p] for p in ALL_PARTS}, "mouths": [m.upper() for m in MOUTHS],
            "prompt": PROMPT, "part_prompt": PART_PROMPT, "concept_prompt": CONCEPT_PROMPT, "torso_prompt": TORSO_PROMPT,
            "model_prompt": MODEL_PROMPT, "extras_prompt": extras_prompt("{who}"),
            # 12 Dec 2026: the same three prompts written for Gemini (the Hub's ChatGPT | Gemini switch)
            "gemini": {"model_prompt": for_gemini(MODEL_PROMPT, "model"), "prompt": GEMINI_SHEET,
                       "extras_prompt": GEMINI_EXTRAS},
            "extras_rows": [{"row": r, "words": EXTRAS_ROW_WORDS[r], "parts": list(ps)} for r, ps in LAYOUT_EXTRAS],
            "defaults": {"look": "as described by the channel's cast card",
                         "style": "flat 2D cartoon with clean dark outlines, matching the channel's style images"},
            "quadruped": _quadruped_json()}


def _quadruped_json():
    """An animal on four legs (hub batch 1): its own rows and prompt, and the words that make a cast card an animal."""
    import quadruped as q          # (it imports this module)
    return {"rows": [{"row": r, "words": q.ROW_WORDS[r], "parts": list(p)} for r, p in q.LAYOUT], "prompt": q.PROMPT,
            "defaults": {"look": "as described by the channel's cast card",
                         "style": "flat 2D cartoon with clean outlines, matching the channel's style images"},
            "animal_words": list(q.ANIMAL_WORDS), "person_words": list(q.PERSON_WORDS)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prompt")
    p.add_argument("--name")
    p.add_argument("--look")
    p.add_argument("--style")
    c = sub.add_parser("cut")
    c.add_argument("sheet")
    c.add_argument("--out", required=True)
    o = sub.add_parser("part")
    o.add_argument("picture")
    o.add_argument("part", choices=PARTS)
    o.add_argument("--out", required=True)
    x = sub.add_parser("cut-extras", help="parts sheet B (the pack's extras) -> pieces; --like A's pieces folder checks the match")
    x.add_argument("sheet")
    x.add_argument("--out", required=True)
    x.add_argument("--like", help="the folder sheet A was cut into")
    j = sub.add_parser("json")
    j.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "cut-extras":
            pieces, report = cut_extras(read_sheet(a.sheet))
            if a.like:
                like = {f[:-4]: png_io.read_rgba(os.path.join(a.like, f)) for f in os.listdir(a.like) if f.endswith(".png")}
                report["pack_problems"] = pack_check(like, pieces)
            save_pieces(pieces, a.out, report)
            print(json.dumps({"parts": sorted(pieces), "pack_problems": report.get("pack_problems", [])}))
            return 1 if report.get("pack_problems") else 0
        if a.cmd == "json":
            with open(a.out, "w", encoding="utf-8") as fh:
                json.dump(sheet_json(), fh, indent=1, ensure_ascii=False)
                fh.write("\n")
            print(a.out)
            return 0
        if a.cmd == "prompt":
            print(prompt(a.name, a.look, a.style))
            return 0
        if a.cmd == "cut":
            pieces, report = cut_sheet(read_sheet(a.sheet))
            save_pieces(pieces, a.out, report)
            print(json.dumps({"parts": len(pieces), "out": a.out, "rows": report["rows"]}, indent=1))
            return 0
        rgba = cut_single(read_sheet(a.picture), a.part)
        save_pieces({a.part: rgba}, a.out)
        print(json.dumps({"part": a.part, "size": [rgba.shape[1], rgba.shape[0]]}))
        return 0
    except (SheetError, png_io.ImageError) as e:
        print(json.dumps({"error": str(e)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
