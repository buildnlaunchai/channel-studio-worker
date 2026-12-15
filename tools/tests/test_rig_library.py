"""Tests for the character libraries (tools/rig_library.py, kits/libraries/):
the "paths" parser (translate, the masked pose, closing tags), exact bounding
boxes, the face split (brows / eyes / nose / mouth, holes, joined brow-eye
strokes), the "tree" parser (safe elements only, ids, references), every
library.json check, the manifests built from the copied SVGs (offsets,
ground drops, views, freshness), the catalog (index.json) and the Remotion
registry (a new library appears with no code change), no library named in
shared code, and character resolution (exact ids, loose names, suggestions,
expressions, outfits, families, tints, talk cycles). Frames libraries (Kenney
Toon): the PNG reader, the frames manifest checks, ground locks, the measured
walk and run stride, the catalog's actions and files, and a new frames library
with no code change; every library's actions (poses a character has, the hop).
"""
import copy
import io
import json
import math
import os
import shutil
import sys
import struct
import tempfile
import unittest
import zlib
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import rig_library as rig  # noqa: E402



def _png(path, w, h, pixel, ctype=6, filt=0):
    """Write a tiny 8-bit PNG: pixel(x, y) -> (r, g, b, a); every row with filter `filt`."""
    ch = {6: 4, 2: 3}[ctype]
    raw = bytearray()
    prev = bytes(w * ch)
    for y in range(h):
        line = bytearray()
        for x in range(w):
            px = pixel(x, y)
            line += bytes(px[:ch])
        enc = bytearray(line)
        if filt == 1:
            enc = bytearray((line[i] - (line[i - ch] if i >= ch else 0)) & 255 for i in range(len(line)))
        elif filt == 2:
            enc = bytearray((line[i] - prev[i]) & 255 for i in range(len(line)))
        raw += bytes([filt]) + enc
        prev = bytes(line)

    def chunk(t, b):
        return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b) & 0xFFFFFFFF)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ctype, 0, 0, 0))
                 + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))
    return path


def _svg(body, w=100, h=100):
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<svg width="{w}px" height="{h}px" viewBox="0 0 {w} {h}" '
            f'version="1.1" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">'
            f"<title>t</title><desc>d</desc>{body}</svg>")


def _write(tmp, name, text):
    p = os.path.join(tmp, name)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    return p


def _square(x, y, s):
    return f"M{x},{y} L{x + s},{y} L{x + s},{y + s} L{x},{y + s} Z"


SPLIT = {"mid_x": 145, "nose_y": 150, "nose_x": [140, 215], "mouth_y": 195}


class SlugTest(unittest.TestCase):
    def test_slugs(self):
        self.assertEqual(rig.slug("Smile Big.svg"), "smile-big")
        self.assertEqual(rig.slug("* None.svg"), "none")
        self.assertEqual(rig.slug("crossed_arms-1"), "crossed-arms-1")
        self.assertEqual(rig.slug("Angry with Fang"), "angry-with-fang")


