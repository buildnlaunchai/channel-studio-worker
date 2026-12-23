"""The rig engine for uploaded and OpenAI sheets (autorig.build_rig): what Rico's preview showed wrong,
checked on the built rigs (Rico, a real ChatGPT sheet; Desmond, the sample) and on Mira's hand-made rig.

  1. layers: the neck and head behind the torso's collar, the face (the head above its chin) in front of
     it, so the collar is behind the chin and never covers it; the chin clears the collar;
  2. shoulders: the sleeve's top sits on the torso's own shoulder line, never above it (no shrug);
  3. elbows: in every gesture (Hand on hip's reach and the wave's wiggle too), in every walk and run
     frame, the elbow points out (or back) and down, never in or up;
  4. joints: round, overlapping limb ends at the shoulders, elbows, hips and knees;
  5. faces: every expression its own eyes, brows and mouth; a big open smile for happy;
  and the layout v2 parts (a neck of its own) used when a sheet has them.
Needs numpy and scipy only (no Pillow, no Remotion).
"""
import json
import math
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import autorig  # noqa: E402
import character_build as cb  # noqa: E402
import parts_sheet as ps  # noqa: E402
import png_io  # noqa: E402
import rig_cutout as rc  # noqa: E402
import rig_library as rl  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
RICO = os.path.join(HERE, "fixtures", "rico-parts-sheet.png")
RICO8 = os.path.join(HERE, "fixtures", "rico-sheet-v8.png")     # a real ChatGPT sheet made with the 8-row prompt (v2)
TORSOS = os.path.join(HERE, "fixtures", "rico-torso-neck.png")  # ChatGPT's two torsos with their necks (Upload rig's torso image)
DESMOND = os.path.join(ROOT, "kits", "libraries", "samples", "desmond-parts-sheet.png")
MIRA = os.path.join(ROOT, "kits", "libraries", "caparison-rigs", "mira-hale")
BUILD = "11111111-2222-4333-8444-555555555555"
_BUILT = {}
_TMP = []


def built(sheet, key, parts_dir=None, torso=None):
    """The character folder of a rig built from a sheet (no preview), built once per test run."""
    k = (sheet, key, parts_dir, torso)
    if k not in _BUILT:
        d = tempfile.mkdtemp()
        _TMP.append(d)
        folder = cb.from_sheet(sheet, d, key, key.title(), "upload", BUILD, parts_dir=parts_dir, log=lambda *_: None,
                               torso_path=torso)
        _BUILT[k] = os.path.join(folder, key)
    return _BUILT[k]


def tearDownModule():
    for d in _TMP:
        shutil.rmtree(d, ignore_errors=True)
    # (other test modules borrow `built`: forget what was removed, so a later one builds again)
    _TMP.clear()
    _BUILT.clear()


def load(cdir):
    with open(os.path.join(cdir, "rig.json")) as fh:
        return json.load(fh), rc.piece_sizes(cdir)


def piece_alpha(cdir, part):
    return np.asarray(png_io.read_rgba(os.path.join(cdir, "pieces", f"{part}.png")))[..., 3] > 127


def pt(P, bone):
    return P[bone]["frame"][4], P[bone]["frame"][5]


def elbow_out(view, S, E, W, torso_x):
    """How far the elbow sits out (front: away from the body; three-quarter: back) and down of the line
    shoulder -> wrist, in rig units; with the hand raised above the shoulder, down is what counts."""
    dx, dy = W[0] - S[0], W[1] - S[1]
    L = math.hypot(dx, dy) or 1.0
    out = (-1.0 if S[0] < torso_x else 1.0) if view == "front" else -1.0
    o = (out, 0.7) if W[1] > S[1] else (0.3 * out, 1.0)
    n = (-dy / L, dx / L)
    if n[0] * o[0] + n[1] * o[1] < 0:
        n = (-n[0], -n[1])
    return (E[0] - S[0]) * n[0] + (E[1] - S[1]) * n[1]


def bend(S, E, W):
    a = math.degrees(math.atan2(W[1] - E[1], W[0] - E[0]) - math.atan2(E[1] - S[1], E[0] - S[0]))
    return abs((a + 180) % 360 - 180)


