"""Tests for Look figures (tools/look_figures.py and their use in tools/characters.py):
a Guide cast member with no Character is drawn in code from its Look. Reading a Look
(hair, clothes and their colours, props, glasses, hats, age, gender from the role),
the Guide's style (palette, outline, shading), "voice only" never drawn, the same spec
every time (one design for every shot), a Character always winning, the spec check,
the plan's people (guide_cast, names, voice only off screen, a figure's own actions),
fetch --guide and the CLI. kits/libraries/look-figure.ts draws the specs (its pose list
is checked against POSES here).
"""
import copy
import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import characters as ch  # noqa: E402
import look_figures as lf  # noqa: E402
import rig_library as rl  # noqa: E402

with open(os.path.join(rl.LIBS, "seeds", "dit.json"), encoding="utf-8") as _fh:
    SEED = json.load(_fh)
with open(os.path.join(rl.LIBS, "seeds", "figures-guide.json"), encoding="utf-8") as _fh:
    GUIDE = json.load(_fh)
CHANNEL = "00000000-0000-4000-8000-000000000001"


def spec(look, role=None, age=None, key="someone", style=None):
    return lf.figure_spec({"key": key, "name": key.title(), "look": look, "role": role, "age": age}, style)


def claim(cast=None, style=None):
    """sample_claim's answer: {sample, snapshot} with the Guide's cast."""
    snap = copy.deepcopy(GUIDE)
    if cast is not None:
        snap["cast"] = cast
    if style is not None:
        snap["style"] = style
    return {"sample": {"id": "s1", "channel_id": CHANNEL}, "snapshot": snap}


