"""Snowy Studio: a video's chunks render on the person's computer or in the cloud (tools/chunk_render.py)."""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import chunk_render as cr  # noqa: E402


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def bundle_json(d):
    p = os.path.join(d, "bundle.json")
    with open(p, "w") as f:
        json.dump({"bundle": os.path.join(d, "bundle.tgz"), "bundle_url": "https://pub.example/b.tgz", "frames": [0, 2999]}, f)
    open(os.path.join(d, "bundle.tgz"), "wb").close()
    return p


class Spec(unittest.TestCase):
    def test_a_whole_video_spec_has_no_audio_and_any_length(self):
        s = cr.chunk_spec("Main", [0, 8999], quality="best")
        self.assertEqual((s["frames"], s["audio"], s["out_width"], s["crf"]), ([0, 8999], None, 1920, 16))


class Computer(unittest.TestCase):
    def test_done_on_the_computer_downloads_the_mp4(self):
        calls, got = [], []

        def hub(tool, args):
            calls.append(tool)
            if tool == "agent_job_create":
                return {"job_id": "j1"}
            return {"status": "done", "output": {"url": "https://pub.example/c.mp4"}}
        ok = cr.on_computer("https://pub.example/b.tgz", [0, 1499], "/tmp/c.mp4", hub, sleep_fn=lambda s: None,
                            download_fn=lambda u, p: got.append(u), log=lambda m: None)
        self.assertTrue(ok)
        self.assertEqual(got, ["https://pub.example/c.mp4"])

    def test_the_chunk_names_its_video_so_it_goes_to_that_videos_computer(self):
        sent = []

        def hub(tool, args):
            if tool == "agent_job_create":
                sent.append(args["input"])
                return {"job_id": "j1"}
            return {"status": "done", "output": {"url": "https://pub.example/c.mp4"}}
        cr.on_computer("u", [0, 9], "/tmp/c.mp4", hub, sleep_fn=lambda s: None, download_fn=lambda u, p: None,
                       log=lambda m: None, episode_id="ep-1")
        cr.on_computer("u", [0, 9], "/tmp/c.mp4", hub, sleep_fn=lambda s: None, download_fn=lambda u, p: None, log=lambda m: None)
        self.assertEqual((sent[0].get("episode_id"), "episode_id" in sent[1]), ("ep-1", False))

    def test_a_computer_that_goes_away_is_cancelled_and_the_chunk_renders_here(self):
        clock, calls = Clock(), []

        def hub(tool, args):
            calls.append(tool)
            if tool == "agent_job_create":
                return {"job_id": "j1"}
            if tool == "agent_job_get":
                return {"status": "claimed", "agent_online": False, "computer_online": False}
            return {"ok": True}
        ok = cr.on_computer("u", [0, 9], "/tmp/x.mp4", hub, sleep_fn=clock.sleep, clock=clock, log=lambda m: None)
        self.assertFalse(ok)
        self.assertIn("agent_job_cancel", calls)
        self.assertGreater(clock.t, cr.GONE_AFTER_S)

    def test_no_computer_online_renders_here_at_once(self):
        def hub(tool, args):
            raise RuntimeError("No computer is online for this workspace.")
        self.assertFalse(cr.on_computer("u", [0, 9], "/tmp/x.mp4", hub, log=lambda m: None))


class Chunk(unittest.TestCase):
    def test_the_hub_decides_where(self):
        with tempfile.TemporaryDirectory() as d:
            bj = bundle_json(d)
            done_here = []
            r = cr.chunk(bj, "e1", [0, 1499], os.path.join(d, "c.mp4"),
                         hub_fn=lambda t, a: {"place": "computer"}, computer_fn=lambda u, f, o: True,
                         here_fn=lambda *a: done_here.append(a))
            self.assertEqual((r["where"], done_here), ("computer", []))
            r = cr.chunk(bj, "e1", [1500, 2999], os.path.join(d, "c2.mp4"),
                         hub_fn=lambda t, a: {"place": "cloud", "moved": True}, computer_fn=lambda *a: self.fail("not the computer"),
                         here_fn=lambda *a: done_here.append(a))
            self.assertEqual((r["where"], r["moved"], len(done_here)), ("cloud", True, 1))

    def test_the_computer_leaving_mid_chunk_moves_it_here(self):
        with tempfile.TemporaryDirectory() as d:
            bj = bundle_json(d)
            places = iter([{"place": "computer"}, {"place": "cloud", "moved": True}])
            done_here = []
            r = cr.chunk(bj, "e1", [0, 1499], os.path.join(d, "c.mp4"), hub_fn=lambda t, a: next(places),
                         computer_fn=lambda *a: False, here_fn=lambda *a: done_here.append(a))
            self.assertEqual((r["where"], r["moved"], len(done_here)), ("cloud", True, 1))

    def test_a_tiled_chunk_from_the_computer_renders_here(self):
        """4 Dec 2026: a render agent older than 1.2.0 draws a Depth video in several tabs of one browser and the frames
        come out as a repeated grid. The chunk renders again here; the video stays on the computer."""
        with tempfile.TemporaryDirectory() as d:
            bj = bundle_json(d)
            calls, done_here = [], []
            r = cr.chunk(bj, "e1", [0, 1499], os.path.join(d, "c.mp4"),
                         hub_fn=lambda t, a: calls.append(t) or {"place": "computer"}, computer_fn=lambda *a: True,
                         here_fn=lambda *a: done_here.append(a),
                         check_fn=lambda p: [{"t": 0.5, "repeat": "41% x 35% of the frame"}, {"t": 0.75, "repeat": "41% x 35% of the frame"}])
            self.assertEqual((r["where"], r["moved"], r["tiled_on_computer"], len(done_here)), ("cloud", False, 2, 1))
            self.assertEqual(calls, ["render_place"])          # no move: the next chunk asks the computer again

    def test_a_clean_chunk_from_the_computer_stays(self):
        with tempfile.TemporaryDirectory() as d:
            bj = bundle_json(d)
            r = cr.chunk(bj, "e1", [0, 1499], os.path.join(d, "c.mp4"), hub_fn=lambda t, a: {"place": "computer"},
                         computer_fn=lambda *a: True, here_fn=lambda *a: self.fail("not here"), check_fn=lambda p: [])
            self.assertEqual((r["where"], "tiled_on_computer" in r), ("computer", False))

    def test_nothing_to_look_at_is_not_tiled(self):
        self.assertEqual(cr.tiled_frames("/nonexistent/c.mp4"), [])


if __name__ == "__main__":
    unittest.main()


class DepthSpec(unittest.TestCase):
    def test_a_depth_project_marks_its_chunks_depth(self):
        """3 Dec 2026: video chunks of a 2.5D Depth source were rendered as flat ones (all tabs, plain SwiftShader) and
        came out as a 3 x 3 grid in the cloud."""
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "src"))
            with open(os.path.join(d, "src", "Scene.tsx"), "w") as fh:
                fh.write("export const S = () => <DepthSpace move={{type: 'dolly_in'}} />;")
            seen = {}
            try:
                cr.make_bundle(d, "Main", (0, 99), os.path.join(d, "b.json"), "ep1",
                               bundle_fn=lambda project, tgz, spec, audio, entry: (seen.update(spec), (_ for _ in ()).throw(RuntimeError("stop"))))
            except RuntimeError:
                pass
            self.assertTrue(seen.get("depth"))
            self.assertFalse(cr.chunk_spec("Main", (0, 9))["depth"])
