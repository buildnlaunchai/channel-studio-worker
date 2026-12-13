"""13 Dec 2026 (Horror sample 4): a person moved across the floor by the video's code, with no walk, is a slide."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import stills_review  # noqa: E402


def t(uid, frame, x, moving=None, h=300, shown=True, who="leo"):
    return {"who": who, "uid": uid, "frame": frame, "x": x, "y": 0, "h": h, "shown": shown, "moving": moving}


class SlidesTest(unittest.TestCase):
    def test_trace_lines_are_read_from_the_scan_output(self):
        out = "noise\n[ytch-rig] " + json.dumps(t("a", 15, 100)) + "\n[ytch-rig] not json\n"
        self.assertEqual(stills_review.rig_trace(out), [t("a", 15, 100)])

    def test_a_person_moved_with_no_walk_slides(self):
        tr = [t("a", f, 100 + i * 80) for i, f in enumerate(range(0, 75, 15))]
        s = stills_review.slides(tr)
        self.assertEqual(len(s), 1)
        self.assertEqual((s[0]["who"], s[0]["start_s"], s[0]["end_s"]), ("leo", 0.0, 2.0))
        self.assertGreater(s[0]["by"], 1)

    def test_a_walk_is_not_a_slide(self):
        tr = [t("a", f, 100 + i * 80, moving="gait") for i, f in enumerate(range(0, 75, 15))]
        self.assertEqual(stills_review.slides(tr), [])

    def test_the_walk_ending_between_two_steps_is_not_a_slide(self):
        tr = [t("a", 0, 100, moving="gait"), t("a", 15, 300), t("a", 30, 300)]
        self.assertEqual(stills_review.slides(tr), [])

    def test_standing_and_small_sway_are_fine(self):
        tr = [t("a", f, 100 + (i % 2) * 10) for i, f in enumerate(range(0, 75, 15))]
        self.assertEqual(stills_review.slides(tr), [])

    def test_two_shots_far_apart_are_not_compared(self):
        tr = [t("a", 0, 100), t("a", 300, 900)]
        self.assertEqual(stills_review.slides(tr), [])

    def test_the_report_fails_on_a_slide_and_names_the_fix(self):
        tr = [t("a", f, 100 + i * 80) for i, f in enumerate(range(0, 75, 15))]
        shares = {f: 0.5 for f in range(0, 75, 15)}
        rep = stills_review.scan_result(shares, 30, 0.5, trace=tr)
        self.assertFalse(rep["ok"])
        self.assertEqual(len(rep["slides"]), 1)
        self.assertIn("walk_to", rep["do_slides"])
        rep = stills_review.scan_result(shares, 30, 0.5, trace=[])
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["slides"], [])


if __name__ == "__main__":
    unittest.main()
