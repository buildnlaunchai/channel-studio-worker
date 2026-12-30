"""31 Dec 2026: the chat that fills the Guide. The examples in tasks/studio-session.md are what the app draws as cards."""
import json
import os
import re
import unittest

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")


class ChatCards(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(REPO, "tasks", "studio-session.md"), encoding="utf-8") as fh:
            self.task = fh.read()
        part = self.task.split("**The question kinds", 1)[1].split("**Voice suggestions:**", 1)[0]
        block = re.search(r"```json\n(.*?)```", part, re.S).group(1)
        self.examples = [json.loads(x) for x in block.strip().split("\n\n")]

    def test_every_example_is_whole(self):
        self.assertEqual([e.get("kind") for e in self.examples], [None, "mistake", "conflict", "check"])
        for e in self.examples:
            self.assertTrue(e["text"] and e["options"], e)
            self.assertLessEqual(len(e["options"]), 8)
            self.assertNotIn("null", json.dumps(e))
        for item in self.examples[3]["items"] + [self.examples[2]["new"]]:
            self.assertTrue(item["value"] and item["summary"] and item["ops"])
            for op in item["ops"]:
                self.assertIn(op["op"], ("set_field", "add_item", "update_item", "remove_item"))

    def test_the_answers_of_the_app_are_known(self):
        for word in ("Use the new one:", "Use both:", "Saved:", "Keep what the Guide\n  says:", "Leave out:"):
            self.assertIn(word, self.task)


if __name__ == "__main__":
    unittest.main()
