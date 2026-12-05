"""6 Dec 2026: models come from GitHub, this repo or the Hub's R2; the check names what is missing."""
import io
import os
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import models  # noqa: E402


class Check(unittest.TestCase):
    def test_a_missing_copy_is_named_without_asking_anyone_to_change_settings(self):
        with mock.patch.object(models, "_hf_cached", return_value=False), \
                mock.patch.object(models, "local", return_value=None):
            r = models.check(reach=lambda url, timeout=15: "github.com" in url)
        self.assertIn("clap", r["missing"])
        self.assertIn("whisper", r["missing"])
        self.assertNotIn("lipsync", r["missing"])
        self.assertNotIn("Settings", r["message"])
        self.assertIn("person's computer", r["message"])

    def test_the_hub_copy_makes_clap_and_whisper_available(self):
        with mock.patch.object(models, "_hf_cached", return_value=False), \
                mock.patch.object(models, "local", side_effect=lambda n, fetch=True: f"/opt/models/{n}"), \
                mock.patch("cutout.model_path", return_value="/x/isnet.onnx"):
            r = models.check(reach=lambda url, timeout=15: True)
        self.assertTrue(r["models"]["clap"] and r["models"]["whisper"])


class Local(unittest.TestCase):
    def test_downloads_once_checks_the_sha256_and_unpacks(self):
        with tempfile.TemporaryDirectory() as d:
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w") as t:
                data = b"{}"
                info = tarfile.TarInfo("whisper/config.json")
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
            blob = buf.getvalue()
            import hashlib
            src = os.path.join(d, "src.tar")
            open(src, "wb").write(blob)
            mirror = {"whisper": {"url": "file://" + src, "sha256": hashlib.sha256(blob).hexdigest(), "dir": "whisper"}}
            dest = os.path.join(d, "models")
            with mock.patch.object(models, "MIRROR", mirror), mock.patch.object(models, "MODEL_DIRS", (dest,)):
                p = models.local("whisper")
                self.assertEqual(p, os.path.join(dest, "whisper"))
                self.assertTrue(os.path.isfile(os.path.join(p, "config.json")))
                self.assertEqual(models.local("whisper", fetch=False), p)
            bad = {"whisper": dict(mirror["whisper"], sha256="0" * 64)}
            with mock.patch.object(models, "MIRROR", bad), mock.patch.object(models, "MODEL_DIRS", (os.path.join(d, "m2"),)):
                self.assertIsNone(models.local("whisper"))


if __name__ == "__main__":
    unittest.main()
