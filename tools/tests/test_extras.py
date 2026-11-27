"""Hub batch 5, phase 6b: the shared Extras (tools/extras.py) — generic background people any channel can use for
crowds and passers-by: 8-10 of them, of different ages, builds and colors, rigged, with no recognisable faces, drawn
in each channel's own outline and colors; a plan's scene `crowd` and a person's `appearance: extra`."""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import characters as ch  # noqa: E402
import extras  # noqa: E402
import freestyle  # noqa: E402

LIB = os.path.join(REPO, "kits", "libraries", extras.LIB_ID)
FAMILY = {"schema": "caparison.family/1", "line": 7, "ink": "#1B2430",
          "palette": ["#2F7C7A", "#E2A93B", "#B9714A", "#C0574A", "#3A3A46", "#E9E2D3", "#5E7F9C", "#7A8A5A"], "head_ratio": None}


class ExtrasPeople(unittest.TestCase):
    def test_eight_to_ten_varied_people(self):
        self.assertTrue(8 <= len(extras.PEOPLE) <= 10)
        self.assertEqual(len({p["key"] for p in extras.PEOPLE}), len(extras.PEOPLE))
        self.assertGreaterEqual(len({p["age"] for p in extras.PEOPLE}), 4)                # kid, teen, adult, older
        self.assertEqual({p["build"] for p in extras.PEOPLE}, {"slim", "average", "heavy"})
        self.assertGreaterEqual(len({p["skin"] for p in extras.PEOPLE}), 8)
        self.assertGreaterEqual(len({p["hair"][0] for p in extras.PEOPLE}), 4)
        self.assertGreaterEqual(len({p["top"] for p in extras.PEOPLE}), 8)

    def test_every_design_is_a_valid_freestyle_character_with_a_generic_face(self):
        for d in extras.designs():
            self.assertEqual(freestyle.problems(d), [], d["key"])
            # nobody recognisable: dot eyes, a short mouth, no named person
            self.assertIn("<circle", d["parts"]["eye-open"]["svg"])
            self.assertNotIn("ellipse", d["parts"]["eye-open"]["svg"])
            self.assertIn("extra", d["look"].lower())

    def test_drawn_in_a_channels_own_style(self):
        neutral = extras.design(extras.PEOPLE[0])
        styled = extras.design(extras.PEOPLE[0], extras.style_of(FAMILY))
        self.assertEqual((neutral["style"]["line"], neutral["style"]["ink"]), (5, "#2A2420"))
        self.assertEqual((styled["style"]["line"], styled["style"]["ink"]), (7, "#1B2430"))
        self.assertIn('stroke="#1B2430"', styled["parts"]["torso-front"]["svg"])
        self.assertIn('stroke-width="7', styled["parts"]["torso-front"]["svg"])
        # clothes in the channel's colors (the nearest of its palette); skin stays the person's own
        top = extras._nearest(extras.PEOPLE[0]["top"], FAMILY["palette"])
        self.assertIn(top, FAMILY["palette"])
        self.assertIn(f'fill="{top}"', styled["parts"]["torso-front"]["svg"])
        self.assertIn(extras.PEOPLE[0]["skin"], styled["parts"]["head-front"]["svg"])
        self.assertEqual(freestyle.problems(styled), [])
        # one library per style: the same style, the same id
        self.assertEqual(extras.style_hash(extras.style_of(FAMILY)), extras.style_hash(extras.style_of(dict(FAMILY))))
        self.assertNotEqual(extras.style_hash(extras.style_of(FAMILY)), extras.style_hash(extras.style_of(None)))

    def test_a_crowd_uses_different_people_the_same_way_every_time(self):
        c = extras.crowd(6, seed=3)
        self.assertEqual(len({x["key"] for x in c}), 6)
        self.assertEqual(c, extras.crowd(6, seed=3))
        self.assertNotEqual([x["key"] for x in c], [x["key"] for x in extras.crowd(6, seed=4)])
        big = extras.crowd(14, seed=1)
        self.assertEqual(len(big), 14)
        self.assertTrue(all(x["flip"] for x in big[10:]))


class ExtrasLibrary(unittest.TestCase):
    def test_the_shared_library_is_installed_rigged(self):
        lib = json.load(open(os.path.join(LIB, "library.json")))
        self.assertEqual(lib["kind"], "rig")
        self.assertEqual(set(lib["characters"]), {p["key"] for p in extras.PEOPLE})
        m = json.load(open(os.path.join(LIB, "parts.json")))
        chars = m["parts"][m["types"][0]["id"]]
        for k, c in chars.items():
            self.assertEqual(set(c["rig"]["views"]), {"front", "three-quarter"}, k)
            self.assertIn("walk", c["rig"]["gaits"])
            self.assertTrue(os.path.getsize(os.path.join(LIB, c["thumbs"]["front"])) > 1000, f"{k}: a real thumbnail")
        idx = json.load(open(os.path.join(REPO, "kits", "libraries", "index.json")))
        self.assertIn(extras.LIB_ID, json.dumps(idx))
        self.assertTrue(m.get("extras"), "the library carries the extras flag (code finds it by that, never by name)")

    def test_a_channel_build(self):
        tmp = tempfile.mkdtemp()
        try:
            folder = extras.build(tmp, extras.style_of(FAMILY), "built-extras-test", log=lambda *_: None)
            m = json.load(open(os.path.join(folder, "parts.json")))
            self.assertEqual(m["library"], "built-extras-test")
            self.assertEqual(len(m["parts"][m["types"][0]["id"]]), len(extras.PEOPLE))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class CrowdsInThePlan(unittest.TestCase):
    CAST = {"channel_id": "c", "characters": [], "figures": []}

    def plan(self, scene):
        return {"scenes": [dict({"id": "S1", "start_s": 0, "end_s": 6}, **scene)]}

    def test_a_scene_crowd(self):
        r = ch.check_people(self.plan({"crowd": {"mode": "extras", "count": 6}, "characters": []}), self.CAST)
        self.assertEqual(r["problems"], [])
        r = ch.check_people(self.plan({"crowd": {"mode": "mob", "count": 40}, "characters": []}), self.CAST)
        self.assertEqual(len(r["problems"]), 2)

    def test_an_extra_person(self):
        r = ch.check_people(self.plan({"characters": [{"name": "A passer-by", "appearance": "extra", "extra": "x05-courier"}]}), self.CAST)
        self.assertEqual(r["problems"], [])
        self.assertEqual(r["people"][0]["as"], "extra")
        r = ch.check_people(self.plan({"characters": [{"name": "Guard", "appearance": "extra", "speaks": True}]}), self.CAST)
        self.assertIn("never speaks", " ".join(r["problems"]))
        r = ch.check_people(self.plan({"characters": [{"name": "X", "appearance": "extra", "extra": "x99"}]}), self.CAST)
        self.assertIn("not one of the Extras", " ".join(r["problems"]))


if __name__ == "__main__":
    unittest.main()
