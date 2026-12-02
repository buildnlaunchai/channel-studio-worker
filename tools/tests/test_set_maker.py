"""The set makers' plumbing (tools/set_maker.py): the prompt, an SVG rendered to a still, a raster fitted to 16:9."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import set_maker as sm  # noqa: E402

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900"><rect width="1600" height="900" fill="#2f5a46"/></svg>'


class SetMakerTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_prompt_is_empty_and_wordless(self):
        p = sm.prompt("recraft_vector", "a throne hall", "flat, thin outlines")
        for want in ("empty", "No people", "no text", "vector"):
            self.assertIn(want, p)

    @unittest.skipUnless(shutil.which("rsvg-convert") or shutil.which("convert"), "no SVG renderer")
    def test_vector_set(self):
        calls = []
        def hub(tool, args):
            calls.append((tool, args))
            return {"url": "https://x/s.svg", "content_type": "image/svg+xml", "model": "recraft", "cost_usd": 0.08}
        loc = sm.make("c1", "recraft_vector", "hall", "p", self.d, sample="s1", hub_fn=hub, fetch=lambda u: SVG)
        self.assertEqual(calls[0][0], "set_image")
        self.assertEqual(calls[0][1]["maker"], "recraft_vector")
        self.assertTrue(os.path.isfile(os.path.join(self.d, "still.png")))
        self.assertEqual(loc["maker"], "recraft_vector")

    def test_raster_set_and_openai(self):
        import cv2
        import numpy as np
        ok, buf = cv2.imencode(".png", np.full((1024, 1536, 3), 120, np.uint8))
        calls = []
        def hub(tool, args):
            calls.append(tool)
            return {"url": "https://x/p.png", "content_type": "image/png"}
        sm.make("c1", "openai", "hall", "p", self.d, episode="e1", hub_fn=hub, fetch=lambda u: buf.tobytes())
        self.assertEqual(calls, ["place_image"])
        self.assertEqual(cv2.imread(os.path.join(self.d, "still.png")).shape[:2], (1080, 1920))

    def test_claude_draws(self):
        with self.assertRaises(RuntimeError):
            sm.make("c1", "claude", "hall", "p", self.d, hub_fn=lambda t, a: {})


if __name__ == "__main__":
    unittest.main()


class DownloadTest(unittest.TestCase):
    def test_sends_a_browser_user_agent_and_falls_back_to_curl(self):
        from unittest import mock
        seen = []

        def boom(req, timeout=0):
            seen.append(req.get_header("User-agent"))
            raise OSError("HTTP Error 403: Forbidden")
        done = mock.Mock(returncode=0, stdout=b"PNGDATA", stderr=b"")
        with mock.patch.object(sm.urllib.request, "urlopen", boom), mock.patch.object(sm.subprocess, "run", return_value=done) as run, \
                mock.patch("time.sleep"), mock.patch.object(sm.shutil, "which", return_value="/usr/bin/curl"):
            self.assertEqual(sm.download("https://pub.r2.dev/x.png", tries=2), b"PNGDATA")
        self.assertTrue(all(u and "Mozilla" in u for u in seen))
        self.assertIn("-A", run.call_args[0][0])
