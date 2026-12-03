"""Hub 046: every video makes its own sets; only kept places (and this video's own) are reused (tools/place_plates.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import place_plates as pp  # noqa: E402

EP, OTHER = "0b0b0b0b-0000-4000-8000-000000000001", "0b0b0b0b-0000-4000-8000-000000000002"
LOCS = [
    {"key": "throne_hall", "name": "Throne hall", "words": "throne, pillars", "pinned": True, "made_for": None, "location": {}},
    {"key": "forge", "name": "Forge", "words": "anvil, fire", "pinned": False, "made_for": f"episode:{OTHER}", "location": {}},
    {"key": "camp", "name": "Camp", "words": "wagon, snow", "pinned": False, "made_for": f"episode:{EP}", "location": {}},
]


def hub(budget=None):
    def fn(tool, args):
        if tool == "channel_locations":
            return {"locations": LOCS}
        if tool == "openai_budget":
            return budget or {"openai_use": "on", "cap_usd": 10, "spent_usd": 1}
        raise AssertionError(tool)
    return fn


class KeepTest(unittest.TestCase):
    def test_a_kept_place_is_never_reused(self):
        # 3 Dec 2026: nothing is kept across videos
        r = pp.find("c", "Throne hall", "throne, pillars", hub_fn=hub(), episode=EP, set_maker="recraft_vector")
        self.assertEqual(r["status"], "make")

    def test_another_videos_place_is_made_new(self):
        r = pp.find("c", "Forge", "anvil, fire", hub_fn=hub(), episode=EP, set_maker="flux2")
        self.assertEqual((r["status"], r["maker"]), ("make", "flux2"))
        self.assertEqual(r["made_for"], f"episode:{EP}")
        self.assertIn("set_maker.py make", r["do"])

    def test_this_videos_own_place_is_reused(self):
        r = pp.find("c", "Camp", "wagon, snow", hub_fn=hub(), episode=EP)
        self.assertEqual((r["status"], r["key"]), ("reuse", "camp"))

    def test_fresh_never_reuses_a_kept_place_and_never_takes_its_key(self):
        r = pp.find("c", "Throne hall", "throne, pillars", key="throne_hall", hub_fn=hub(), sample=EP, set_maker="flux2", fresh=True)
        self.assertEqual(r["status"], "make")
        self.assertEqual(r["key"], "throne_hall_2")

    def test_limit_reached_draws_in_code(self):
        r = pp.find("c", "Forge", "anvil", hub_fn=hub({"openai_use": "on", "cap_usd": 10, "spent_usd": 9.9}), episode=EP, set_maker="flux2")
        self.assertEqual(r["maker"], "claude")

    def test_an_older_hub_reuses_nothing(self):
        old = [{k: v for k, v in L.items() if k not in ("pinned", "made_for")} for L in LOCS]
        self.assertEqual(pp.reusable(old, episode=EP), [])


if __name__ == "__main__":
    unittest.main()
