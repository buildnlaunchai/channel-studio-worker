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
