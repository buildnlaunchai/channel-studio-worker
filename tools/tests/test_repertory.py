"""ERP v44 (the shared Repertory): who plays each person of a scene — the channel's own cast first, then the best
Repertory match (roles, then gender/age tags, then description; ties by name then id, alternatives listed; a person's
`plays` wins), else "Needs a new character"; `appearance: repertory` in a plan; Ideas counting a Repertory match as
available; the channel restyle (outline and colors, as the shared Extras) of a real built character; fetch (files
downloaded) and bin/hub's `repertory` tool. The Hub's _shared/hubRepertory_test.ts checks the same cases."""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import character_build as cb  # noqa: E402
import characters as ch  # noqa: E402
import ideas  # noqa: E402
import png_io  # noqa: E402
import repertory as rp  # noqa: E402

_l = importlib.machinery.SourceFileLoader("hubcli", os.path.join(REPO, "bin", "hub"))
hubcli = importlib.util.module_from_spec(importlib.util.spec_from_loader("hubcli", _l))
_l.exec_module(hubcli)

U = "00000000-0000-4000-8000-0000000000%02d"
REP = {"supporting_repertory": True, "repertory_restyle": "channel", "repertory": [
    {"character_id": U % 1, "name": "Dana", "role": "doctor", "roles": ["doctor", "physician"], "tags": ["woman", "adult", "hijab"],
     "description": "calm hospital doctor in a white coat"},
    {"character_id": U % 2, "name": "Ben", "role": "doctor", "roles": ["doctor"], "tags": ["man", "adult"], "description": "young doctor, scrubs"},
    {"character_id": U % 3, "name": "Joe", "role": "grandpa", "roles": ["grandpa", "retired"], "tags": ["man", "elder"], "description": "cane"},
    {"character_id": U % 4, "name": "Officer Hale", "role": "police", "roles": ["police officer"], "tags": ["woman", "adult"], "description": ""},
    {"character_id": U % 5, "name": "Vince", "role": "scam caller", "roles": ["scam caller", "call center"], "tags": ["man"], "description": "headset"},
]}
CAST = {"characters": [{"key": "ana", "name": "Ana", "role": "doctor", "library": "built-ana-1", "parts": {"character": "ana"}, "actions": ["walk"]}]}


class Resolution(unittest.TestCase):
    def test_cast_first(self):
        self.assertEqual(rp.resolve({"cast": "ana", "role": "doctor"}, REP, ["ana"]), {"as": "cast", "key": "ana"})

    def test_best_match_by_role_then_tags_and_description(self):
        woman = rp.resolve({"role": "doctor", "name": "the woman doctor", "appearance": "repertory"}, REP)
        self.assertEqual((woman["as"], woman["name"]), ("repertory", "Dana"))
        self.assertEqual([a["name"] for a in woman["alternatives"]], ["Ben"], "the other match is listed")
        man = rp.resolve({"role": "doctor", "look": "a young man in scrubs", "appearance": "repertory"}, REP)
        self.assertEqual(man["name"], "Ben")
        self.assertEqual(rp.resolve({"role": "cop", "appearance": "repertory"}, REP)["name"], "Officer Hale", "synonyms (cop → police)")
        self.assertEqual(rp.resolve({"role": "grandfather"}, REP)["name"], "Joe")
        self.assertEqual(rp.resolve({"role": "scammer on the phone"}, REP)["name"], "Vince")

    def test_a_tie_is_always_the_same(self):
        tie = rp.resolve({"role": "doctor", "appearance": "repertory"}, REP)     # Dana and Ben score the same
        self.assertEqual(tie["name"], "Ben", "ties: by name")
        for _ in range(3):
            shuffled = {**REP, "repertory": list(reversed(REP["repertory"]))}
            self.assertEqual(rp.resolve({"role": "doctor"}, shuffled)["name"], "Ben")

    def test_a_persons_pick_wins(self):
        p = rp.resolve({"role": "doctor", "plays": U % 1}, REP)
        self.assertEqual((p["name"], p["picked"]), ("Dana", True))

    def test_nobody_and_switch_off(self):
        self.assertEqual(rp.resolve({"role": "astronaut"}, REP), {"as": "new", "text": "Astronaut: Claude draws them in code"})
        self.assertEqual(rp.resolve({"role": "doctor"}, {**REP, "supporting_repertory": False})["as"], "new", "switch off: as before")


