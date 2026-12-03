import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


class UploadFailureTest(unittest.TestCase):
    def test_only_an_upload_error_moves_the_render_to_the_cloud(self):
        import sample_run as sr
        self.assertTrue(sr._upload_failure({"message": "The computer could not render this sample: Render on this Mac failed: upload refused: HTTP 500."}))
        self.assertFalse(sr._upload_failure({"message": "The computer could not render this sample: Remotion crashed."}))


if __name__ == "__main__":
    unittest.main()


class ShareTest(unittest.TestCase):
    """3 Dec 2026: what is ready goes up while the sample is made (smp-<id>-<part>), and sharing never fails it."""
    def test_share_uploads_and_never_raises(self):
        import tempfile, types
        root = tempfile.mkdtemp()
        calls = []
        def hub(tool, args):
            calls.append((tool, args))
            if tool == "upload_url":
                return {"signedUrl": "https://r2/put", "publicUrl": "https://pub/x.txt", "contentType": "text/plain"}
            return {}
        def run(cmd, **kw):
            calls.append(("run", cmd[0]))
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        import sample_run
        r = sample_run.Runner("s1", root=root, run=run, hub=hub, log=lambda m: None)
        os.makedirs(r.path(), exist_ok=True)
        r.save_state({"channel": "ch1"})
        with open(r.path("script.md"), "w") as fh:
            fh.write("L001 MARK: Hi.")
        self.assertEqual(r.share("script", r.path("script.md"), "txt"), "https://pub/x.txt")
        up = [a for t, a in calls if t == "upload_url"][0]
        self.assertEqual((up["file_name"], up["kind"], up["channel_id"]), ("smp-s1-script.txt", "sample", "ch1"))
        self.assertIsNone(r.share("voice", r.path("missing.wav")))
        def bad_hub(tool, args):
            raise RuntimeError("Hub down")
        r.hub_fn = bad_hub
        self.assertIsNone(r.share("script", r.path("script.md"), "txt"))
