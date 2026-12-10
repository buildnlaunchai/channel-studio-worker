"""Tests for tools/share_stills.py: each still goes to the shot that holds its frame (the one nearest the shot's
middle), named shot-<id>, kind frame, on the card; a failed upload is a warning. The Hub and R2 are faked.
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import share_stills  # noqa: E402

RECIPE = {"shots": [
    {"id": "S1a", "start_s": 0, "end_s": 7.16},
    {"id": "S1b", "start_s": 7.16, "end_s": 11},
    {"id": "S2a", "start_s": 16.9, "end_s": 19.92},
    {"id": "bad", "start_s": 5},
]}
PLAN = {"scenes": [{"id": "s1", "shots": [{"id": "A", "at_s": 0, "end_s": 2}, {"id": "B", "at_s": 2, "end_s": 4}]}]}


def folder(frames):
    d = tempfile.mkdtemp()
    for f in frames:
        with open(os.path.join(d, f"still-{f:05d}.png"), "wb") as fh:
            fh.write(b"png")
    with open(os.path.join(d, "sheet.png"), "wb") as fh:
        fh.write(b"sheet")
    return d


class Fake:
    def __init__(self, fail=()):
        self.calls, self.puts, self.fail = [], [], set(fail)

    def hub(self, tool, args):
        self.calls.append((tool, args))
        if args["file_name"] in self.fail:
            raise RuntimeError("upload_url refused")
        return {"signedUrl": f"https://r2/put/{args['file_name']}", "publicUrl": f"https://r2/{args['file_name']}", "contentType": "image/jpeg"}

    def put(self, url, data, ctype):
        self.puts.append((url, data, ctype))


def jpeg(path, tmp):
    return b"jpg:" + os.path.basename(path).encode(), "image/jpeg"


class ShotsOf(unittest.TestCase):
    def test_recipe(self):
        self.assertEqual([s["id"] for s in share_stills.shots_of(RECIPE)], ["S1a", "S1b", "S2a"])

    def test_plan(self):
        self.assertEqual(share_stills.shots_of(None, PLAN), [{"id": "A", "start": 0.0, "end": 2.0}, {"id": "B", "start": 2.0, "end": 4.0}])


class Pick(unittest.TestCase):
    def test_one_per_shot_nearest_the_middle(self):
        d = folder([10, 100, 110, 260, 400])   # 0.33 s, 3.33 s, 3.67 s (S1a, middle 3.58), 8.67 s (S1b), 13.3 s (no shot)
        picks = share_stills.pick(share_stills.stills_in(d), share_stills.shots_of(RECIPE), 30)
        self.assertEqual([(s, os.path.basename(p)) for s, p in picks], [("S1a", "still-00110.png"), ("S1b", "still-00260.png")])

    def test_sheet_is_not_a_still(self):
        self.assertNotIn("sheet", " ".join(share_stills.stills_in(folder([1])).values()))


class Share(unittest.TestCase):
    def test_uploads_each_pick_as_a_frame_on_the_card(self):
        f = Fake()
        res = share_stills.share("ep-1", [("S1a", "/x/still-00110.png"), ("S10b", "/x/still-03000.png")], f.hub, f.put, convert=jpeg, log=lambda *_: None)
        self.assertEqual([c[1] for c in f.calls], [
            {"file_name": "shot-S1a.jpg", "episode_id": "ep-1", "kind": "frame"},
            {"file_name": "shot-S10b.jpg", "episode_id": "ep-1", "kind": "frame"},
        ])
        self.assertEqual(f.puts[0], ("https://r2/put/shot-S1a.jpg", b"jpg:still-00110.png", "image/jpeg"))
        self.assertEqual([s["shot"] for s in res["shared"]], ["S1a", "S10b"])
        self.assertEqual(res["failed"], [])

    def test_a_failed_upload_is_a_warning(self):
        f = Fake(fail={"shot-S1a.jpg"})
        res = share_stills.share("ep-1", [("S1a", "/x/a.png"), ("S1b", "/x/b.png")], f.hub, f.put, convert=jpeg, log=lambda *_: None)
        self.assertEqual([s["shot"] for s in res["shared"]], ["S1b"])
        self.assertEqual(res["failed"][0]["shot"], "S1a")


class Main(unittest.TestCase):
    def test_end_to_end_and_dry_run(self):
        d = folder([110, 260])
        ep = os.path.join(d, "episode.json")
        rc = os.path.join(d, "recipe.json")
        json.dump({"card": {"id": "ep-9"}}, open(ep, "w"))
        json.dump({"recipe": RECIPE}, open(rc, "w"))
        f = Fake()
        self.assertEqual(share_stills.main(["--episode", ep, "--stills", d, "--recipe", rc], hub_fn=f.hub, put_fn=f.put), 0)
        self.assertEqual([c[1]["file_name"][:8] for c in f.calls], ["shot-S1a", "shot-S1b"])
        f2 = Fake()
        self.assertEqual(share_stills.main(["--episode", ep, "--stills", d, "--recipe", rc, "--dry-run"], hub_fn=f2.hub, put_fn=f2.put), 0)
        self.assertEqual(f2.calls, [])


if __name__ == "__main__":
    unittest.main()


class ShareSetsTest(unittest.TestCase):
    def test_sets_json_and_stills_go_up(self):
        import share_stills
        d = tempfile.mkdtemp()
        sets = os.path.join(d, "sets.json")
        with open(sets, "w") as fh:
            json.dump({"sets": [{"key": "glen", "name": "The glen"}]}, fh)
        st = os.path.join(d, "stills"); os.makedirs(st)
        for n in ("set-glen-wide.png", "set-glen-close.png", "still-12.png"):
            open(os.path.join(st, n), "wb").write(b"x")
        calls = []
        hub = lambda tool, a: calls.append(a) or {"signedUrl": "u", "publicUrl": "p", "contentType": "image/jpeg"}
        put = lambda url, data, ctype: None
        conv = lambda path, tmp: (b"j", "image/jpeg")
        stills = share_stills.set_stills_in(st)
        self.assertEqual([s for s, _ in stills], ["set-glen-close", "set-glen-wide"])
        res = share_stills.share_sets("ep", sets, stills, hub, put, convert=conv, log=lambda *_: None)
        self.assertTrue(res["sets"]); self.assertEqual(res["stills"], 2)
        self.assertEqual(calls[0], {"file_name": "sets.json", "episode_id": "ep", "kind": "other"})
        self.assertEqual({c["file_name"] for c in calls[1:]}, {"set-glen-close.jpg", "set-glen-wide.jpg"})
        self.assertTrue(all(c["kind"] == "frame" for c in calls[1:]))
