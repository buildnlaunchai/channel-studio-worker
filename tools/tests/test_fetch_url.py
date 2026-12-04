import io
import os
import sys
import tempfile
import unittest
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fetch_url  # noqa: E402


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def _err(code):
    return urllib.error.HTTPError("https://x.r2.dev/a.mp4", code, "Forbidden", {}, None)


class FetchUrl(unittest.TestCase):
    def test_sends_a_browser_like_user_agent(self):
        req = fetch_url.request("https://x.r2.dev/a.mp4")
        self.assertNotIn("Python-urllib", req.get_header("User-agent"))
        self.assertIn("Mozilla", req.get_header("User-agent"))

    def test_a_403_is_tried_again(self):
        calls = []

        def opener(u, t):
            calls.append(u)
            if len(calls) == 1:
                raise _err(403)
            return _Resp(b"chunk")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.mp4")
            fetch_url.download_to("https://x.r2.dev/a.mp4", p, opener=opener, sleep_fn=lambda s: None, curl_fn=lambda *a: False)
            self.assertEqual(open(p, "rb").read(), b"chunk")
            self.assertFalse(os.path.exists(p + ".part"))
        self.assertEqual(len(calls), 2)

    def test_curl_is_the_last_way(self):
        def opener(u, t):
            raise _err(403)

        def curl(url, part, timeout):
            with open(part, "wb") as f:
                f.write(b"from curl")
            return True
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.mp4")
            fetch_url.download_to("https://x.r2.dev/a.mp4", p, opener=opener, sleep_fn=lambda s: None, curl_fn=curl)
            self.assertEqual(open(p, "rb").read(), b"from curl")

    def test_a_missing_file_is_not_tried_again_and_raises(self):
        calls = []

        def opener(u, t):
            calls.append(u)
            raise _err(404)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(urllib.error.HTTPError):
                fetch_url.download_to("https://x.r2.dev/a.mp4", os.path.join(d, "c.mp4"), opener=opener,
                                      sleep_fn=lambda s: None, curl_fn=lambda *a: False)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