def elbows_inward(cdir):
    """Every arm in every pose (its reach solved, its wiggle at both ends) and every gait frame whose
    elbow bends in or up (a straight arm, under 8 degrees, never counts). -> [(where, view, side, …)]."""
    rig, sizes = load(cdir)
    bad = []

    def check(name, view, P, s):
        S, E, W = pt(P, f"upper_arm_{s}"), pt(P, f"forearm_{s}"), pt(P, f"hand_{s}")
        d = elbow_out(view, S, E, W, P["torso"]["frame"][4])
        if d < -1.0 and bend(S, E, W) > 8:
            bad.append((name, view, s, round(d, 1), round(bend(S, E, W))))

    for pid, pose in rig["poses"].items():
        for view, pv in pose["views"].items():
            variants = [dict(pv.get("angles", {}))]
            for b, (amp, _period) in (pv.get("wiggle") or {}).items():
                for sg in (-1, 1):
                    v = dict(pv.get("angles", {}))
                    v[b] = v.get(b, 0) + sg * amp
                    variants.append(v)
            for ang in variants:
                if pv.get("reach"):
                    ang, _ = rl.solve_reach(rig, view, sizes, ang, pv["reach"], states=pv.get("slots"))
                P = rl.rig_pose(rig, view, sizes, ang, pv.get("slots"))
                for s in ("r", "l"):
                    if any(k in ang for k in (f"upper_arm_{s}", f"forearm_{s}")):
                        check(pid, view, P, s)
    for gid, g in rig["gaits"].items():
        for i in range(g["frames"]):
            P = rl.rig_pose(rig, g["view"], sizes, angles=rl.gait_angles(g, i / g["frames"]))
            for s in ("r", "l"):
                check(f"{gid}@{i}", g["view"], P, s)
    return bad


class ElbowTest(unittest.TestCase):
    def test_elbows_point_out_and_down_in_every_pose_and_stride(self):
        for name, cdir in (("rico", built(RICO, "rico")), ("desmond", built(DESMOND, "desmond")), ("mira", MIRA)):
            with self.subTest(name):
                self.assertEqual(elbows_inward(cdir), [])

    def test_an_arm_drawn_leaning_hangs_straight_at_rest(self):
        # Rico's upper arm is drawn 9 degrees off: the rest pose takes that out, so his arms hang like Desmond's
        for cdir in (built(RICO, "rico"), built(DESMOND, "desmond")):
            rig, sizes = load(cdir)
            P = rl.rig_pose(rig, "front", sizes)
            for s, sign in (("r", -1), ("l", 1)):
                S, E, W = pt(P, f"upper_arm_{s}"), pt(P, f"forearm_{s}"), pt(P, f"hand_{s}")
                upper = math.degrees(math.atan2(E[0] - S[0], E[1] - S[1]))
                self.assertAlmostEqual(upper, sign * 5.0, delta=1.0)          # splayed 5 degrees out
                self.assertLess(bend(S, E, W), 6)


class LayerTest(unittest.TestCase):
    def test_collar_behind_the_chin_neck_behind_the_collar(self):
        for name in ("rico", "desmond"):
            cdir = built(RICO if name == "rico" else DESMOND, name)
            rig, sizes = load(cdir)
            for view, v in rig["views"].items():
                with self.subTest(f"{name} {view}"):
                    draw = v["draw"]
                    self.assertLess(draw.index("head"), draw.index("torso"))     # the neck goes in under the collar
                    self.assertGreater(draw.index("face"), draw.index("torso"))  # the face (above the chin) on top
                    for f in ("eye_r", "eye_l", "brow_r", "brow_l", "mouth"):
                        self.assertGreater(draw.index(f), draw.index("face"))
                    face = next(b for b in v["bones"] if b["id"] == "face")
                    head = face["piece"]
                    m = piece_alpha(cdir, head)
                    y0, y1, _, _ = autorig._rows(m)
                    widths = m.sum(axis=1)
                    neck_w = float(np.median(widths[y1 - int(0.06 * (y1 - y0)):y1 + 1]))
                    tip = next(y for y in range(y1 - int(0.04 * (y1 - y0)), y0, -1) if widths[y] > 1.12 * neck_w)
                    self.assertGreaterEqual(face["clip"][3], tip)                # the whole chin is in front

    def test_the_chin_clears_the_collar(self):
        cdir = built(RICO, "rico")
        rig, sizes = load(cdir)
        build = json.load(open(os.path.join(os.path.dirname(cdir), "build.json")))
        for view, torso, head in (("front", "torso-front", "head-front"), ("three-quarter", "torso-side", "head-side")):
            P = rl.rig_pose(rig, view, sizes)
            chin = rl.apply_affine(P["head"]["image"], *build["parts"][head]["joints"]["chin"])[1]
            tm = piece_alpha(cdir, torso)
            nx = build["parts"][torso]["joints"]["neck"][0]
            collar_top = min(float(np.argmax(tm[:, c])) for c in range(int(nx) - 10, int(nx) + 11) if tm[:, c].any())
            collar = rl.apply_affine(P["torso"]["image"], nx, collar_top)[1]
            self.assertLess(chin, collar - 5, view)                      # a little neck shows between them

    def test_a_neck_of_its_own_goes_behind_the_collar(self):
        # a v2 sheet draws the neck alone: here a neck picture is added to Desmond (Fix this part's way)
        d = tempfile.mkdtemp()
        try:
            yy, xx = np.mgrid[0:90, 0:60]
            cap = ((np.abs(xx - 30) <= 22) & (yy >= 22) & (yy <= 68)) | (np.hypot(xx - 30, yy - 22) <= 22) | (np.hypot(xx - 30, yy - 68) <= 22)
            img = np.full((90, 60, 4), 255, np.uint8)
            img[cap] = (200, 140, 110, 255)
            png_io.write_png(os.path.join(d, "neck.png"), img)
            cdir = built(DESMOND, "desmond", parts_dir=d)
            rig, _ = load(cdir)
            for view, v in rig["views"].items():
                bones = {b["id"]: b for b in v["bones"]}
                self.assertEqual(bones["neck"]["parent"], "torso")
                self.assertEqual(bones["head"]["parent"], "neck")
                self.assertLess(v["draw"].index("neck"), v["draw"].index("torso"))
                self.assertLess(v["draw"].index("neck"), v["draw"].index("head"))
        finally:
            shutil.rmtree(d, ignore_errors=True)


