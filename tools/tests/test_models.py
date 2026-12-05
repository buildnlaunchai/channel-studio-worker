"""6 Dec 2026: the model check at the start of a run names what is missing and the domains to allow."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import models  # noqa: E402


class Check(unittest.TestCase):
    def test_no_hugging_face_names_clap_and_whisper_and_the_domains(self):
        with mock.patch.object(models, "_hf_cached", return_value=False):
            r = models.check(reach=lambda url, timeout=15: "github.com" in url)
        self.assertIn("clap", r["missing"])
        self.assertIn("whisper", r["missing"])
        self.assertNotIn("lipsync", r["missing"])
        self.assertIn("huggingface.co", r["message"])
        self.assertIn("Settings", r["message"])

    def test_everything_reachable_is_ok(self):
        with mock.patch.object(models, "_hf_cached", return_value=False), \
                mock.patch("cutout.model_path", return_value="/x/isnet.onnx"):
            r = models.check(reach=lambda url, timeout=15: True)
        self.assertEqual([k for k in r["missing"] if k != "depth"], [])
        self.assertTrue(r["models"]["clap"])


if __name__ == "__main__":
    unittest.main()
