"""Batch 2: runs kits/libraries/natural-walk_test.ts (rig-core's natural walk and run) when deno is installed:
the planted foot never slides and nothing goes into the floor (Mira, Rico, Gus, Desmond, Pepper the dog), arms
opposite the legs with follow-through, the bob, smoothness, weight and energy, start and stop, and every standing,
talking and gesture pose exactly as main drew it. Skipped without deno."""
import os
import shutil
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@unittest.skipUnless(shutil.which("deno"), "deno is not installed")
class NaturalWalkTest(unittest.TestCase):
    def test_deno(self):
        r = subprocess.run(["deno", "test", "--no-check", "--allow-read", "--allow-env=NODE_ENV", "--config", "kits/libraries/deno.test.json",
                            "kits/libraries/natural-walk_test.ts"], cwd=REPO, capture_output=True, text=True, timeout=900,
                           env={**os.environ, "NO_COLOR": "1"})
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-3000:])
        self.assertIn("0 failed", r.stdout)


if __name__ == "__main__":
    unittest.main()
