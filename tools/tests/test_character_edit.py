"""Edit an approved character (v34, feat/character-edit): an edit is a build with `build.edit` (the character, the
version it starts from, the custom actions it has). The worker builds it like any build from its sheet, then adds
the character's actions again onto the new version (`character_build.reapply_actions`), so "Use this version" in the
Hub never drops one; an action that cannot be added again is a warning, never a failure. No Remotion: the still
preview is faked. Needs numpy and scipy only."""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import character_build as cb  # noqa: E402
import custom_action as ca  # noqa: E402

FIX = os.path.join(HERE, "fixtures")
RICO = os.path.join(FIX, "rico-sheet-v8.png")
TORSO = os.path.join(FIX, "rico-torso-neck.png")
SCOOTER = os.path.join(FIX, "rico-scooter-sheet.png")


def url(path):
    return "file://" + os.path.abspath(path)


class EditJob(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp()
        cls.plan = ca.plan("rides a red delivery scooter", "Rico")
        cls.calls = []

        def hub(tool, args):
            cls.calls.append((tool, args))
            if tool == "character_build_claim":
                return {"claim_id": "c0ffee34-0000", "build": {
                    "id": "e1", "channel_id": "ch1", "source": "upload", "key": "rico", "name": "Rico", "attempt": 1,
                    "input": {"sheet_url": url(RICO), "torso_url": url(TORSO)}, "fixes": {"note": "the hands are too big"},
                    "edit_of": "char1", "base_version": 2,
                    "edit": {"character_id": "char1", "name": "Rico", "version": 2,
                             "actions": [{"build_id": "a1", "id": "ride_scooter", "action": cls.plan, "sheet_url": url(SCOOTER), "reuse_props": []},
                                         {"build_id": "a2", "id": "cook_stove", "action": ca.plan("cooks at a stove", "Rico"),
                                          "sheet_url": url(os.path.join(FIX, "no-such-props-sheet.png")), "reuse_props": []}]}}}
            if tool == "upload_url":
                return {"signedUrl": "x", "publicUrl": f"https://r2.example/ytch/characters/{args['file_name']}", "contentType": "image/png",
                        "key": f"ytch/characters/{args['file_name']}"}
            if tool == "character_build_progress":
                return {"stop": False}
            return {"ok": True}

        def fake_preview(folder, title=None, subtitle=None, note=None, run=None):
            shutil.copy(RICO, os.path.join(folder, "sheet.png"))
            return {"sheet": os.path.join(folder, "sheet.png"), "renders": []}

        orig = cb._upload_rel, cb.preview
        cb._upload_rel = lambda path, rel, bid, ch, hf: (f"https://r2.example/ytch/characters/{bid}/{rel}", rel, "image/png")
        cb.preview = fake_preview
        try:
            cls.out = cb.job("e1", work=os.path.join(cls.root, "work"), hub_fn=hub, log=lambda m: None)
        finally:
            cb._upload_rel, cb.preview = orig
        cls.folder = os.path.dirname(cls.out["sheet"])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def test_the_edit_is_saved_as_a_preview_with_what_it_started_from(self):
        self.assertEqual(self.out["status"], "preview", self.out)
        save = next(a for t, a in self.calls if t == "character_build_save")
        self.assertEqual(save["result"]["edit"], {"character_id": "char1", "from_version": 2, "actions": ["ride_scooter"]})
        self.assertTrue(save["result"]["rig"]["files_base"].startswith("https://r2.example/ytch/characters/e1-c0ffee34/"))
        self.assertIn("note_reply", save["result"], "the note was read (Tell Claude what's wrong in Edit)")

    def test_the_characters_actions_are_on_the_new_version(self):
        with open(os.path.join(self.folder, "library.json")) as fh:
            lib = json.load(fh)
        self.assertIn("ride_scooter", lib.get("actions") or {})
        with open(os.path.join(self.folder, "rico", "rig.json")) as fh:
            rig = json.load(fh)
        self.assertIn("ride_scooter", rig["poses"])
        for part in ("scooter-body", "scooter-wheel", "hand-grip"):
            self.assertTrue(os.path.isfile(os.path.join(self.folder, "rico", "pieces", f"{part}.png")), part)
        self.assertIn("adding its actions again", [a["step"] for t, a in self.calls if t == "character_build_progress"])

    def test_an_action_that_cannot_come_back_is_a_warning_not_a_failure(self):
        save = next(a for t, a in self.calls if t == "character_build_save")
        warn = [w for w in save["result"]["warnings"] if "could not be added to this version" in w]
        self.assertEqual(len(warn), 1, save["result"]["warnings"])
        self.assertIn("Add an action", warn[0])
        self.assertFalse(any(t == "character_build_fail" for t, _ in self.calls))


class ReapplyNothing(unittest.TestCase):
    def test_no_actions_is_no_change(self):
        self.assertEqual(cb.reapply_actions("/nowhere", [], "/tmp", "Rico"), {"kept": [], "warnings": []})


if __name__ == "__main__":
    unittest.main()
