"""9 Dec 2026: every Hub tool a script calls must be one bin/hub knows (an unknown one fails quietly in a run)."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def known():
    src = open(os.path.join(ROOT, "bin", "hub"), encoding="utf-8").read()
    block = src[src.index("TOOLS = {"):]
    return set(re.findall(r'^\s+"([a-z_]+)":', block, re.M))


class HubTools(unittest.TestCase):
    def test_sample_run_calls_only_known_tools(self):
        src = open(os.path.join(ROOT, "tools", "sample_run.py"), encoding="utf-8").read()
        used = set(re.findall(r'hub_fn\(\s*"([a-z_]+)"', src))
        self.assertTrue(used)
        self.assertEqual(used - known(), set())

    def test_the_worker_task_calls_only_known_tools(self):
        src = open(os.path.join(ROOT, "tasks", "channel-studio-worker.md"), encoding="utf-8").read()
        used = set(re.findall(r"bin/hub ([a-z_]+)", src))
        self.assertEqual(used - known(), set())

    def test_side_characters_call_a_known_tool(self):
        src = open(os.path.join(ROOT, "tools", "side_characters.py"), encoding="utf-8").read()
        used = set(re.findall(r'hub_fn\(\s*"([a-z_]+)"', src))
        self.assertEqual(used - known(), set())
