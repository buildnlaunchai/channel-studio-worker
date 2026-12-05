"""6 Dec 2026: text out of its box, seen in the browser, stops the stills (text guard -> stills_review -> shot_check)."""
import json
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import shot_check  # noqa: E402
import stills_review  # noqa: E402


class TextGuard(unittest.TestCase):
    def test_the_last_report_of_a_still_is_kept(self):
        out = ("Rendering...\n[ytch-text] " + json.dumps({"kind": "scan", "problems": [{"kind": "out_of_box", "text": "A"}]})
               + "\nnoise\n🌐 [ytch-text] " + json.dumps({"kind": "scan", "problems": [{"kind": "out_of_box", "text": "LAUNCH ORDER", "by": 78, "side": "right"}]}))
        self.assertEqual([p["text"] for p in stills_review.text_scan(out)], ["LAUNCH ORDER"])
        self.assertEqual(stills_review.text_scan("[ytch-text] " + json.dumps({"kind": "scan", "problems": []})), [])
        self.assertEqual(stills_review.text_scan("nothing here"), [])

    def test_shot_check_refuses_text_out_of_its_card(self):
        with tempfile.TemporaryDirectory() as d:
            import png_io
            img = np.full((108, 192, 3), 90, np.uint8)
            img[30:80, 40:150] = 230
            for n in ("a.png", "b.png"):
                png_io.write_rgb(os.path.join(d, n), img) if hasattr(png_io, "write_rgb") else __import__("PIL.Image", fromlist=["Image"]).fromarray(img).save(os.path.join(d, n))
            json.dump({"a.png": [{"kind": "out_of_box", "text": "LAUNCH ORDER", "by": 78, "side": "right"}]}, open(os.path.join(d, "text-problems.json"), "w"))
            doc = {"duration_s": 10, "shots": [{"id": "S1", "start_s": 0, "end_s": 5, "size": "wide", "still": "a.png"},
                                               {"id": "S2", "start_s": 5, "end_s": 10, "size": "close", "still": "b.png"}]}
            rep = shot_check.check(doc, d)
            self.assertTrue(any("LAUNCH ORDER" in p and "S1" in p for p in rep["problems"]), rep["problems"])


if __name__ == "__main__":
    unittest.main()
