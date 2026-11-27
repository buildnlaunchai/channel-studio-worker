"""Hub batch 6, phase 4: the renderer's version (tools/rig_version.py) — the Hub's previews' cache key.

The Hub draws character previews (the still sheet, Walk, Run, Point) live with its synced copy of rig-core; npm run
sync-libraries writes RIG_CORE_VERSION = the same 12 hex (sha256 of kits/libraries/rig-core.tsx), so any rig-core change
gives the previews a new key and they load and draw again. A build stamps the version its still sheet was drawn with."""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import rig_version  # noqa: E402
import test_rig_engine as tre  # noqa: E402


def tearDownModule():
    tre.tearDownModule()


class RigVersion(unittest.TestCase):
    def test_the_version_is_rig_cores_hash(self):
        with open(rig_version.RIG_CORE, "rb") as fh:
            self.assertEqual(rig_version.current(), hashlib.sha256(fh.read()).hexdigest()[:12])

    def test_any_change_to_rig_core_changes_it(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "rig-core.tsx")
            shutil.copy(rig_version.RIG_CORE, p)
            a = rig_version.current(p)
            with open(p, "a", encoding="utf-8") as fh:
                fh.write("\n// a change\n")
            self.assertNotEqual(rig_version.current(p), a)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_a_build_stamps_the_version_its_sheet_was_drawn_with(self):
        cdir = tre.built(tre.RICO8, "rico")
        with open(os.path.join(os.path.dirname(cdir), "build.json"), encoding="utf-8") as fh:
            b = json.load(fh)
        self.assertEqual(b["rig_core"], rig_version.current())


if __name__ == "__main__":
    unittest.main()