class ReadingALookTest(unittest.TestCase):
    def test_colours_go_to_the_right_garment(self):
        s = spec("Bald with grey hair at the sides, grey beard, round glasses, olive work jacket, jeans, brown boots, holds a wrench.",
                 role="grandfather", age="70")
        self.assertEqual((s["gender"], s["age"]), ("male", "elder"))
        self.assertEqual(s["hair"], {"style": "bald", "color": lf.HAIR_COLOURS["grey"]})
        self.assertEqual((s["facial_hair"], s["glasses"]), ("beard", True))
        self.assertEqual(s["layer"], {"kind": "jacket", "color": lf.COLOURS["olive"]})
        self.assertEqual(s["bottom"], {"kind": "jeans", "color": lf.COLOURS["denim"]}, "the comma ends 'jeans': the boots are brown, not the jeans")
        self.assertEqual(s["shoes"], lf.COLOURS["brown"])
        self.assertEqual(s["prop"]["kind"], "wrench")
        self.assertNotIn("cross_arms", s["poses"], "a hand holds the wrench")
        self.assertNotIn("cross_arms", s["actions"])

    def test_hair_clothes_and_props(self):
        s = spec("Curly red hair, green hoodie, black joggers, white sneakers, coffee mug", role="barista, she", age="20s")
        self.assertEqual((s["gender"], s["age"], s["hair"]["style"]), ("female", "adult", "curly"))
        self.assertEqual(s["hair"]["color"], lf.HAIR_COLOURS["red"])
        self.assertEqual(s["top"], {"kind": "hoodie", "color": lf.COLOURS["green"]})
        self.assertEqual(s["bottom"], {"kind": "trousers", "color": lf.COLOURS["black"]})
        self.assertEqual(s["shoes"], lf.COLOURS["white"])
        self.assertEqual(s["prop"]["kind"], "mug")
        s = spec("blonde ponytail, navy blazer, red tie, briefcase", role="lawyer")
        self.assertEqual((s["hair"]["style"], s["hair"]["color"]), ("ponytail", lf.HAIR_COLOURS["blonde"]))
        self.assertEqual(s["layer"], {"kind": "blazer", "color": lf.COLOURS["navy"]})
        self.assertEqual((s["top"]["kind"], s["top"]["color"]), ("shirt", "#F2F0EA"), "a blazer and tie get a light shirt")
        self.assertEqual(s["tie"], lf.COLOURS["red"])
        s = spec("hard hat, hi-vis vest over a plaid flannel, cargo trousers, carrying a toolbox")
        self.assertEqual(s["headwear"]["kind"], "hard_hat")
        self.assertEqual(s["layer"], {"kind": "vest", "color": lf.COLOURS["hi-vis"]})
        self.assertEqual(s["prop"]["kind"], "wrench")
        s = spec("light blue scrubs, stethoscope, white lab coat, long black hair", role="doctor (she)")
        self.assertEqual(s["top"]["kind"], "scrubs")
        self.assertEqual(s["bottom"], {"kind": "trousers", "color": s["top"]["color"]}, "scrubs come as a set")
        self.assertEqual((s["layer"]["kind"], s["chest"]), ("lab_coat", "stethoscope"))
        self.assertEqual(s["hair"], {"style": "long", "color": lf.HAIR_COLOURS["black"]})
        s = spec("Little girl with braids, yellow dress, holds a book.", role="daughter", age="7")
        self.assertEqual((s["age"], s["top"]["kind"], s["bottom"]["kind"], s["hair"]["style"]), ("child", "dress", "none", "braids"))

    def test_a_hex_colour_is_kept_exactly(self):
        s = spec("a #12AB34 sweater", style=lf.guide_style({"style": {"Palette": "#26344F #E9C74A"}}))
        self.assertEqual(s["top"], {"kind": "sweater", "color": "#12AB34"})

    def test_what_a_figure_cannot_show_is_listed(self):
        s = spec("backpack, holds a phone and a clipboard")
        self.assertEqual(s["prop"]["kind"], "phone")
        self.assertIn("backpack", s["unshown"])
        self.assertTrue(any("second prop" in u for u in s["unshown"]))

    def test_gender_comes_from_the_role(self):
        self.assertEqual(spec("", role="her son")["gender"], "male", "a noun says who; 'her' is someone else")
        self.assertEqual(spec("", role="mother of two")["gender"], "female")
        self.assertEqual(spec("", role="store clerk, she runs the till")["gender"], "female")
        self.assertEqual(spec("", role="store clerk")["gender"], "neutral")
        self.assertEqual(spec("grey beard", role="store clerk")["gender"], "male")
        self.assertEqual(spec("", role="waitress")["gender"], "female")

    def test_age(self):
        for age, want in (("34", "adult"), ("30s", "adult"), ("late 60s", "older"), ("7", "child"), ("teen", "teen"),
                          ("16", "teen"), ("82", "elder"), ("", "adult")):
            self.assertEqual(spec("", age=age)["age"], want, age)
        self.assertEqual(spec("", role="retired grandpa")["age"], "older")
        self.assertEqual(spec("", role="little boy")["age"], "child")

    def test_voice_only_is_never_drawn(self):
        for look in ("Voice only.", "voice-only narrator", "Only a voice on the phone", "never on screen", "Off-screen caller", "not seen"):
            self.assertIsNone(spec(look), look)
        self.assertIsNotNone(spec("radio host with a microphone and a voice like gravel"))

    def test_the_same_look_the_same_figure(self):
        a = spec("tall, short hair, red jacket", role="neighbor", key="nell")
        self.assertEqual(a, spec("tall, short hair, red jacket", role="neighbor", key="nell"))
        b = spec("tall, short hair, red jacket", role="neighbor", key="otto")
        self.assertEqual((b["hair"]["style"], b["layer"]), (a["hair"]["style"], a["layer"]), "what the Look says never depends on the key")

    def test_specs_check(self):
        for m in GUIDE["cast"]:
            s = lf.figure_spec(m, lf.guide_style(GUIDE))
            if s:
                self.assertEqual(lf.check_figure(s), [], m["key"])
        s = spec("phone")
        self.assertEqual(lf.check_figure({**s, "poses": list(lf.POSES)}), ["poses: no cross_arms while it holds a prop"])
        bad = {**s, "skin": "tan", "hair": {"style": "mohawk", "color": "#000000"}, "schema": "x"}
        probs = lf.check_figure(bad)
        self.assertTrue(any(p.startswith("skin") for p in probs) and any(p.startswith("hair") for p in probs)
                        and any(p.startswith("schema") for p in probs), probs)
        with self.assertRaises(lf.FigureError):
            lf.figure_spec({"key": "Bad Key", "look": ""})

    def test_the_drawing_has_the_same_poses(self):
        with open(os.path.join(rl.LIBS, "look-figure.ts"), encoding="utf-8") as fh:
            src = fh.read()
        m = re.search(r"FIGURE_POSES = \[([^\]]+)\]", src)
        self.assertEqual(tuple(re.findall(r"'([a-z_]+)'", m.group(1))), lf.POSES)
        self.assertIn(f"FIGURE_SCHEMA = '{lf.SCHEMA}'", src)


