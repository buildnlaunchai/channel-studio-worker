"""Hub batch 6, phase 3: an unknown character never crashes anything (tools/characters.py, kits/libraries/cast.ts).

Side Hustle Math: a plan named "dave", who has no character; Dave's record pointed into another character's library
(built-jake-9c5fe6), so the draw threw 'built-jake-9c5fe6: unknown character "dave"' and the Hub page went down.
Now the cast is resolved member by member against each one's OWN library: one that cannot be drawn is listed in
`missing` (with why and "Dave has no character yet: build one in Characters"), the rest of the cast still loads, and
the planner (characters.py people) flags anyone in a plan who names them, before rendering. Runs
kits/libraries/unknown-character_test.ts (rig-core hasCharacter, MissingFigure, cast.ts) when deno is installed."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import characters as ch  # noqa: E402

RICO = os.path.join(REPO, "kits", "libraries", "testdata", "rico.parts.json")


class MissingCharacters(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        with open(RICO, encoding="utf-8") as fh:
            m = json.load(fh)
        self.lib = m["library"]
        os.makedirs(os.path.join(self.root, self.lib))
        with open(os.path.join(self.root, self.lib, "parts.json"), "w", encoding="utf-8") as fh:
            json.dump(m, fh)
        self.data = {"channel_id": "c1", "characters": [
            {"key": "rico", "name": "Rico", "role": "delivery kid", "library": self.lib, "parts": {"character": "rico", "view": "three-quarter"}},
            # Dave's record points into Rico's own build: his character is not in it
            {"key": "dave", "name": "Dave", "role": "landlord", "library": self.lib, "parts": {"character": "dave", "view": "three-quarter"}},
            # and one whose build is not there at all
            {"key": "zed", "name": "Zed", "library": "built-zed-000000", "parts": {"character": "zed"}},
        ]}

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_one_bad_member_never_fails_the_cast(self):
        cast = ch.load_cast(self.data, built_root=self.root)
        self.assertEqual([c["key"] for c in cast["characters"]], ["rico"])
        by = {m["key"]: m for m in cast["missing"]}
        self.assertEqual(set(by), {"dave", "zed"})
        self.assertIn("another character's own build", by["dave"]["why"])
        self.assertIn("'dave' is not in " + self.lib, by["dave"]["why"])
        self.assertEqual(by["dave"]["text"], "Dave has no character yet: build one in Characters")
        self.assertIn("not available", by["zed"]["why"])

    def test_never_resolved_against_another_characters_library(self):
        cast = ch.load_cast(self.data, built_root=self.root)
        for c in cast["characters"]:
            self.assertIn(c["parts"]["character"], c["key"])       # each member draws its own character
        self.assertNotIn("dave", [c["key"] for c in cast["characters"]])

    def test_the_planner_flags_a_missing_character_before_rendering(self):
        cast = ch.load_cast(self.data, built_root=self.root)
        plan = {"scenes": [
            {"id": "S1", "characters": [{"name": "Rico", "cast": "rico"}, {"name": "dave"}]},
            {"id": "S2", "characters": [{"name": "Dave", "cast": "dave"}]},
        ]}
        rep = ch.check_people(plan, cast)
        self.assertFalse(rep["ok"])
        self.assertEqual(rep["missing_characters"], ["Dave", "dave"])
        texts = [p for p in rep["problems"] if "has no character yet" in p]
        self.assertEqual(len(texts), 2, rep["problems"])
        self.assertTrue(all("Dave has no character yet: build one in Characters" in p for p in texts))
        self.assertTrue(all("appearance: new" in p for p in texts))
        self.assertIn({"scene": "S1", "name": "Rico", "as": "cast", "key": "rico"}, rep["people"])

    def test_a_plan_without_the_missing_person_is_fine(self):
        cast = ch.load_cast(self.data, built_root=self.root)
        rep = ch.check_people({"scenes": [{"id": "S1", "characters": [{"name": "Rico", "cast": "rico"},
                                                                        {"name": "Dave", "appearance": "silhouette"}]}]}, cast)
        self.assertEqual(rep["problems"], [])
        self.assertEqual(rep["missing_characters"], [])

    def test_missing_text(self):
        self.assertEqual(ch.missing_text("dave"), "Dave has no character yet: build one in Characters")
        self.assertEqual(ch.missing_text("nonna-vee"), "Nonna vee has no character yet: build one in Characters")


class CastTs(unittest.TestCase):
    def test_a_scene_naming_a_missing_member_gets_the_plain_words(self):
        src = open(os.path.join(REPO, "kits", "libraries", "cast.ts"), encoding="utf-8").read()
        self.assertIn("missing?: Array<", src)
        self.assertIn("const gone = !c && (cast.missing || []).find((x) => x.key === key);", src)
        self.assertIn("${gone.text}", src)


@unittest.skipUnless(shutil.which("deno"), "deno is not installed")
class UnknownCharacterDraw(unittest.TestCase):
    def test_deno(self):
        r = subprocess.run(["deno", "test", "--no-check", "--allow-read", "--allow-env=NODE_ENV", "--config", "kits/libraries/deno.test.json",
                            "kits/libraries/unknown-character_test.ts"], cwd=REPO, capture_output=True, text=True, timeout=900,
                           env={**os.environ, "NO_COLOR": "1"})
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-3000:])
        self.assertIn("0 failed", r.stdout)


if __name__ == "__main__":
    unittest.main()
