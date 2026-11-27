"""Runs kits/libraries/look-figure_test.ts (the Look figures drawn by rig-core) when deno is
installed: every figure in every pose, talking, blinking, moving. Skipped without deno."""
import os
import shutil
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@unittest.skipUnless(shutil.which("deno"), "deno is not installed")
class LookFigureDrawTest(unittest.TestCase):
    def test_deno(self):
        r = subprocess.run(["deno", "test", "--no-check", "--allow-env=NODE_ENV", "--config", "kits/libraries/deno.test.json",
                            "kits/libraries/look-figure_test.ts"], cwd=REPO, capture_output=True, text=True, timeout=600,
                           env={**os.environ, "NO_COLOR": "1"})
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-3000:])
        self.assertIn("0 failed", r.stdout)


if __name__ == "__main__":
    unittest.main()