class GuideStyleTest(unittest.TestCase):
    def test_nothing_in_the_guide(self):
        self.assertEqual(lf.guide_style({}), {"palette": [], "outline": "#1E1E24", "line": 6, "shade": False, "ink": "#1E1E24"})

    def test_palette_outline_and_shading(self):
        st = lf.guide_style({"style": {"Palette": "#26344F, #E9C74A, #C2413A", "Line": "bold black outlines, flat colour"},
                             "aspects": {"look": {"analysis": {"look": {"palette": ["#2E7C7A", "#26344F"], "notes": "soft paper cut-out shading"}}}}})
        self.assertEqual(st["palette"], ["#26344F", "#E9C74A", "#C2413A", "#2E7C7A"])
        self.assertEqual((st["line"], st["outline"]), (10, "#1E1E24"))
        st = lf.guide_style({"style": {"Palette": "#E9C74A #14142B #C2413A"}})
        self.assertEqual((st["line"], st["outline"], st["ink"]), (6, "#14142B", "#14142B"), "the line in the palette's darkest colour")
        self.assertFalse(st["shade"], "'flat colour' wins over shading words")
        st = lf.guide_style({"style": {"Look": "No outlines, soft shading, paper cut-out"}})
        self.assertEqual((st["outline"], st["line"], st["shade"]), (None, 0, True))
        st = lf.guide_style({"style": {"Line": "thin brown lines"}})
        self.assertEqual((st["line"], st["outline"]), (3.5, "#4E3426"))

    def test_colours_move_into_the_palette(self):
        pal = ["#26344F", "#E9C74A", "#C2413A"]
        self.assertEqual(lf.in_style(lf.COLOURS["navy"], pal), "#26344F")
        self.assertEqual(lf.in_style(lf.COLOURS["yellow"], pal), "#E9C74A")
        self.assertEqual(lf.in_style(lf.COLOURS["crimson"], pal), "#C2413A")
        far = lf.in_style(lf.COLOURS["lime"], pal)
        self.assertNotIn(far, pal, "a colour far from the palette keeps its hue")
        self.assertNotEqual(far, lf.COLOURS["lime"], "but leans toward it")
        self.assertEqual(lf.in_style("#12AB34", pal, exact=True), "#12AB34")
        s = spec("navy cardigan", style=lf.guide_style({"style": {"Palette": " ".join(pal)}}))
        self.assertEqual(s["layer"]["color"], "#26344F")
        self.assertIn(s["top"]["color"], pal, "colours the Look does not give come from the palette")


