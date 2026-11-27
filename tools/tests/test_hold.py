"""Hub batch 3, phase 3: holding things. Runs kits/libraries/hold_test.ts (rig-core holdPose: a carried box stays
between the hands across a walk cycle, no arm swing, the walk and planted feet untouched, take out, put down, the
phone) when deno is installed, and checks the plan's `hold` moves and the `holds_needed` pass of tools/characters.py
(a scene that says someone carries, takes out, puts down or calls gets a hold: props never move on their own)."""
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import characters as ch  # noqa: E402

RIG = {"kind": "rig", "expressions": ["neutral"]}


class HoldMoves(unittest.TestCase):
    def test_good_holds_pass(self):
        motion = [{"at_s": 0, "do": "place", "x": 0.3},
                  {"at_s": 0, "do": "hold", "hold": "carry", "prop": "box"},
                  {"at_s": 0.5, "do": "walk_to", "x": 0.8},
                  {"at_s": 4, "do": "hold", "hold": "put_down", "prop": "box", "surface": 0.3, "x": 0.85, "for_s": 1.2},
                  {"at_s": 6, "do": "hold", "hold": "take_out", "prop": "pocket_watch", "from": "pocket", "hand": "right"},
                  {"at_s": 8, "do": "hold", "hold": "phone_ear", "prop": "phone"},
                  {"at_s": 9, "do": "hold", "hold": "none"}]
        moves, problems = ch.check_motion(motion, "S2: Gus", member=RIG)
        self.assertEqual(problems, [])
        self.assertEqual(len(moves), 7)

    def test_bad_holds_are_named(self):
        motion = [{"at_s": 0, "do": "hold", "hold": "carry"},
                  {"at_s": 0, "do": "hold", "hold": "juggle", "prop": "ball"},
                  {"at_s": 0, "do": "hold", "hold": "put_down", "prop": "Pocket Watch"},
                  {"at_s": 0, "do": "hold", "hold": "hold", "prop": "cup", "from": "bag", "hand": "middle"}]
        _, p = ch.check_motion(motion, "S2: Gus", member=RIG)
        text = "\n".join(p)
        self.assertIn("motion[0] (carry): needs the prop", text)
        self.assertIn("hold must be one of", text)
        self.assertIn("prop must be a prop key", text)
        self.assertIn("(put_down): surface", text)
        self.assertIn("from must be pocket or other_hand", text)
        self.assertIn("hand must be left or right", text)
        _, p = ch.check_motion([{"at_s": 0, "do": "hold", "hold": "hold", "prop": "cup"}], "S2: Sam", member={"kind": "parts"})
        self.assertTrue(any("only a rig character holds things" in x for x in p))

    def test_a_scene_that_says_carry_or_put_down_needs_a_hold(self):
        plan = {"scenes": [
            {"id": "S1", "characters": [{"name": "Gus", "acting": "carries a heavy box down the hall"}]},
            {"id": "S2", "characters": [{"name": "Mira", "acting": "takes the watch out of the envelope",
                                         "motion": [{"at_s": 1, "do": "hold", "hold": "take_out", "prop": "pocket_watch"}]}]},
            {"id": "S3", "characters": [{"name": "Mira", "acting": "puts the watch down on the desk"}]},
            {"id": "S4", "characters": [{"name": "Gus", "acting": "is on the phone, worried"}]},
            {"id": "S5", "characters": [{"name": "Ana", "acting": "listens", "appearance": "off_screen"}]}]}
        need = {(n["scene"], n["hold"]) for n in ch.holds_needed(plan)}
        self.assertEqual(need, {("S1", "carry"), ("S3", "put_down"), ("S4", "phone_ear")})


@unittest.skipUnless(shutil.which("deno"), "deno is not installed")
class HoldPoseTest(unittest.TestCase):
    def test_deno(self):
        r = subprocess.run(["deno", "test", "--no-check", "--allow-read", "--allow-env=NODE_ENV", "--config", "kits/libraries/deno.test.json",
                            "kits/libraries/hold_test.ts"], cwd=REPO, capture_output=True, text=True, timeout=900,
                           env={**os.environ, "NO_COLOR": "1"})
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-3000:])
        self.assertIn("0 failed", r.stdout)


if __name__ == "__main__":
    unittest.main()
