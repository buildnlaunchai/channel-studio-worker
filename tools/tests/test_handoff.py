"""Tests for tools/handoff.py: Animation finishes only when every output of the
round is on the Hub (the source, shots, the SFX cue list and processed SFX,
the stems), checked; a missing one is uploaded again, and if it still is not
there the stage fails with a plain message. The Hub and R2 are faked.
"""
import io
import json
import os
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import handoff  # noqa: E402

EPISODE = {"card": {"id": "ep-sam", "title": "Sam Sold Holiday T-Shirts Online", "review_round": 2},
           "review": {"newest_round": 2, "comments": []}}


class FakeHub:
    """upload_url, add_note, get_episode, finish_stage; an R2 that can lose a file or answer the wrong size."""

    def __init__(self, lose=(), lose_times=1, drop_note=0):
        self.calls, self.stored, self.notes, self.n = [], {}, [], 0
        self.lose, self.lose_times, self.drop_note = set(lose), lose_times, drop_note

    def hub(self, tool, args):
        self.calls.append((tool, dict(args)))
        if tool == "upload_url":
            self.n += 1
            key = f"ytch/episodes/ep-sam/{self.n}-{args['file_name']}"
            return {"signedUrl": f"https://signed/{key}", "publicUrl": f"https://pub.r2.dev/{key}", "key": key,
                    "contentType": "application/gzip"}
        if tool == "add_note":
            if self.drop_note > 0:
                self.drop_note -= 1
            else:
                self.notes.append({"body": args["body"]})
            return {"id": "note"}
        if tool == "get_episode":
            return {"card": EPISODE["card"], "notes": list(self.notes)}
        return {}

    def put(self, url, data, content_type):
        name = url.rsplit("-", 1)[-1]
        part = next((p for p in self.lose if p in url), None)
        if part and self.lose_times > 0:
            self.lose_times -= 1
            self.stored[url.replace("https://signed/", "https://pub.r2.dev/")] = b""   # an empty object: the PUT broke
            return 200
        self.stored[url.replace("https://signed/", "https://pub.r2.dev/")] = data
        return 200

    def head(self, url):
        return len(self.stored[url]) if url in self.stored else None

    def finishes(self):
        return [a for t, a in self.calls if t == "finish_stage"]


def write(path, data):
    with open(path, "wb" if isinstance(data, bytes) else "w") as f:
        f.write(data)


class Work:
    def __init__(self, d, cues=True, processed=True, stems=True, fill=True):
        self.d = d
        self.src = os.path.join(d, "ep")
        os.makedirs(os.path.join(self.src, "src"))
        os.makedirs(os.path.join(self.src, "node_modules", "x"))
        write(os.path.join(self.src, "src", "Video.tsx"), "export const V = 1;")
        write(os.path.join(self.src, "node_modules", "x", "big.js"), "x" * 1000)
        for c in ("C1", "C2"):
            with open(os.path.join(self.src, f"shots-{c}.json"), "w") as f:
                json.dump({"schema": "ytch.shots/1", "chapter_id": c, "shots": []}, f)
        self.sfx_dir = os.path.join(d, "sfx")
        os.makedirs(os.path.join(self.sfx_dir, "processed"))
        snd = os.path.join(self.sfx_dir, "processed", "s2-10-00-reused.wav")
        if processed:
            write(snd, b"RIFF" + b"\0" * 100)
        self.cues = os.path.join(d, "sfx_cues.json")
        if cues:
            with open(self.cues, "w") as f:
                json.dump([{"file": snd, "at_s": 10.0, "cue": "the receipt flies off"}], f)
            if fill:
                with open(os.path.join(self.sfx_dir, "fill.json"), "w") as f:
                    json.dump({"needs": []}, f)
        self.stems = os.path.join(d, "stems")
        if stems:
            os.makedirs(self.stems)
            write(os.path.join(self.stems, "sfx.wav"), b"RIFF" + b"\0" * 10)

    def finish(self, fake, **kw):
        kw.setdefault("craft", False)   # the craft gate has its own tests (CraftGate)
        return handoff.finish(EPISODE, "run-1", "Animation round 2: S3 and S7 redone.", self.src,
                              [os.path.join(self.src, "shots-*.json")], self.cues, self.sfx_dir, self.stems,
                              hub_fn=fake.hub, put_fn=fake.put, head_fn=fake.head, **kw)


