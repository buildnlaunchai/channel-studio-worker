"""Hub batch 5, phase 1: phones held like phones. Runs kits/libraries/phone_test.ts (rig-core holdPose: a mobile at
the near ear with its top at eye level and its bottom at the jaw, the elbow down; a phone looked at in one hand at
chest height with the other arm relaxed; a landline handset from the ear to the mouth; no prop over the eyes or the
mouth on any frame; front and 3/4 for Mira, Gus, Rico and Desmond) when deno is installed, and checks the plan side:
the new hold kinds and the words that ask for them."""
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


class PhoneHoldPlan(unittest.TestCase):
    def test_new_kinds_pass_and_need_a_prop(self):
        motion = [{"at_s": 0, "do": "place", "x": 0.3},
                  {"at_s": 0, "do": "hold", "hold": "phone_look", "prop": "phone"},
                  {"at_s": 2, "do": "hold", "hold": "phone_handset", "prop": "grave_handset", "hand": "left"},
                  {"at_s": 4, "do": "hold", "hold": "none"}]
        moves, problems = ch.check_motion(motion, "S2: Grave", member=RIG)
        self.assertEqual(problems, [])
        self.assertEqual(len(moves), 4)
        _, p = ch.check_motion([{"at_s": 0, "do": "hold", "hold": "phone_look"}], "S2: Maya", member=RIG)
        self.assertIn("needs the prop", "\n".join(p))

    def test_words_ask_for_the_right_phone_hold(self):
        plan = {"scenes": [
            {"id": "S1", "characters": [{"name": "Maya", "acting": "checks her phone, frowning"}]},
            {"id": "S2", "characters": [{"name": "Grave", "acting": "picks up the landline and listens"}]},
            {"id": "S3", "characters": [{"name": "Gus", "acting": "is on the phone, worried"}]},
            {"id": "S4", "characters": [{"name": "Maya", "acting": "scrolling through messages on her phone"}]},
            {"id": "S5", "characters": [{"name": "Maya", "acting": "reads the text",
                                         "motion": [{"at_s": 0, "do": "hold", "hold": "phone_look", "prop": "phone"}]}]},
        ]}
        need = {(n["scene"], n["hold"]) for n in ch.holds_needed(plan)}
        self.assertEqual(need, {("S1", "phone_look"), ("S2", "phone_handset"), ("S3", "phone_ear"), ("S4", "phone_look")})


@unittest.skipUnless(shutil.which("deno"), "deno is not installed")
class PhonePoseTest(unittest.TestCase):
    def test_deno(self):
        r = subprocess.run(["deno", "test", "--no-check", "--allow-read", "--allow-env=NODE_ENV", "--config", "kits/libraries/deno.test.json",
                            "kits/libraries/phone_test.ts"], cwd=REPO, capture_output=True, text=True, timeout=900,
                           env={**os.environ, "NO_COLOR": "1"})
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-3000:])
        self.assertIn("0 failed", r.stdout)


if __name__ == "__main__":
    unittest.main()
