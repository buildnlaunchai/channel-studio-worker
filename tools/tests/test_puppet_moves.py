"""4 Dec 2026 (Snowy Studio): a plan's puppet moves — a rig character drives, rides a bike, sits, sleeps, aims or fires
a pistol (rig-core PUPPET_RECIPES, drawn with their props), checked before the plan is saved."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import characters as c  # noqa: E402

RIG_CORE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "kits", "libraries", "rig-core.tsx")
RIG = {"kind": "rig"}


class PuppetMoves(unittest.TestCase):
    def test_the_recipes_are_rig_core_s(self):
        src = open(RIG_CORE, encoding="utf-8").read()
        block = src[src.index("export const PUPPET_RECIPES"):src.index("/** A puppet move this frame")]
        found = dict((m.group(1), m.group(2) == "true") for m in re.finditer(r"\n    (\w+): \{ label: '[^']*', side: \w+, travel: (\w+)", block))
        self.assertEqual(found, c.PUPPET_RECIPES)

    def test_a_ride_travels_a_pose_stays(self):
        ok = [{"at_s": 0, "do": "place", "x": 0.2}, {"at_s": 1, "do": "puppet", "recipe": "drive", "for_s": 4, "x": 0.8},
              {"at_s": 5.5, "do": "puppet", "recipe": "sleep", "for_s": 3, "puppet": {"angles": {"head": -10}, "states": {"eye": "closed"}}}]
        self.assertEqual(c.check_motion(ok, "Bea", member=RIG)[1], [])
        bad = c.check_motion([{"at_s": 0, "do": "puppet", "recipe": "sit", "x": 0.4}], "Bea", member=RIG)[1]
        self.assertIn("only for a ride", bad[0])

    def test_unknown_recipe_or_pose_and_not_a_rig(self):
        p = c.check_motion([{"at_s": 0, "do": "puppet", "recipe": "fly"}], "Bea", member=RIG)[1]
        self.assertIn("recipe must be one of", p[0])
        p = c.check_motion([{"at_s": 0, "do": "puppet", "recipe": "sit", "puppet": {"angles": {"tail": 10}}}], "Bea", member=RIG)[1]
        self.assertIn("must be a bone", p[0])
        p = c.check_motion([{"at_s": 0, "do": "puppet", "recipe": "sit", "puppet": {"reach": []}}], "Bea", member=RIG)[1]
        self.assertIn("nothing else", p[0])
        p = c.check_motion([{"at_s": 0, "do": "puppet", "recipe": "sit"}], "Bea", member={"kind": "parts"})[1]
        self.assertIn("only a rig character", p[0])


if __name__ == "__main__":
    unittest.main()
