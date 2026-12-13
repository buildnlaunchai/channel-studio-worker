"""The drawn neck check poses the walk and the run as rig-core DRAWS them (its natural cycle), not the stored gait
curves (hub batch 7). Leo, a boy built from a Repertory sheet, got "three-quarter, run k/8: the neck's top shows above
the chin" for all 8 run phases: a child's short neck leaves the chin only the minimum overlap on the neck's flat top,
and the check turned the head 7-8 degrees against the chest (the stored run, never drawn for a rig with legs), where
rig-core's natural run turns it 4-6 (a light, energetic child at most 6.3).

  - tools/rig_library.py natural_body_angles gives rig-core's numbers (fixtures/natural_head.json, written by
    kits/libraries/natural-head.ts; kits/libraries/natural-head_test.ts checks rig-core still gives them);
  - Pip (fixtures/pip-parts-sheet.png, make_human_sheets.py pip: a child's round lower face, a short wide neck)
    builds with no neck warning, while the stored run would have warned (the bug reproduced);
  - a drawn turn that really shows the neck still warns.
Needs numpy and scipy (no Remotion: the preview is not rendered).
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import autorig  # noqa: E402
import character_build as cb  # noqa: E402
import rig_library as rl  # noqa: E402

TABLE = os.path.join(HERE, "fixtures", "natural_head.json")
PIP = os.path.join(HERE, "fixtures", "pip-parts-sheet.png")


class NaturalAngles(unittest.TestCase):
    def test_python_gives_rig_cores_numbers(self):
        with open(TABLE, encoding="utf-8") as fh:
            rows = json.load(fh)
        self.assertGreater(len(rows), 300)
        self.assertEqual({r["kind"] for r in rows}, {"walk", "run"})
        for r in rows:
            a = rl.natural_body_angles(r["kind"], r["step"] / r["frames"], r["style"])
            self.assertAlmostEqual(a["head"], r["head"], places=3, msg=r)
            self.assertAlmostEqual(a["torso"], r["torso"], places=3, msg=r)

    def test_the_drawn_run_turns_the_head_less_than_the_stored_run(self):
        worst = min(rl.natural_body_angles("run", k / 40, s)["head"] for s in rl.GUESSED_GAIT_STYLES for k in range(40))
        stored = min(rl.gait_angles({"curves": autorig.RUN, "bones": {"head": ["head", 0]}}, k / 40)["head"] for k in range(40))
        self.assertGreater(worst, -6.5)          # a light, energetic child: -6.3
        self.assertLess(stored, -7.9)            # the stored curves: -8 at the steps

    def test_a_rig_with_legs_walks_the_natural_way(self):
        rig = {"views": {"three-quarter": {"bones": [{"id": b} for b in ("pelvis", "thigh_r", "shin_r", "thigh_l", "shin_l", "torso", "head")]},
                         "front": {"bones": [{"id": "torso"}, {"id": "head"}]}}}
        self.assertTrue(rl.has_natural_gait(rig, "three-quarter"))
        self.assertFalse(rl.has_natural_gait(rig, "front"))
        self.assertFalse(rl.has_natural_gait(rig, "missing"))


class PipNeck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.folder = cb.from_sheet(PIP, cls.tmp, "pip", "Pip", "upload", "b-pip", log=lambda *_: None)
        with open(os.path.join(cls.folder, "build.json"), encoding="utf-8") as fh:
            cls.build = json.load(fh)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_a_childs_short_neck_is_seated_with_the_least_overlap(self):
        for v, r in self.build["neck"].items():
            with self.subTest(v):
                self.assertTrue(r["ok"], r)
                self.assertLess(r["overlap"], 0.06 * r["head_h"])     # the collar right under the chin

    def test_no_warning_for_the_walk_and_run_as_drawn(self):
        posed = self.build["neck_poses"]
        self.assertEqual(posed["bad"], [])
        self.assertGreaterEqual(posed["checked"], 20)
        self.assertFalse(self.build.get("warnings"))
        self.assertEqual(cb.neck_check(self.folder), posed)

    def test_the_stored_run_would_have_warned(self):
        # the old check (the stored curves for every gait): the warnings Leo got
        # (13 Dec 2026: measured to the last px: the stored run left only the flat top's outermost column out, which
        # NECK_EDGE_PX now counts as the soft edge under the head's own)
        with mock.patch.object(rl, "has_natural_gait", return_value=False), mock.patch.object(cb, "NECK_EDGE_PX", 0):
            bad = cb.neck_check(self.folder)["bad"]
        runs = [b for b in bad if b["pose"].startswith("run ")]
        self.assertTrue(runs)
        self.assertTrue(all(b["view"] == "three-quarter" for b in runs))
        self.assertTrue(all(b["covered"] < autorig.NECK_COVER_MIN for b in runs))

    def test_a_drawn_turn_that_shows_the_neck_still_warns(self):
        with mock.patch.object(rl, "natural_body_angles", return_value={"torso": 10.0, "head": -14.0}):
            bad = cb.neck_check(self.folder)["bad"]
        self.assertTrue(any(b["pose"].startswith("run ") for b in bad))
        self.assertTrue(any(b["pose"].startswith("walk ") for b in bad))

    def test_a_rigs_own_motion_is_the_style_checked(self):
        seen = []
        real = rl.natural_body_angles

        def spy(kind, phase, style=None):
            seen.append(style)
            return real(kind, phase, style)
        cdir = os.path.join(self.folder, self.build["character"])
        path = os.path.join(cdir, "rig.json")
        with open(path, encoding="utf-8") as fh:
            rig = json.load(fh)
        keep = json.dumps(rig)
        try:
            rig["motion"] = {"weight": 0.2, "energy": 0.9}
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(rig, fh)
            with mock.patch.object(rl, "natural_body_angles", side_effect=spy):
                cb.neck_check(self.folder)
        finally:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(keep)
        self.assertTrue(seen)
        self.assertTrue(all(s == {"weight": 0.2, "energy": 0.9} for s in seen))


if __name__ == "__main__":
    unittest.main()
