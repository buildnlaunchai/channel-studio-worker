"""4 Dec 2026 (Snowy Studio): a video's side characters as character packs with the workspace's OpenAI key
(tools/side_characters.py): the Hub's switch and per-video cap decide, the three pictures go through
side_character_image in order (each with the ones before it), the rig is built and joins this video's cast; anything
refused is drawn in code and the video goes on. No network: the Hub, the downloads and the upload are stand-ins."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import character_build as cb  # noqa: E402
import side_characters as sc  # noqa: E402

FIX = os.path.join(HERE, "fixtures")
SHEET_A = os.path.join(FIX, "rico-sheet-v8.png")


class FakeHub:
    def __init__(self, side="openai", left=2, refuse_role=None):
        self.calls = []
        self.side, self.left, self.refuse_role = side, left, refuse_role

    def __call__(self, cmd, args):
        self.calls.append((cmd, dict(args)))
        if cmd == "openai_status":
            return {"side_characters": self.side, "side_characters_left": self.left}
        if cmd == "side_character_image":
            if args["role"] == self.refuse_role:
                raise RuntimeError("OpenAI not used: OpenAI refused the picture. Draw the person in code.")
            return {"url": f"https://pub.example/ytch/{args['role'].replace(' ', '-')}-{args['step']}.png"}
        raise AssertionError(cmd)


def fake_download(url, path):
    shutil.copyfile(SHEET_A, path)          # sheet A for every picture: sheet B then fails the match and A alone is used
    return path


class SideCharacters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.built = os.path.join(cls.tmp, "built")
        cls.public = os.path.join(cls.tmp, "public")

    def cast_file(self):
        p = os.path.join(tempfile.mkdtemp(dir=self.tmp), "characters.json")
        with open(p, "w") as fh:
            json.dump({"channel_id": "c1", "characters": [], "credits": []}, fh)
        return p

    def up(self, folder, build_id, channel_id, hub_fn=None, tag=None):
        return {"files_base": f"https://pub.example/ytch/characters/{build_id}/", "manifest_url": f"https://pub.example/ytch/characters/{build_id}/parts.json"}

    def test_prompts_are_the_pack_s(self):
        p = sc.prompts("Dr. Lee", "a woman in her 50s, short grey hair")
        self.assertIn("MODEL SHEET", p["model"])
        self.assertIn("short grey hair", p["sheet"])
        self.assertIn("model sheet", p["sheet"].split("\n")[-1])
        self.assertIn("SECOND CHARACTER PARTS SHEET", p["extras"])
        self.assertEqual(sc.side_key("Dr. Lee"), "side-dr-lee")

    def test_a_person_is_made_rigged_and_joins_the_video_cast(self):
        hub = FakeHub(left=1)
        cast = self.cast_file()
        with mock.patch.object(cb, "upload_folder", self.up):
            res = sc.make([{"name": "Dr. Lee", "role": "the doctor", "look": "white coat"}, {"name": "Officer Ray", "role": "the cop"}],
                          "c1", "e1234567-0000", cast, public=self.public, built_root=self.built, hub_fn=hub, log=lambda *_: None,
                          download=fake_download)
        self.assertEqual([m["key"] for m in res["made"]], ["side-dr-lee"])
        self.assertEqual(res["drawn_in_code"], [{"name": "Officer Ray", "reason": "no room left"}])     # the cap: 1 a video
        steps = [(a["step"], len(a["references"])) for c, a in hub.calls if c == "side_character_image"]
        self.assertEqual(steps, [("model", 0), ("sheet", 1), ("extras", 2)])
        with open(cast) as fh:
            got = json.load(fh)
        lee = got["characters"][0]
        self.assertEqual((lee["key"], lee["name"], lee["kind"], lee["rig"]["source"]), ("side-dr-lee", "Dr. Lee", "rig", "openai"))
        self.assertEqual(got["side"], ["side-dr-lee"])
        self.assertTrue(os.path.isfile(os.path.join(self.public, "built", lee["library"], "parts.json")))

    def test_off_or_refused_means_drawn_in_code(self):
        cast = self.cast_file()
        res = sc.make([{"name": "Bea"}], "c1", "e1", cast, hub_fn=FakeHub(side="claude"), log=lambda *_: None)
        self.assertEqual(res, {"made": [], "drawn_in_code": [{"name": "Bea", "reason": "this channel's side characters are drawn by Claude"}]})
        res = sc.make([{"name": "Bea", "role": "the baker"}], "c1", "e1", cast, hub_fn=FakeHub(refuse_role="the baker"), log=lambda *_: None)
        self.assertEqual(res["made"], [])
        self.assertIn("OpenAI refused", res["drawn_in_code"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