class Plans(unittest.TestCase):
    def plan(self, people):
        return {"scenes": [{"id": "S1", "set": "a hospital corridor", "vo": "The doctor checks the chart.", "characters": people}]}

    def test_who_plays_each_person(self):
        res = rp.who_plays(self.plan([{"cast": "ana"}, {"name": "the nurse's boss", "role": "doctor", "appearance": "repertory", "look": "a woman"},
                                      {"name": "a stranger", "role": "astronaut", "appearance": "repertory"}, {"name": "crowd", "appearance": "silhouette"}]),
                           CAST, REP)
        by = {p["name"]: p for p in res["people"]}
        self.assertEqual(by["Ana"]["as"], "cast")
        self.assertEqual((by["the nurse's boss"]["as"], by["the nurse's boss"]["played_by"]), ("repertory", "Dana"))
        self.assertEqual(by["a stranger"]["as"], "missing")
        self.assertEqual(by["crowd"]["as"], "silhouette")
        self.assertEqual(res["needs_new"], [{"scene": "S1", "role": "astronaut", "text": "Astronaut: Claude draws them in code"}])

    def test_check_people_takes_repertory(self):
        rep = ch.check_people(self.plan([{"name": "the doctor", "role": "doctor", "appearance": "repertory", "plays": U % 1}]), {**CAST, "figures": []})
        self.assertEqual([p["as"] for p in rep["people"]], ["repertory"])
        self.assertFalse(rep["problems"])
        bad = ch.check_people(self.plan([{"name": "x", "role": "doctor", "appearance": "repertory", "plays": "Dana"}]), {**CAST, "figures": []})
        self.assertTrue(any("plays must be a Repertory character id" in p for p in bad["problems"]))
        main = ch.check_people(self.plan([{"name": "Dr. X", "role": "doctor", "appearance": "repertory", "speaks": True, "importance": "main"}]), {**CAST, "figures": []})
        self.assertTrue(any("supporting roles only" in p for p in main["problems"]))
        self.assertIn("repertory", hubcli.TOOLS)
        self.assertNotIn("repertory", hubcli.WRITE_TOOLS)


class Ideas(unittest.TestCase):
    CTX = {"source": {"source": "guide", "guide_version": 3, "dna_version": None, "label": "Guide v3"},
           "cast": [{"key": "mira", "name": "Mira"}], "ready_characters": ["mira"], "past_titles": []}

    def test_a_repertory_role_is_available_only_with_the_switch(self):
        doc = {"rows": [{"title": "The Night Shift", "characters": ["mira"], "new_character": "a doctor and a cop"}]}
        off, _ = ideas.check(doc, self.CTX)
        self.assertTrue(off["rows"][0]["needs_new_character"], "switch off: as before")
        on, _ = ideas.check(doc, {**self.CTX, "repertory": REP})
        self.assertFalse(on["rows"][0]["needs_new_character"])
        self.assertEqual(on["rows"][0]["repertory"], ["Ben", "Officer Hale"])
        part, _ = ideas.check({"rows": [{"title": "Moon", "characters": ["mira"], "new_character": "a doctor and an astronaut"}]}, {**self.CTX, "repertory": REP})
        self.assertTrue(part["rows"][0]["needs_new_character"], "one role nobody plays: still needs a new character")
        self.assertIn("## Repertory", ideas.brief_text({**self.CTX, "repertory": REP}))