class ParseSvgTest(unittest.TestCase):
    def test_paths_in_order_with_fills(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _write(tmp, "a.svg", _svg('<g id="x"><path d="M0,0 L1,1 Z" fill="#ffffff"></path>'
                                          '<path d="M2,2 L3,3 Z" fill="#000000"></path></g>'))
            out = rig.parse_svg(p)
        self.assertEqual(out["canvas"], [100.0, 100.0])
        self.assertEqual([l["fill"] for l in out["layers"]], ["#FFFFFF", "#000000"])
        self.assertEqual((out["layers"][0]["dx"], out["layers"][0]["dy"]), (0.0, 0.0))

    def test_translate_survives_closing_leaf_tags(self):
        # the bug this guards: </use> and </path> popped every open group, so the
        # masked line art of pose/sitting/one_leg_up-2 lost its translate(100, -54)
        body = ('<defs><polygon id="p1" points="0 0 10 0 10 10"></polygon></defs>'
                '<g id="outer"><path d="M0,0 L5,5 Z" fill="#FFFFFF"></path>'
                '<g id="G" transform="translate(100.000000, -54.000000)">'
                '<mask id="m2" fill="white"><use xlink:href="#p1"></use></mask>'
                '<g id="Clip-2"></g>'
                '<path d="M1,1 L2,2 Z" fill="#000000" mask="url(#m2)"></path></g></g>')
        with tempfile.TemporaryDirectory() as tmp:
            out = rig.parse_svg(_write(tmp, "m.svg", _svg(body)))
        fill, ink = out["layers"]
        self.assertEqual((fill["dx"], fill["dy"]), (0.0, 0.0))
        self.assertEqual((ink["dx"], ink["dy"]), (100.0, -54.0))
        self.assertEqual(ink["clip"], "0 0 10 0 10 10")
        self.assertNotIn("clip", fill)


    def test_unsupported_features_raise(self):
        cases = {
            "circle": _svg('<circle cx="1" cy="1" r="1"></circle>'),
            "rotate": _svg('<g transform="rotate(5)"><path d="M0,0 L1,1 Z"></path></g>'),
            "relative": _svg('<path d="m0,0 l1,1 z"></path>'),
            "mask": _svg('<g><mask id="m"></mask><path d="M0,0 L1,1 Z" mask="url(#m)"></path></g>'),
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in cases.items():
                with self.subTest(name):
                    with self.assertRaises(rig.RigError):
                        rig.parse_svg(_write(tmp, name + ".svg", text))


class BboxTest(unittest.TestCase):
    def test_lines(self):
        self.assertEqual(rig.bbox("M10,20 L30,5 L0,40 Z"), [0.0, 5.0, 30.0, 40.0])

    def test_curve_extremes_not_control_points(self):
        # a symmetric arch: control points reach y=-100, the curve itself only y=-75
        b = rig.bbox("M0,0 C0,-100 100,-100 100,0")
        self.assertAlmostEqual(b[1], -75.0, places=6)
        self.assertEqual((b[0], b[2], b[3]), (0.0, 100.0, 0.0))

    def test_offset(self):
        self.assertEqual(rig.bbox("M0,0 L10,10", 5, -5), [5.0, -5.0, 15.0, 5.0])


class FaceSplitTest(unittest.TestCase):
    def test_regions(self):
        d = " ".join([
            _square(60, 60, 30),     # left brow   (centre y 75)
            _square(70, 110, 20),    # left eye    (120)
            _square(190, 62, 30),    # right brow
            _square(195, 112, 20),   # right eye
            _square(160, 150, 30),   # nose        (165, x 175)
            _square(130, 210, 40),   # mouth       (230)
            _square(50, 160, 10),    # a sweat drop (165, x 55): kept with the brows
        ])
        r = rig.split_face(d, SPLIT)
        self.assertEqual(len(rig.subpaths(r["brows"])), 3)
        self.assertEqual(len(rig.subpaths(r["eyes"])), 2)
        self.assertEqual(rig.subpaths(r["nose"]), [_square(160, 150, 30)])
        self.assertEqual(rig.subpaths(r["mouth"]), [_square(130, 210, 40)])
        self.assertTrue(r["blink_ok"])

    def test_a_hole_stays_with_its_outline(self):
        # an open mouth with teeth: the teeth hole must stay in the mouth path for even-odd
        d = " ".join([_square(60, 60, 30), _square(70, 110, 20), _square(190, 62, 30), _square(195, 112, 20),
                      _square(120, 200, 80), _square(130, 210, 20)])
        r = rig.split_face(d, SPLIT)
        self.assertEqual(len(rig.subpaths(r["mouth"])), 2)

    def test_a_dot_inside_a_brow_box_is_not_a_hole(self):
        # a wide unibrow arch whose bounding box covers the eye dots (face "serious"):
        # the dots are not inside the stroke itself, so they are eyes, not holes
        arch = "M50,80 C100,40 200,40 250,80 L250,90 C200,52 100,52 50,90 Z"   # bbox y 50-90, stroke ends near y 72
        d = " ".join([arch, _square(90, 78, 8), _square(200, 78, 8)])
        groups, _ = rig.outer_groups(rig.subpaths(d))
        self.assertEqual(len(groups), 3)

    def test_joined_brow_and_eye_cannot_blink(self):
        d = " ".join([_square(60, 60, 60), _square(190, 62, 30), _square(195, 112, 20), _square(130, 210, 40)])
        r = rig.split_face(d, SPLIT)
        self.assertFalse(r["blink_ok"])



class TreeParserTest(unittest.TestCase):
    def _parse(self, body, prefix="lib-x-"):
        with tempfile.TemporaryDirectory() as tmp:
            return rig.parse_svg_tree(_write(tmp, "t.svg", _svg(body)), prefix)

    def test_shapes_transforms_and_ids(self):
        out = self._parse('<g id="G" transform="translate(5, 6) rotate(10)" fill="#b28b67">'
                          '<defs><polygon id="p" points="0 0 1 0 1 1"></polygon></defs>'
                          '<mask id="m" fill="white"><use xlink:href="#p"></use></mask>'
                          '<path d="M0,0 L1,1 Z" mask="url(#m)" stroke-width="2"></path>'
                          '<circle cx="1" cy="2" r="3" onclick="alert(1)"></circle></g>')
        g = out["layers"][0]
        self.assertEqual(g["el"], "g")
        self.assertEqual(g["a"]["id"], "lib-x-G")
        self.assertEqual(g["a"]["fill"], "#B28B67")
        self.assertEqual(g["a"]["transform"], "translate(5, 6) rotate(10)")
        tags = [c["el"] for c in g["c"]]
        self.assertEqual(tags, ["defs", "mask", "path", "circle"])
        self.assertEqual(g["c"][1]["c"][0]["a"]["href"], "#lib-x-p")
        self.assertEqual(g["c"][2]["a"]["mask"], "url(#lib-x-m)")
        self.assertEqual(g["c"][2]["a"]["strokeWidth"], "2")
        self.assertNotIn("onclick", g["c"][3]["a"])
        self.assertIn("onclick", out["dropped"])

    def test_unsafe_svgs_are_refused(self):
        cases = {
            "script": '<script>alert(1)</script>',
            "foreign": '<foreignObject><div></div></foreignObject>',
            "image": '<image href="https://example.com/x.png"></image>',
            "outside link": '<use xlink:href="https://example.com/a.svg#x"></use>',
            "url": '<path d="M0,0 Z" fill="url(https://example.com/x)"></path>',
            "javascript value": '<path d="M0,0 Z" fill="javascript:alert(1)"></path>',
        }
        for name, body in cases.items():
            with self.subTest(name):
                with self.assertRaises(rig.RigError):
                    self._parse(body)
        with tempfile.TemporaryDirectory() as tmp:
            p = _write(tmp, "e.svg", '<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY a "x">]><svg viewBox="0 0 1 1"></svg>')
            with self.assertRaises(rig.RigError):
                rig.parse_svg_tree(p, "x-")



class ManifestTest(unittest.TestCase):




    def test_generated_files_are_current(self):
        files, _ = rig.generated_files()
        for path, text in files.items():
            with self.subTest(path=os.path.relpath(path, REPO)):
                with open(path, encoding="utf-8") as fh:
                    self.assertEqual(fh.read(), text, "stale: run python3 tools/rig_library.py build")




class LibraryCheckTest(unittest.TestCase):



    def test_shared_code_names_no_library(self):
        # only a library's own folder (and seeds/previews made from data) may name a library
        shared = [os.path.join(rig.LIBS, f) for f in ("rig-core.tsx", "LibraryRig.tsx", "cast.ts")]
        shared += [os.path.join(REPO, "tools", f) for f in ("rig_library.py", "characters.py", "rig_cutout.py")]
        ids = [os.path.basename(d) for d in rig.library_dirs()]
        for path in shared:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            for lid in ids:
                with self.subTest(file=os.path.basename(path), library=lid):
                    self.assertNotIn(lid, text, f"{os.path.basename(path)} names the library {lid}")








class FramesLibraryTest(unittest.TestCase):
    """Kenney Toon Characters: whole-character PNG frames."""






    def test_measure_advance(self):
        # a foot 10 px wide planted 2 px above the ground moves back 12 px a frame; the other foot swings forward
        def frame(back, front):
            rows = [bytearray(100) for _ in range(40)]
            for x in range(back, back + 10):
                rows[37][x] = 255
            for x in range(front, front + 10):
                rows[30][x] = 255
            return [bytes(r) for r in rows], 0
        frames = [frame(60 - 12 * i, 10 + 15 * i) for i in range(4)]
        adv, n = rig.measure_advance(frames, 40, 2)
        self.assertEqual(n, 3)                      # the last step wraps to the first frame: no match, the mean
        self.assertEqual(adv, [12.0, 12.0, 12.0, 12.0])
        mirrored = [([bytes(reversed(r)) for r in rows], d) for rows, d in frames]
        self.assertEqual(rig.measure_advance(mirrored, 40, 2, forward=-1), ([12.0, 12.0, 12.0, 12.0], 3), "a left-facing cycle measures the same")
        self.assertEqual(rig.measure_advance([(r, d) for (r, _), d in zip(frames, [0, 0, 0, 0])][:1] * 2, 40, 20), (None, 0),
                         "no foot in the band: nothing measured")






    def test_a_new_frames_library_needs_no_code(self):
        with tempfile.TemporaryDirectory() as root:
            new = os.path.join(root, "stick")
            for cid in ("red", "blue"):
                d = os.path.join(new, "frames", cid)
                os.makedirs(d)
                body = lambda x, y: (200, 40, 40, 255) if 8 <= x <= 12 and 4 <= y < 30 else (0, 0, 0, 0)
                _png(os.path.join(d, "s_idle.png"), 20, 40, body)
                for i in range(2):          # a two-frame walk: the planted foot moves back 6 px
                    foot = 10 - 6 * i

                    def px(x, y, foot=foot):
                        if 36 <= y < 40 and foot <= x < foot + 6:
                            return (0, 0, 0, 255)
                        return body(x, y) if y < 36 else (0, 0, 0, 0)
                    _png(os.path.join(d, f"s_walk{i}.png"), 20, 40, px)
            _write(new, "LICENSE.md", "CC0")
            with open(os.path.join(new, "library.json"), "w", encoding="utf-8") as fh:
                json.dump({
                    "schema": rig.SCHEMA, "kind": "frames", "id": "stick", "name": "Stick", "credit": "Characters: Stick, CC0",
                    "license": {"name": "CC0", "url": "https://creativecommons.org/publicdomain/zero/1.0/", "file": "LICENSE.md",
                                "commercial_use": True, "attribution_required": False},
                    "art_style": "Sticks.", "source": "Made for this test.", "views": ["front"], "canvas": [20, 40], "facing": "right",
                    "ground": {"mode": "canvas", "contact_band": 2},
                    "characters": {"red": {"label": "Red", "folder": "frames/red"}, "blue": {"label": "Blue", "folder": "frames/blue"}},
                    "actions": {"idle": {"label": "Idle", "frames": ["idle"]},
                                "walk": {"label": "Walk", "frames": ["walk0", "walk1"], "fps": 8, "loop": True, "lock": True}},
                    "roles": {"idle": "idle", "walk": "walk", "run": "walk"},
                    "tint": None, "defaults": {"character": "red"}, "silhouette": {"character": "blue"},
                }, fh)
            built, index, reg = rig.build_all(root)
            m = built[0][1]
            self.assertEqual(m["parts"]["character"]["red"]["actions"]["walk"]["advance"], [6.0, 6.0])
            self.assertEqual(index["libraries"][0]["files"], ["stick/frames/blue/s_idle.png", "stick/frames/blue/s_walk0.png",
                                                              "stick/frames/blue/s_walk1.png", "stick/frames/red/s_idle.png",
                                                              "stick/frames/red/s_walk0.png", "stick/frames/red/s_walk1.png"])
            self.assertEqual(index["libraries"][0]["supports"]["talk_mode"], "bob")      # no talk pose: a small bob
            self.assertIn("jump", m["actions"])                                          # the built-in hop
            self.assertIn("import f0_5 from './stick/frames/red/s_walk1.png';", reg)




if __name__ == "__main__":
    unittest.main()


RG = os.path.join(rig.LIBS, "caparison-rigs")
RIGS = rig.load_manifest("caparison-rigs")


def _tiny_rig(root, lid="tiny"):
    """A minimal rig library: hips, two one-piece legs with a foot contact, a torso, a head with one eye slot."""
    new = os.path.join(root, lid)
    pdir = os.path.join(new, "kid", "pieces")
    os.makedirs(pdir)
    os.makedirs(os.path.join(new, "kid", "thumbs"))
    solid = lambda x, y: (60, 60, 60, 255)
    for name, (w, h) in {"hips": (20, 10), "leg-a": (6, 40), "leg-b": (6, 40), "torso": (20, 30), "head": (16, 16),
                         "eye-open": (4, 4), "eye-shut": (4, 2)}.items():
        _png(os.path.join(pdir, f"{name}.png"), w, h, solid)
    for v in ("front", "side"):
        _png(os.path.join(new, "kid", "thumbs", f"{v}.png"), 8, 8, solid)
    bones = lambda legs: [
        {"id": "pelvis", "piece": "hips", "pivot": [10, 5]},
        {"id": "leg_a", "parent": "pelvis", "at": [6, 5], "piece": legs[0], "pivot": [3, 0]},
        {"id": "leg_b", "parent": "pelvis", "at": [14, 5], "piece": legs[1], "pivot": [3, 0]},
        {"id": "torso", "parent": "pelvis", "at": [10, 0], "piece": "torso", "pivot": [10, 30]},
        {"id": "head", "parent": "torso", "at": [10, 0], "piece": "head", "pivot": [8, 16]},
        {"id": "eye", "parent": "head", "at": [8, 8], "slot": "eye"}]
    rigj = {
        "schema": rig.RIG_SCHEMA,
        "pieces": {"hips": {"scale": 1}, "leg-a": {"scale": 1, "contacts": [[3, 40]]}, "leg-b": {"scale": 1, "contacts": [[3, 40]]},
                   "torso": {"scale": 1}, "head": {"scale": 1}},
        "slots": {"eye": {"pattern": "eye-{state}", "states": ["open", "shut"], "default": "open"}},
        "views": {
            "front": {"label": "Front", "faces": "camera", "root": [0, 60], "bones": bones(["leg-a", "leg-b"]),
                      "draw": ["leg_a", "leg_b", "pelvis", "torso", "head", "eye"]},
            "side": {"label": "Side", "faces": "side", "root": [0, 50], "bones": bones(["leg-a", "leg-b"]),
                     "draw": ["leg_b", "leg_a", "pelvis", "torso", "head", "eye"]}},
        "poses": {"wave": {"label": "Wave", "views": {"front": {"angles": {"torso": 5}}}}},
        "gaits": {"walk": {"view": "side", "frames": 8, "curves": {"swing": [[0, -20], [0.5, 20]]},
                           "bones": {"leg_a": ["swing", 0], "leg_b": ["swing", 0.5]}},
                  "run": {"view": "side", "frames": 8, "smooth": 3, "curves": {"swing": [[0, -30], [0.5, 30]]},
                          "bones": {"leg_a": ["swing", 0], "leg_b": ["swing", 0.5]}}},
        "face": {"expressions": {"neutral": {"eye": "open"}, "sleepy": {"eye": "shut"}}, "blink": ["shut"], "visemes": {}},
    }
    with open(os.path.join(new, "kid", "rig.json"), "w", encoding="utf-8") as fh:
        json.dump(rigj, fh)
    _write(new, "LICENSE.md", "Ours.")
    lib = {
        "schema": rig.SCHEMA, "kind": "rig", "id": lid, "name": "Tiny", "credit": "Characters: ours",
        "license": {"name": "Ours", "url": "https://example.com/", "file": "LICENSE.md", "commercial_use": True, "attribution_required": False},
        "art_style": "Blocks.", "source": "Made for this test.", "views": ["front"], "facing": "right",
        "characters": {"kid": {"label": "Kid", "rig": "kid/rig.json", "default_view": "side",
                               "thumbs": {"front": "kid/thumbs/front.png", "side": "kid/thumbs/side.png"}}},
        "actions": {"idle": {"label": "Idle"}, "walk": {"label": "Walk", "gait": "walk"}, "run": {"label": "Run", "gait": "run"},
                    "wave": {"label": "Wave", "pose": "wave"}},
        "roles": {"idle": "idle", "walk": "walk", "run": "run"},
        "tint": None, "defaults": {"character": "kid", "view": "side"}, "silhouette": {"character": "kid", "view": "front"},
    }
    with open(os.path.join(new, "library.json"), "w", encoding="utf-8") as fh:
        json.dump(lib, fh)
    return new, rigj, lib


class RigLibraryTest(unittest.TestCase):
    """Rig libraries (kind "rig"): cut-out pieces on bones; Caparison Rigs (Mira Hale)."""

    def test_counts(self):
        self.assertEqual(RIGS["kind"], "rig")
        self.assertEqual([t["id"] for t in RIGS["types"]], ["character", "view"])
        mira = RIGS["parts"]["character"]["mira-hale"]
        self.assertEqual(mira["name"], "Mira Hale")
        self.assertEqual(mira["views"], ["front", "three-quarter"])
        self.assertEqual(len(mira["rig"]["pieces"]), 61)           # 66 cut, minus the three reference figures and the two whole skirts (drawn as panels)
        self.assertEqual(mira["expressions"], ["neutral", "suspicious", "shocked", "tired", "determined", "smile", "happy", "sad", "angry", "scared", "surprised", "worried", "scheming"])
        self.assertEqual(sorted(mira["rig"]["poses"]), ["fist", "hand_on_hip", "open_palm", "point", "write"])
        self.assertEqual(sorted(RIGS["actions"]), ["fist", "hand_on_hip", "idle", "jump", "open_palm", "point", "run", "walk", "write"])
        # 7 eyes and 5 brows a side, 10 mouths, 6 hands; the mouth shapes lip sync uses are the face's own
        slots = mira["rig"]["slots"]
        self.assertEqual((len(slots["eye"]["states"]), len(slots["brow"]["states"]), len(slots["mouth"]["states"]), len(slots["hand"]["states"])),
                         (7, 5, 10, 6))
        vis = mira["rig"]["face"]["visemes"]
        self.assertEqual(sorted(set(vis.values())), ["ah", "ee", "eh", "mbp", "oh", "oo", "rest", "wide"])

    def test_sources_are_the_originals(self):
        src = os.path.expanduser("~/Projects/dit-assets/mira")
        sheets = ["arms.png", "body-legs.png", "coat-34.png", "full-look.png", "head-face.png", "torso-v2.png"]
        for name in sheets:
            path = os.path.join(RG, "mira-hale", "source", name)
            with self.subTest(sheet=name):
                self.assertEqual(rig.png_size(path), (1536, 1024))
                orig = os.path.join(src, name)
                if os.path.exists(orig):            # the art is on this machine: byte for byte
                    with open(orig, "rb") as a, open(path, "rb") as b:
                        self.assertEqual(a.read(), b.read())

    def test_every_view_stands_on_one_ground(self):
        mira = RIGS["parts"]["character"]["mira-hale"]["rig"]
        sizes = {p: tuple(d["size"]) for p, d in mira["pieces"].items()}
        ground = RIGS["families"]["rig"]["ground"]
        for vid, v in mira["views"].items():
            placed = rig.rig_pose(mira, vid, sizes, offset=(0, v["shift"]))
            low = max(rig._lowest_contact(mira, placed, f)[0][1] for f in rig.rig_feet(mira, vid))
            self.assertAlmostEqual(low, ground, places=1, msg=vid)

    def test_the_walk_plants_the_stance_foot(self):
        mira = RIGS["parts"]["character"]["mira-hale"]["rig"]
        sizes = {p: tuple(d["size"]) for p, d in mira["pieces"].items()}
        g = mira["gaits"]["walk"]
        n = g["frames"]
        self.assertEqual((n, len(g["advance"]), g["slide"]), (32, 32, 0.0))
        self.assertGreater(g["stride"], 500)               # a real step: about two thirds of her height per cycle
        x = 0.0
        for i in range(n):
            here = rig.rig_pose(mira, g["view"], sizes, angles=rig.gait_angles(g, i / n), offset=(x, g["drop"][i]))
            nxt = rig.rig_pose(mira, g["view"], sizes, angles=rig.gait_angles(g, ((i + 1) % n) / n), offset=(x + g["advance"][i], g["drop"][(i + 1) % n]))
            feet = rig.rig_feet(mira, g["view"])
            lows = {f: rig._lowest_contact(mira, here, f) for f in feet}
            stance = max(feet, key=lambda f: lows[f][0][1])
            (x0, y0), k = lows[stance]
            x1, _ = rig.apply_affine(nxt[stance]["image"], *mira["pieces"][nxt[stance]["piece"]]["contacts"][k])
            with self.subTest(step=i):
                self.assertAlmostEqual(y0, RIGS["families"]["rig"]["ground"] - mira["views"][g["view"]]["shift"], delta=0.05)   # on the ground
                self.assertLess(abs(x1 - x0), 0.05)          # the stance foot does not move
            x += g["advance"][i]
        # the body bobs: lower when the knees bend
        self.assertGreater(max(g["drop"]) - min(g["drop"]), 8)
        # the run is smoothed (an even speed), and says how far its foot slides
        self.assertGreater(mira["gaits"]["run"]["slide"], 0)

    def test_curves(self):
        keys = [[0, -20], [0.25, 0], [0.5, 20], [0.75, 0]]
        for p, v in keys:
            self.assertAlmostEqual(rig.curve_at(keys, p), v)
        self.assertAlmostEqual(rig.curve_at(keys, 1.0), -20)          # periodic
        self.assertAlmostEqual(rig.curve_at(keys, 0.999), rig.curve_at(keys, -0.001), places=6)
        self.assertEqual(rig.curve_at([[0, 7]], 0.3), 7)

    def test_a_new_rig_library_needs_no_code(self):
        with tempfile.TemporaryDirectory() as root:
            _tiny_rig(root)
            built, index, reg = rig.build_all(root)
            m = built[0][1]
            kid = m["parts"]["character"]["kid"]
            g = kid["rig"]["gaits"]["walk"]
            # legs 40 long swinging ±20° in opposite phase: the feet are always level, so one foot stays the stance foot
            # and the body moves exactly as far as it sweeps back, once a cycle (2 · 40 · sin 20°); never while it swings forward
            self.assertEqual(len(g["advance"]), 8)
            self.assertAlmostEqual(g["stride"], 2 * 40 * math.sin(math.radians(20)), delta=0.2)
            self.assertEqual(kid["actions"]["walk"]["slide"], 0.0)
            self.assertEqual(sorted(m["parts"]["view"]), ["front", "side"])
            self.assertEqual((kid["rig"]["views"]["front"]["shift"], kid["rig"]["views"]["side"]["shift"]), (0.0, 10.0))   # the side view stands 10 higher: moved down onto one ground
            lib = index["libraries"][0]
            self.assertEqual((lib["kind"], lib["supports"]["talk_mode"], lib["supports"]["walk"]), ("rig", "mouth", "cycle"))
            self.assertIn("tiny/kid/pieces/leg-a.png", lib["files"])
            self.assertIn("tiny/kid/thumbs/side.png", lib["files"])
            self.assertEqual(lib["types"][0]["parts"][0]["views"]["front"], "tiny/kid/thumbs/front.png")
            self.assertIn("import f0_0 from './tiny/kid/pieces/eye-open.png';", reg)
            r = rig.resolve_character(m, {"parts": {"character": "kid"}, "expression": "sleepy"})
            self.assertEqual(r["parts"], {"character": "kid", "view": "side"})
            self.assertEqual(r["actions"], ["idle", "jump", "run", "walk", "wave"])

    def test_refusals(self):
        def bad(mutate_rig=None, mutate_lib=None):
            with tempfile.TemporaryDirectory() as root:
                new, rj, lib = _tiny_rig(root)
                if mutate_rig:
                    mutate_rig(rj)
                    with open(os.path.join(new, "kid", "rig.json"), "w", encoding="utf-8") as fh:
                        json.dump(rj, fh)
                if mutate_lib:
                    mutate_lib(lib)
                    with open(os.path.join(new, "library.json"), "w", encoding="utf-8") as fh:
                        json.dump(lib, fh)
                with self.assertRaises(rig.RigError) as cm:
                    rig.build_all(root)
                return str(cm.exception)
        self.assertIn("pieces/nope.png", bad(lambda r: r["pieces"].update(nope={"scale": 1})))
        self.assertIn("pieces/eye-wide.png", bad(lambda r: r["slots"]["eye"]["states"].append("wide")))
        self.assertIn("at most once", bad(lambda r: r["views"]["front"]["draw"].append(r["views"]["front"]["draw"][0])))  # 15 Dec: a left-out bone = hidden, allowed
        self.assertIn("must come before it", bad(lambda r: r["views"]["front"]["bones"].reverse()))
        self.assertIn("faces the side", bad(lambda r: r["gaits"]["walk"].update(view="front")))
        self.assertIn("no bone 'arm'", bad(lambda r: r["poses"]["wave"]["views"]["front"]["angles"].update(arm=3)))
        self.assertIn("not a state of that slot", bad(lambda r: r["face"]["expressions"].update(odd={"eye": "wink"})))
        self.assertIn("faces must be", bad(lambda r: r["views"]["front"].pop("faces")))
        self.assertIn("thumbs", bad(mutate_lib=lambda l: l["characters"]["kid"].update(thumbs={"front": "kid/thumbs/back.png"})))
        self.assertIn("gait", bad(mutate_lib=lambda l: l["roles"].update(walk="idle")))

    def test_resolve(self):
        r = rig.resolve_character(RIGS, {"parts": {"character": "mira-hale"}}, exact=True)
        self.assertEqual(r["parts"], {"character": "mira-hale", "view": "three-quarter"})
        self.assertEqual((r["can_blink"], r["can_talk"], r["talk_mode"]), (True, True, "mouth"))
        front = rig.resolve_character(RIGS, {"parts": {"character": "mira-hale", "view": "front"}, "expression": "suspicious"})
        self.assertEqual(front["expression"], "suspicious")
        self.assertEqual(rig.look_of(front), rig.look_of(r), "a view and an expression are not a new look")
        for spec, msg in [({"parts": {"character": "mira-hale", "view": "back"}}, "no view 'back'"),
                          ({"parts": {"character": "mira-hale"}, "expression": "grumpy"}, "unknown expression"),
                          ({"parts": {"character": "mira-hale"}, "poses": {"view": ["front"]}}, "no pose parts"),
                          ({"parts": {"character": "mira-hale", "hat": "x"}}, "no part type hat")]:
            with self.subTest(msg=msg), self.assertRaises(rig.RigError) as cm:
                rig.resolve_character(RIGS, spec)
            self.assertIn(msg, str(cm.exception))

    def test_catalog(self):
        lib = next(l for l in rig.load_index()["libraries"] if l["id"] == "caparison-rigs")
        self.assertEqual((lib["kind"], lib["part_count"], lib["piece_count"]), ("rig", 1, 61))
        self.assertTrue(lib["supports"]["lip_sync"] and lib["supports"]["views"])
        self.assertEqual(len(lib["files"]), 63)                        # 61 pieces and 2 view thumbnails
        mira = lib["types"][0]["parts"][0]
        self.assertEqual(mira["views"]["front"], "caparison-rigs/mira-hale/thumbs/front.png")
        self.assertEqual(mira["default_view"], "three-quarter")
        self.assertEqual([v["id"] for v in lib["types"][1]["parts"]], ["front", "three-quarter"])
        gaits = {a["id"]: a.get("gait") for a in lib["actions"]}
        self.assertEqual((gaits["walk"], gaits["run"]), ("walk", "run"))
        for f in lib["files"]:
            self.assertTrue(os.path.isfile(os.path.join(rig.LIBS, f)), f)


class RigCutoutTest(unittest.TestCase):
    """tools/rig_cutout.py: the background flood, the un-matte (no white halo, the ink kept), skin matching."""

    def setUp(self):
        sys.path.insert(0, os.path.dirname(HERE))
        import rig_cutout
        self.rc = rig_cutout
        np = self.np = __import__("numpy")
        h = w = 60
        yy, xx = np.mgrid[0:h, 0:w]
        r = np.hypot(yy - 30, xx - 30)
        img = np.full((h, w, 3), 255.0)
        ink = np.array([30.0, 24.0, 22.0])
        cover = np.clip(22 - r, 0, 1)[..., None]                   # an anti-aliased disc of ink…
        img = img * (1 - cover) + ink * cover
        fill = np.clip(18 - r, 0, 1)[..., None]                    # …filled with skin…
        img = img * (1 - fill) + np.array([214.0, 149.0, 110.0]) * fill
        hole = np.clip(6 - r, 0, 1)[..., None]                     # …with a white spot inside (an eye white)
        self.img = (img * (1 - hole) + 252.0 * hole).round().astype(np.uint8)

    def test_unmatte(self):
        np = self.np
        bg = self.rc.background(self.img)
        self.assertTrue(bg[0, 0] and not bg[30, 30], "the white inside the art is not background")
        rgba = self.rc.unmatte(self.img, bg)
        self.assertEqual(rgba[0, 0, 3], 0.0)
        self.assertEqual(rgba[30, 30, 3], 1.0)
        self.assertTrue(np.allclose(rgba[30, 30, :3] * 255, 252, atol=1))
        edge = (rgba[..., 3] > 0.2) & (rgba[..., 3] < 0.8)
        self.assertGreater(edge.sum(), 20)
        self.assertLess(self.rc.halo_score(rgba), 60, "the edge is the ink, not a white halo")

    def test_skin(self):
        np = self.np
        rgba = self.rc.unmatte(self.img, self.rc.background(self.img))
        src = self.rc.skin_median(self.img)
        self.assertTrue(np.allclose(src, [214, 149, 110], atol=2))
        out = self.rc.match_skin(rgba, src, [200, 140, 120])
        self.assertTrue(np.allclose(out[30, 15, :3] * 255, [200, 140, 120], atol=3))
        self.assertTrue(np.allclose(out[30, 30], rgba[30, 30]), "the white spot is not skin")
        self.assertTrue(np.allclose(out[..., 3], rgba[..., 3]))

    def test_find_pieces(self):
        two = np_img = self.np.concatenate([self.img, self.img], axis=1)
        boxes = self.rc.find_pieces(np_img, min_area=50)
        self.assertEqual(len(boxes), 2)
        self.assertLess(boxes[0][0], boxes[1][0])
        self.assertIs(two, np_img)


class RigLookTest(unittest.TestCase):
    """Mira Hale's rig looks right at every frame (geometry and pixels, no renderer): the jaw over the collar,
    no joint circle at knees, elbows or shoulders, an invisible coat join, the pen on the clipboard, the hand on
    the hip, and legs that never poke out of the coat."""

    @classmethod
    def setUpClass(cls):
        import numpy as np
        cls.np = np
        cls.rig = RIGS["parts"]["character"]["mira-hale"]["rig"]
        cls.sizes = {p: tuple(d["size"]) for p, d in cls.rig["pieces"].items()}
        cls.pdir = os.path.join(RG, "mira-hale", "pieces")
        cls._alpha, cls._rgba = {}, {}

    def alpha(self, piece):
        if piece not in self._alpha:
            w, h, rows = rig.read_png_alpha(os.path.join(self.pdir, piece + ".png"))
            self._alpha[piece] = self.np.frombuffer(b"".join(rows), dtype=self.np.uint8).reshape(h, w)
        return self._alpha[piece]

    def rgba(self, piece):
        if piece not in self._rgba:
            w, h, data = rig.read_png_rgba(os.path.join(self.pdir, piece + ".png"))
            self._rgba[piece] = self.np.frombuffer(data, dtype=self.np.uint8).reshape(h, w, 4).astype(float)
        return self._rgba[piece]

    def piece_xy(self, placed, bone, x, y):
        """A rig point -> the bone's piece pixels."""
        a, b, c, d, e, f = placed[bone]["image"]
        det = a * d - b * c
        return ((d * (x - e) - c * (y - f)) / det, (-b * (x - e) + a * (y - f)) / det)

    def covers(self, placed, bone, x, y, fade=True):
        """How opaque `bone` draws at the rig point (0-1): its piece's alpha inside its clip, times its fade."""
        b = placed[bone]
        px, py = self.piece_xy(placed, bone, x, y)
        al = self.alpha(b["piece"])
        ix, iy = int(round(px)), int(round(py))
        if not (0 <= iy < al.shape[0] and 0 <= ix < al.shape[1]) or not rig.clip_contains(b["clip"], px, py):
            return 0.0
        v = al[iy, ix] / 255.0
        if fade and b.get("fade"):
            v *= max(0.0, min(1.0, (b["clip"][3] - py) / b["fade"]))
        return v

    def frames(self):
        """(view, label, angles, states, mirror, front_of) for rest, every gesture (held, with its reach) and every walk and run sample."""
        out = []
        for v in self.rig["views"]:
            out.append((v, "rest", {}, {}, {}, []))
            for pid, po in self.rig["poses"].items():
                pv = po["views"][v]
                ang = dict(pv.get("angles", {}))
                if pv.get("reach"):
                    ang, _ = rig.solve_reach(self.rig, v, self.sizes, ang, pv["reach"], pv.get("slots"), pv.get("mirror"))
                out.append((v, pid, ang, pv.get("slots", {}), pv.get("mirror", {}), pv.get("front_of", [])))
        for gid, g in self.rig["gaits"].items():
            for i in range(g["frames"]):
                out.append((g["view"], f"{gid} {i}", rig.gait_angles(g, i / g["frames"]), {}, {}, []))
        return out

    # ---- fix 1: the collar and neck behind the head; the jaw covers the collar
    def test_the_jaw_covers_the_collar(self):
        chin = {"front": (250, 414), "three-quarter": (285, 399)}
        for v, view in self.rig["views"].items():
            draw = view["draw"]
            bones = {b["id"]: b for b in view["bones"]}
            with self.subTest(view=v):
                self.assertLess(draw.index("head"), draw.index("torso"), "the neck goes under the collar")
                self.assertGreater(draw.index("face"), draw.index("torso"), "the jaw is drawn over the collar")
                self.assertEqual(bones["face"]["piece"], bones["head"]["piece"])
                self.assertIsInstance(bones["face"]["clip"][0], list, "the jaw is cut out of the head with a polygon")
                if v == "front":
                    # the front collar reaches up under the chin: there the jaw must be the one drawn on top
                    placed = rig.rig_pose(self.rig, v, self.sizes)
                    x, y = rig.apply_affine(placed["head"]["image"], *chin[v])
                    self.assertGreater(self.covers(placed, "face", x, y), 0.5, "the chin is drawn by the jaw")
                    self.assertGreater(self.covers(placed, "torso", x, y), 0.5, "the collar reaches the chin (so the jaw must cover it)")
                # the jaw keeps no neck: the neck's outline below the chin is not in it
                neck = (250, 470) if v == "front" else (240, 470)
                self.assertFalse(rig.clip_contains(bones["face"]["clip"], *neck))

    # ---- fix 2 and 7: no visible joint circles (knees, elbows, shoulders)
    JOINTS = [("thigh_r", "shin_r"), ("thigh_l", "shin_l"), ("upper_arm_r", "forearm_r"), ("upper_arm_l", "forearm_l")]

    def test_the_cap_circles_are_painted_out(self):
        np = self.np
        spec = json.load(open(os.path.join(RG, "mira-hale", "cutout.json"), encoding="utf-8"))["pieces"]
        for pid, p in spec.items():
            for cx, cy, r, side in p.get("erase_arcs", []):
                img = self.rgba(pid)
                h, w = img.shape[:2]
                yy, xx = np.mgrid[0:h, 0:w]
                ring = (np.abs(np.hypot(xx - cx, yy - cy) - r) < 2) & ((yy < cy - 3) if side == "above" else (yy > cy + 3))
                inside = ring & (img[..., 3] > 250)
                # inside the limb (not its silhouette): more than 6 px from a transparent pixel
                from scipy import ndimage as ndi
                deep = ndi.distance_transform_edt(img[..., 3] > 128) > 6
                arc = inside & deep
                dark = arc & (img[..., :3].mean(axis=2) < 50)         # the outline's ink (the art's sheet: 70-96 % of this ring)
                with self.subTest(piece=pid):
                    self.assertGreater(arc.sum(), 20)
                    self.assertLess(dark.sum() / arc.sum(), 0.15, "the cap's outline no longer crosses the limb (only the pants' own seams)")

    def test_no_joint_circle_shows_at_any_angle(self):
        """The parent (thigh, upper arm) is clipped at the joint and drawn over the child; the child's rounded end
        shows only on the outer side of a bend, never more than the bend itself (a straight joint shows none)."""
        np = self.np
        worst = 0.0
        for v, label, ang, st, mi, front in self.frames():
            placed = rig.rig_pose(self.rig, v, self.sizes, ang, st, mi)
            draw = rig.draw_order(self.rig["views"][v]["draw"], front)
            bones = {b["id"]: b for b in self.rig["views"][v]["bones"]}
            for par, ch in self.JOINTS:
                if par not in placed:
                    continue
                with self.subTest(view=v, frame=label, joint=ch):
                    self.assertGreater(draw.index(par), draw.index(ch), "the parent covers the child's end")
                    clip = placed[par]["clip"]
                    self.assertLessEqual(clip[3], bones[ch]["at"][1] + 3, "the parent's own cap is clipped off at the joint")
                    bend = abs(rig._wrap(rig._angle(placed[ch]["frame"]) - rig._angle(placed[par]["frame"])))
                    # the child's rounded end: its silhouette, 4 px in, on the parent's side of the joint
                    cpx, cpy = bones[ch]["pivot"]
                    al = self.alpha(placed[ch]["piece"])
                    seen = 0
                    for k in range(181):
                        t = math.radians(180 + k)                 # the half toward the parent (up in the child's piece)
                        rr = 0
                        while rr < 80:
                            x, y = cpx + rr * math.cos(t), cpy + rr * math.sin(t)
                            if not (0 <= int(y) < al.shape[0] and 0 <= int(x) < al.shape[1]) or al[int(y), int(x)] < 128:
                                break
                            rr += 1
                        x, y = cpx + (rr - 4) * math.cos(t), cpy + (rr - 4) * math.sin(t)
                        wx, wy = rig.apply_affine(placed[ch]["image"], x, y)
                        if self.covers(placed, par, wx, wy, fade=False) < 0.5:
                            seen += 1
                    worst = max(worst, seen - bend)
                    self.assertLessEqual(seen, bend + 20, f"{seen}° of the end shows at a {bend:.0f}° bend")
        self.assertLess(worst, 20)

    def test_the_shoulder_is_one_shape(self):
        for v, view in self.rig["views"].items():
            draw = view["draw"]
            bones = {b["id"]: b for b in view["bones"]}
            for side in ("r", "l"):
                arm = bones[f"upper_arm_{side}"]
                if draw.index(f"upper_arm_{side}") < draw.index("torso"):
                    continue                                     # the far arm, behind the body
                with self.subTest(view=v, arm=side):
                    sh = bones[f"shoulder_{side}"]
                    self.assertLess(draw.index(f"shoulder_{side}"), draw.index("torso"), "the shoulder's dome is under the coat")
                    self.assertEqual((sh["piece"], sh["pivot"], sh["at"]), (arm["piece"], arm["pivot"], arm["pivot"]))
                    self.assertGreaterEqual(arm["clip"][1], arm["pivot"][1] - 1, "the arm over the coat starts at the shoulder line")
                    self.assertLessEqual(sh["clip"][3], arm["pivot"][1] + 10)
        # the arm and the coat are one color
        np = self.np
        def coat(piece):
            img = self.rgba(piece)
            r, g, b, a = (img[..., i] for i in range(4))
            m = (a > 250) & (r > 150) & (g > 110) & (b < 90) & (r - b > 90)
            return np.median(img[m][:, :3], axis=0)
        self.assertLess(np.abs(coat("upper-arm-1") - coat("torso-front")).max(), 6)

    # ---- fix 3: the coat's join is invisible
    def test_the_coat_join_is_hidden_under_the_upper_coat(self):
        np = self.np
        for v, view in self.rig["views"].items():
            draw = view["draw"]
            bones = {b["id"]: b for b in view["bones"]}
            for k in ("skirt_r", "skirt_l"):
                with self.subTest(view=v, panel=k):
                    self.assertGreater(draw.index("torso"), draw.index(k), "the upper coat is drawn over the skirt")
                    self.assertEqual(bones[k]["parent"], "torso", "the skirt hangs from the coat, so the join holds while it sways")
                    al = self.alpha(bones[k]["piece"])
                    top = int(np.nonzero(al.max(axis=1) >= 128)[0][0])
                    self.assertGreaterEqual(self.rig["pieces"][bones[k]["piece"]]["clip"][1], top + 6, "the skirt's top outline is cut off")
            self.assertTrue(self.rig["pieces"][bones["torso"]["piece"]].get("fade"), "the upper coat's edge fades into the skirt")
        # the skirt's top edge stays under the upper coat at rest and in every walk and run frame
        for v, label, ang, st, mi, _ in self.frames():
            placed = rig.rig_pose(self.rig, v, self.sizes, ang, st, mi)
            for k in ("skirt_r", "skirt_l"):
                b = placed[k]
                y0 = b["clip"][1]
                al = self.alpha(b["piece"])
                xs = np.nonzero(al[y0 + 1] >= 128)[0]
                for x in np.linspace(xs.min(), xs.max(), 12)[1:-1]:
                    wx, wy = rig.apply_affine(b["image"], x, y0 + 1)
                    cov = max(self.covers(placed, bb, wx, wy) for bb in ("torso", "belt", "waist") if bb in placed)
                    with self.subTest(view=v, frame=label, panel=k, x=round(x)):
                        self.assertGreater(cov, 0.85, "the skirt's top edge shows")
        # the width matches at the waist: the panels' outer edges meet the coat's outer edges (rest, 4 units)
        for v in self.rig["views"]:
            placed = rig.rig_pose(self.rig, v, self.sizes)
            t = placed["torso"]
            ta = self.alpha(t["piece"])
            y = t["clip"][3] - t["fade"]
            xs = np.nonzero(ta[y] >= 128)[0]
            left = rig.apply_affine(t["image"], xs.min(), y)[0]
            right = rig.apply_affine(t["image"], xs.max(), y)[0]
            for k, edge, want in (("skirt_r", "min", left), ("skirt_l", "max", right)):
                b = placed[k]
                pa = self.alpha(b["piece"])
                row = b["clip"][1] + 2
                px = getattr(np.nonzero(pa[row] >= 128)[0], edge)()
                got = rig.apply_affine(b["image"], px, row)[0]
                with self.subTest(view=v, panel=k):
                    self.assertLess(abs(got - want), 4.5)
        # and its color
        def coat(piece):
            img = self.rgba(piece)
            r, g, b, a = (img[..., i] for i in range(4))
            m = (a > 250) & (r > 150) & (g > 110) & (b < 90) & (r - b > 90)
            return np.median(img[m][:, :3], axis=0)
        for k in ("skirt-front-1", "skirt-front-2", "skirt-three-quarter-1", "skirt-three-quarter-2"):
            self.assertLess(np.abs(coat(k) - coat("torso-front")).max(), 6, k)

    # ---- fix 4: the pen tip stays on the clipboard
    def test_the_pen_tip_stays_on_the_clipboard(self):
        for v in self.rig["views"]:
            pv = self.rig["poses"]["write"]["views"][v]
            r = pv["reach"]
            board = self.rgba(f"hand-{pv['slots'][r['to']]}")
            self.assertEqual(pv["slots"][r["end"]], "pen")
            for t in range(r["period"]):
                ang, err = rig.solve_reach(self.rig, v, self.sizes, dict(pv["angles"]), r, pv["slots"], pv["mirror"], t)
                placed = rig.rig_pose(self.rig, v, self.sizes, ang, pv["slots"], pv["mirror"])
                tip = rig.apply_affine(placed[r["end"]]["image"], *r["tip"])
                px, py = self.piece_xy(placed, r["to"], *tip)
                R, G, B, A = board[int(round(py)), int(round(px))]
                with self.subTest(view=v, frame=t):
                    self.assertLess(err, 0.5)
                    self.assertTrue(A > 200 and 45 < R < 115 and 25 < G < 85 and B < 65 and R > G,
                                    f"the pen tip is on the board's brown surface (got {R:.0f},{G:.0f},{B:.0f})")
            # the clipboard is pinned to the hand that holds it (one piece), and the pen hand is drawn over it
            order = rig.draw_order(self.rig["views"][v]["draw"], pv["front_of"])
            self.assertGreater(order.index(r["end"]), order.index(r["to"]))
            # and the board is seen: at least half of it is not hidden by an arm or sleeve drawn after it
            np = self.np
            above = [b for b in order[order.index(r["to"]) + 1:] if b != r["end"]]
            brown = (board[..., 3] > 200) & (board[..., 0] > 45) & (board[..., 0] < 115) & (board[..., 1] < 85) & (board[..., 2] < 65)
            ys, xs = np.nonzero(brown[::4, ::4])
            hidden = 0
            for y, x in zip(ys * 4, xs * 4):
                wx, wy = rig.apply_affine(placed[r["to"]]["image"], x, y)
                if any(self.covers(placed, b, wx, wy) > 0.5 for b in above):
                    hidden += 1
            with self.subTest(view=v, what="the board is visible"):
                self.assertLess(hidden / len(ys), 0.5, f"{hidden / len(ys):.0%} of the board is hidden")

    # ---- fix 5: the hand rests on the hip at the belt line, the elbow out
    def test_hand_on_hip(self):
        for v in self.rig["views"]:
            pv = self.rig["poses"]["hand_on_hip"]["views"][v]
            r = pv["reach"]
            ang, err = rig.solve_reach(self.rig, v, self.sizes, dict(pv["angles"]), r, pv["slots"], pv.get("mirror"))
            placed = rig.rig_pose(self.rig, v, self.sizes, ang, pv["slots"], pv.get("mirror"))
            sx = placed[r["bones"][0]]["frame"][4]
            ex = placed[r["bones"][1]]["frame"][4]
            torso = placed["torso"]
            ta = self.alpha(torso["piece"])
            ax, ay = r["at"]
            row = self.np.nonzero(ta[int(ay)] >= 128)[0]
            with self.subTest(view=v):
                self.assertLess(err, 0.5, "the hand reaches the hip")
                self.assertEqual(r["to"], "torso")
                self.assertLess(abs(ax - row.min()), 14, "at the coat's side, not on the stomach")
                belt = {"front": (630, 700), "three-quarter": (630, 700)}[v]   # the belt rows of torso-v2
                self.assertTrue(belt[0] <= ay <= belt[1], "at the belt line")
                self.assertLess(ex, sx - 40, "the elbow points out")

    # ---- fix 6: the skirt follows the legs; no leg pokes out of the coat
    def test_legs_stay_under_the_coat(self):
        np = self.np
        worst, where = 0.0, ""
        for gid, g in self.rig["gaits"].items():
            # the front panel follows whichever thigh is forward, the back panel whichever is back; later and smaller
            th = g["curves"]["thigh"]
            for name, pick in (("flap_front", min), ("flap_back", max)):
                for ph, val in g["curves"][name]:
                    self.assertAlmostEqual(val, pick(rig.curve_at(th, ph), rig.curve_at(th, ph + 0.5)), delta=0.02)
            for k in ("skirt_r", "skirt_l"):
                self.assertIn(g["bones"][k][0], ("flap_front", "flap_back"))
                self.assertLess(g["bones"][k][1], 0, f"{gid}: {k} lags the legs")
                self.assertLess(g["bones"][k][2], 1.0, f"{gid}: {k} swings less than the legs")
            for i in range(g["frames"]):
                ang = rig.gait_angles(g, i / g["frames"])
                placed = rig.rig_pose(self.rig, g["view"], self.sizes, ang)
                rows = {}
                hem = -1e9
                for k in ("skirt_r", "skirt_l"):
                    b = placed[k]
                    al = self.alpha(b["piece"])
                    ys, xs = np.nonzero(al[::2, ::2] >= 128)
                    for y, x in zip(ys * 2, xs * 2):
                        if not rig.clip_contains(b["clip"], x, y):
                            continue
                        wx, wy = rig.apply_affine(b["image"], x, y)
                        key = int(wy // 4)
                        lo, hi = rows.get(key, (1e9, -1e9))
                        rows[key] = (min(lo, wx), max(hi, wx))
                        hem = max(hem, wy)
                for th in ("thigh_r", "thigh_l"):
                    b = placed[th]
                    al = self.alpha(b["piece"])
                    ys, xs = np.nonzero(al[::3, ::3] >= 128)
                    for y, x in zip(ys * 3, xs * 3):
                        if not rig.clip_contains(b["clip"], x, y):
                            continue
                        wx, wy = rig.apply_affine(b["image"], x, y)
                        if wy > hem - 50 or int(wy // 4) not in rows:
                            continue                     # near the hem the legs come out of the coat, as they should
                        lo, hi = rows[int(wy // 4)]
                        out = max(lo - wx, wx - hi, 0.0)
                        if out > worst:
                            worst, where = out, f"{gid} frame {i}: {th} at y {wy:.0f}"
        self.assertLessEqual(worst, 3, f"a leg pokes {worst:.0f} units out of the coat ({where if worst else ''})")


    # ---- v2 torso (shirt collar with points, a visible neck; no tall collar)
    def test_the_v2_torso_and_its_neck(self):
        spec = json.load(open(os.path.join(RG, "mira-hale", "cutout.json"), encoding="utf-8"))
        self.assertEqual(spec["sheets"]["torso-v2"], "source/torso-v2.png")
        stub = {"front": 250, "three-quarter": 244}           # the neck's center in the torso pieces (piece x)
        for v, view in self.rig["views"].items():
            bones = {b["id"]: b for b in view["bones"]}
            t = bones["torso"]["piece"]
            with self.subTest(view=v):
                self.assertEqual(spec["pieces"][t]["sheet"], "torso-v2", "the old torso (tall teal collar) is gone")
                self.assertNotIn("belt", bones, "the v2 torso has its whole belt")
                placed = rig.rig_pose(self.rig, v, self.sizes)
                top = self.rig["pieces"][t]["clip"][1]
                for dx in (-30, 0, 30):
                    # the neck's top edge (its outline cut off) lies under the jaw, or meets the head's own neck
                    # skin just above it (the three-quarter jaw is a diagonal): no seam where the necks meet
                    x, y = rig.apply_affine(placed["torso"]["image"], stub[v] + dx, top + 1)
                    jaw = self.covers(placed, "face", x, y)
                    above = rig.apply_affine(placed["torso"]["image"], stub[v] + dx, top - 4)
                    self.assertGreater(max(jaw, self.covers(placed, "head", *above)), 0.5, f"the neck's top edge at {dx} meets the head")
                # the head's own neck end is hidden under the torso's neck
                hx, hy = rig.apply_affine(placed["head"]["image"], 250 if v == "front" else 245, 470)
                self.assertGreater(self.covers(placed, "torso", hx, hy), 0.5)

    # ---- the writing hand: her right hand, not mirrored, the wrist on the forearm's line
    def test_the_writing_hand_continues_the_forearm(self):
        for v in self.rig["views"]:
            pv = self.rig["poses"]["write"]["views"][v]
            r = pv["reach"]
            with self.subTest(view=v):
                self.assertEqual((r["end"], r["bones"]), ("hand_r", ["upper_arm_r", "forearm_r"]))
                self.assertEqual(pv["slots"]["hand_r"], "pen")
                self.assertIs(pv["mirror"].get("hand_r"), False, "the back of the hand to the camera: never mirrored")
                self.assertEqual(pv["angles"].get("hand_r", 0), 0, "the wrist is straight")
                self.assertIn("hand_r", pv["front_of"])
            for t in range(0, r["period"], 6):
                ang, _ = rig.solve_reach(self.rig, v, self.sizes, dict(pv["angles"]), r, pv["slots"], pv["mirror"], t)
                placed = rig.rig_pose(self.rig, v, self.sizes, ang, pv["slots"], pv["mirror"])
                fa, hd = rig._angle(placed["forearm_r"]["frame"]), rig._angle(placed["hand_r"]["frame"])
                # the hand piece's aim (wrist -> knuckles) points down the forearm
                with self.subTest(view=v, frame=t):
                    self.assertLess(abs(rig._wrap(hd - fa)), 1.0)

    def test_the_clipboard_stays_inside_the_figure_box(self):
        np = self.np
        vx, vy, vw, vh = RIGS["families"]["rig"]["view"]
        for v, view in self.rig["views"].items():
            pv = self.rig["poses"]["write"]["views"][v]
            r = pv["reach"]
            board = self.alpha("hand-clipboard")
            ys, xs = np.nonzero(board[::5, ::5] >= 128)
            for t in range(0, r["period"], 4):
                ang, _ = rig.solve_reach(self.rig, v, self.sizes, dict(pv["angles"]), r, pv["slots"], pv["mirror"], t)
                placed = rig.rig_pose(self.rig, v, self.sizes, ang, pv["slots"], pv["mirror"], offset=(0, view["shift"]))
                hold = r["to"]
                pts = [rig.apply_affine(placed[hold]["image"], x * 5, y * 5) for y, x in zip(ys, xs)]
                with self.subTest(view=v, frame=t):
                    self.assertGreaterEqual(min(p[0] for p in pts), vx + 10)
                    self.assertLessEqual(max(p[0] for p in pts), vx + vw - 10, "the clipboard would be cut off")
                    self.assertGreaterEqual(min(p[1] for p in pts), vy)

    # ---- the far shoulder (three-quarter): nothing of it shows past the coat
    def test_the_far_shoulder_stays_behind_the_coat(self):
        np = self.np
        v = "three-quarter"
        placed = rig.rig_pose(self.rig, v, self.sizes)
        if "shoulder_l" not in placed:
            return
        b = placed["shoulder_l"]
        al = self.alpha(b["piece"])
        ys, xs = np.nonzero(al[::3, ::3] >= 200)
        shown = total = 0
        for y, x in zip(ys * 3, xs * 3):
            if not rig.clip_contains(b["clip"], x, y):
                continue
            total += 1
            wx, wy = rig.apply_affine(b["image"], x, y)
            if max(self.covers(placed, k, wx, wy) for k in ("torso", "upper_arm_l", "face", "head")) < 0.5:
                shown += 1
        self.assertGreater(total, 20)
        self.assertLess(shown / total, 0.03, f"{shown / total:.0%} of the far shoulder dome shows past the coat")

    # ---- the joint caps are painted out crisply (copied, not blurred)
    def test_painting_out_a_cap_does_not_blur(self):
        np = self.np
        import rig_cutout as rc
        img = np.zeros((60, 60, 4))
        img[..., 3] = 1.0
        img[:, :30, :3] = (0.8, 0.6, 0.2)
        img[:, 30:, :3] = (0.6, 0.4, 0.1)
        yy, xx = np.mgrid[0:60, 0:60]
        ring = np.abs(np.hypot(xx - 30, yy - 30) - 15) < 1.5
        img[ring, :3] = 0.1
        out = rc.erase_arc(img, 30, 30, 15, "above", width=2.5, inside=0)
        colors = {tuple(np.round(c, 3)) for c in out[..., :3].reshape(-1, 3)}
        self.assertLessEqual(colors, {(0.8, 0.6, 0.2), (0.6, 0.4, 0.1), (0.1, 0.1, 0.1)}, "a painted pixel is a blend")
        self.assertTrue((out[ring & (yy > 31)] == img[ring & (yy > 31)]).all(), "the lower half of the ring is kept")
        self.assertFalse((out[ring & (yy < 22), 0] == 0.1).any(), "the upper half is painted out")
