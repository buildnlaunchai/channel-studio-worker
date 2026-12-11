"""Hub batch 6, phase 2 (v2): hips and legs in Walk, Run and Point, for every rig (rig-core hipWiden / taperHips).

Seen on Linda Brooks (Side Hustle Math): in three-quarter the hips/shorts were much narrower than the jacket, and a
planted thigh could stretch to 112 %. Phase 2 drew the hips as wide as facing us and their crotch cut solid; on
jeans-type characters (Rico) that was a hard flat edge across the jeans, a lump beside the hip and a ragged cut (v2).
Now: hips with their own drawn bottom (shorts, a skirt) are as wide against the torso as facing us; hips cut straight at
the crotch keep the build's fade into the thighs, are never wider than the legs' span there, and their corners in the
fade band taper to the legs in each pose (nothing see-through hangs past a swinging leg); legs never longer than at
rest. The cutter's thigh tops are drawn caps (anti-aliased only), never feathered.

Here, on a rig built from a real ChatGPT sheet (Rico), drawn in rig-core's Walk, Run and Point with a small numpy
compositor (Pillow is not needed): the seam at the joint is no stronger than main 3bfa3fe's (by a clear margin), the
check catches a hard cut, never more see-through than main; and kits/libraries/hips-legs_test.ts (every rig) when deno
is installed."""
import os
import shutil
import subprocess
import sys
import unittest

import numpy as np
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import png_io  # noqa: E402
import rig_cutout as rc  # noqa: E402
import rig_library as rl  # noqa: E402
import test_rig_engine as tre  # noqa: E402  (its `built` helper: Rico built once from the sheet fixture)

LEGS = ("thigh_r", "thigh_l", "shin_r", "shin_l", "pelvis", "waist", "torso")


def tearDownModule():
    tre.tearDownModule()


def _sample(img, inv, shape):
    """Bilinear sample of an RGBA float image through an inverse affine (out px -> piece px)."""
    h, w = shape
    ys, xs = np.mgrid[0:h, 0:w].astype(float)
    a, b, c, d, e, f = inv
    u = a * xs + c * ys + e
    v = b * xs + d * ys + f
    H, W = img.shape[:2]
    pad = np.zeros((H + 2, W + 2, 4))
    pad[1:-1, 1:-1] = img
    u, v = u + 1, v + 1
    x0, y0 = np.floor(u).astype(int), np.floor(v).astype(int)
    fx, fy = (u - x0)[..., None], (v - y0)[..., None]
    ok = (x0 >= 0) & (y0 >= 0) & (x0 < W + 1) & (y0 < H + 1)
    x0, y0 = np.clip(x0, 0, W), np.clip(y0, 0, H)
    x1, y1 = np.clip(x0 + 1, 0, W + 1), np.clip(y0 + 1, 0, H + 1)
    # premultiplied, so a transparent neighbour never darkens an edge
    pm = pad.copy()
    pm[..., :3] *= pm[..., 3:4]
    out = (pm[y0, x0] * (1 - fx) * (1 - fy) + pm[y0, x1] * fx * (1 - fy) + pm[y1, x0] * (1 - fx) * fy + pm[y1, x1] * fx * fy)
    out[~ok] = 0
    return out


def _in_polygon(x, y, poly):
    """Even-odd point in polygon (ray casting), vectorised."""
    inside = np.zeros(x.shape, bool)
    n = len(poly)
    for i in range(n):
        (xa, ya), (xb, yb) = poly[i], poly[(i + 1) % n]
        cross = ((ya > y) != (yb > y))
        with np.errstate(divide="ignore", invalid="ignore"):
            xi = xa + (y - ya) * (xb - xa) / (yb - ya)
        inside ^= cross & (x < xi)
    return inside


