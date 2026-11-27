"""Character packages from the command line (hub batch 7, ERP v46; docs/character-package/FORMAT.md):
tools/character_package.py exports a REAL built character (Pip, built here from fixtures/pip-parts-sheet.png) the way the
Hub does, verifies packages with the Hub's own import checks, and refuses damaged or changed ones. The Hub's TypeScript
export of the same Pip (fixtures/pip-hub-export.character.zip, written by the ERP's _shared/hubCharacterPackage.ts) reads
here with the same package id. Needs numpy and scipy (the build); no network (files are read from the build folder).
"""
import datetime as dt
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import character_build as cb  # noqa: E402
import character_package as cp  # noqa: E402

PIP_SHEET = os.path.join(HERE, "fixtures", "pip-parts-sheet.png")
HUB_EXPORT = os.path.join(HERE, "fixtures", "pip-hub-export.character.zip")
BASE = "https://pub.example/ytch/characters/0b5f3a7e-1111-4222-8333-944455556666-ab12cd34/"
NOW = dt.datetime(2026, 11, 27, 10, 0, tzinfo=dt.timezone.utc)


def _bin_hub_source():
    with open(os.path.join(os.path.dirname(os.path.dirname(HERE)), "bin", "hub"), encoding="utf-8") as fh:
        return fh.read()


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.folder = cb.from_sheet(PIP_SHEET, cls.tmp, "pip", "Pip", "upload", "0b5f3a7e-1111-4222-8333-944455556666", log=lambda *_: None)
        shutil.copyfile(os.path.join(cls.folder, "pip", "thumbs", "three-quarter.png"), os.path.join(cls.folder, "sheet.png"))
        with open(os.path.join(cls.folder, "parts.json"), encoding="utf-8") as fh:
            cls.parts = json.load(fh)
        cls.rec = {"id": "11111111-2222-4333-8444-555555555555", "name": "Pip", "role": "schoolboy", "library": cls.parts["library"],
                   "parts": {"character": "pip", "view": "three-quarter"}, "voice": {"voice_id": "abcdefgh1234"},
                   "repertory": True, "repertory_roles": ["schoolboy"], "repertory_tags": ["boy"], "repertory_description": "A curious boy.",
                   "rig": {"source": "upload", "files_base": BASE, "manifest_url": BASE + "parts.json", "preview_url": BASE + "sheet.png"}}
        cls.fetched = []
        cls.pkg = cp.export_package(cls.rec, "https://hub.example", rig_core="8edcb739e44e", fetch=cls.fetch, now=NOW)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def fetch(cls, url):
        cls.fetched.append(url)
        if not url.startswith(BASE):
            return None
        p = os.path.join(cls.folder, url[len(BASE):])
        if not os.path.isfile(p):
            return None
        with open(p, "rb") as fh:
            return fh.read()

    def rezip(self, change):
        files = cp.unzip_files(self.pkg[0])
        change(files)
        return cp.zip_files(list(files.items()))

    # ------------------------------------------------------------ export

    def test_a_built_character_exports_every_file_with_checksums_and_no_voice(self):
        z, m, name, files = self.pkg
        got = cp.unzip_files(z)
        for f in self.parts["files"] + ["parts.json", "build.json", "library.json", "pip/rig.json", "sheet.png", cp.MANIFEST, cp.CHECKSUMS]:
            self.assertIn(f, got)
        self.assertEqual((m["format"], m["format_version"]), ("caparison.character-package", 1))
        self.assertIsNone(m["character"]["voice"])
        self.assertNotIn("abcdefgh1234", got[cp.MANIFEST].decode())
        self.assertEqual(m["rig_core"]["exported_with"], "8edcb739e44e")
        self.assertEqual(m["rig_core"]["built_with"], json.loads(got["build.json"])["rig_core"])
        self.assertEqual(m["build"]["checks"], {}, "a build made here has no result.checks (the Hub's result adds them)")
        self.assertEqual(m["files"]["sheet"], "sheet.png")
        self.assertTrue(name.startswith("pip-") and name.endswith(".character.zip"))
        listed = cp.parse_checksums(got[cp.CHECKSUMS].decode())
        self.assertEqual(sorted(listed), sorted(f for f in got if f != cp.CHECKSUMS))
        self.assertTrue(all(listed[f] == cp.sha256(b) for f, b in got.items() if f != cp.CHECKSUMS))
        self.assertTrue(all(u.startswith(BASE) for u in self.fetched), "only the character's own public files")

    def test_round_trip_and_the_package_id(self):
        r = cp.read_package(self.pkg[0], rig_core="8edcb739e44e")
        self.assertTrue(r["ok"], r["problems"])
        self.assertEqual(r["character"], "pip")
        again = cp.export_package(self.rec, "https://hub.example", fetch=self.fetch, now=dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc))
        self.assertEqual(again[1]["package_id"], self.pkg[1]["package_id"])
        other = cp.export_package(dict(self.rec, id="99999999-2222-4333-8444-555555555555"), "https://hub.example", fetch=self.fetch, now=NOW)
        self.assertNotEqual(other[1]["package_id"], self.pkg[1]["package_id"])

    def test_the_same_id_as_the_hub(self):
        shas = {"parts.json": cp.sha256(b'{"kind": "rig"}'), "pip/pieces/head-front.png": cp.sha256(b"PNG-head"), "manifest.json": cp.sha256(b"ignored")}
        self.assertEqual(cp.package_id(shas, "https://hub.example", "c1"), "a3425619b5abc8b6d2c589ec735bdcf94f4eca31f3a8634ef4c2d8ff68a2910c")
        with open(HUB_EXPORT, "rb") as fh:
            r = cp.read_package(fh.read(), rig_core="8edcb739e44e")
        self.assertTrue(r["ok"], r["problems"])
        self.assertEqual(r["manifest"]["package_id"], "b8169718eb689022da627c05311089e2e13d55a67893c55eb4463e90de42a21a")

    def test_a_library_figure_or_a_missing_file_is_not_exported(self):
        with self.assertRaisesRegex(cp.PackageError, "character-library figure"):
            cp.export_package(dict(self.rec, rig=None), "https://hub.example", fetch=self.fetch)
        piece = self.parts["files"][0]
        with self.assertRaisesRegex(cp.PackageError, "could not be read"):
            cp.export_package(self.rec, "https://hub.example", fetch=lambda u: None if u.endswith(piece) else self.fetch(u))

    # ------------------------------------------------------------ refused

    def test_a_damaged_zip_is_refused(self):
        bad = bytearray(self.pkg[0])
        mid = len(bad) // 2
        for i in range(64):
            bad[mid + i] ^= 0x5A
        r = cp.read_package(bytes(bad))
        self.assertFalse(r["ok"])
        self.assertRegex(" ".join(r["problems"]), "damaged|not a zip")
        self.assertFalse(cp.read_package(b"hello, not a zip")["ok"])
        self.assertFalse(cp.read_package(self.pkg[0][:-40])["ok"])

    def test_a_checksum_mismatch_is_refused(self):
        piece = next(f for f in self.parts["files"] if f.endswith(".png"))

        def flip(files):
            b = bytearray(files[piece])
            b[-1] ^= 1
            files[piece] = bytes(b)
        r = cp.read_package(self.rezip(flip))
        self.assertFalse(r["ok"])
        self.assertIn("does not match the checksum list", r["problems"][0])
        self.assertIn(piece, r["problems"][0])
        r = cp.read_package(self.rezip(lambda f: f.__setitem__("extra.png", b"\x01")))
        self.assertIn("not in the checksum list", " ".join(r["problems"]))
        r = cp.read_package(self.rezip(lambda f: f.pop(piece)))
        self.assertIn("missing", " ".join(r["problems"]))

    def test_a_changed_source_or_a_newer_format_is_refused(self):
        def remake(files):
            shas = {f: cp.sha256(b) for f, b in files.items() if f != cp.CHECKSUMS}
            files[cp.CHECKSUMS] = cp.checksums_text(shas).encode()

        def other_source(files):
            m = json.loads(files[cp.MANIFEST])
            m["source_hub"]["character_id"] = "someone-else"
            files[cp.MANIFEST] = json.dumps(m).encode()
            remake(files)
        self.assertIn("package id does not match", " ".join(cp.read_package(self.rezip(other_source))["problems"]))

        def newer(files):
            m = json.loads(files[cp.MANIFEST])
            m["format_version"] = 2
            files[cp.MANIFEST] = json.dumps(m).encode()
        self.assertIn("made by a newer Hub", " ".join(cp.read_package(self.rezip(newer))["problems"]))

    def test_another_rig_core_is_a_warning(self):
        r = cp.read_package(self.pkg[0], rig_core="bbbbbbbbbbbb")
        self.assertTrue(r["ok"])
        self.assertTrue(any("this Hub draws with bbbbbbbbbbbb" in w for w in r["warnings"]))

    def test_a_collection_splits_into_packages(self):
        two = cp.export_package(dict(self.rec, id="99999999-2222-4333-8444-555555555555", name="Pip Two"), "https://hub.example", fetch=self.fetch, now=NOW)
        col = cp.export_collection([self.pkg, two], "https://hub.example", "All", now=NOW)
        parts = cp.split_collection(col)
        self.assertEqual([n for n, _ in parts], ["Pip", "Pip Two"])
        self.assertTrue(all(cp.read_package(z)["ok"] for _, z in parts))
        self.assertIsNone(cp.split_collection(self.pkg[0]))
        self.assertFalse(cp.read_package(col)["ok"])

    def test_zips_written_here_are_stored_and_safe(self):
        z = zipfile.ZipFile(io.BytesIO(self.pkg[0]))
        self.assertTrue(all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist()))
        with self.assertRaises(cp.PackageError):
            cp.zip_files([("../evil", b"")])
        for bad in ("../x", "/abs", "a/../b", "a\\b", "C:/x", "a//b", ""):
            self.assertFalse(cp.safe_path(bad), bad)

    # ------------------------------------------------------------ the command line

    def test_the_command_line_export_and_verify(self):
        out = tempfile.mkdtemp()
        try:
            recs = os.path.join(out, "chars.json")
            with open(recs, "w", encoding="utf-8") as fh:
                json.dump({"characters": [self.rec], "library_figures_left_out": 2, "channel": None}, fh)
            buf = io.StringIO()
            with mock.patch.object(cp, "fetch_url", side_effect=self.fetch), redirect_stdout(buf):
                code = cp.main(["export", recs, "--out", out, "--hub-url", "https://hub.example"])
            self.assertEqual(code, 0)
            rep = json.loads(buf.getvalue())
            self.assertEqual(rep["exported"], ["Pip"])
            self.assertEqual(rep["left_out"], ["2 character-library figure(s)"])
            path = os.path.join(out, rep["files"][0])
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(cp.main(["verify", path]), 0)
            self.assertTrue(json.loads(buf.getvalue())[0]["ok"])
            with open(path, "rb") as fh:
                data = bytearray(fh.read())
            data[len(data) // 2] ^= 0xFF
            with open(path, "wb") as fh:
                fh.write(bytes(data))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cp.main(["verify", path]), 1)
            with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()):
                with mock.patch.dict(os.environ, {"YTCH_HUB_URL": ""}):
                    cp.main(["export", recs, "--out", out])
        finally:
            shutil.rmtree(out, ignore_errors=True)

    def test_format_md_states_the_rules_this_tool_follows(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(HERE)), "docs", "character-package", "FORMAT.md"), encoding="utf-8") as fh:
            doc = fh.read()
        for words in (cp.FORMAT, cp.COLLECTION_FORMAT, "a3425619b5abc8b6d2c589ec735bdcf94f4eca31f3a8634ef4c2d8ff68a2910c", "caparison.rig/1",
                      "\"voice\": null", "at most 600 files", "15 MB", "40 MB"):
            self.assertIn(words, doc)
        self.assertEqual((cp.MAX_FILES, cp.MAX_FILE_BYTES, cp.MAX_PACKAGE_BYTES), (600, 15 * 1024 * 1024, 40 * 1024 * 1024))

    def test_bin_hub_has_the_read(self):
        src = _bin_hub_source()
        self.assertIn('"export_characters": "[channel_id] [repertory=true|false]', src)
        writes = src[src.index("WRITE_TOOLS = {"):src.index("}", src.index("WRITE_TOOLS = {"))]
        self.assertNotIn('"export_characters"', writes)


if __name__ == "__main__":
    unittest.main()