class ShoulderTest(unittest.TestCase):
    def test_the_sleeve_top_sits_on_the_shoulder_line_not_above(self):
        for name in ("rico", "desmond"):
            cdir = built(RICO if name == "rico" else DESMOND, name)
            rig, sizes = load(cdir)
            build = json.load(open(os.path.join(os.path.dirname(cdir), "build.json")))
            P = rl.rig_pose(rig, "front", sizes)
            tm = piece_alpha(cdir, "torso-front")
            um = piece_alpha(cdir, "upper-arm")
            ux = build["parts"]["upper-arm"]["joints"]["top"][0]
            sleeve_top = rl.apply_affine(P["upper_arm_r"]["image"], ux, autorig._rows(um)[0])
            sx = build["parts"]["torso-front"]["joints"]["shoulder_r"][0]
            line = rl.apply_affine(P["torso"]["image"], sx, autorig._top_at(tm, sx))[1]
            with self.subTest(name):
                self.assertGreaterEqual(sleeve_top[1], line - 2)          # never sticks up past the shoulder (a shrug)


class JointCapTest(unittest.TestCase):
    def test_a_square_end_becomes_round_with_its_outline(self):
        a = np.zeros((120, 40, 4))
        a[:, :] = [0.2, 0.3, 0.7, 1.0]
        a[:, :3, :3] = [0.05, 0.05, 0.1]                                # a dark outline down the sides
        a[:, -3:, :3] = [0.05, 0.05, 0.1]
        r = autorig.round_end(a, [20, 100], "bottom")
        self.assertEqual(float(r[119, 0, 3]), 0.0)                      # the square corners are gone
        self.assertEqual(float(r[119, 39, 3]), 0.0)
        self.assertGreater(float(r[118, 20, 3]), 0.9)                   # the middle of the end stays
        self.assertLess(float(r[118, 20, :3].mean()), 0.2)              # and is outlined again
        self.assertGreater(float(r[60, 20, :3].mean()), 0.3)            # the rest of the limb is untouched

    def test_built_limbs_have_round_ends_around_their_joints(self):
        cdir = built(RICO, "rico")
        rig, _ = load(cdir)
        build = json.load(open(os.path.join(os.path.dirname(cdir), "build.json")))
        for part, joint, end in autorig.CAP_ENDS:
            # shin-back comes only from parts sheet B (7 Dec 2026); Rico's sheet has none, and round_ends skips a part
            # the rig does not have
            if part not in build["parts"]:
                continue
            with self.subTest(f"{part} {joint}"):
                a = piece_alpha(cdir, part)
                jx, jy = build["parts"][part]["joints"][joint]
                row = a[int(round(jy))]
                xs = np.where(row)[0]
                rad, cx = (xs[-1] - xs[0] + 1) / 2.0, (xs[-1] + xs[0]) / 2.0
                yy, xx = np.nonzero(a)
                beyond = (yy < jy) if end == "top" else (yy > jy)
                dist = np.hypot(xx[beyond] - cx, yy[beyond] - jy)
                self.assertLessEqual(float(dist.max()), rad + 1.5)       # nothing past the round cap


