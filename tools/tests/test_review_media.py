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
            import cutout as co
            co._SESSION["s"] = None                     # the plumbing, with the GrabCut cut-out (the model is tested below)
            try:
                res = rm.prep(parsed, out, get=get)
            finally:
                co._SESSION.clear()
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


class PlaceAndCutout(unittest.TestCase):
    def test_the_person_s_layout_is_read(self):
        line = ("   Use this in the video (the person owns it or has permission): https://x.r2.dev/b.png (b.png, image); cut it out, "
                "remove the background; show as: Cut-out on the scene; the person placed it on the frame (a rough layout: keep the "
                "idea, make it better): centre 62% across, 58% down, 40% of the frame wide, turned -4°, flipped left to right")
        f = rm._file(line)
        self.assertEqual(f["place"], {"x": 62, "y": 58, "w": 40, "rot": -4, "flip": True})
        self.assertEqual(f["show_as"], "Cut-out on the scene")
        f = rm._file(line.replace(", turned -4°, flipped left to right", ""))
        self.assertEqual(f["place"], {"x": 62, "y": 58, "w": 40, "rot": 0, "flip": False})

    def test_the_model_s_mask_is_the_alpha_and_grabcut_is_the_fallback(self):
        import cv2
        import cutout as co

        class FakeSession:                              # the model's answer: logits, high in the middle
            def get_inputs(self):
                return [type("I", (), {"name": "input_image"})()]

            def run(self, _names, feed):
                x = feed["input_image"]
                assert x.shape == (1, 3, 1024, 1024) and x.dtype == np.float32
                m = np.full((1, 1, 1024, 1024), -8.0, np.float32)
                m[..., 256:768, 256:768] = 8.0
                return [m]
        img = cv2.cvtColor(np.full((100, 200, 3), (240, 240, 240), np.uint8), cv2.COLOR_BGR2BGRA)
        out, by = co.cut(img, FakeSession())
        self.assertEqual(by, "isnet")
        self.assertLess(int(out[2, 2, 3]), 5)
        self.assertGreater(int(out[50, 100, 3]), 250)
        co._SESSION["s"] = None                         # no onnxruntime / model here: GrabCut
        img2 = np.full((120, 160, 3), (200, 180, 160), np.uint8)
        cv2.circle(img2, (80, 60), 35, (30, 60, 200), -1)
        out2, by2 = co.cut(cv2.cvtColor(img2, cv2.COLOR_BGR2BGRA))
        self.assertEqual(by2, "grabcut")
        self.assertGreater(int(out2[60, 80, 3]), 200)
        co._SESSION.clear()


if __name__ == "__main__":
    unittest.main()


class MarkedFrames(unittest.TestCase):
    """6 Dec 2026: the person's point or box, drawn on the reviewed frame for Claude to look at."""

    def test_point_and_box_are_parsed_and_drawn_on_the_frame(self):
        import shutil
        import cv2
        note = ("Review round 3 feedback — back to Build.\n"
                "1. [0:02] visual: this one\n   Marked on the frame: 80% across, 20% down\n   Kind: Change this shot · only here\n"
                "2. [0:03-0:04] visual: these\n   Marked on the frame: area 10–40% across, 50–90% down\n   Kind: Change this shot · only here\n"
                "3. [0:00] visual: everything\n   Marked on the frame: 50% across, 50% down\n   Kind: Match this look · whole video\n")
        p = rm.parse(note)
        self.assertEqual(p["comments"][0]["point"], {"x": 80, "y": 20})
        self.assertEqual(p["comments"][1]["box"], {"x1": 10, "x2": 40, "y1": 50, "y2": 90})
        if not shutil.which("ffmpeg"):
            self.skipTest("no ffmpeg")
        with tempfile.TemporaryDirectory() as d:
            vid = os.path.join(d, "render.mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x404040:size=320x180:rate=10", "-t", "6",
                            "-pix_fmt", "yuv420p", vid], check=True)
            warn = rm.marked_frames(p, vid, d)
            self.assertEqual(warn, [])
            self.assertTrue(os.path.isfile(p["comments"][0]["marked_frame"]))
            self.assertNotIn("marked_frame", p["comments"][2])            # a whole-video comment has no spot
            img = cv2.imread(p["comments"][1]["marked_frame"])
            b, g, r = (int(v) for v in img[int(0.5 * 180), int(0.25 * 320)])  # the box's top edge: yellow
            self.assertTrue(r > 200 and g > 180 and b < 80, (b, g, r))
            outside = img[20, 300]                                        # dimmed outside the box
            self.assertLess(int(outside[0]), 0x40)
        self.assertEqual(rm.marked_frames(p, None, "/tmp"), ["no render on the card: the marks stay as numbers only"])

    def test_the_newest_render_that_is_still_there(self):
        ep = {"assets": [{"kind": "render", "r2_url": "a", "created_at": "2026-12-01"},
                         {"kind": "render", "r2_url": "b", "created_at": "2026-12-05"},
                         {"kind": "render", "r2_url": "c", "created_at": "2026-12-06", "deleted_at": "x"},
                         {"kind": "vo", "r2_url": "d", "created_at": "2026-12-07"}]}
        self.assertEqual(rm.latest_render(ep), "b")
