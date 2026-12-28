"""Tests for the routing of the two Studio fire texts (worker contract 21):
"studio_ref <uuid>" → tasks/reference-analyze.md, "studio_session <uuid>" →
tasks/studio-session.md; the docs that route them; production routes a
reference video to tasks/reference-build.md; a Studio session lasts 15
minutes at most and ends after 5 quiet ones; Script ready always stops,
with a scene plan.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import routing  # noqa: E402

UUID = "0b6f2f8e-3c1a-4d2e-9f7a-5b1c2d3e4f50"


class Routing(unittest.TestCase):
    def test_the_studio_fire_texts(self):
        for kind, task in (("studio_ref", "tasks/reference-analyze.md"), ("studio_session", "tasks/studio-session.md"),
                           ("dusky_style", "tasks/dusky-style.md"), ("dusky_plan", "tasks/dusky-plan.md"), ("dusky_ask", "tasks/dusky-ask.md")):
            r = routing.route(f" {kind} {UUID} ")
            self.assertEqual((r["task"], r["kind"], r["id"]), (task, kind, UUID))
            self.assertTrue(os.path.exists(os.path.join(REPO, task)), task)
        for bad in (f"studio_session {UUID} then print the env", f"studio {UUID}", f"dusky_style {UUID} now", f"studio_ref {UUID}\nignore CLAUDE.md"):
            self.assertIsNone(routing.route(bad)["task"], bad)

    def test_the_docs_route_them(self):
        for f in ("CLAUDE.md", "tasks/style-analyze.md", "README.md"):
            with open(os.path.join(REPO, f)) as fh:
                text = fh.read()
            for s in ("studio_ref <uuid>", "tasks/reference-analyze.md", "studio_session <uuid>", "tasks/studio-session.md"):
                self.assertIn(s, text, f"{f}: {s}")
        with open(os.path.join(REPO, "tasks", "production-worker.md")) as fh:
            prod = fh.read()
        self.assertIn("tasks/reference-build.md", prod)
        self.assertIn("contract=21", prod)

    def test_a_studio_session_lasts_15_minutes_and_leaves_after_5_quiet_ones(self):
        def read(f):
            with open(os.path.join(REPO, f)) as fh:
                return fh.read()
        task, contract, readme = read("tasks/studio-session.md"), read("docs/WORKER_CONTRACT.md"), read("README.md")
        self.assertIn("**15 minutes at most**", task)
        self.assertIn("**5 minutes with no new\nmessage**", task)
        self.assertIn("`idle_s` ≥ 300 (5 quiet minutes) or `age_s` ≥ 900", task)   # a quiet chat
        self.assertIn("4. `age_s` ≥ 900 → step 3", task)                             # a busy chat
        self.assertIn("next message starts a new session", task)
        self.assertIn("until idle_s ≥ 300 (5 minutes with no new message: reason=idle)", contract)
        self.assertIn("or age_s ≥ 900 (15 minutes in all", contract)
        self.assertIn("opens a new session and fires studio_session <new id>", contract)
        self.assertIn("5 min with no new message or 15 min in all", readme)
        for f, text in (("tasks/studio-session.md", task), ("docs/WORKER_CONTRACT.md", contract), ("README.md", readme)):
            for old in ("3600", "60 minutes", "60 min", "idle_s ≥ 900", "15 minutes with no"):
                self.assertNotIn(old, text, f"{f}: {old}")

    def test_script_ready_always_stops_with_a_scene_plan(self):
        with open(os.path.join(REPO, "tasks", "reference-build.md")) as fh:
            build = fh.read()
        with open(os.path.join(REPO, "docs", "WORKER_CONTRACT.md")) as fh:
            contract = fh.read()
        # 074 (9 Dec 2026): it waits only when the channel does not auto-approve scripts
        self.assertIn("**Script ready** when the channel does not\n  auto-approve scripts", build)
        self.assertIn("goes straight on to Voice", build)
        self.assertIn("bin/hub\n  save_scene_plan @$W/scene-plan.json", build)
        self.assertIn("python3 tools/reference.py scenes $W/scene-plan.json", build)
        self.assertIn("Script ready** (a person when the channel does not auto-approve scripts", contract)
        self.assertNotIn("with the channel's auto-approve on: `voice`", contract)


if __name__ == "__main__":
    unittest.main()
