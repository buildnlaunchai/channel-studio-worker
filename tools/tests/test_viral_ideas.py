"""105: an idea from a viral video carries its format, parts, shape and length; check catches bad ones."""
import unittest

from tools import ideas


def good(**kw):
    r = {"title": "Why the Bengal Sultanate Was Rich", "angle": "a", "source_trend_id": "11111111-1111-4111-8111-111111111111",
         "format": "claim → 3 proofs → the fall → today", "shape": "horizontal", "length_s": 720, "fit": "a Bengal story.",
         "parts": [{"part": "Hook", "theirs": "A city richer than kings.", "yours": "A sultan richer than a king."},
                   {"part": "Ending", "theirs": "Today.", "yours": "Dhaka today."}],
         "why": ["Title: a surprising comparison."]}
    r.update(kw)
    return r


class ViralIdeas(unittest.TestCase):
    def test_good(self):
        self.assertEqual(ideas.viral_problems(good()), [])

    def test_viral_needs_format(self):
        self.assertTrue(ideas.viral_problems(good(format=None, parts=None)))

    def test_plain_idea_needs_nothing(self):
        self.assertEqual(ideas.viral_problems({"title": "x", "angle": "a"}), [])

    def test_bad_fields(self):
        self.assertTrue(ideas.viral_problems(good(shape="square")))
        self.assertTrue(ideas.viral_problems(good(length_s=5)))
        self.assertTrue(ideas.viral_problems(good(parts=[{"part": "Hook"}])))
        self.assertTrue(ideas.viral_problems(good(why="not a list")))


if __name__ == "__main__":
    unittest.main()
