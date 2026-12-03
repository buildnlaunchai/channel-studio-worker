"""052 (3 Dec 2026): the Character style sheet's rules, the start step and the save step."""
import json
import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import character_style as cs  # noqa: E402

GOOD = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 1000">'
        + "".join(f'<g id="{g}"><circle cx="1" cy="1" r="1"/></g>' for g in cs.GROUPS) + "</svg>")


class Sheet(unittest.TestCase):
    def test_a_good_sheet_passes(self):
        self.assertEqual(cs.check_svg(GOOD), [])

    def test_missing_groups_and_unsafe_parts_are_named(self):
        bad = GOOD.replace('id="faces"', 'id="x"').replace("</svg>", '<image href="https://x/y.png"/><script>1</script></svg>')
        p = " ".join(cs.check_svg(bad))
        self.assertIn('id="faces"', p)
        self.assertIn("<script", p)
        self.assertIn("<image", p)


class Flow(unittest.TestCase):
    def test_start_downloads_the_pictures_and_writes_the_brief(self):
        def hub(tool, args):
            return {"stop": False, "claim_id": "c1", "channel": {"id": "ch"}, "style": {"version": 2, "takes": {"clothes": False},
                    "change_note": "bigger eyes", "refs": [{"url": "https://x/a.png", "name": "a.png"}]},
                    "based_on": {"version": 1, "spec": {"summary": "s"}, "sheet_url": "https://x/s.png"}}
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(cs.start("s1", d, hub_fn=hub, fetch=lambda u: b"png"), 0)
            b = json.load(open(os.path.join(d, "brief.json")))
            self.assertEqual((b["claim_id"], b["change_note"], b["based_on"]["version"], len(b["pictures"])), ("c1", "bigger eyes", 1, 1))

    def test_start_stops_when_there_is_nothing_to_do(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(cs.start("s1", d, hub_fn=lambda t, a: {"stop": True, "message": "accepted"}), 3)

    def test_save_uploads_and_sends_the_svg_in_the_spec(self):
        calls = []
        def hub(tool, args):
            calls.append((tool, args))
            return {"signedUrl": "https://put", "publicUrl": "https://pub/s.png", "contentType": "image/png"} if tool == "upload_url" else {"ok": True}
        with tempfile.TemporaryDirectory() as d:
            for n, t in (("spec.json", json.dumps({"summary": "round heads"})), ("sheet.svg", GOOD), ("sheet.png", "x")):
                open(os.path.join(d, n), "w").write(t)
            rc = cs.save("s1", "c1", "ch", os.path.join(d, "spec.json"), os.path.join(d, "sheet.svg"), os.path.join(d, "sheet.png"),
                         hub_fn=hub, put=lambda *a, **k: types.SimpleNamespace(returncode=0))
            self.assertEqual(rc, 0)
            saved = [a for t, a in calls if t == "character_style_save"][0]
            self.assertIn("person-1", saved["spec"]["svg"])
            self.assertEqual(saved["sheet_url"], "https://pub/s.png")


if __name__ == "__main__":
    unittest.main()