def compose(cdir, view, pose, look="now", k=1.6, canvas=(700, 900), origin=(350, 0)):
    """The legs, hips and torso of a pose, drawn: premultiplied RGBA floats, the placed bones and the px matrix.
    look = "now" (rig_library as it is), "main" (main 3bfa3fe: the hips at their stored width, cut straight at the
    crotch with the build's fade, no taper) or "solid" (phase 2 before v2: cut straight across, solid, no fade)."""
    rig = rc.load_rig(cdir)
    sizes = rc.piece_sizes(cdir)
    ang = pose.get("angles", pose)
    saved = (rl.hip_widen, rl._taper_hips)
    if look == "main":
        rl.hip_widen, rl._taper_hips = (lambda *a: 1.0), (lambda *a: None)
    try:
        placed = rl.rig_pose(rig, view, sizes, ang, nudge=pose.get("nudge"))
    finally:
        rl.hip_widen, rl._taper_hips = saved
    shape = (int(canvas[1] * k), int(canvas[0] * k))
    out = np.zeros(shape + (4,))
    K = rl._mul(rl._tr(origin[0] * k, origin[1] * k), rl._sc(k, k))
    for bid in rl.draw_order(rig["views"][view]["draw"]):
        if bid not in LEGS or bid not in placed:
            continue
        b = placed[bid]
        im = np.asarray(png_io.read_rgba(os.path.join(cdir, "pieces", b["piece"] + ".png"))).astype(float) / 255.0
        clip, fd, end = b.get("clip"), b.get("fade"), b.get("fade_to")
        if bid == "pelvis" and look == "main":
            pc = rig["pieces"].get(b["piece"], {})
            clip, fd, end = pc.get("clip", clip), pc.get("fade", 0), None
        if bid == "pelvis" and look == "solid":
            clip, fd = rig["pieces"].get(b["piece"], {}).get("clip", clip), 0   # cut straight across, solid
        if clip:
            ys, xs = np.mgrid[0:im.shape[0], 0:im.shape[1]]
            if isinstance(clip[0], (int, float)):
                m = ((xs >= clip[0]) & (xs < clip[2]) & (ys >= clip[1]) & (ys < clip[3])).astype(float)
                end = clip[3]
            else:
                m = _in_polygon(xs + 0.5, ys + 0.5, clip).astype(float)
            if fd and end is not None:
                m = m * np.clip((end - ys) / float(fd), 0.0, 1.0)
            a0 = im[..., 3].copy()
            im = im.copy()
            im[..., 3] *= m
        if b.get("ink") and look == "now":
            from PIL import Image as _I
            pim = rl.ink_piece(_I.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8), "RGBA"), {**b, "_alpha": (a0 * 255).astype(np.uint8)})
            im = np.asarray(pim).astype(float) / 255.0
        a, bb, c, d, e, f = rl._mul(K, b["image"])
        det = a * d - bb * c
        inv = (d / det, -bb / det, -c / det, a / det, (c * f - d * e) / det, (bb * e - a * f) / det)
        layer = _sample(im, inv, shape)
        out = layer + out * (1 - layer[..., 3:4])
    return out, placed, K


def _crotch_y(cdir, placed, K):
    """The crotch cut's row on screen (the hips piece's clip bottom, at its middle)."""
    pc = rc.load_rig(cdir)["pieces"][placed["pelvis"]["piece"]]["clip"]
    return rl.apply_affine(rl._mul(K, placed["pelvis"]["image"]), (pc[0] + pc[2]) / 2.0, pc[3])[1]


def see_through(out, placed, K, cdir):
    """Pixels around the hip/thigh joint that are neither solid nor an anti-aliased silhouette edge: 0.05 < alpha < 0.95
    and more than 5 px inside the figure (a piece's soft edge is <= 2 piece px, x 1.6 here, plus the resampling)."""
    al = out[..., 3]
    yc = _crotch_y(cdir, placed, K)
    inside = ndi.distance_transform_edt(al >= 0.05)
    semi = (al > 0.05) & (al < 0.95) & (inside > 5)
    return int(semi[int(yc - 50):int(yc + 30)].sum())


