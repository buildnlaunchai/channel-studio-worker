"""15 Dec 2026: a bone Rig Studio hid (left out of a view's draw) is allowed; unknown or repeated ids still fail."""
import json, os, shutil, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import rig_library as rl  # noqa: E402
import character_build as cb  # noqa: E402

SRC = os.path.join(rl.LIBS, "caparison-rigs")


class HiddenBones(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        shutil.copytree(os.path.join(SRC, "mira-hale"), os.path.join(self.tmp, "mira-hale"))
        self.path = os.path.join(self.tmp, "mira-hale", "rig.json")
        with open(self.path, encoding="utf-8") as fh:
            self.rig = json.load(fh)
        self.view = next(iter(self.rig["views"]))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _load(self, rig):
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(rig, fh)
        return rl.load_rig(self.tmp, "mira-hale/rig.json")

    def test_hidden_bone_loads(self):
        draw = self.rig["views"][self.view]["draw"]
        bone = "pelvis" if "pelvis" in draw else draw[0]
        cb.apply_layer_fixes(self.rig, {"hide": {self.view: [bone]}})
        self.assertNotIn(bone, self.rig["views"][self.view]["draw"])
        self._load(self.rig)  # no RigError

    def test_unknown_or_repeated_fails(self):
        draw = self.rig["views"][self.view]["draw"]
        self.rig["views"][self.view]["draw"] = draw + ["no_such_bone"]
        with self.assertRaises(rl.RigError):
            self._load(self.rig)
        self.rig["views"][self.view]["draw"] = draw + [draw[0]]
        with self.assertRaises(rl.RigError):
            self._load(self.rig)

    def test_empty_draw_fails(self):
        self.rig["views"][self.view]["draw"] = []
        with self.assertRaises(rl.RigError):
            self._load(self.rig)


if __name__ == "__main__":
    unittest.main()
