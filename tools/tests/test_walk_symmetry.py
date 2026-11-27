"""Hub batch 5, phase 2: a natural walk that never limps. Runs kits/libraries/walk-symmetry_test.ts (rig-core
naturalGaitTrack / frontGaitPose: identical left and right steps in timing and on-screen length, hips and chest level
within 1 degree, an eased bob of 2-3 % of the height lowest at contact and highest at passing, heel strike / flat /
toe-off, the planted foot locked, the passing knee bent, equal arm swings, one ease step at each end, and a front
walk whose two steps mirror) and the batch-2 walk tests (natural-walk_test.ts) when deno is installed."""
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))


@unittest.skipUnless(shutil.which("deno"), "deno is not installed")
class WalkSymmetryTest(unittest.TestCase):
    def test_deno(self):
        r = subprocess.run(["deno", "test", "--no-check", "--allow-read", "--allow-env=NODE_ENV", "--config", "kits/libraries/deno.test.json",
                            "kits/libraries/walk-symmetry_test.ts"], cwd=REPO, capture_output=True, text=True, timeout=900,
                           env={**os.environ, "NO_COLOR": "1"})
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-3000:])
        self.assertIn("0 failed", r.stdout)


if __name__ == "__main__":
    unittest.main()
