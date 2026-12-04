import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import review_media as rm  # noqa: E402

NOTE = """Review round 2 feedback — back to Build.

General: Make it feel like Vox.
1. [0:07-0:12] visual: Put my launch photo here, the rocket only.
   Marked on the frame: area 58–74% across, 22–40% down
   Kind: Use my file · only here · remembered for this channel (Guide rule added)
   Use this in the video (the person owns it or has permission): https://x.r2.dev/launch.png (launch.png, image); crop 25–75% across, 10–90% down; cut it out, remove the background; show as: Cut-out on the scene
   Make it look like this (reference only, never in the video): https://x.r2.dev/collage.png (collage.png, image)
2. [1:24] voice: Say Kuiper as KOY-per.
   Kind: Voice line · only here
3. [3:10-3:18] visual (Claude): Frame is almost empty.
   Kind: Use my file · whole video
   Reference only (no rights tick, do not put it in the video): https://x.r2.dev/call.mp4 (call.mp4, video); use 0:42–0:50 of the clip; show as: TV frame; clip sound off
   Use this in the video (the person owns it or has permission): (screenshot of https://example.com/news pending) (example.com, link); screenshot of https://example.com/news
   ↳ reply: and keep it short

The person asked to see the changed shots first: after the build, save their before/after stills."""


class Parse(unittest.TestCase):
    def test_the_note_as_data(self):
        p = rm.parse(NOTE)
        self.assertEqual((p["round"], p["to_stage"], p["stills_first"]), (2, "build", True))
        self.assertEqual(p["general"], "Make it feel like Vox.")
        c1, c2, c3 = p["comments"]
        self.assertEqual((c1["at_s"], c1["end_s"], c1["kind"], c1["scope"], c1["remember"]), (7.0, 12.0, "use_file", "here", True))
        self.assertEqual(c1["box"], {"x1": 58, "x2": 74, "y1": 22, "y2": 40})
        use, look = c1["files"]
        self.assertEqual((use["role"], use["crop"], use["cutout"], use["show_as"]), ("use", {"x1": 25, "x2": 75, "y1": 10, "y2": 90}, True, "Cut-out on the scene"))
        self.assertEqual(look["role"], "look")
        self.assertEqual((c2["kind"], c2["at_s"], c2["end_s"]), ("voice_line", 84.0, None))
        self.assertTrue(c3["claude"])
        ref, shot = c3["files"]
        self.assertEqual((ref["role"], ref["clip"], ref["sound"]), ("reference", {"in_s": 42.0, "out_s": 50.0}, "off"))
        self.assertTrue(shot["pending"])
        self.assertEqual(shot["link"], "https://example.com/news")
        self.assertEqual(c3["replies"], ["and keep it short"])


class Prep(unittest.TestCase):
    def test_crop_cut_out_and_the_rights_rule(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "src.png")
            import cv2
            img = np.full((200, 300, 3), (200, 180, 160), np.uint8)
            cv2.circle(img, (150, 100), 50, (30, 60, 200), -1)
            cv2.imwrite(src, img)
            clip = os.path.join(d, "clip.mp4")
            have_ffmpeg = shutil.which("ffmpeg") is not None
            if have_ffmpeg:
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=10", "-t", "6", "-pix_fmt", "yuv420p", clip], check=True)

            def get(url, path):
                shutil.copy(clip if url.endswith(".mp4") else src, path)
                return path
            parsed = rm.parse(NOTE.replace("call.mp4 (call.mp4, video); use 0:42–0:50", "call.mp4 (call.mp4, video); use 0:01–0:03")
                              .replace("Reference only (no rights tick, do not put it in the video): https://x.r2.dev/call.mp4",
                                       "Use this in the video (the person owns it or has permission): https://x.r2.dev/call.mp4"))
            out = os.path.join(d, "public", "review")
            res = rm.prep(parsed, out, get=get)
            png = os.path.join(out, "c1-1.png")
            self.assertTrue(os.path.exists(png))
            a = cv2.imread(png, cv2.IMREAD_UNCHANGED)
            self.assertEqual(a.shape[2], 4)
            self.assertLess(int(a[2, 2, 3]), 64, "the corner (background) is cut away")
            self.assertGreater(int(a[a.shape[0] // 2, a.shape[1] // 2, 3]), 200, "the subject stays")
            self.assertFalse(os.path.exists(os.path.join(out, "c1-2.png")), "a reference never goes into the video")
            self.assertEqual(res["pending"], [{"comment": 3, "link": "https://example.com/news"}])
            if have_ffmpeg:
                mp4 = os.path.join(out, "c3-1.mp4")
                self.assertTrue(os.path.exists(mp4))
                dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4],
                                           capture_output=True, text=True).stdout)
                self.assertAlmostEqual(dur, 2.0, delta=0.3)


if __name__ == "__main__":
    unittest.main()