class FaceTest(unittest.TestCase):
    def test_every_expression_reads_on_its_own(self):
        rig, _ = load(built(RICO, "rico"))
        ex = rig["face"]["expressions"]
        looks = {eid: tuple(sorted(e.items())) for eid, e in ex.items()}
        self.assertEqual(len(set(looks.values())), len(looks))          # no two expressions look the same
        for eid, e in ex.items():
            for key, st in e.items():
                slot = key.split("_")[0]
                self.assertIn(f"{slot}-{st}", rig["pieces"], (eid, key))  # a real piece for every state
        self.assertEqual(ex["happy"], {"eye": "happy", "brow": "happy", "mouth": "smile"})
        self.assertNotEqual(ex["suspicious"]["brow_r"], ex["suspicious"]["brow_l"])

    def test_the_made_face_parts(self):
        pieces, _ = ps.cut_sheet(ps.read_sheet(RICO))
        out, made = autorig.face_extras(pieces)
        self.assertEqual(sorted(made), sorted(["eye-happy", "eye-sad", "eye-angry", "brow-happy", "brow-surprised",
                                               "mouth-smile", "mouth-grin", "mouth-frown", "mouth-shout", "mouth-sad",
                                           "mouth-tight", "mouth-tense"]))
        self.assertFalse(autorig._arc_middle_low(out["eye-happy"]))      # a happy squint arches up (^)
        self.assertGreaterEqual(out["mouth-smile"].shape[1], 1.8 * pieces["mouth-d"].shape[1])   # a BIG smile
        sm = out["mouth-smile"]
        self.assertGreater(float((sm[..., 3] > 0.5).mean()), 0.3)       # open and filled, not a line
        self.assertTrue(autorig._arc_middle_low(out["mouth-frown"]) is False)
        # a sheet that draws them (layout v2) keeps its own
        drawn = dict(pieces, **{"mouth-smile": pieces["mouth-d"]})
        self.assertIs(autorig.face_extras(drawn)[0]["mouth-smile"], pieces["mouth-d"])

    def test_a_brow_state_sits_higher_or_lower(self):
        rig, _ = load(built(RICO, "rico"))
        piv = {s: rig["pieces"][f"brow-{s}"].get("pivot") for s in ("neutral", "surprised", "angry")}
        self.assertIsNone(piv["neutral"])
        self.assertGreater(piv["surprised"][1], piv["angry"][1])         # a lower pivot = drawn higher

    def test_a_freestyle_rig_falls_back_to_the_states_it_draws(self):
        ex = autorig.expressions_for({f"eye-{s}" for s in ("open", "half", "closed", "wide")}
                                     | {f"brow-{s}" for s in ("neutral", "raised", "angry", "worried")}
                                     | {f"mouth-{m}" for m in ps.MOUTHS})
        self.assertEqual(ex["happy"], {"eye": "closed", "brow": "raised", "mouth": "b"})
        self.assertEqual(ex["surprised"]["mouth"], "e")


