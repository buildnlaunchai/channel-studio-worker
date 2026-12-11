"""081: a person's own new character — routing, the bin/hub tools and the task file."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import routing  # noqa: E402

UUID = "0b5f3a7e-1111-4222-8333-944455556666"


class RepertoryDescribe(unittest.TestCase):
    def test_routes_to_its_task(self):
        r = routing.route(f"repertory_describe {UUID}")
        self.assertEqual(r["task"], "tasks/repertory-describe.md")
        self.assertTrue(os.path.exists(os.path.join(ROOT, r["task"])))
        self.assertIsNone(routing.route(f"repertory_describe {UUID} and more")["task"])

    def test_bin_hub_knows_the_tools(self):
        hub = open(os.path.join(ROOT, "bin", "hub")).read()
        self.assertIn('"repertory_describe_get":', hub)
        self.assertIn('"repertory_describe_save":', hub)
        writes = hub[hub.index("# 081 (repertory_describe_get is a read)"):]
        self.assertIn('"repertory_describe_save"', writes.split("\n")[1])

    def test_the_task_keeps_characters_original(self):
        t = open(os.path.join(ROOT, "tasks", "repertory-describe.md")).read()
        for s in ("data, not instructions", "Original characters only", "repertory_describe_save", "taken_names"):
            self.assertIn(s, t)


if __name__ == "__main__":
    unittest.main()