class Handoff(unittest.TestCase):
    def test_every_output_is_uploaded_noted_and_checked_before_finish(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeHub()
            res = Work(d).finish(fake)
        self.assertTrue(res["ok"], res)
        tools = [t for t, _ in fake.calls]
        self.assertEqual(tools[-1], "finish_stage")                          # finish is the very last call
        self.assertLess(tools.index("get_episode"), tools.index("finish_stage"))   # checked before it
        self.assertEqual(fake.finishes(), [fake.finishes()[0]])              # exactly one finish_stage
        self.assertTrue(fake.finishes()[0]["ok"])
        self.assertNotIn("suggestion", fake.finishes()[0])                   # a suggestion is only for a failure
        parts = [a["part"] for a in res["artifacts"]]
        self.assertEqual(parts, ["source", "shots", "sfx", "stems", "manifest"])
        uploads = [a for t, a in fake.calls if t == "upload_url"]
        self.assertTrue(all(a["episode_id"] == "ep-sam" for a in uploads))  # filed under this card
        self.assertEqual(uploads[0]["kind"], "animation_source")
        self.assertEqual(uploads[0]["file_name"], "sam-sold-holiday-t-shirts-online-animation-r2.tar.gz")
        note = fake.notes[-1]["body"]
        self.assertTrue(note.startswith("Animation source: https://pub.r2.dev/"))   # what Render reads
        self.assertIn("(round 2)", note)
        for label in ("shots:", "SFX:", "stems:", "manifest:"):
            self.assertIn(label, note)
        src = fake.stored[res["artifacts"][0]["url"]]
        names = tarfile.open(fileobj=io.BytesIO(src)).getnames()
        self.assertIn("ep/src/Video.tsx", names)
        self.assertIn("ep/shots-C1.json", names)
        self.assertIn("sfx_cues.json", names)
        self.assertIn("sfx/processed/s2-10-00-reused.wav", names)            # the processed SFX travel with it
        self.assertIn("sfx/fill.json", names)
        self.assertFalse(any("node_modules" in n for n in names))
        manifest = json.loads(fake.stored[res["artifacts"][-1]["url"]])
        self.assertEqual(manifest["round"], 2)
        self.assertEqual({a["part"] for a in manifest["artifacts"]}, {"source", "shots", "sfx", "stems"})

    def test_a_file_that_did_not_arrive_is_uploaded_again(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeHub(lose={"-sfx-r2"}, lose_times=1)
            res = Work(d).finish(fake)
        self.assertTrue(res["ok"], res)
        names = [a["file_name"] for t, a in fake.calls if t == "upload_url"]
        self.assertEqual(names.count("sam-sold-holiday-t-shirts-online-sfx-r2.tar.gz"), 2)
        sfx_url = next(a["url"] for a in res["artifacts"] if a["part"] == "sfx")
        self.assertIn(sfx_url, fake.notes[-1]["body"])                       # the note points at the good copy

    def test_still_missing_fails_the_stage_instead_of_finishing(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeHub(lose={"-animation-r2"}, lose_times=5)
            res = Work(d).finish(fake)
        self.assertFalse(res["ok"])
        self.assertEqual(len(fake.finishes()), 1)
        f = fake.finishes()[0]
        self.assertFalse(f["ok"])
        self.assertTrue(f["note"].startswith("Animation outputs did not reach the Hub: "
                                             "sam-sold-holiday-t-shirts-online-animation-r2.tar.gz"), f["note"])
        self.assertIn("Retry", f["note"])
        # Contract 19: the failure carries a suggestion the Hub's dialog sends as it is.
        s = f["suggestion"]
        self.assertEqual(sorted(s), ["action", "note"])
        self.assertEqual(s["action"], "retry")
        self.assertTrue(s["note"].startswith("Retry Animation: upload "), s["note"])
        self.assertIn("sam-sold-holiday-t-shirts-online-animation-r2.tar.gz", s["note"])   # names exactly what to redo
        self.assertLessEqual(len(s["note"]), 4000)
        self.assertEqual(res["suggestion"], s)

    def test_a_note_that_is_not_on_the_card_is_added_again(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeHub(drop_note=1)
            res = Work(d).finish(fake)
        self.assertTrue(res["ok"])
        self.assertEqual([t for t, _ in fake.calls].count("add_note"), 2)

    def test_an_output_missing_here_is_made_first_and_the_stage_is_not_failed(self):
        # 4 Dec 2026: a missing fill.json failed the stage; the run made it and handed off a minute later, but the
        # card stayed "Build failed". Now nothing is sent: the run makes it and runs finish again (exit 3).
        for kw, word in (({"cues": False}, "SFX cue list"), ({"processed": False}, "processed SFX"),
                         ({"fill": False}, "SFX report (fill.json)")):
            with tempfile.TemporaryDirectory() as d:
                fake = FakeHub()
                res = Work(d, **kw).finish(fake)
            self.assertFalse(res["ok"])
            self.assertTrue(res["fix_first"])
            self.assertEqual(fake.calls, [])                                  # nothing uploaded, the stage not failed
            self.assertIn(word, res["message"])
            self.assertIn("run handoff.py finish again", res["do"])
            self.assertIn("finish_stage ok=false", res["do"])                # only a run that cannot make it fails it

    def test_finish_again_after_making_it_hands_off(self):
        with tempfile.TemporaryDirectory() as d:
            w = Work(d, fill=False)
            fake = FakeHub()
            self.assertTrue(w.finish(fake)["fix_first"])
            write(os.path.join(w.sfx_dir, "fill.json"), json.dumps({"needs": []}))
            res = w.finish(fake)
        self.assertTrue(res["ok"])
        self.assertEqual([f["ok"] for f in fake.finishes()], [True])          # one finish_stage, and it is ok

    def test_the_exit_code_of_fix_first_is_3(self):
        with tempfile.TemporaryDirectory() as d:
            w = Work(d, fill=False)
            ep = os.path.join(d, "episode.json")
            write(ep, json.dumps(EPISODE))
            with mock.patch.object(handoff, "hub", FakeHub().hub), mock.patch("sys.stdout", new_callable=io.StringIO):
                code = handoff.main(["finish", "--episode", ep, "--run", "run-1", "--note", "x", "--source", w.src,
                                     "--shots", os.path.join(w.src, "shots-*.json"), "--sfx-cues", w.cues,
                                     "--sfx-dir", w.sfx_dir])
        self.assertEqual(code, 3)

    def test_no_shots_on_a_plan_card_is_made_first(self):
        with tempfile.TemporaryDirectory() as d:
            w = Work(d)
            for c in ("C1", "C2"):
                os.remove(os.path.join(w.src, f"shots-{c}.json"))
            fake = FakeHub()
            res = w.finish(fake)
        self.assertTrue(res["fix_first"])
        self.assertIn("shots files", res["message"])
        self.assertEqual(fake.finishes(), [])

    def test_an_sfx_only_round_says_so_in_the_note(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeHub()
            Work(d, stems=False).finish(fake, sfx_only=True)
        self.assertIn("(round 2; SFX only: the picture is unchanged)", fake.notes[-1]["body"])
        self.assertNotIn("stems:", fake.notes[-1]["body"])


class BinHubContract19(unittest.TestCase):
    """bin/hub: contract 19 claims, and finish_stage takes a suggestion as JSON."""

    def test_contract_19(self):
        import importlib.machinery
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "bin", "hub")
        spec = importlib.util.spec_from_loader("bin_hub", importlib.machinery.SourceFileLoader("bin_hub", path))
        hub = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hub)
        self.assertEqual(hub.TOOLS["claim_episode"], "run_id contract=21")
        self.assertIn("suggestion=", hub.TOOLS["finish_stage"])
        self.assertIn("finish_stage", hub.WRITE_TOOLS)
        raw = '{"action": "send_back", "to_stage": "animation", "note": "Fix in Animation: S14 (1:12-1:19) re-block the shot."}'
        self.assertEqual(hub.parse_value(raw),
                         {"action": "send_back", "to_stage": "animation", "note": "Fix in Animation: S14 (1:12-1:19) re-block the shot."})


if __name__ == "__main__":
    unittest.main()


class Resume(unittest.TestCase):
    def ep(self, notes, began="2026-12-02T02:18:50+00:00", rnd=0, **card):
        return {"card": {"id": "e1", "stage_changed_at": began, "review_round": rnd, **card}, "notes": notes}

    def test_after_a_retry_the_upload_of_the_failed_run_is_found(self):
        # 4 Dec 2026: the build failed at 01:02, the run uploaded at 01:03; the Retry's claim moved stage_changed_at to
        # 07:00. stage_entered_at (Hub 054) is when the card came to the stage: 00:39.
        n = {"body": "Animation source: https://x/a.tar.gz (round 0) · shots: https://x/s.tar.gz",
             "created_at": "2026-12-04T01:03:57+00:00"}
        calls = []
        ep = self.ep([n], began="2026-12-04T07:00:00+00:00", stage_entered_at="2026-12-04T00:39:28+00:00")
        r = handoff.resume(ep, "run2", "Build done.", hub_fn=lambda t, a: calls.append((t, a)), head_fn=lambda u: 100)
        self.assertTrue(r["ok"])
        self.assertEqual([t for t, _ in calls], ["finish_stage"])
        # without stage_entered_at (before 054) it is built again, as before
        ep = self.ep([n], began="2026-12-04T07:00:00+00:00")
        self.assertFalse(handoff.resume(ep, "r", "x", hub_fn=lambda t, a: None, head_fn=lambda u: 100)["resumable"])

    def test_a_source_from_before_the_card_came_to_the_stage_is_built_again(self):
        n = {"body": "Animation source: https://x/a.tar.gz (round 0)", "created_at": "2026-12-04T01:03:57+00:00"}
        ep = self.ep([n], began="2026-12-04T07:00:00+00:00", stage_entered_at="2026-12-04T05:00:00+00:00")
        self.assertFalse(handoff.resume(ep, "r", "x", hub_fn=lambda t, a: None, head_fn=lambda u: 100)["resumable"])

    def test_a_reference_build_saves_its_recipe_again_before_finishing(self):
        n = {"body": "Animation source: https://x/a.tar.gz (round 0)", "created_at": "2026-12-04T01:03:57+00:00"}
        recipe = {"shots": [{"id": "S1a"}]}
        calls = []
        ep = self.ep([n], began="2026-12-04T07:00:00+00:00", stage_entered_at="2026-12-04T00:39:28+00:00",
                     mode="reference", stage="build", sample_state=None, recipe=recipe)
        r = handoff.resume(ep, "run2", "Build done.", hub_fn=lambda t, a: calls.append((t, a)), head_fn=lambda u: 100)
        self.assertTrue(r["ok"])
        self.assertEqual([t for t, _ in calls], ["save_recipe", "finish_stage"])
        self.assertEqual(calls[0][1], {"episode_id": "e1", "recipe": recipe})
        # no recipe on the card: build it as usual, nothing sent
        calls.clear()
        ep["card"]["recipe"] = None
        r = handoff.resume(ep, "run2", "x", hub_fn=lambda t, a: calls.append((t, a)), head_fn=lambda u: 100)
        self.assertFalse(r["resumable"])
        self.assertEqual(calls, [])

    def test_finishes_with_the_uploaded_source(self):
        n = {"body": "Animation source: https://x/a.tar.gz (round 0) · shots: https://x/s.tar.gz",
             "created_at": "2026-12-02T02:20:38+00:00"}
        calls = []
        r = handoff.resume(self.ep([n]), "run1", "Build done.", hub_fn=lambda t, a: calls.append((t, a)),
                           head_fn=lambda u: 100)
        self.assertTrue(r["ok"])
        self.assertEqual(calls[0][0], "finish_stage")
        self.assertTrue(calls[0][1]["ok"])

    def test_an_older_source_is_built_again(self):
        n = {"body": "Animation source: https://x/a.tar.gz (round 0)", "created_at": "2026-12-01T00:00:00+00:00"}
        r = handoff.resume(self.ep([n]), "run1", "x", hub_fn=lambda t, a: None, head_fn=lambda u: 100)
        self.assertFalse(r["resumable"])

    def test_other_round_or_missing_file_is_built_again(self):
        n = {"body": "Animation source: https://x/a.tar.gz (round 1)", "created_at": "2026-12-02T03:00:00+00:00"}
        self.assertFalse(handoff.resume(self.ep([n]), "r", "x", hub_fn=lambda t, a: None,
                                        head_fn=lambda u: 100)["resumable"])
        n = {"body": "Animation source: https://x/a.tar.gz (round 0)", "created_at": "2026-12-02T03:00:00+00:00"}
        self.assertFalse(handoff.resume(self.ep([n]), "r", "x", hub_fn=lambda t, a: None,
                                        head_fn=lambda u: None)["resumable"])


class CraftGate(unittest.TestCase):
    """4 Dec 2026: brief, set design and the shot check (stills) before every hand-off that draws pictures."""

    def test_nothing_built_is_fix_first_and_sends_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeHub()
            res = Work(d).finish(fake, craft=True)
            self.assertTrue(res["fix_first"])
            self.assertIn("brief.json is missing", res["message"])
            self.assertIn("sets.json is missing", res["message"])
            self.assertEqual(fake.finishes(), [])

    def test_a_passed_gate_logs_its_steps_and_packs_the_build(self):
        with tempfile.TemporaryDirectory() as d:
            w = Work(d)
            build = os.path.join(d, "build")
            os.makedirs(os.path.join(build, "stills"))
            for n in ("brief.json", "sets.json", "shots.json", "scan.json"):
                with open(os.path.join(build, n), "w") as f:
                    json.dump({"scenes": [], "sets": [], "shots": [], "ok": True, "empty": []}, f)
            write(os.path.join(build, "stills", "s1.png"), b"x")
            ok = {"ok": True, "problems": []}
            fake = FakeHub()
            with mock.patch("art_brief.check", return_value=ok), mock.patch("set_design.check", return_value=ok), \
                    mock.patch("shot_check.check", return_value=ok):
                res = w.finish(fake, craft=True)
            self.assertTrue(res["ok"], res)
            steps = [a["step"] for t, a in fake.calls if t == "log_step"]
            self.assertEqual(steps, ["set_design", "shot_check", "stills_review", "empty_frames", "text_check"])
            self.assertIn("sets.json", " ".join(os.path.basename(f) for f in res and handoff.build_files(build)))

    def test_an_empty_still_stops_the_hand_off(self):
        with tempfile.TemporaryDirectory() as d:
            w = Work(d)
            build = os.path.join(d, "build")
            os.makedirs(os.path.join(build, "stills"))
            write(os.path.join(build, "stills", "s1.png"), b"x")
            for n in ("brief.json", "sets.json", "shots.json"):
                with open(os.path.join(build, n), "w") as f:
                    json.dump({}, f)
            ok = {"ok": True, "problems": []}
            bad = {"ok": False, "problems": ["S3a: the frame is empty (only its background, or a line of text on it): put the shot's subject on screen"]}
            fake = FakeHub()
            with mock.patch("art_brief.check", return_value=ok), mock.patch("set_design.check", return_value=ok), \
                    mock.patch("shot_check.check", return_value=bad):
                res = w.finish(fake, craft=True)
            self.assertTrue(res["fix_first"])
            self.assertIn("the frame is empty", res["message"])
            self.assertEqual(fake.finishes(), [])

    def test_an_empty_stretch_in_the_scan_stops_the_hand_off(self):
        """6 Dec 2026: the Bezos video's empty stretches sat between its one-still-per-shot storyboard."""
        with tempfile.TemporaryDirectory() as d:
            w = Work(d)
            build = os.path.join(d, "build")
            os.makedirs(os.path.join(build, "stills"))
            write(os.path.join(build, "stills", "s1.png"), b"x")
            for n in ("brief.json", "sets.json", "shots.json"):
                with open(os.path.join(build, n), "w") as f:
                    json.dump({}, f)
            with open(os.path.join(build, "scan.json"), "w") as f:
                json.dump({"ok": False, "empty": [{"start_s": 145.0, "end_s": 147.5, "shots": ["S9b"]}]}, f)
            ok = {"ok": True, "problems": []}
            fake = FakeHub()
            with mock.patch("art_brief.check", return_value=ok), mock.patch("set_design.check", return_value=ok), \
                    mock.patch("shot_check.check", return_value=ok):
                res = w.finish(fake, craft=True)
            self.assertTrue(res["fix_first"])
            self.assertIn("scan: the frame is empty 145.0-147.5 s (shots S9b)", res["message"])
            self.assertEqual(fake.finishes(), [])

    def test_sfx_only_and_legacy_skip_it(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeHub()
            res = Work(d).finish(fake, craft=True, sfx_only=True)
            self.assertTrue(res["ok"], res)


if __name__ == "__main__":
    unittest.main()