class RealV2SheetTest(unittest.TestCase):
    """Rico drawn again in ChatGPT with the current (8-row) prompt: every part from the sheet itself."""

    def test_cut_with_the_eight_row_layout(self):
        rgb = ps.read_sheet(RICO8)
        for layout in (ps.LAYOUT_V2, None):                         # forced, and found by itself
            pieces, rep = ps.cut_sheet(rgb, layout)
            self.assertEqual(rep["layout"], "v2")
            self.assertEqual(set(pieces), {p for _r, row in ps.LAYOUT_V2 for p in row})   # all 44
            self.assertEqual([r["found"] for r in rep["rows"]], [5, 3, 5, 4, 7, 6, 9, 5])
            self.assertTrue(all(not r["joined"] and not r["split"] and not r["dropped"] for r in rep["rows"]))

    def test_the_build_uses_the_sheets_own_face_parts_and_neck(self):
        cdir = built(RICO8, "rico")
        b = json.load(open(os.path.join(os.path.dirname(cdir), "build.json")))
        self.assertEqual(b["cut"]["layout"], "v2")
        # 7 eyes, 6 brows, 5 expression mouths drawn; only hub batch 5's tight and tense mouths are always made here
        self.assertEqual(b["face_parts_made"], ["mouth-tight", "mouth-tense"])
        rig, sizes = load(cdir)
        for st in ("happy", "sad", "angry"):
            self.assertIn(st, rig["slots"]["eye"]["states"])
        for m in ("smile", "grin", "frown", "shout", "sad"):
            self.assertIn(m, rig["slots"]["mouth"]["states"])
        ex = rig["face"]["expressions"]
        self.assertEqual(ex["happy"]["mouth"], "smile")
        self.assertEqual(ex["angry"]["eye"], "angry")
        self.assertEqual(ex["surprised"]["brow"], "surprised")
        self.assertEqual(ex["worried"]["eye"], "wide")              # hub batch 5: worried = wider eyes (never tired's)
        self.assertEqual(ex["angry"]["mouth"], "tight")

    def test_a_short_neck_shows_between_the_chin_and_the_collar(self):
        cdir = built(RICO8, "rico")
        rig, sizes = load(cdir)
        b = json.load(open(os.path.join(os.path.dirname(cdir), "build.json")))
        for view, torso, head in (("front", "torso-front", "head-front"), ("three-quarter", "torso-side", "head-side")):
            with self.subTest(view):
                bones = {x["id"]: x for x in rig["views"][view]["bones"]}
                self.assertEqual(bones["neck"]["parent"], "torso")
                self.assertEqual(bones["head"]["parent"], "neck")
                P = rl.rig_pose(rig, view, sizes)
                hm = piece_alpha(cdir, head)
                head_h = b["parts"][head]["joints"]["chin"][1] - autorig._rows(hm)[0]
                chin = rl.apply_affine(P["head"]["image"], *b["parts"][head]["joints"]["chin"])[1]
                tm = piece_alpha(cdir, torso)
                nx = b["parts"][torso]["joints"]["neck"][0]
                collar_top = float(np.median([np.argmax(tm[:, c]) for c in range(int(nx) - 8, int(nx) + 9) if tm[:, c].any()]))
                collar = rl.apply_affine(P["torso"]["image"], nx, collar_top)[1]
                shown = collar - chin
                self.assertGreater(shown, 0.02 * head_h)            # a neck shows…
                self.assertLess(shown, 0.1 * head_h)                # …a short one, as on ChatGPT's own Rico (5-8 %)
                nm = piece_alpha(cdir, "neck")
                neck_bottom = rl.apply_affine(P["neck"]["image"], nm.shape[1] / 2, autorig._rows(nm)[1])[1]
                self.assertGreater(neck_bottom, collar)              # its bottom end is inside the collar

    def test_the_three_quarter_face_sits_where_the_front_one_does(self):
        b = json.load(open(os.path.join(os.path.dirname(built(RICO8, "rico")), "build.json")))
        f, s = b["face"]["front"], b["face"]["side"]
        self.assertTrue(f["found"] and s["found"])
        hf, hs = b["parts"]["head-front"]["size"][1], b["parts"]["head-side"]["size"][1]
        fy = sum(e[1] for e in f["eyes"]) / 2 / hf
        sy = sum(e[1] for e in s["eyes"]) / 2 / hs
        self.assertLess(abs(fy - sy), 0.06)                          # not up in the hair or under the helmet
        self.assertGreater(s["eyes"][1][0] - s["eyes"][0][0], 0.15 * b["parts"]["head-side"]["size"][0])
        self.assertLess(abs(f["brows"][0][1] - f["brows"][1][1]), 2.0)   # the front brows are level

    def test_hips_end_at_the_crotch_over_the_thighs(self):
        rig, _ = load(built(RICO8, "rico"))
        hips = rig["pieces"]["hips"]
        self.assertIn("clip", hips)
        # it fades into the thighs (hub batch 6 v2: drawn solid it was a hard edge across the jeans; rig-core keeps the
        # fade over the thighs only)
        self.assertGreater(hips["fade"], 0)
        pel = next(x for x in rig["views"]["three-quarter"]["bones"] if x["id"] == "pelvis")
        self.assertLessEqual(pel["scale"][0], 0.8)                   # the legs' joints: within the legs' span

    def test_no_seam_line_on_the_part_drawn_on_top_at_a_joint(self):
        cdir = built(RICO8, "rico")
        b = json.load(open(os.path.join(os.path.dirname(cdir), "build.json")))
        for part in ("thigh", "upper-arm"):
            with self.subTest(part):
                a = np.asarray(png_io.read_rgba(os.path.join(cdir, "pieces", f"{part}.png"))).astype(float) / 255.0
                jx, jy = b["parts"][part]["joints"]["bottom"]
                col = int(round(jx))
                ys = np.where(a[:, col, 3] > 0.5)[0]
                tip = a[ys[-1], col, :3].mean()                       # the very end of the limb, under its joint
                body = a[int(jy) - 5, col, :3].mean()
                self.assertGreater(tip, body - 0.15)                  # fill, not a dark outline across the joint

    def test_elbows_point_out_and_down(self):
        self.assertEqual(elbows_inward(built(RICO8, "rico")), [])

    def test_angry_and_sad_eyes_face_the_right_way(self):
        pieces, _ = ps.cut_sheet(ps.read_sheet(RICO8))
        self.assertTrue(ps._lid_right_lower(pieces["eye-angry"]))   # stored as the left eye on screen: toward the nose
        self.assertFalse(ps._lid_right_lower(pieces["eye-sad"]))    # toward the outer corner
        flipped = ps.orient("eye-angry", pieces["eye-angry"][:, ::-1])
        self.assertTrue(ps._lid_right_lower(flipped))