class FiguresForTest(unittest.TestCase):
    def test_the_sample_guide(self):
        rep = lf.figures_for(GUIDE)
        self.assertEqual([f["key"] for f in rep["figures"]], ["rosa", "frank", "kyle", "dr_lee", "dale", "mia", "sam"])
        self.assertEqual(rep["skipped"], [{"key": "narrator", "name": "Narrator", "why": "voice_only"}])
        with open(os.path.join(rl.LIBS, "seeds", "figures.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["figures"], rep["figures"],
                             "seeds/figures.json is stale: python3 tools/look_figures.py figures kits/libraries/seeds/figures-guide.json --out kits/libraries/seeds/figures.json")

    def test_a_character_always_wins(self):
        rigs = [{"key": "rosa", "name": "Someone"}, {"key": "dr-lee", "name": "X"}, {"key": "k9", "name": "Dale"}]
        rep = lf.figures_for(GUIDE, rigs)
        self.assertEqual([f["key"] for f in rep["figures"]], ["frank", "kyle", "mia", "sam"])
        self.assertEqual([(s["key"], s.get("character")) for s in rep["skipped"]],
                         [("rosa", "rosa"), ("dr_lee", "dr-lee"), ("dale", "k9"), ("narrator", None)])

    def test_the_snapshot_from_any_answer(self):
        self.assertEqual(lf.snapshot_from(claim())["cast"][0]["key"], "rosa")
        self.assertEqual(lf.snapshot_from({"mode": "reference", "guide": GUIDE})["cast"][0]["key"], "rosa")
        self.assertIsNone(lf.snapshot_from({"mode": "standard", "episode": {}}), "a standard video has no Guide cast")


class CastWithFiguresTest(unittest.TestCase):
    """tools/characters.py: fetch --guide, characters.json read again, and the plan's people."""

    def setUp(self):
        guide_cast = copy.deepcopy(GUIDE["cast"]) + [{"key": "field_agent", "name": "Field agent", "look": "trench coat", "role": "agent"}]

        def fake_hub(tool, args):
            return {"characters": copy.deepcopy(SEED["characters"])}
        self.cast = ch.fetch(CHANNEL, hub_fn=fake_hub, guide=claim(guide_cast))

    def scene(self, *people):
        return {"schema": "ytch.plan/1", "scenes": [{"id": "S1", "start_s": 0, "end_s": 10, "characters": list(people)}]}

    def test_fetch_with_the_guide(self):
        self.assertEqual(len(self.cast["characters"]), 6)
        keys = [f["key"] for f in self.cast["figures"]]
        self.assertEqual(keys, ["rosa", "frank", "kyle", "dr_lee", "dale", "mia", "sam"])
        self.assertIn({"key": "field_agent", "name": "Field agent", "why": "character", "character": "agent"}, self.cast["figures_skipped"])
        self.assertIn({"key": "narrator", "name": "Narrator", "why": "voice_only"}, self.cast["figures_skipped"])
        plain = ch.fetch(CHANNEL, hub_fn=lambda t, a: {"characters": copy.deepcopy(SEED["characters"])})
        self.assertNotIn("figures", plain, "without --guide nothing changes")
        std = ch.fetch(CHANNEL, hub_fn=lambda t, a: {"characters": []}, guide={"mode": "standard"})
        self.assertEqual((std["figures"], std["figures_skipped"]), ([], []))

    def test_characters_json_reads_again(self):
        again = ch.load_cast(json.loads(json.dumps(self.cast)))
        self.assertEqual(again["figures"], self.cast["figures"])
        # a Character made later for Rosa: the figure goes, the Character wins
        data = json.loads(json.dumps(self.cast))
        data["characters"].append(dict(copy.deepcopy(SEED["characters"][0]), key="rosa", name="Rosa", tint="#F6E2DE"))
        later = ch.load_cast(data)
        self.assertNotIn("rosa", [f["key"] for f in later["figures"]])
        self.assertIn({"key": "rosa", "name": "Rosa", "why": "character", "character": "rosa"}, later["figures_skipped"])
        broken = json.loads(json.dumps(self.cast))
        broken["figures"][0]["skin"] = "pink"
        with self.assertRaises(ch.CastError):
            ch.load_cast(broken)

    def test_people(self):
        rep = ch.check_people(self.scene(
            {"name": "Rosa", "guide_cast": "rosa", "acting": "rings up"},
            {"name": "Dr. Lee", "acting": "explains"},                   # by name
            {"name": "Field agent", "guide_cast": "field_agent"},        # has a Character
            {"name": "Narrator", "acting": "narrates"},                  # voice only
            {"name": "Frank", "acting": "waves", "motion": [{"at_s": 1, "do": "enter", "from": "left", "x": 0.3}, {"at_s": 2, "do": "action", "action": "wave"}]},
        ), self.cast)
        self.assertTrue(rep["ok"], rep["problems"])
        self.assertEqual([(p["as"], p.get("key")) for p in rep["people"]],
                         [("figure", "rosa"), ("figure", "dr_lee"), ("cast", "agent"), ("off_screen", "narrator"), ("figure", "frank")])
        self.assertEqual(rep["proposals"], [], "a figure is never proposed: it already has a look")

    def test_an_assigned_rig_wins_over_a_figure(self):
        """Mira Hale is a rig Character (caparison-rigs): a Guide cast member with her name or key is her rig, never a figure."""
        guide_cast = copy.deepcopy(GUIDE["cast"]) + [{"key": "mira_hale", "name": "Mira Hale", "look": "teal coat, red hair", "role": "rookie agent"}]
        cast = ch.fetch(CHANNEL, hub_fn=lambda t, a: {"characters": copy.deepcopy(SEED["characters"])}, guide=claim(guide_cast))
        mira = next(c for c in cast["characters"] if c["key"] == "mira")
        self.assertEqual(mira["kind"], "rig")
        self.assertNotIn("mira_hale", [f["key"] for f in cast["figures"]])
        self.assertIn({"key": "mira_hale", "name": "Mira Hale", "why": "character", "character": "mira"}, cast["figures_skipped"])
        rep = ch.check_people(self.scene({"name": "Mira Hale", "guide_cast": "mira_hale", "acting": "writes"},
                                         {"name": "Mira Hale", "acting": "talks"}), cast)
        self.assertTrue(rep["ok"], rep["problems"])
        self.assertEqual([(p["as"], p.get("key")) for p in rep["people"]], [("cast", "mira"), ("cast", "mira")])
        again = ch.load_cast(json.loads(json.dumps(cast)))
        self.assertNotIn("mira_hale", [f["key"] for f in again["figures"]])

    def test_people_refused(self):
        rep = ch.check_people(self.scene(
            {"name": "Ghost", "guide_cast": "ghost"},
            {"name": "Rosa", "guide_cast": "rosa", "appearance": "silhouette"},
            {"name": "Narrator", "guide_cast": "narrator", "motion": [{"at_s": 1, "do": "place", "x": 0.5}]},
            {"name": "Frank", "motion": [{"at_s": 1, "do": "place", "x": 0.5}, {"at_s": 2, "do": "action", "action": "cross_arms"}]},
            {"name": "Mia", "motion": [{"at_s": 1, "do": "place", "x": 0.5}, {"at_s": 2, "do": "action", "action": "dance"}]},
        ), self.cast)
        self.assertFalse(rep["ok"])
        text = "\n".join(rep["problems"])
        self.assertIn("'ghost', which is not a figure", text)
        self.assertIn("guide_cast is on its own", text)
        self.assertIn("voice only, so it is off screen and has no motion", text)
        self.assertIn("cannot 'cross_arms'", text, "Frank holds a wrench")
        self.assertIn("cannot 'dance'", text)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            g = os.path.join(tmp, "claim.json")
            with open(g, "w", encoding="utf-8") as fh:
                json.dump(claim(), fh)
            o = os.path.join(tmp, "figures.json")
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(lf.main(["figures", g, "--out", o]), 0)
            with open(o, encoding="utf-8") as fh:
                self.assertEqual(len(json.load(fh)["figures"]), 7)
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(lf.main(["spec", "Voice only"]), 0)
            self.assertIn("voice_only", out.getvalue())
            # characters.py fetch --guide through a stand-in bin/hub
            orig = ch.hub
            ch.hub = lambda tool, args: {"characters": copy.deepcopy(SEED["characters"])}
            try:
                c = os.path.join(tmp, "characters.json")
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(ch.main(["fetch", CHANNEL, "--guide", g, "--out", c]), 0)
                self.assertIn("7 figures drawn from the Look", out.getvalue())
                self.assertIn("narrator: voice only, off screen", out.getvalue())
                p = os.path.join(tmp, "plan.json")
                with open(p, "w", encoding="utf-8") as fh:
                    json.dump(self.scene({"name": "Kyle", "guide_cast": "kyle"}), fh)
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(ch.main(["people", p, "--cast", c]), 0)
            finally:
                ch.hub = orig


if __name__ == "__main__":
    unittest.main()