def seam_strength(out, placed, K, cdir):
    """How strongly a line shows across the legs at the hip/thigh joint: the biggest row-to-row change of brightness
    inside the figure (solid pixels away from its outline) in the rows around the crotch cut, above the usual change
    there (the median row). A hard cut edge across the jeans is a spike; a soft blend is not."""
    al = out[..., 3]
    rgb = out[..., :3] / np.maximum(al[..., None], 1e-6)
    lum = rgb @ np.array([0.299, 0.587, 0.114])
    interior = (al >= 0.98) & (ndi.distance_transform_edt(al >= 0.5) > 4)
    yc = int(round(_crotch_y(cdir, placed, K)))
    rows = []
    for r in range(yc - 34, yc + 34):
        both = interior[r] & interior[r + 1]
        rows.append(float(np.abs(lum[r + 1] - lum[r])[both].mean()) if both.sum() > 10 else 0.0)
    rows = np.array(rows)
    return float(rows[34 - 12:34 + 12].max() - np.median(rows))


# Walk, Run (in place: the natural cycle at steps 8 and 5) and Point on Rico in three-quarter, as rig-core draws them
# (rigFrameState angles and the walk's hip nudge; the stills in ~/Downloads/batch6-check-v2 are the same frames)
WALK = {"angles": {"thigh_r": -10.6, "shin_r": 60.44, "thigh_l": -2.07, "shin_l": 2.38, "pelvis": 0.47, "torso": 2.09},
        "nudge": {"thigh_r": [12.36, 0], "thigh_l": [-12.36, 0]}}
RUN = {"angles": {"thigh_r": -23.58, "shin_r": 89.55, "thigh_l": 7.15, "shin_l": 3.96, "pelvis": 0.53, "torso": 8.47},
       "nudge": {"thigh_r": [12.36, 0], "thigh_l": [-12.36, 0]}}
POINT = {"angles": {"torso": 2}}
POSES = (("walk", WALK), ("run", RUN), ("point", POINT))
# a clear margin: worse than main by more than this fails (main: 0.002-0.005; the hard cut was 0.04-0.07)
SEAM_MARGIN = (2.0, 0.006)


