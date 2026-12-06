import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import frame_check as fc  # noqa: E402
import shot_check  # noqa: E402

W, H = 640, 360


def dark():
    y, x = np.mgrid[0:H, 0:W]
    glow = np.clip(0.12 - 0.15 * np.sqrt(((x - W * 0.6) / W) ** 2 + ((y - H * 0.5) / H) ** 2), 0, 1)
    a = np.zeros((H, W, 3)) + np.array([14, 17, 22]) / 255 + glow[..., None] * np.array([0.2, 0.3, 0.25])
    return (np.clip(a, 0, 1) * 255).astype(np.uint8)


class EmptyFrames(unittest.TestCase):
    def test_a_background_alone_is_empty(self):
        self.assertTrue(fc.is_empty(dark()))
        self.assertTrue(fc.is_empty(np.full((H, W, 3), 240, np.uint8)))

    def test_one_thin_line_is_still_empty(self):
        a = dark()
        a[60:66, 380:560] = 230          # a short line of text, more or less
        self.assertTrue(fc.is_empty(a))

    def test_a_chart_or_a_figure_is_not(self):
        a = dark()
        a[120:330, 100:210] = (245, 176, 65)
        a[120:330, 280:390] = (46, 204, 113)
        self.assertFalse(fc.is_empty(a))
        b = np.full((H, W, 3), (239, 230, 210), np.uint8)     # a paper collage
        b[50:250, 50:300] = (255, 255, 250)
        for i in range(8):
            b[90 + i * 18:92 + i * 18, 70:280] = (140, 140, 140)
        self.assertFalse(fc.is_empty(b))


class TextChecks(unittest.TestCase):
    def shots(self, texts):
        return {"duration_s": 8, "shots": [{"id": "S1", "at_s": 0, "end_s": 8, "size": "wide", "kind": "title", "texts": texts}]}

    def test_overlapping_tiny_and_cut_text(self):
        r = shot_check.check(self.shots([
            {"text": "If you own the rocket", "box": [0.6, 0.2, 0.3, 0.1], "px": 40},
            {"text": "Project Suncatcher", "box": [0.62, 0.24, 0.3, 0.1], "px": 40},
            {"text": "source: Aviation Week", "box": [0.02, 0.92, 0.2, 0.03], "px": 14},
            {"text": "who profits", "box": [0.85, 0.5, 0.25, 0.1], "px": 60},
        ]))
        joined = " ".join(r["problems"])
        self.assertIn("overlap", joined)
        self.assertIn("14 px tall", joined)
        self.assertIn("cut by the edge", joined)

    def test_good_text_passes(self):
        r = shot_check.check(self.shots([{"text": "Who profits?", "box": [0.3, 0.4, 0.4, 0.12], "px": 72}]))
        self.assertTrue(r["ok"], r)


class NeverEmpty(unittest.TestCase):
    """6 Dec 2026: the Bezos video failed QC on six empty stretches. Build scans the whole timeline; QC fills what is
    left instead of failing."""

    def test_the_scan_names_the_stretch_and_its_shots(self):
        import stills_review as sr
        every = 0.5
        shares = {int(i * every * 30): (0.0 if 4.0 <= i * every < 6.5 else 0.2) for i in range(40)}
        rep = sr.scan_result(shares, 30, every, recipe={"shots": [{"id": "S1", "start_s": 0, "end_s": 5},
                                                                   {"id": "S2", "start_s": 5, "end_s": 20}]})
        self.assertFalse(rep["ok"])
        self.assertEqual([(e["start_s"], e["end_s"], e["shots"]) for e in rep["empty"]], [(4.0, 6.5, ["S1", "S2"])])
        self.assertTrue(sr.scan_result({0: 0.2, 15: 0.2}, 30, every)["ok"])

    def test_the_scan_frames_cover_the_video(self):
        import stills_review as sr
        self.assertEqual(sr.scan_frames(90, 30, 0.5), [0, 15, 30, 45, 60, 75])

    def test_patch_fills_an_empty_stretch_and_keeps_the_sound(self):
        import shutil
        import subprocess
        import tempfile
        if not shutil.which("ffmpeg"):
            self.skipTest("no ffmpeg")
        with tempfile.TemporaryDirectory() as d:
            src, out = os.path.join(d, "in.mp4"), os.path.join(d, "out.mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=3",
                            "-f", "lavfi", "-i", "color=c=0x1a1f2e:s=320x180:r=30:d=2.5",
                            "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=5", "-f", "lavfi", "-i", "sine=d=10.5",
                            "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1[v]", "-map", "[v]", "-map", "3:a",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", src], check=True)
            self.assertTrue(fc.check_video(src))
            rep = fc.patch(src, out)
            self.assertTrue(rep["ok"], rep)
            self.assertEqual(len(rep["filled"]), 1)
            self.assertLess(rep["filled"][0]["from_s"], rep["filled"][0]["start_s"])
            streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", out],
                                     capture_output=True, text=True).stdout.split()
            self.assertEqual(sorted(streams), ["audio", "video"])


if __name__ == "__main__":
    unittest.main()