def constructed_v3_sheet(path):
    """A layout-v3 sheet CONSTRUCTED from the real v8 sheet (not drawn by ChatGPT; no real v3 sheet exists
    yet): each torso gets the sheet's own neck drawn behind its collar, up to where the chin goes and cut
    flat there, as the v3 prompt asks; the separate neck is taken out of row 2. -> path."""
    img = ps.read_sheet(RICO8).copy()
    found, lab, _ = ps.assign(ps.whiten(img), ps.LAYOUT_V2)
    nx0, ny0, nx1, ny1 = found["neck"]["box"]
    neck = img[ny0:ny1, nx0:nx1].copy()
    nmask = np.isin(lab[ny0:ny1, nx0:nx1], found["neck"]["labels"])
    for t in ("torso-front", "torso-side"):
        x0, y0, x1, y1 = found[t]["box"]
        tm = np.isin(lab[y0:y1, x0:x1], found[t]["labels"])
        cols = np.where(tm[:int(0.1 * (y1 - y0))].any(axis=0))[0]
        cx = x0 + int((cols[0] + cols[-1]) / 2)
        collar = y0 + int(np.median([np.argmax(tm[:, c - x0]) for c in range(cx - 6, cx + 7)]))
        part, pm = neck[-67:], nmask[-67:]
        h, w = part.shape[:2]
        reg = img[collar - 32:collar - 32 + h, cx - w // 2:cx - w // 2 + w]
        paint = pm & (reg.min(axis=2) >= 236)                         # behind the torso: only on white
        reg[paint] = part[paint]
    img[ny0 - 4:ny1 + 4, nx0 - 4:nx1 + 4] = 255
    png_io.write_png(path, np.dstack([img, np.full(img.shape[:2], 255, np.uint8)]))
    return path


class DrawnNeckTest(unittest.TestCase):
    """Layout v3, as Mira's cut-out: the torso carries the neck and collar exactly as drawn (cut flat under
    the chin) and the head (no neck) is drawn on top of it, its jaw on the neck's flat top."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        _TMP.append(cls.dir)
        cls.sheet = constructed_v3_sheet(os.path.join(cls.dir, "rico-v3.png"))

    def test_cut_with_layout_v3(self):
        pieces, rep = ps.cut_sheet(ps.read_sheet(self.sheet))
        self.assertEqual(rep["layout"], "v3")
        self.assertEqual(set(pieces), set(ps.PARTS))                   # 43: no separate neck
        self.assertEqual([r["found"] for r in rep["rows"]], [5, 2, 5, 4, 7, 6, 9, 5])

    def test_a_drawn_neck_is_found_only_where_one_is_drawn(self):
        pieces, _ = ps.cut_sheet(ps.read_sheet(self.sheet))
        skin = autorig.skin_of(pieces["head-front"])
        for t in ("torso-front", "torso-side"):
            self.assertIsNotNone(autorig.torso_neck(pieces[t], skin), t)
        for sheet in (RICO8, RICO, DESMOND):                           # a torso drawn without its neck
            p, _ = ps.cut_sheet(ps.read_sheet(sheet))
            self.assertIsNone(autorig.torso_neck(p["torso-front"], autorig.skin_of(p["head-front"])), sheet)
        mira_t = png_io.read_rgba(os.path.join(MIRA, "pieces", "torso-front.png"))
        mira_h = png_io.read_rgba(os.path.join(MIRA, "pieces", "head-front.png"))
        self.assertIsNotNone(autorig.torso_neck(mira_t, autorig.skin_of(mira_h)))   # Mira's cut-out: her neck is on her torso

    def test_the_head_goes_on_top_of_the_drawn_neck(self):
        cdir = built(self.sheet, "rico")
        rig, sizes = load(cdir)
        b = json.load(open(os.path.join(os.path.dirname(cdir), "build.json")))
        self.assertNotIn("neck", rig["pieces"])                           # never a separate neck added
        for view, torso, head in (("front", "torso-front", "head-front"), ("three-quarter", "torso-side", "head-side")):
            with self.subTest(view):
                v = rig["views"][view]
                bones = {x["id"]: x for x in v["bones"]}
                self.assertNotIn("neck", bones)
                self.assertEqual(bones["head"]["parent"], "torso")
                self.assertGreater(v["draw"].index("head"), v["draw"].index("torso"))     # ABOVE the torso
                self.assertEqual(bones["face"]["clip"][3], sizes[head][1])                 # the whole head, no cut
                # the neck's flat top is hidden behind the jaw: both its corners land on the head
                P = rl.rig_pose(rig, view, sizes)
                tj = b["parts"][torso]["joints"]
                w = b["parts"][torso]["neck_drawn"]
                hm = piece_alpha(cdir, head)
                inv = np.linalg.inv(np.array([[P["head"]["image"][0], P["head"]["image"][2], P["head"]["image"][4]],
                                              [P["head"]["image"][1], P["head"]["image"][3], P["head"]["image"][5]], [0, 0, 1]]))
                for dx in (-w / 2 + 2, 0, w / 2 - 2):
                    sx, sy = rl.apply_affine(P["torso"]["image"], tj["neck"][0] + dx, tj["neck"][1] + 1)
                    hx, hy, _ = inv @ np.array([sx, sy, 1.0])
                    self.assertTrue(hm[int(round(hy)), int(round(hx))], (dx, hx, hy))
                # and some of the drawn neck shows between the chin and the collar, as the artist drew it
                tm = piece_alpha(cdir, torso)
                chin = rl.apply_affine(P["head"]["image"], hm.shape[1] / 2, autorig._rows(hm)[1])[1]
                nx = tj["neck"][0]
                band = tm[:, int(nx) - 4:int(nx) + 5]
                ys = np.where(band.all(axis=1))[0]
                self.assertTrue(ys.size)

    def test_a_neck_picture_never_replaces_a_drawn_neck(self):
        d = tempfile.mkdtemp()
        _TMP.append(d)
        img = np.full((90, 60, 4), 255, np.uint8)
        img[10:80, 15:45] = (240, 170, 110, 255)
        png_io.write_png(os.path.join(d, "neck.png"), img)
        cdir = built(self.sheet, "rico", parts_dir=d)
        rig, _ = load(cdir)
        self.assertNotIn("neck", {x["id"] for x in rig["views"]["front"]["bones"]})

    def test_elbows_point_out_and_down(self):
        self.assertEqual(elbows_inward(built(self.sheet, "rico")), [])


class TorsoImageTest(unittest.TestCase):
    """Upload rig's optional "torso with neck" picture (Rico: rico-torso-neck.png, from ChatGPT): its two torsos,
    each with the neck drawn in front of the collar's inside, replace the sheet's; the head goes on top."""

    def test_the_two_torsos_are_cut_and_fitted_to_the_sheet(self):
        sheet, _ = ps.cut_sheet(ps.read_sheet(RICO8))
        torsos, rep = ps.cut_torsos(ps.read_sheet(TORSOS), like={p: sheet[p] for p in ("torso-front", "torso-side")})
        self.assertEqual(set(torsos), {"torso-front", "torso-side"})
        for p in torsos:
            self.assertAlmostEqual(ps._body_w(torsos[p]), ps._body_w(sheet[p]), delta=3)   # the sheet's jacket width
            self.assertLess(rep["scales"][p], 0.6)                                         # drawn bigger: scaled down
            self.assertIsNotNone(autorig.torso_neck(torsos[p], autorig.skin_of(sheet["head-front"])), p)

    def test_the_head_goes_on_the_drawn_neck_and_nothing_else_covers_it(self):
        cdir = built(RICO8, "rico", torso=TORSOS)
        rig, sizes = load(cdir)
        b = json.load(open(os.path.join(os.path.dirname(cdir), "build.json")))
        self.assertIn("torso_image", b["cut"])
        for view, torso, head in (("front", "torso-front", "head-front"), ("three-quarter", "torso-side", "head-side")):
            with self.subTest(view):
                v = rig["views"][view]
                bones = {x["id"]: x for x in v["bones"]}
                self.assertNotIn("neck", bones)                         # the sheet's separate neck is never used
                self.assertEqual(bones["head"]["parent"], "torso")
                draw = v["draw"]
                self.assertEqual(draw[draw.index("torso") + 1], "head")  # straight on top of the torso (its neck)
                # nothing but the head is drawn over the neck at rest: the arms hang clear of it
                P = rl.rig_pose(rig, view, sizes)
                tj = b["parts"][torso]["joints"]
                nx = tj["neck"][0]
                for arm in ("upper_arm_r", "upper_arm_l"):
                    ax = P[arm]["frame"][4]
                    sx = rl.apply_affine(P["torso"]["image"], nx, tj["neck"][1])[0]
                    self.assertGreater(abs(ax - sx), 0.5 * b["parts"][torso]["neck_drawn"], arm)
        self.assertEqual(elbows_inward(cdir), [])

    def test_only_a_short_stretch_of_neck_shows_above_the_collar(self):
        # ChatGPT's own Rico (story frames 2-3): the collar comes almost up to the jaw
        cdir = built(RICO8, "rico", torso=TORSOS)
        rig, sizes = load(cdir)
        b = json.load(open(os.path.join(os.path.dirname(cdir), "build.json")))
        for view, torso, head in (("front", "torso-front", "head-front"), ("three-quarter", "torso-side", "head-side")):
            with self.subTest(view):
                tm, hm = piece_alpha(cdir, torso), piece_alpha(cdir, head)
                hy0, hy1, _, _ = autorig._rows(hm)
                P = rl.rig_pose(rig, view, sizes)
                chin = rl.apply_affine(P["head"]["image"], hm.shape[1] / 2, hy1)[1]
                nx = b["parts"][torso]["joints"]["neck"][0]
                w = b["parts"][torso]["neck_drawn"]
                beside = [float(np.argmax(tm[:, int(round(nx + sd * (w / 2 + k)))])) for sd in (-1, 1) for k in range(3, 10)]
                collar = rl.apply_affine(P["torso"]["image"], nx, float(np.median(beside)))[1]
                shown = (collar - chin) / (hy1 - hy0)
                self.assertGreater(shown, 0.015)                     # a neck shows…
                self.assertLess(shown, 0.05)                         # …only a short stretch
                top = autorig._rows(tm)[0]
                self.assertGreaterEqual(b["parts"][torso]["joints"]["neck"][1], top)     # never above the drawn neck

    def test_shoulders_cover_a_puffy_jacket(self):
        # the drawn torso is narrow at its neck and collar and widest lower down: the arms hang from that edge
        cdir = built(RICO8, "rico", torso=TORSOS)
        b = json.load(open(os.path.join(os.path.dirname(cdir), "build.json")))
        tm = piece_alpha(cdir, "torso-front")
        y0, y1, x0, x1 = autorig._rows(tm)
        sh = b["parts"]["torso-front"]["joints"]
        arm_w = autorig._body_width(piece_alpha(cdir, "upper-arm"))
        self.assertLess(sh["shoulder_r"][0] - 0.5 * arm_w, x0 + 0.08 * (x1 - x0))   # the arm's outer edge at the jacket's
        self.assertGreater(sh["shoulder_l"][0] + 0.5 * arm_w, x1 - 0.08 * (x1 - x0))


class PromptTest(unittest.TestCase):
    def test_the_prompt_asks_for_the_neck_on_the_torso_round_joints_and_more_face_parts(self):
        t = ps.prompt("Rico")
        for words in ("Eight rows", "ROUND", "the shoulder and elbow ends of the upper arm", "the knee end of each lower leg",
                      "shoulders to waist WITH the neck and collar exactly as on the character", "the neck drawn IN FRONT of the collar's inside",
                      "no head (the neck cut flat just under the chin), no arms",
                      "Its face shows ONE feature: the NOSE", "Row 2, FACE REFERENCE (2 parts)",
                      "Row 5, EYES (7 parts)", "happy, squinting", "Row 6, EYEBROWS (6 parts)", "surprised, a high round arch",
                      "Row 8, EXPRESSION MOUTHS (5 parts)", "a big open smile", "a shout", "at least 30 pixels wide"):
            self.assertIn(words, t)
        for gone in ("the neck alone", "both ends of the neck", "AND NECK"):
            self.assertNotIn(gone, t)
        js = ps.sheet_json()
        self.assertEqual(js["layout"], "v3")
        self.assertEqual(len(js["rows"]), 8)
        self.assertNotIn("neck", [p for r in js["rows"] for p in r["parts"]])


if __name__ == "__main__":
    unittest.main()
