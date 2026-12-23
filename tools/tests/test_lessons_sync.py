"""Hub batch 4, phase 1: tools/lessons_sync.py pushes kits/<folder>/LESSONS.md to the Hub (save_lessons), so the
Studio Guide's "Import from Channel DNA" brings the lessons into Learned. No network: bin/hub is a stand-in."""
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import lessons_sync as ls  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))


class Folder(unittest.TestCase):
    def test_slug_of_the_name(self):
        self.assertEqual(ls.folder_of("The Lost World"), "the-lost-world")
        self.assertEqual(ls.folder_of("Department of Impossible Things"), "department-of-impossible-things")
        self.assertEqual(ls.folder_of("  Side Hustle Math! "), "side-hustle-math")
        self.assertEqual(ls.folder_of("Café Crème"), "cafe-creme")
        self.assertEqual(ls.folder_of("???"), "")

    @unittest.skipUnless(os.path.isdir(os.path.join(ROOT, "kits", "debtland")),
                         "Caparison's own channel kits are left out of the Snowy Studio worker (make_worker_repo.py)")
    def test_every_kit_in_the_readme_table_is_found(self):
        for name, folder in [("Debtland", "debtland"), ("Lost Jobs", "lost-jobs"), ("Then vs Now", "then-vs-now"),
                             ("Scam Anatomy", "scam-anatomy"), ("Second Chance Stories", "second-chance-stories")]:
            self.assertEqual(ls.folder_of(name), folder)
            self.assertIsNotNone(ls.lessons_path(folder), folder)

    def test_blob_sha_matches_git(self):
        data = b"# Lessons\n\n## Lessons\n\n- one\n"
        self.assertEqual(ls.blob_sha(data), hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest())
        with tempfile.NamedTemporaryFile("wb", delete=False) as fh:
            fh.write(data)
        try:
            git = subprocess.run(["git", "hash-object", fh.name], capture_output=True, text=True)
            if git.returncode == 0:
                self.assertEqual(ls.blob_sha(data), git.stdout.strip())
        finally:
            os.unlink(fh.name)


class Push(unittest.TestCase):
    def setUp(self):
        self.kits = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.kits, "money-talk"))
        with open(os.path.join(self.kits, "money-talk", "LESSONS.md"), "w", encoding="utf-8") as fh:
            fh.write("# Lessons\n\n## Lessons\n\n- Keep the hook under 5 s.\n")
        self.calls = []
        self.lines = []

    def call(self, tool, args):
        self.calls.append((tool, args))
        if tool == "list_channels":
            return [{"id": "c1", "name": "Money Talk", "active": True}, {"id": "c2", "name": "No Kit", "active": True},
                    {"id": "c3", "name": "Money Talk Old", "active": False}]
        if args.get("channel_id") == "boom":
            raise RuntimeError("HTTP 500")
        return {"channel_id": args["channel_id"], "lessons": 1, "changed": True}

    def test_pushes_the_file_and_skips_a_channel_without_one(self):
        rows = ls.plan([{"id": "c1", "name": "Money Talk"}, {"id": "c2", "name": "No Kit"}], kits=self.kits)
        pushed, skipped, failed = ls.push(rows, call=self.call, log=self.lines.append)
        self.assertEqual((pushed, skipped, failed), (["Money Talk"], ["No Kit"], []))
        tool, args = self.calls[0]
        self.assertEqual(tool, "save_lessons")
        self.assertEqual(args["kit_folder"], "money-talk")
        self.assertIn("- Keep the hook under 5 s.", args["text"])
        self.assertEqual(args["sha"], ls.blob_sha(args["text"].encode()))
        self.assertTrue(any("no kits/no-kit/LESSONS.md" in ln for ln in self.lines))

    def test_dry_run_sends_nothing(self):
        rows = ls.plan([{"id": "c1", "name": "Money Talk"}], kits=self.kits)
        pushed, _, _ = ls.push(rows, call=self.call, dry_run=True, log=self.lines.append)
        self.assertEqual(pushed, ["Money Talk"])
        self.assertEqual(self.calls, [])

    def test_one_failure_does_not_stop_the_others(self):
        rows = ls.plan([{"id": "boom", "name": "Money Talk"}, {"id": "c1", "name": "Money Talk"}], kits=self.kits)
        pushed, _, failed = ls.push(rows, call=self.call, log=self.lines.append)
        self.assertEqual((pushed, failed), (["Money Talk"], ["Money Talk"]))

    def test_a_given_folder_wins(self):
        rows = ls.plan([{"id": "c9", "name": "Renamed Channel"}], kits=self.kits, folder="money-talk")
        self.assertTrue(rows[0][2].endswith(os.path.join("money-talk", "LESSONS.md")))

    def test_main_all_skips_inactive_channels(self):
        orig = ls.KITS
        try:
            ls.KITS = self.kits
            # plan() reads ls.KITS through its default only at definition, so pass through main with a patched plan
            real_plan = ls.plan
            ls.plan = lambda chs, kits=None, folder=None: real_plan(chs, kits=self.kits, folder=folder)
            code = ls.main(["push", "--all"], call=self.call)
        finally:
            ls.KITS = orig
            ls.plan = real_plan
        self.assertEqual(code, 0)
        saved = [a["channel_id"] for t, a in self.calls if t == "save_lessons"]
        self.assertEqual(saved, ["c1"])

    def test_main_one_channel_unknown(self):
        self.assertEqual(ls.main(["push", "--channel", "nope"], call=self.call), 2)


class Cli(unittest.TestCase):
    def test_bin_hub_knows_the_tool(self):
        with open(os.path.join(ROOT, "bin", "hub"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('"save_lessons":', src)
        writes = src[src.index("WRITE_TOOLS = {"):src.index("}", src.index("WRITE_TOOLS = {"))]
        self.assertIn('"save_lessons",', writes, "a repeat-safe write (anywhere in WRITE_TOOLS)")

    def test_folder_command(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "lessons_sync.py"), "folder", "The Lost World"],
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "the-lost-world")


if __name__ == "__main__":
    unittest.main()
