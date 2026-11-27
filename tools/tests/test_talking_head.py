"""Hub batch 6, phase 1: a talking head that moves with the phrase and never shakes (kits/libraries/rig-core.tsx talkHead).

The shake: with a lip sync, rig-core's talking nod restarted its "syllable" every frame (span [frame-2, frame+3]) with a
random 3-5 frame length, and kept going through Rhubarb's X (silence): 0.6 deg/frame, a reversal every frame or two.
Now: slow nods (2-3 deg) at phrase starts and stressed syllables, a tilt drift (<= 3 deg) eased over 0.5-1.5 s, holds
between phrases, still in silence; <= 0.3 deg/frame at 30 fps and no reversal within 0.4 s — every rig character.
Runs kits/libraries/talking-head_test.ts when deno is installed."""
import os
import shutil
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@unittest.skipUnless(shutil.which("deno"), "deno is not installed")
class TalkingHeadTest(unittest.TestCase):
    def test_deno(self):
        r = subprocess.run(["deno", "test", "--no-check", "--allow-read", "--allow-env=NODE_ENV", "--config", "kits/libraries/deno.test.json",
                            "kits/libraries/talking-head_test.ts"], cwd=REPO, capture_output=True, text=True, timeout=900,
                           env={**os.environ, "NO_COLOR": "1"})
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-3000:])
        self.assertIn("0 failed", r.stdout)

    def test_the_per_frame_syllable_nod_is_not_drawn(self):
        src = open(os.path.join(REPO, "kits", "libraries", "rig-core.tsx")).read()
        self.assertNotIn("[[frame - 2, frame + 3]]", src)
        self.assertIn("talkHead(frame, fps, seed, talkPlan(", src)


if __name__ == "__main__":
    unittest.main()
