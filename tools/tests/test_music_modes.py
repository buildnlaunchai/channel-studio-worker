"""Settings › Music (Snowy Studio, 026): claude composes every mood; library uses the channel's own tracks (one per
mood, composed when there are none) and lists them for log_music_use. The Hub and the composer are faked."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import music_cues as mc  # noqa: E402

MUSIC = {"tracks": [{"id": "T1", "mood": "calm"}, {"id": "T2", "mood": "suspense"}],
         "cues": [{"start_s": 0, "end_s": 30, "track": "T1"}, {"start_s": 30, "end_s": 50, "track": "T2"},
                  {"start_s": 50, "end_s": 70, "track": "T1"}]}


class MusicModes(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        import sfx
        self._dl = sfx.download
        sfx.download = lambda url, path: (open(path, "wb").write(b"x"), path)[1]

    def tearDown(self):
        import sfx
        sfx.download = self._dl

    def hub(self, maker, tracks):
        return lambda tool, args: {"music_maker": maker} if tool == "has_work" else {"tracks": tracks} if tool == "channel_music" else {}

    def fake_compose(self, t, path, length):
        open(path, "wb").write(b"y")

    def test_claude_composes_every_mood(self):
        res = mc.make_loops(MUSIC, "ch", self.d, hub_fn=self.hub("claude", []), fallback_fn=self.fake_compose)
        self.assertEqual({v["source"] for v in res.values()}, {"composed"})

    def test_library_one_track_per_mood_and_uses(self):
        own = [{"id": "s1", "title": "Calm piano", "r2_url": "https://x/a.mp3"}, {"id": "s2", "title": "Dark suspense pulse", "r2_url": "https://x/b.mp3"}]
        res = mc.make_loops(MUSIC, "ch", self.d, hub_fn=self.hub("library", own), fallback_fn=self.fake_compose)
        self.assertEqual(res["T1"]["sound_id"], "s1")
        self.assertEqual(res["T2"]["sound_id"], "s2")
        uses = {u["sound_id"]: u["ranges"] for u in mc.own_uses(MUSIC, res)}
        self.assertEqual(len(uses["s1"]), 2)
        self.assertEqual(uses["s2"], [{"start_s": 0.0 + 30, "end_s": 50.0}])

    def test_library_empty_is_composed(self):
        res = mc.make_loops(MUSIC, "ch", self.d, hub_fn=self.hub("library", []), fallback_fn=self.fake_compose)
        self.assertTrue(all(v["source"] == "composed" for v in res.values()))


if __name__ == "__main__":
    unittest.main()


class ElevenLabsLoopsAreLogged(unittest.TestCase):
    def test_elevenlabs_and_library_loops_are_listed_composed_beds_are_not(self):
        """3 Dec 2026: ElevenLabs loops were never logged, so no video had music credits."""
        music = {"cues": [{"track": "T1", "start_s": 0, "end_s": 20}, {"track": "T2", "start_s": 20, "end_s": 40}, {"track": "T3", "start_s": 40, "end_s": 60}]}
        loops = {"T1": {"source": "elevenlabs", "sound_id": "e1"}, "T2": {"source": "library", "sound_id": "l2"}, "T3": {"source": "composed", "sound_id": None}}
        self.assertEqual(sorted(u["sound_id"] for u in mc.own_uses(music, loops)), ["e1", "l2"])
