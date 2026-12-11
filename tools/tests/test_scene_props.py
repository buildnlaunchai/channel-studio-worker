"""Scene props (12 Dec 2026): a free pose brings what the body uses (a horse), drawn by Claude as safe SVG shapes."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import characters as c  # noqa: E402

RIG = {"kind": "rig"}


def horse():
    return json.load(open(os.path.join(HERE, "fixtures", "horse_ride_moves.json")))


class SceneProps(unittest.TestCase):
    def test_a_horse_ride_passes_and_keeps_its_props(self):
        out, probs = c.check_motion(horse(), "Rico", member=RIG)
        self.assertEqual(probs, [])
        self.assertEqual([p["layer"] for p in out[1]["props"]], ["back", "front"])

    def test_unsafe_drawings_are_named(self):
        for bad in ('<script>alert(1)</script>', '<image href="x.png"/>', '<path d="M0 0" onload="x"/>',
                    '<path d="M0 0" fill="url(#g)"/>', '<text>hi</text>', '<foreignObject></foreignObject>'):
            mv = horse()
            mv[1]["props"][0]["pieces"][0]["svg"] = bad
            self.assertTrue(c.check_motion(mv, "Rico", member=RIG)[1], bad)

    def test_shape_mistakes_are_named(self):
        mv = horse()
        mv[1]["props"][0]["layer"] = "middle"
        mv[1]["props"][1]["id"] = mv[1]["props"][0]["id"]
        mv[1]["props"][0]["w"] = 40
        probs = " ".join(c.check_motion(mv, "Rico", member=RIG)[1])
        for word in ("layer", "id is", "w is"):
            self.assertIn(word, probs)

    def test_rig_core_draws_them_safely(self):
        src = open(os.path.join(os.path.dirname(os.path.dirname(HERE)), "kits", "libraries", "rig-core.tsx")).read()
        for s in ("export const safeSvg", "export const scenePropsAt", "SVG_TAGS = new Set(['g', 'path', 'circle'",
                  "/url|script|expression/i"):
            self.assertIn(s, src)


if __name__ == "__main__":
    unittest.main()
