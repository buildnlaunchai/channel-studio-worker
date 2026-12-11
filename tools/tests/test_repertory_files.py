"""084: a shared character's files are copied into its own folder (no network: fake fetch and upload)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import repertory_files as rf  # noqa: E402
import routing  # noqa: E402

MAN = {"types": [{"id": "character"}], "parts": {"character": {"k": {"rig": {"pieces": {"a": {"file": "k/pieces/a.png"}, "b": {"file": "k/pieces/b.png"}}}}}}}


class CopyFiles(unittest.TestCase):
    def test_copies_every_file_into_its_own_folder(self):
        get = {"character_id": "c1", "files_base": "https://r.dev/ws/a/ytch/characters/b1/", "manifest_url": "https://r.dev/ws/a/ytch/characters/b1/parts.json",
               "preview_url": "https://r.dev/ws/a/ytch/characters/b1/sheet.png"}
        fetched, put = [], []

        def fetch(url, path):
            fetched.append(url)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w").write(json.dumps(MAN) if url.endswith("parts.json") else "x")

        def hub(tool, name, kind):
            rel = name.split("=", 1)[1]
            return {"signedUrl": "s", "contentType": "image/png", "publicUrl": f"https://r.dev/ws/z/ytch/characters/{rel}"}
        with tempfile.TemporaryDirectory() as d:
            save, n = rf.copy(get, d, hub=hub, put=lambda local, u: put.append(u["publicUrl"]), fetch=fetch)
        self.assertEqual(n, 4)
        self.assertEqual(save["files_base"], "https://r.dev/ws/z/ytch/characters/c1/")
        self.assertEqual(save["manifest_url"], "https://r.dev/ws/z/ytch/characters/c1/parts.json")
        self.assertEqual(save["preview_url"], "https://r.dev/ws/z/ytch/characters/c1/sheet.png")
        self.assertIn("https://r.dev/ws/a/ytch/characters/b1/k/pieces/b.png", fetched)

    def test_the_jobs_are_routed(self):
        self.assertEqual(routing.ROUTES["repertory_public_check"], "tasks/repertory-public-check.md")
        self.assertEqual(routing.ROUTES["repertory_copy_files"], "tasks/repertory-copy-files.md")


if __name__ == "__main__":
    unittest.main()