class StyleAndFetch(unittest.TestCase):
    def test_restyle_piece(self):
        a = np.zeros((20, 30, 4))
        a[..., 3] = 1.0
        a[:, :10, :3] = (0.05, 0.05, 0.05)
        a[:, 10:20, :3] = (0.9, 0.1, 0.1)
        a[:, 20:, :3] = (0.92, 0.72, 0.55)
        out = rp.restyle_piece(a, {"ink": "#1E3A5F", "palette": ["#2E7D32", "#F5F5F5"], "line": 5})
        self.assertLess(np.abs(out[5, 5, :3] - np.array([0x1E, 0x3A, 0x5F]) / 255).max(), 0.1, "the channel's ink")
        self.assertGreater(out[5, 15, 1], out[5, 15, 0], "the red jacket takes the palette's green")
        self.assertTrue(np.allclose(out[5, 25, :3], a[5, 25, :3]), "skin kept")

    def test_fetch_and_channel_copies_of_a_real_character(self):
        d = tempfile.mkdtemp()
        try:
            folder = cb.from_sheet(os.path.join(HERE, "fixtures", "rico-sheet-v8.png"), os.path.join(d, "r2"), "rico", "Rico", "upload", "rep-rico",
                                   log=lambda *_: None)
            lib = os.path.basename(folder)

            def get(url, path):
                os.makedirs(os.path.dirname(path), exist_ok=True)
                shutil.copyfile(os.path.join(d, "r2", url.split("https://r2.example/", 1)[1]), path)
                return path
            ans = {"supporting_repertory": True, "repertory_restyle": "channel", "repertory": [
                {"character_id": U % 9, "name": "Rico", "roles": ["courier"], "library": lib, "parts": {"character": "rico"},
                 "rig": {"source": "upload", "files_base": f"https://r2.example/{lib}/", "manifest_url": f"https://r2.example/{lib}/parts.json"}}]}
            pub = os.path.join(d, "public")
            rep = rp.fetch("ch", hub_fn=lambda t, a: json.loads(json.dumps(ans)), built_root=os.path.join(d, "built"), download_fn=get, public=pub)
            self.assertTrue(os.path.isfile(os.path.join(pub, "built", lib, "parts.json")))
            self.assertTrue(os.path.isdir(rep["built"][lib]["folder"]))
            style = {"ink": "#1E3A5F", "palette": ["#2E7D32", "#F5F5F5"], "line": 5}
            restyled = rp.channel_copies(rep, style, os.path.join(pub, "built"))
            lid = restyled[lib]
            self.assertTrue(lid.startswith("built-rs") and len(lid) <= 40)
            self.assertEqual(rep["built"][lid]["manifest"]["library"], lid)
            self.assertEqual(rep["built"][lid]["base"], f"built/{lid}")
            a = np.asarray(png_io.read_rgba(os.path.join(folder, "rico", "pieces", "torso-front.png"))).astype(float)
            b = np.asarray(png_io.read_rgba(os.path.join(pub, "built", lid, "rico", "pieces", "torso-front.png"))).astype(float)
            self.assertEqual(a.shape, b.shape)
            self.assertTrue(np.array_equal(a[..., 3], b[..., 3]), "the same shape")
            self.assertGreater(np.abs(a[..., :3] - b[..., :3]).max(), 30, "its colors are the channel's")
            self.assertEqual(rp.channel_copies(rep, style, os.path.join(pub, "built")), restyled, "cached: the same copy")
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()


class Pack(unittest.TestCase):
    def test_the_prompt_pack(self):
        import parts_sheet as ps
        import repertory_pack as rpk
        self.assertEqual(len(rpk.CHARACTERS), 40)
        self.assertEqual(sum(1 for c in rpk.CHARACTERS if c[7]), 12, "a first 12")
        self.assertEqual(len({c[0] for c in rpk.CHARACTERS}), 40, "names are unique")
        looks = " ".join(c[3] + " " + c[5] for c in rpk.CHARACTERS)
        for w in ("hijab", "glasses", "beard", "deep brown skin", "pale skin", "heavy-set", "freckles", "cane", "headset"):
            self.assertIn(w, looks, "varied looks")
        first = [c for c in rpk.CHARACTERS if c[7]]
        self.assertGreaterEqual(len({t for c in first for t in c[2] if t in ("man", "woman", "boy", "girl")}), 4, "the first 12 vary")
        self.assertTrue(any("elder" in c[2] for c in first) and any("child" in c[2] for c in first))
        d = tempfile.mkdtemp()
        try:
            rpk.write(d)
            with open(os.path.join(d, "REPERTORY_CHARACTERS.md"), encoding="utf-8") as fh:
                doc = fh.read()
            self.assertEqual(doc.count("Create a CHARACTER PARTS SHEET"), 40, "a filled prompt each")
            self.assertIn("Character: Dr. Fatima", doc)
            self.assertIn(ps.PROMPT.split("{who}")[0].strip(), doc, "the builder's own prompt")
            with open(os.path.join(d, "CHARACTER_SHEET_PROMPT.md"), encoding="utf-8") as fh:
                t = fh.read()
            for f in rpk.FIELDS:
                self.assertIn(f, t)
            for row, parts in ps.LAYOUT_V3:
                self.assertIn(f"**{row}** ({len(parts)})", t, "the layout the cutter expects")
            self.assertTrue(os.path.isfile(os.path.join(d, "WORKFLOW.md")))
        finally:
            shutil.rmtree(d, ignore_errors=True)
