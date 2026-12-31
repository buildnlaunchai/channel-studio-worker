"""A review note's files: read, made ready to look at, and put beside the new shot (tools/ref_compare.py)."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ref_compare as rc  # noqa: E402
import sample_run  # noqa: E402


class Words(unittest.TestCase):
    def test_every_file_of_a_note(self):
        n = {"text": "ei rokom koro (cut out) Also: Look like https://f.example/a.mp4 (clip 0:05-0:09, its sound off) · Use https://f.example/b.png",
             "file": {"url": "https://f.example/m.png", "name": "m.png", "use": "use"}}
        a, b, c = rc.files_of(n)
        self.assertEqual((a["use"], a["cutout"]), ("use", True))
        self.assertEqual((b["use"], b["clip"], "cutout" in b), ("like", {"in_s": 5, "out_s": 9}, False))
        self.assertEqual((c["use"], c["url"], "cutout" in c), ("use", "https://f.example/b.png", False))
        self.assertEqual(rc.files_of({"text": "look like https://x.example/a"}), [])

    def test_what_a_note_asks_to_make_again(self):
        self.assertEqual(rc.heard("remove the background"), {"voice": False, "sound": False})
        self.assertEqual(rc.heard("background music ta kom koro"), {"voice": False, "sound": True})
        self.assertEqual(rc.heard("put this in (clip 0:01-0:03, its sound under voice) Also: Use https://x.example/music.mp4"),
                         {"voice": False, "sound": False})
        redo = sample_run.Runner._redo_of
        self.assertEqual(redo([{"kind": "shot", "text": "make him bigger and add a whoosh sfx"}]), {"voice": False, "sound": True})
        self.assertEqual(redo([{"kind": "shot", "text": "make him bigger"}]), {"voice": False, "sound": False})


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
class Pictures(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def make(self, name, src, *more):
        p = os.path.join(self.d, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src, *more, p], check=True)
        return p

    def test_a_reference_beside_before_and_now(self):
        clip = self.make("r.mp4", "testsrc=s=320x180:d=2:r=30")
        r = rc.ready(clip, {"use": "like"})
        self.assertTrue(os.path.exists(r["look"]))
        self.assertNotIn("made", r)
        before = self.make("b.png", "color=red:s=640x360", "-frames:v", "1")
        self.make("still-00063.png", "color=blue:s=1920x1080", "-frames:v", "1")
        md = os.path.join(self.d, "pass1.md")
        with open(md, "w") as fh:
            fh.write("- Weak: fine as it is\n")
        self.assertTrue(sample_run._notes_written(md))
        notes = [{"text": "x", "at_s": 2, "frame": before, "files": [{"use": "like", "local": clip, **r}]}, {"text": "y", "at_s": 1}]
        self.assertEqual(rc.frames_of(notes, 0, 900), [63])
        res = rc.after_review(notes, self.d, 1, 0, 900)
        self.assertTrue(os.path.exists(res[0]["picture"]))
        self.assertFalse(sample_run._notes_written(md))         # the render waits for the comparison

    def test_a_picture_to_show_keeps_its_background(self):
        p = self.make("p.png", "color=green:s=64x64", "-frames:v", "1")
        self.assertEqual(rc.ready(p, {"use": "use"})["made"], p)


if __name__ == "__main__":
    unittest.main()
