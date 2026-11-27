"""Tests for tools/sfx_backfill.py: which items get a sound, the credit check
(items × length × the per-second rate against the account's remaining
credits), and a run with ElevenLabs and the Hub mocked. Standard library only.
"""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import sfx_backfill as bf  # noqa: E402
import sfx_eleven as el  # noqa: E402

ITEMS = [
    {"id": "i1", "name": "soft paper whoosh", "category": "whoosh", "status": "open", "description": "A light paper swish.",
     "sounds": []},
    {"id": "i2", "name": "coin drop on wood", "category": "money", "status": "open", "needed_again": True,
     "sounds": [{"id": "own-1", "source": "own", "r2_url": "https://x/own.wav"}]},            # reopened by v17
    {"id": "i3", "name": "cash register ding", "category": "money", "status": "done",
     "sounds": [{"id": "el-1", "source": "elevenlabs", "r2_url": "https://x/el.mp3"}]},
    {"id": "i4", "name": "dog bark", "category": "animal", "status": "dismissed", "sounds": []},
]


class Todo(unittest.TestCase):
    def test_open_items_without_an_elevenlabs_sound(self):
        fill, skipped = bf.todo(ITEMS)
        self.assertEqual([it["id"] for it in fill], ["i1", "i2"])            # an own upload does not count
        why = {s["id"]: s["why"] for s in skipped}
        self.assertEqual(why, {"i3": "already has an ElevenLabs sound", "i4": "dismissed by a person"})


class CreditCheck(unittest.TestCase):
    def test_items_times_length_times_the_rate(self):
        fill, _ = bf.todo(ITEMS)
        res = bf.credit_check(fill, remaining=10_000)
        self.assertAlmostEqual(res["seconds"], 3.4)                        # whoosh 1.8 s, coin 1.6 s (with tails)
        self.assertEqual(res["estimate"], round(3.4 * el.CREDITS_PER_S))
        self.assertEqual(res["worst_case"], 2 * res["estimate"])
        self.assertTrue(res["enough"])
        self.assertFalse(bf.credit_check(fill, remaining=res["estimate"] - 1)["enough"])
        self.assertTrue(bf.credit_check(fill, remaining=res["estimate"])["enough"])

    def test_not_enough_credits_stops_before_anything_is_made(self):
        made = []
        res = bf.run(ITEMS, tempfile.gettempdir(), make_fn=lambda c: made.append(c),
                     hub_fn=lambda t, a: self.fail("no Hub call"), credits_fn=lambda: {"remaining": 10})
        self.assertEqual(made, [])
        self.assertIn("Not enough ElevenLabs credits: about 136 needed, 10 left", res["stopped"])

    def test_the_remaining_credits_come_from_the_subscription(self):
        res = el.remaining_credits(lambda: (200, b'{"character_limit": 100000, "character_count": 98500, "tier": "pro"}'))
        self.assertEqual((res["remaining"], res["tier"]), (1500, "pro"))
        with self.assertRaises(el.ElevenError):
            el.remaining_credits(lambda: (401, b""))


class Run(unittest.TestCase):
    def hub(self, calls):
        def fn(tool, args):
            calls.append((tool, dict(args)))
            if tool == "add_elevenlabs_sound":
                return {"id": f"s-{args['to_add_id']}", "item_status": "done"}
            if tool == "list_channels":
                return [{"id": "ch1", "name": "Side Hustle Math"}]
            if tool == "list_recent_episodes":
                return [{"id": "e1", "stage": "review", "title": "Sam's T-shirts"}, {"id": "e2", "stage": "upload"}]
            if tool == "get_episode":
                return {"sound_needs": [{"item_id": "i1", "name": "soft paper whoosh"}]}
            return {}
        return fn

    def make(self, cue):
        if cue["name"] == "coin drop on wood" and not getattr(self, "busy_once", False):
            self.busy_once = True
            raise el.explain(503, b"")
        return {"file": f"/tmp/{cue['name']}.mp3", "prompt": el.prompt_for(cue), "model": el.MODEL,
                "credits": 40, "tags": ["x"]}

    def test_each_item_is_made_saved_linked_and_indexed_busy_retried_once(self):
        calls = []
        res = bf.run(ITEMS, tempfile.gettempdir(), make_fn=self.make, hub_fn=self.hub(calls),
                     upload_fn=lambda p, n: (f"ytch/sounds/{n}.mp3", f"https://r2/{n}.mp3"),
                     index_fn=lambda p: {"duration_s": 1.0, "embedding": [0.0] * 512, "embedding_model": "clap",
                                         "loudness_lufs": -20.0},
                     credits_fn=lambda: {"remaining": 5000})
        self.assertEqual([f["id"] for f in res["filled"]], ["i1", "i2"])     # i2 after its retry
        adds = [a for t, a in calls if t == "add_elevenlabs_sound"]
        self.assertEqual([a["to_add_id"] for a in adds], ["i1", "i2"])
        self.assertEqual(adds[0]["model"], "eleven_text_to_sound_v3")
        self.assertEqual([t for t, _ in calls].count("save_sound_index"), 2)
        self.assertEqual(res["credits_used"], 80)
        self.assertEqual(res["review_videos"], [{"episode_id": "e1", "title": "Sam's T-shirts",
                                                 "channel": "Side Hustle Math", "needs": ["soft paper whoosh"]}])

    def test_out_of_credits_midway_skips_the_rest_with_the_reason(self):
        def make(cue):
            raise el.explain(402, b"quota_exceeded")
        calls = []
        res = bf.run(ITEMS, tempfile.gettempdir(), make_fn=make, hub_fn=self.hub(calls),
                     credits_fn=lambda: {"remaining": 5000})
        self.assertEqual(res["filled"], [])
        self.assertTrue(res["stopped"].startswith("ElevenLabs sound effects failed: not enough credits"))
        why = {s["id"]: s["why"] for s in res["skipped"]}
        self.assertTrue(why["i2"].startswith("not started:"))


if __name__ == "__main__":
    unittest.main()
