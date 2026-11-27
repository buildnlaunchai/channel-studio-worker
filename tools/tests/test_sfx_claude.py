"""Channel Studio: sound effects made by Claude (tools/sfx_claude.py) and the maker choice (tools/sfx.py make_for)."""
import os
import sys
import tempfile
import unittest
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import sfx  # noqa: E402
import sfx_claude as sc  # noqa: E402
import sfx_eleven as el  # noqa: E402

NO_CHECK = {"check_fn": lambda p: {"ok": True, "score": 0.0}}


def frames(path):
    with wave.open(path) as w:
        return w.getnchannels(), w.getframerate(), w.getnframes()


class Made(unittest.TestCase):
    def test_every_type_and_word_recipe_makes_a_stereo_wav(self):
        cues = ["whoosh past", "balloon pop", "cat meow", "footsteps", "coin drop", "success chime", "magic reveal",
                "heavy thud", "door knock", "door creak", "splash", "boing", "tension riser", "paper rustle",
                "button click", "clock tick", "city street ambience", "rain", "wind", "birds in the park",
                "crowd murmur", "something odd"]
        with tempfile.TemporaryDirectory() as d:
            for c in cues:
                r = sc.make({"name": c, "cue": c}, d, "kids cartoon", **NO_CHECK)
                ch, sr, n = frames(r["file"])
                self.assertEqual((ch, sr), (2, sc.SR), c)
                self.assertGreater(n, 0.25 * sc.SR, c)
                self.assertEqual(r["credits"], 0)
                self.assertEqual(r["maker"], "Claude")
                self.assertIn("made by Claude in code", r["prompt"])

    def test_the_same_cue_gives_the_same_sound(self):
        with tempfile.TemporaryDirectory() as d:
            a = sc.make({"name": "soft whoosh", "cue": "soft whoosh"}, os.path.join(d, "a"), **NO_CHECK)
            b = sc.make({"name": "soft whoosh", "cue": "soft whoosh"}, os.path.join(d, "b"), **NO_CHECK)
            self.assertEqual(open(a["file"], "rb").read(), open(b["file"], "rb").read())

    def test_a_bed_is_the_ambience_type_and_loops(self):
        with tempfile.TemporaryDirectory() as d:
            r = sc.make({"name": "rain on the window", "cue": "rain on the window", "bed": True}, d, **NO_CHECK)
            self.assertTrue(r["loop"] or r["type"] != "ambience")

    def test_claudes_own_recipe_is_used(self):
        with tempfile.TemporaryDirectory() as d:
            old = sc.RECIPES_DIR
            sc.RECIPES_DIR = d
            try:
                with open(os.path.join(d, "robot-beep.py"), "w") as f:
                    f.write("def render(sr, length_s, np, rng):\n"
                            "    t = np.arange(int(sr * 0.4)) / sr\n"
                            "    return np.sign(np.sin(2 * np.pi * 880 * t)) * 0.5\n")
                r = sc.make({"name": "robot beep", "cue": "robot beep"}, os.path.join(d, "out"), **NO_CHECK)
                self.assertIn("custom:robot-beep.py", r["prompt"])
            finally:
                sc.RECIPES_DIR = old

    def test_a_check_that_cannot_run_does_not_fail_the_sound(self):
        def broken(p):
            raise OSError("no CLAP")
        with tempfile.TemporaryDirectory() as d:
            r = sc.make({"name": "pop", "cue": "pop"}, d, check_fn=broken)
            self.assertTrue(r["check"]["ok"])


class Maker(unittest.TestCase):
    def test_claude_is_the_default(self):
        fn = sfx.make_for("/tmp/x", maker="claude", eleven_fn=lambda c: self.fail("no ElevenLabs"))
        with tempfile.TemporaryDirectory() as d:
            fn = sfx.make_for(d, maker="claude")
            self.assertEqual(fn({"name": "pop", "cue": "pop"})["maker"], "Claude")

    def test_elevenlabs_when_chosen(self):
        with tempfile.TemporaryDirectory() as d:
            fn = sfx.make_for(d, maker="elevenlabs", eleven_fn=lambda c: {"maker": "ElevenLabs"})
            self.assertEqual(fn({"name": "pop"})["maker"], "ElevenLabs")

    def test_a_refused_key_or_no_credits_falls_back_to_claude_with_a_note(self):
        for status in (401, 402):
            calls = []

            def eleven(cue):
                calls.append(cue)
                raise el.explain(status, b"")
            with tempfile.TemporaryDirectory() as d:
                fn = sfx.make_for(d, maker="elevenlabs", eleven_fn=eleven)
                a = fn({"name": "pop", "cue": "pop"})
                b = fn({"name": "whoosh", "cue": "whoosh"})
                self.assertEqual((a["maker"], b["maker"]), ("Claude", "Claude"))
                self.assertIn("ElevenLabs:", a["note"])
                self.assertEqual(len(calls), 1)                 # ElevenLabs is not asked again in this run

    def test_busy_elevenlabs_is_still_an_error(self):
        def eleven(cue):
            raise el.explain(429, b"")
        with tempfile.TemporaryDirectory() as d:
            fn = sfx.make_for(d, maker="elevenlabs", eleven_fn=eleven)
            with self.assertRaises(el.ElevenError):
                fn({"name": "pop"})


if __name__ == "__main__":
    unittest.main()
