"""18 Dec 2026: chunks cut at scene starts, so a longer scene re-renders only its own chunk (tools/chunk_plan.py)."""
import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import chunk_plan as cp  # noqa: E402


def scenes(lengths_s):
    out, t = [], 0.0
    for i, d in enumerate(lengths_s):
        out.append({"id": f"S{i + 1}", "start_s": t, "end_s": t + d})
        t += d
    return out, int(round(t * 30))


class PlanTest(unittest.TestCase):
    def test_chunks_start_on_scenes_and_cover_every_frame(self):
        sc, total = scenes([8, 12, 6, 20, 9, 15, 7, 11, 30, 5])
        ch = cp.plan(sc, total)
        starts = {int(round(s["start_s"] * 30)) for s in sc}
        self.assertEqual(ch[0]["frames"][0], 0)
        self.assertEqual(ch[-1]["frames"][1], total - 1)
        for a, b in zip(ch, ch[1:]):
            self.assertEqual(a["frames"][1] + 1, b["frames"][0])
            self.assertIn(b["frames"][0], starts)
        self.assertTrue(all(c["frames"][1] - c["frames"][0] + 1 <= 1500 for c in ch))

    def test_a_longer_scene_changes_only_its_own_chunks(self):
        lengths = [8, 12, 6, 20, 9, 15, 7, 11, 30, 5, 14, 9, 13, 10, 6, 18]
        before = cp.plan(*scenes(lengths))
        lengths[3] += 2.5                            # S4 holds 2.5 s longer: everything after it moves 75 frames
        after = cp.plan(*scenes(lengths))
        old_keys = {c["key"] for c in before}
        changed = [c for c in after if c["key"] not in old_keys]
        self.assertGreaterEqual(len(changed), 1)
        self.assertLessEqual(len(changed), 2)        # its chunk, at most the next one
        self.assertIn("S4", [s for c in changed for s in c["scenes"]])
        later = [c for c in after if c["frames"][0] > next(x for x in changed if "S4" in x["scenes"])["frames"][1]]
        self.assertTrue(later)
        self.assertGreaterEqual(sum(c["key"] in old_keys for c in later), len(later) - 1)

    def test_a_long_scene_is_split_into_parts(self):
        sc, total = scenes([5, 120, 5])
        ch = cp.plan(sc, total)
        parts = [c for c in ch if c["scenes"] == ["S2"]]
        self.assertGreaterEqual(len(parts), 3)
        self.assertTrue(all(c["frames"][1] - c["frames"][0] + 1 <= 1500 for c in ch))

    def test_recipe_shots_and_plan_scenes(self):
        self.assertEqual(len(cp.scenes_of({"shots": [{"id": "a", "start_s": 0, "end_s": 2}, {"start_s": 2, "end_s": 1}]})), 1)
        self.assertEqual(cp.scenes_of({"scenes": [{"id": "S1", "start_s": 0, "end_s": 3}]})[0]["id"], "S1")


class NoteTest(unittest.TestCase):
    def test_note_round_trip_and_old_notes(self):
        n = cp.note(3, 7, [4500, 5999], "abc123def456", "0123456789abcdef", "https://pub/x-03.mp4")
        self.assertEqual(n, "Render chunk 03/07 frames 4500-5999 src=abc123def456 scenes=0123456789abcdef: https://pub/x-03.mp4")
        got = cp.notes_of({"notes": [{"body": n, "created_at": "2"},
                                     {"body": "Render chunk 01/07 frames 0-1499 src=abc123def456: https://pub/x-01.mp4", "created_at": "1"},
                                     {"body": "Render chunk 02/07 frames 1500-2999 src=abc123def456 where=computer: https://pub/x-02.mp4", "created_at": "1b"}]})
        self.assertEqual([g["n"] for g in got], [1, 2, 3])
        self.assertEqual(got[1]["url"], "https://pub/x-02.mp4")
        self.assertIn("where=cloud:", cp.note(1, 2, [0, 9], "abc123", "0123456789abcdef", "u", "cloud"))
        self.assertIsNone(got[0]["key"])
        self.assertEqual(got[2]["key"], "0123456789abcdef")


class ReuseTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def run_fake(self, cmd, **kw):
        if cmd[0] == "curl":
            dst = cmd[cmd.index("-o") + 1]
            if "gone" in cmd[-1]:
                return types.SimpleNamespace(returncode=22)
            open(dst, "wb").write(b"mp4")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    def episode(self, chunks, src):
        return {"notes": [{"body": cp.note(c["n"], c["of"], c["frames"], src, c["key"], f"https://pub/old-{c['n']}.mp4"), "created_at": str(c["n"])}
                          for c in chunks]}

    def test_same_scenes_shifted_are_reused_after_the_picture_check(self):
        lengths = [8, 12, 6, 20, 9, 15, 7, 11, 30, 5, 14, 9]
        before = cp.plan(*scenes(lengths))
        lengths[1] += 3
        after = cp.plan(*scenes(lengths))
        ep = self.episode(before, "aaaaaaaaaaaa")
        shot = []
        out = cp.reuse(after, ep, "/proj", "Main", "bbbbbbbbbbbb", self.dir, run=self.run_fake, log=lambda m: None,
                       stills_fn=lambda frames, d: (shot.extend(frames), [f"new{f}.png" for f in frames])[1],
                       frames_fn=lambda mp4, offs, d: [f"old{o}.png" for o in offs],
                       compare_fn=lambda a, b: (True, 0.5, 3.0))
        acts = [c["action"] for c in out]
        self.assertIn("reuse", acts)
        self.assertIn("render", acts)
        moved = [c for c in out if c["action"] == "reuse"]
        self.assertTrue(any(c["frames"] != b["frames"] for c in moved for b in before if b["key"] == c["key"]))
        self.assertTrue(shot)

    def test_a_changed_picture_renders_again(self):
        sc, total = scenes([8, 12, 6, 20, 9])
        ch = cp.plan(sc, total)
        out = cp.reuse(ch, self.episode(ch, "aaaaaaaaaaaa"), "/proj", "Main", "bbbbbbbbbbbb", self.dir, run=self.run_fake, log=lambda m: None,
                       stills_fn=lambda frames, d: [f"new{f}.png" for f in frames],
                       frames_fn=lambda mp4, offs, d: [f"old{o}.png" for o in offs],
                       compare_fn=lambda a, b: (False, 9.0, 120.0))
        self.assertTrue(all(c["action"] == "render" and "changed" in c["why"] for c in out))

    def test_same_source_reuses_without_looking(self):
        sc, total = scenes([8, 12, 6])
        ch = cp.plan(sc, total)
        out = cp.reuse(ch, self.episode(ch, "aaaaaaaaaaaa"), "/proj", "Main", "aaaaaaaaaaaa", self.dir, run=self.run_fake, log=lambda m: None,
                       stills_fn=lambda *a: self.fail("no stills needed"))
        self.assertTrue(all(c["action"] == "reuse" for c in out))

    def test_a_gone_file_renders(self):
        sc, total = scenes([8, 12])
        ch = cp.plan(sc, total)
        ep = {"notes": [{"body": cp.note(c["n"], c["of"], c["frames"], "aaaaaaaaaaaa", c["key"], "https://pub/gone.mp4")} for c in ch]}
        out = cp.reuse(ch, ep, "/proj", "Main", "bbbbbbbbbbbb", self.dir, run=self.run_fake, log=lambda m: None,
                       stills_fn=lambda frames, d: [f"new{f}.png" for f in frames])
        self.assertTrue(all(c["action"] == "render" for c in out))


class PictureTest(unittest.TestCase):
    def test_same_picture_after_noise_but_not_a_new_caption(self):
        from PIL import Image, ImageDraw
        import numpy as np
        d = tempfile.mkdtemp()
        rng = np.random.default_rng(1)
        base = (rng.random((180, 320, 3)) * 60 + 100).astype("uint8")
        a = os.path.join(d, "a.png"); Image.fromarray(base).save(a)
        noisy = np.clip(base.astype(int) + rng.integers(-2, 3, base.shape), 0, 255).astype("uint8")
        b = os.path.join(d, "b.png"); Image.fromarray(noisy).save(b)
        im = Image.fromarray(base); ImageDraw.Draw(im).rectangle([20, 140, 200, 170], fill=(255, 255, 255))
        c = os.path.join(d, "c.png"); im.save(c)
        self.assertTrue(cp.same_picture(a, b)[0])
        self.assertFalse(cp.same_picture(a, c)[0])


if __name__ == "__main__":
    unittest.main()