class HipJointPixels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cdir = tre.built(tre.RICO8, "rico")

    def test_no_seam_at_the_joint_far_below_a_hard_cut(self):
        # 12 Dec 2026: the hips end opaque in a V over the legs (the fade showed as a smudge at the waist). The cut follows
        # the legs, so no line runs across them: its seam stays far below the old straight hard cut's
        for name, pose in POSES:
            with self.subTest(name):
                solid = seam_strength(*compose(self.cdir, "three-quarter", pose, "solid"), self.cdir)
                now = seam_strength(*compose(self.cdir, "three-quarter", pose), self.cdir)
                self.assertLessEqual(now, 0.5 * solid, f"{name}: seam {now:.4f} vs the hard cut {solid:.4f}")

    def test_the_seam_check_sees_a_hard_cut(self):
        for name, pose in POSES:
            with self.subTest(name):
                main = seam_strength(*compose(self.cdir, "three-quarter", pose, "main"), self.cdir)
                solid = seam_strength(*compose(self.cdir, "three-quarter", pose, "solid"), self.cdir)
                self.assertGreater(solid, max(SEAM_MARGIN[0] * main, main + SEAM_MARGIN[1]), f"{name}: the solid cut is caught")

    def test_never_more_see_through_than_main(self):
        # the fade lies over the thighs (its corners tapered to the legs): never more see-through pixels than main had
        for name, pose in POSES:
            with self.subTest(name):
                main = see_through(*compose(self.cdir, "three-quarter", pose, "main"), self.cdir)
                now = see_through(*compose(self.cdir, "three-quarter", pose), self.cdir)
                self.assertLessEqual(now, main, f"{name}: {now} see-through pixels vs main {main}")

    def test_hip_width_three_quarter(self):
        rig, sizes = rc.load_rig(self.cdir), rc.piece_sizes(self.cdir)
        ratio = {}
        for v in ("front", "three-quarter"):
            P = rl.rig_pose(rig, v, sizes)

            def drawn(bid):
                # the image's x axis (piece px -> rig units) times the piece's width (a rect clip's, if narrower)
                w = sizes[P[bid]["piece"]][0]
                c = rig["pieces"][P[bid]["piece"]].get("clip") if bid == "pelvis" else P[bid]["clip"]
                if c and isinstance(c[0], (int, float)):
                    w = min(w, c[2] - c[0])
                return float(np.hypot(P[bid]["image"][0], P[bid]["image"][1])) * w
            ratio[v] = drawn("pelvis") / drawn("torso")
        view = rig["views"]["three-quarter"]
        fit = rl._hip_fit(rig, view, sizes)
        # Rico's hips are cut at the crotch (jeans): as wide as the front's ratio asks, but never wider than his legs
        self.assertLessEqual(ratio["three-quarter"], ratio["front"] * 1.02)
        self.assertLessEqual(rl.hip_widen(rig, "three-quarter", sizes), max(1.0, fit) + 1e-9)
        self.assertGreaterEqual(rl.hip_widen(rig, "three-quarter", sizes), 1.0)               # never narrower than built
        self.assertEqual(rl.hip_widen(rig, "front", sizes), 1.0)

    def test_nothing_fades_the_hips_end_in_a_v(self):
        rig, sizes = rc.load_rig(self.cdir), rc.piece_sizes(self.cdir)
        self.assertGreater(rig["pieces"]["hips"].get("fade", 0), 0)            # autorig still stores the band
        self.assertTrue(rig["pieces"]["thigh"].get("edges"))                    # and where the thigh is drawn
        clip = rig["pieces"]["hips"]["clip"]
        for name, pose in POSES:
            P = rl.rig_pose(rig, "three-quarter", sizes, pose["angles"], nudge=pose.get("nudge"))
            self.assertFalse(P["thigh_r"]["fade"] or P["thigh_l"]["fade"], name)
            self.assertFalse(P["pelvis"]["fade"], f"{name}: the hips never fade (opaque)")
            poly = P["pelvis"]["clip"]
            self.assertEqual(len(poly), 7, f"{name}: the hips end in a V")
            self.assertAlmostEqual(max(p[1] for p in poly), clip[3], 6)          # the V's point is the crotch cut
            self.assertEqual(len(P["pelvis"]["ink"]), 2, f"{name}: the sloped sides are inked")
        F = rl.rig_pose(rig, "front", sizes)
        self.assertFalse(F["pelvis"]["fade"])                                    # facing us: cut, as built
        self.assertFalse(F["pelvis"].get("ink"))

    def test_the_cutters_thigh_top_is_solid(self):
        # the top of a thigh piece: a drawn cap, anti-aliased over 1-2 px, never a feathered (soft) band
        a = np.asarray(png_io.read_rgba(os.path.join(self.cdir, "pieces", "thigh.png")))[..., 3].astype(float) / 255
        rows = np.where(a.max(axis=1) > 0.05)[0]
        top = rows[0]
        inside = ndi.distance_transform_edt(a >= 0.05)
        semi = (a > 0.05) & (a < 0.95) & (inside > 2.5)
        self.assertEqual(int(semi[top:top + 40].sum()), 0)


@unittest.skipUnless(shutil.which("deno"), "deno is not installed")
class HipsLegsEveryRig(unittest.TestCase):
    def test_deno(self):
        r = subprocess.run(["deno", "test", "--no-check", "--allow-read", "--allow-env=NODE_ENV", "--config", "kits/libraries/deno.test.json",
                            "kits/libraries/hips-legs_test.ts"], cwd=REPO, capture_output=True, text=True, timeout=900,
                           env={**os.environ, "NO_COLOR": "1"})
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-3000:])
        self.assertIn("0 failed", r.stdout)


if __name__ == "__main__":
    unittest.main()
