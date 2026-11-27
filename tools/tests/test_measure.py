"""Tests for tools/measure.py script, plan, edits, plan-vs-shots and scorecard
modes and the text-on-word matcher (standard library only).

    python3 -m unittest discover -s tools/tests -v

The fixture in fixtures/lamplighter/ is rebuilt from the first planned Lost
Jobs video, "Paid to Light the City" (the Hub's copy was not used):
script_draft.md has the slipped promise (~34 s) and the unsupported "some early
American cities"; script.md is the same script after a Plan check's
allowed edits; plan.json is a checked plan for script.md.
"""
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import measure  # noqa: E402

FIX = os.path.join(HERE, "fixtures", "lamplighter")
DRAFT = os.path.join(FIX, "script_draft.md")
SCRIPT = os.path.join(FIX, "script.md")
PLAN = os.path.join(FIX, "plan.json")
DNA = os.path.join(FIX, "dna.json")
SHOTS = [os.path.join(FIX, "shots_c1.json"), os.path.join(FIX, "shots_c2.json")]


def run(*argv):
    """-> (exit code, report JSON)."""
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "r.json")
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = measure.main(list(argv) + ["--json", out])
        with open(out) as f:
            return code, json.load(f)


def load(path):
    with open(path) as f:
        return json.load(f)


def read(path):
    with open(path) as f:
        return f.read()


def save(path, content):
    with open(path, "w") as f:
        f.write(content)


def gate(rep, name):
    return next(g for g in rep["gates"] if g["name"] == name)


def write_plan(d, plan):
    p = os.path.join(d, "plan.json")
    with open(p, "w") as f:
        json.dump(plan, f)
    return p


class SpokenWords(unittest.TestCase):
    def test_numbers_count_as_read(self):
        self.assertEqual(measure.number_words("$1,480"), 6)     # dollars + one thousand four hundred eighty
        self.assertEqual(measure.number_words("1790s"), 2)      # seventeen nineties
        self.assertEqual(measure.number_words("3.5%"), 4)       # three point five percent
        self.assertEqual(measure.number_words("2005"), 3)       # two thousand five
        self.assertEqual(measure.number_words("$300"), 3)       # three hundred dollars
        self.assertEqual(measure.int_words(21), 2)
        self.assertEqual(measure.int_words(1_000_000), 2)

    def test_tags_are_not_spoken(self):
        lines, _ = measure.parse_script("L001 NARRATOR: Hello there. [show: a very long label] [promise]\n")
        self.assertEqual(lines[0]["text"], "Hello there.")
        self.assertEqual(lines[0]["speaker"], "NARRATOR")
        self.assertTrue(lines[0]["tags"]["promise"])
        self.assertEqual(lines[0]["tags"]["show"], ["a very long label"])

    def test_tag_on_the_next_line_belongs_to_the_line_above(self):
        lines, _ = measure.parse_script("- **L001** Why now?\n  [beat: question] [show: now]\nL002 Because.\n")
        self.assertEqual(lines[0]["tags"]["beats"], ["question"])
        self.assertEqual(lines[1]["text"], "Because.")


class ScriptMode(unittest.TestCase):
    def test_draft_promise_slipped_to_about_34s(self):
        code, rep = run("script", DRAFT, "--dna", DNA)
        self.assertEqual(code, 1)
        g = gate(rep, "promise")
        self.assertFalse(g["ok"])
        t = float(rep["measures"]["promise"].split()[0])
        self.assertTrue(33.0 <= t <= 35.0, t)
        self.assertTrue(gate(rep, "question")["ok"])

    def test_fixed_script_passes_every_gate(self):
        code, rep = run("script", SCRIPT, "--dna", DNA)
        self.assertEqual(code, 0, rep["gates"])
        self.assertTrue(all(g["ok"] for g in rep["gates"]))

    def test_dna_sets_the_numbers(self):
        _, rep = run("script", SCRIPT, "--dna", DNA)
        applied = " ".join(rep["measures"]["dna_rules_applied"])
        self.assertIn("wpm = 145", applied)
        self.assertIn("question_by = 5", applied)
        self.assertIn("120", applied)                         # "2-4 minutes"

    def test_a_flag_overrides_the_default(self):
        code, rep = run("script", DRAFT, "--promise-by", "40")
        self.assertTrue(gate(rep, "promise")["ok"])

    def test_target_length_alone_is_plus_minus_20_percent(self):
        rules, applied, _ = measure.dna_rules({"format": "", "notes": "", "target_length_min": 10})
        self.assertEqual(rules["length"], (480.0, 720.0))

    def test_cold_open_limit_only_from_the_dna(self):
        _, rep = run("script", SCRIPT)
        self.assertTrue(gate(rep, "cold_open")["ok"])
        self.assertIn("report only", gate(rep, "cold_open")["detail"])
        code, rep = run("script", SCRIPT, "--cold-open-max", "20")
        self.assertFalse(gate(rep, "cold_open")["ok"])

    def test_beat_gap(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.md")
            text = read(SCRIPT).replace("[beat: pattern_break]", "").replace("[beat: escalation]", "").replace("[beat: reveal]", "")
            save(p, text)
            code, rep = run("script", p)
        self.assertFalse(gate(rep, "beat_gap")["ok"])

    def test_short(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.md")
            save(p, "L001 Why did the lights go out? [beat: question]\nL002 One switch. [beat: reveal]\n")
            code, rep = run("script", p, "--short")
        self.assertEqual(code, 0)
        self.assertIn("Short", gate(rep, "promise")["detail"])
        code, rep = run("script", SCRIPT, "--short")
        self.assertFalse(gate(rep, "length")["ok"])


class PlanMode(unittest.TestCase):
    def test_checked_plan_passes_with_the_fixed_script(self):
        code, rep = run("plan", PLAN, "--script", SCRIPT, "--dna", DNA)
        self.assertEqual(code, 0, rep["gates"])
        self.assertEqual(rep["checks"], [])

    def test_draft_script_fails_and_shows_the_cut_line(self):
        code, rep = run("plan", PLAN, "--script", DRAFT, "--dna", DNA)
        self.assertEqual(code, 1)
        self.assertFalse(gate(rep, "script promise")["ok"])
        self.assertTrue(any("L005" in c for c in rep["checks"]))

    def test_flat_energy_fails(self):
        plan = load(PLAN)
        for s in plan["scenes"]:
            s["energy"] = 3
        with tempfile.TemporaryDirectory() as d:
            code, rep = run("plan", write_plan(d, plan))
        self.assertFalse(gate(rep, "energy")["ok"])

    def test_long_or_short_lived_label_fails(self):
        plan = load(PLAN)
        s = plan["scenes"][5]
        s["on_screen_text"] = [{"text": "Flame on one end and a hook on the other", "at_s": s["start_s"]}]
        with tempfile.TemporaryDirectory() as d:
            _, rep = run("plan", write_plan(d, plan))
        self.assertFalse(gate(rep, "labels")["ok"])
        plan = load(PLAN)
        s = plan["scenes"][0]
        s["on_screen_text"] = [{"text": "Paid to climb all night?", "at_s": s["end_s"] - 0.5}]
        with tempfile.TemporaryDirectory() as d:
            _, rep = run("plan", write_plan(d, plan))
        self.assertFalse(gate(rep, "labels")["ok"])

    def test_missing_show_mark_and_wrong_order_are_checks(self):
        plan = load(PLAN)
        plan["scenes"][5]["props"] = ["lamp post"]
        plan["scenes"][5]["on_screen_text"] = []
        a, b = plan["scenes"][7]["script_line_ids"], plan["scenes"][8]["script_line_ids"]
        plan["scenes"][7]["script_line_ids"], plan["scenes"][8]["script_line_ids"] = b, a
        with tempfile.TemporaryDirectory() as d:
            code, rep = run("plan", write_plan(d, plan), "--script", SCRIPT)
        self.assertEqual(code, 0)          # checks never fail the run
        joined = "\n".join(rep["checks"])
        self.assertIn("pole with wick and hook", joined)
        self.assertIn("line order", joined)

    def test_energy_low_at_a_payoff_is_a_story_check(self):
        plan = load(PLAN)
        plan["scenes"][13]["energy"] = 1
        with tempfile.TemporaryDirectory() as d:
            code, rep = run("plan", write_plan(d, plan))
        self.assertTrue(any("payoff" in c for c in rep["checks"]))

    def test_plan_wrapper_is_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "save.json")
            save(p, json.dumps({"episode_id": "x", "kind": "final", "plan": load(PLAN)}))
            code, _ = run("plan", p)
        self.assertEqual(code, 0)


class EditsMode(unittest.TestCase):
    def test_plan_check_edits_fit_the_limits(self):
        code, rep = run("edits", DRAFT, SCRIPT)
        self.assertEqual(code, 0, rep["gates"])
        edits = rep["measures"]["edits"]
        self.assertEqual(len(edits), 5)
        self.assertTrue(any(e.startswith('L006: "In some early American cities') for e in edits))
        self.assertTrue(any("(cut)" in e for e in edits))

    def test_too_many_changes_fail(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.md")
            text = read(DRAFT)
            for i in range(8, 20):
                text = text.replace(f"L{i:03d} NARRATOR:", f"L{i:03d} NARRATOR: Completely different words here.", 1)
            save(p, text)
            code, rep = run("edits", DRAFT, p)
        self.assertFalse(gate(rep, "edit_size")["ok"])

    def test_reorder_fails_and_new_numbers_are_flagged(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.md")
            text = read(DRAFT)
            l9 = next(l for l in text.splitlines() if l.startswith("L009"))
            l10 = next(l for l in text.splitlines() if l.startswith("L010"))
            text = text.replace(l9, "@@").replace(l10, l9).replace("@@", l10)
            text = text.replace("The pay was modest", "The pay was $14 a week, modest")
            save(p, text)
            code, rep = run("edits", DRAFT, p)
        self.assertFalse(gate(rep, "order")["ok"])
        self.assertTrue(any("$14" in c for c in rep["checks"]))


class PlanVsShots(unittest.TestCase):
    """shots_c1.json / shots_c2.json follow plan.json; each test breaks one thing."""

    def broken(self, change, files=None):
        files = files or SHOTS
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for i, f in enumerate(files):
                data = load(f)
                change(data)
                p = os.path.join(d, f"shots{i}.json")
                save(p, json.dumps(data))
                paths.append(p)
            return run("plan-vs-shots", PLAN, *paths)

    @staticmethod
    def shot(data, scene_id, k=0):
        return [sh for sh in data["shots"] if sh["scene_id"] == scene_id][k] if any(
            sh["scene_id"] == scene_id for sh in data["shots"]) else None

    def each(self, scene_id, fn):
        def change(data):
            sh = self.shot(data, scene_id)
            if sh:
                fn(sh, data)
        return change

    def test_shots_that_follow_the_plan_pass(self):
        code, rep = run("plan-vs-shots", PLAN, *SHOTS)
        self.assertEqual(code, 0, rep["gates"])

    def test_one_chapter_is_checked_alone(self):
        code, rep = run("plan-vs-shots", PLAN, SHOTS[0])
        self.assertEqual(code, 0)
        self.assertIn("8 scenes", gate(rep, "scenes")["detail"])

    def test_missing_scene(self):
        code, rep = self.broken(lambda d: d.update(shots=[sh for sh in d["shots"] if sh["scene_id"] != "S3"]))
        self.assertFalse(gate(rep, "scenes")["ok"])
        self.assertIn("S3", gate(rep, "scenes")["detail"])

    def test_wrong_transition_and_unplanned_hard_cut(self):
        code, rep = self.broken(self.each("S5", lambda sh, d: sh["transition_in"].update(type="hard_cut", frames=0)))
        self.assertFalse(gate(rep, "transitions")["ok"])
        self.assertIn("S5: plan match_cut, shots hard_cut", gate(rep, "transitions")["detail"])

    def test_wrong_camera_move(self):
        def change(sh, d):
            for x in d["shots"]:
                if x["scene_id"] == "S6":
                    x["camera"]["move"] = "pan left"
        code, rep = self.broken(self.each("S6", change))
        self.assertFalse(gate(rep, "camera")["ok"])

    # ---- Quality unlock: Animation may improve the plan's visuals, with a reason; the story stays

    def test_marked_camera_improvement_passes_and_is_reported(self):
        def change(sh, d):
            for x in d["shots"]:
                if x["scene_id"] == "S6":
                    x["camera"]["move"] = "pan left"
            sh["improved"] = {"camera": "a slow pan follows her walk to the files"}
        code, rep = self.broken(self.each("S6", change))
        self.assertTrue(gate(rep, "camera")["ok"], gate(rep, "camera"))
        self.assertTrue(gate(rep, "improvements")["ok"])
        self.assertTrue(any("S6: camera" in x and "follows her walk" in x for x in rep["measures"]["improved"]))
        self.assertNotIn("S6", " ".join(rep["measures"]["scenes_off_plan"]))

    def test_marked_transition_improvement_passes(self):
        def change(sh, d):
            sh["transition_in"].update(type="fade", frames=12, easing="ease-in-out")
            sh["improved"] = {"transition": "a soft fade carries the quiet beat"}
        code, rep = self.broken(self.each("S5", change))
        self.assertTrue(gate(rep, "transitions")["ok"], gate(rep, "transitions"))
        self.assertTrue(any("S5: transition match_cut -> fade" in x for x in rep["measures"]["improved"]))

    def test_story_never_changes_by_an_improvement_mark(self):
        def change(sh, d):
            sh["improved"] = {"text": "shorter is better", "sfx": "no sound here"}
            sh["texts"] = []
        code, rep = self.broken(self.each("S2", change))
        self.assertFalse(gate(rep, "improvements")["ok"])
        self.assertIn("only camera, transition, framing, set, light", gate(rep, "improvements")["detail"])

    def test_improvement_needs_a_reason(self):
        def change(sh, d):
            for x in d["shots"]:
                if x["scene_id"] == "S6":
                    x["camera"]["move"] = "pan left"
            sh["improved"] = {"camera": "ok"}
        code, rep = self.broken(self.each("S6", change))
        self.assertFalse(gate(rep, "improvements")["ok"])
        self.assertFalse(gate(rep, "camera")["ok"])

    # ---- a review comment that removes or changes a planned text or card (done in Animation)

    COMMENT = "Do not show the chapter cards."

    def drop_text(self, scene_id, words, mark=None, on_item=False):
        def fn(sh, d):
            for x in d["shots"]:
                if x["scene_id"] == scene_id:
                    x["texts"] = [t for t in x["texts"] if t["text"] != words]
            if mark is not None:
                sh.setdefault("changed_by_review", []).append(mark)
        return self.each(scene_id, fn)

    def test_a_removed_card_marked_by_review_passes(self):
        mark = {"kind": "card", "planned": "Charleston", "now": None, "round": 2, "comment": self.COMMENT,
                "comment_id": "c-1"}
        code, rep = self.broken(self.drop_text("S3", "Charleston", mark))
        self.assertEqual(code, 0, rep["gates"])
        self.assertTrue(gate(rep, "on_screen_text")["ok"])
        self.assertTrue(gate(rep, "review_changes")["ok"])
        self.assertEqual(rep["measures"]["changed_by_review"],
                         ['S3: "Charleston" removed (round 2: "Do not show the chapter cards.")'])
        self.assertEqual(rep["measures"]["plan_adherence_pct"], 100.0)

    def test_a_removed_text_without_a_mark_still_fails(self):
        code, rep = self.broken(self.drop_text("S3", "Charleston"))
        self.assertFalse(gate(rep, "on_screen_text")["ok"])
        self.assertIn('S3: "Charleston"', gate(rep, "on_screen_text")["detail"])

    def test_a_mark_needs_the_round_and_the_comment(self):
        for bad in ({"planned": "Charleston", "now": None, "comment": self.COMMENT},
                    {"planned": "Charleston", "now": None, "round": 2, "comment": " "}):
            code, rep = self.broken(self.drop_text("S3", "Charleston", bad))
            self.assertFalse(gate(rep, "review_changes")["ok"])
            self.assertFalse(gate(rep, "on_screen_text")["ok"])               # and it excuses nothing
            self.assertIn("needs the review round and the comment", gate(rep, "review_changes")["detail"])

    def test_only_texts_and_cards_a_story_change_still_fails(self):
        def change(sh, d):
            sh["transition_in"].update(type="hard_cut", frames=0)
            sh["changed_by_review"] = [{"kind": "transition", "planned": "match_cut", "now": "hard_cut", "round": 2,
                                        "comment": "Cut straight to the street."}]
        code, rep = self.broken(self.each("S5", change))
        self.assertFalse(gate(rep, "transitions")["ok"])                      # not accepted
        self.assertFalse(gate(rep, "review_changes")["ok"])
        self.assertIn("goes back to Plan", gate(rep, "review_changes")["detail"])

    def test_a_mark_for_a_text_the_plan_does_not_have_excuses_nothing(self):
        mark = {"kind": "text", "planned": "Chapter 1: The Night Shift", "now": None, "round": 2, "comment": self.COMMENT}
        code, rep = self.broken(self.drop_text("S3", "Charleston", mark))
        self.assertFalse(gate(rep, "review_changes")["ok"])
        self.assertIn("is not a text the plan has", gate(rep, "review_changes")["detail"])
        self.assertFalse(gate(rep, "on_screen_text")["ok"])                   # Charleston is still missing

    def test_a_changed_text_marked_on_the_item_passes_and_must_show_its_new_words(self):
        def change(sh, d):
            t = sh["texts"][0]
            t["changed_by_review"] = {"planned": t["text"], "round": 3, "comment": "Shorter: just 'One pole'."}
            t["text"] = "One pole"
        code, rep = self.broken(self.each("S6", change))
        self.assertEqual(code, 0, rep["gates"])
        self.assertIn('S6: "One pole: a flame and a hook" changed to "One pole" (round 3',
                      rep["measures"]["changed_by_review"][0])

        def says_other(sh, d):
            sh["texts"] = []
            sh["changed_by_review"] = [{"planned": "One pole: a flame and a hook", "now": "One pole", "round": 3,
                                        "comment": "Shorter."}]
        code, rep = self.broken(self.each("S6", says_other))
        self.assertFalse(gate(rep, "on_screen_text")["ok"])
        self.assertIn("but no shot shows that", gate(rep, "on_screen_text")["detail"])

    def test_missing_or_changed_text(self):
        code, rep = self.broken(self.each("S6", lambda sh, d: sh["texts"][0].update(text="One pole, a flame and a hook")))
        self.assertFalse(gate(rep, "on_screen_text")["ok"])
        self.assertIn("One pole: a flame and a hook", gate(rep, "on_screen_text")["detail"])

    def test_pop_in_text_and_element(self):
        code, rep = self.broken(self.each("S1", lambda sh, d: sh["texts"][0].update(enter={"type": "cut"})))
        self.assertFalse(gate(rep, "no_pops")["ok"])
        code, rep = self.broken(self.each("S1", lambda sh, d: sh["texts"][0].update(
            enter={"type": "fade", "frames": 2, "easing": "ease_out"})))
        self.assertIn("2 frames", gate(rep, "no_pops")["detail"])
        code, rep = self.broken(self.each("S1", lambda sh, d: sh["elements"][0].update(
            exit={"type": "fade", "frames": 8, "easing": "linear"})))
        self.assertIn("not eased", gate(rep, "no_pops")["detail"])

    def test_sfx_missing_or_silent(self):
        code, rep = self.broken(self.each("S11", lambda sh, d: sh.update(sfx=sh["sfx"][:1])))
        self.assertFalse(gate(rep, "sfx")["ok"])
        # Contract 16: a planned cue is never left silent, even with a reason.
        code, rep = self.broken(self.each("S11", lambda sh, d: [x.update(sound=None, reason="nothing passed the quality bar")
                                                                for x in sh["sfx"]]))
        self.assertFalse(gate(rep, "sfx")["ok"])
        self.assertIn("left silent (nothing passed the quality bar)", gate(rep, "sfx")["detail"])
        code, rep = self.broken(self.each("S11", lambda sh, d: sh["sfx"][0].update(sound=None)))
        self.assertFalse(gate(rep, "sfx")["ok"])

    def test_sfx_say_their_source(self):
        _, rep = run("plan-vs-shots", PLAN, *SHOTS)
        self.assertFalse(any("says no source" in c for c in rep["checks"]))
        code, rep = self.broken(self.each("S11", lambda sh, d: [x.update(sound="soft thud", source="elevenlabs") for x in sh["sfx"]]))
        self.assertTrue(gate(rep, "sfx")["ok"])
        self.assertFalse(any("says no source" in c or "before contract 17" in c for c in rep["checks"]))
        code, rep = self.broken(self.each("S11", lambda sh, d: [x.update(sound="soft thud", source="synth") for x in sh["sfx"]]))
        self.assertTrue(gate(rep, "sfx")["ok"])
        self.assertTrue(any("before contract 17" in c for c in rep["checks"]))              # an older source: a check
        code, rep = self.broken(self.each("S11", lambda sh, d: [x.pop("source", None) for x in sh["sfx"]]))
        self.assertTrue(gate(rep, "sfx")["ok"])
        self.assertTrue(any("says no source" in c for c in rep["checks"]))

    def test_plan_adherence_is_100_when_the_shots_follow_the_plan(self):
        _, rep = run("plan-vs-shots", PLAN, *SHOTS)
        self.assertEqual(rep["measures"]["plan_adherence_pct"], 100.0)
        self.assertEqual(rep["measures"]["scenes_off_plan"], [])
        self.assertEqual(rep["measures"]["pops"], 0)

    def test_plan_adherence_counts_each_scene_once(self):
        n = len(load(PLAN)["scenes"])

        def change(d):
            for x in d["shots"]:
                if x["scene_id"] == "S6":
                    x["camera"]["move"] = "pan left"                    # camera off plan
                if x["scene_id"] == "S1" and x.get("texts"):
                    x["texts"][0]["text"] = "Paid to climb at night?"   # text off plan
            d["shots"] = [x for x in d["shots"] if x["scene_id"] != "S3"]   # a missing scene
        _, rep = self.broken(change)
        off = rep["measures"]["scenes_off_plan"]
        self.assertEqual(sorted(o.split(":")[0] for o in off), ["S1", "S3", "S6"])
        self.assertIn("S3: no shots", off)
        self.assertIn("S6: camera", off)
        self.assertAlmostEqual(rep["measures"]["plan_adherence_pct"], round(100 * (n - 3) / n, 1))

    def test_pops_are_counted(self):
        _, rep = self.broken(self.each("S1", lambda sh, d: (sh["texts"][0].update(enter={"type": "cut"}),
                                                            sh["elements"][0].update(enter={"type": "cut"}))))
        self.assertEqual(rep["measures"]["pops"], 2)
        self.assertEqual(rep["measures"]["plan_adherence_pct"], 100.0)   # pops are their own key, not adherence


class TextOnWord(unittest.TestCase):
    WORDS = [{"text": "Paid", "start": 0.62, "end": 0.9}, {"text": "to", "start": 0.9, "end": 1.0},
             {"text": "climb", "start": 1.0, "end": 1.3}, {"text": "$300", "start": 8.0, "end": 8.6},
             {"text": "paid", "start": 20.0, "end": 20.3}]

    def shots(self, *texts):
        return [{"id": "C1-01", "scene_id": "S1", "start_s": 0, "end_s": 30,
                 "texts": [{"text": t, "at_s": a} for t, a in texts]}]

    def words(self, obj):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "w.json")
            save(p, json.dumps(obj))
            return measure.read_words(p)

    def test_word_timing_files_in_every_shape(self):
        flat = self.words(self.WORDS)
        self.assertEqual(flat[0], ("paid", 0.62, 0.9))
        self.assertEqual(self.words({"words": self.WORDS}), flat)
        per_line = {"L001": {"at": 0.6, "words": self.WORDS[:3]}, "L002": {"at": 8.0, "words": self.WORDS[3:]}}
        self.assertEqual(self.words(per_line), flat)

    def test_on_its_word_passes_and_late_text_is_off(self):
        w = self.words(self.WORDS)
        off, unmatched, n = measure.text_on_word(self.shots(("Paid to climb all night?", 0.6), ("$300", 8.1)), w)
        self.assertEqual((off, unmatched, n), ([], [], 2))
        off, _, _ = measure.text_on_word(self.shots(("Paid to climb all night?", 1.1)), w)
        self.assertEqual(len(off), 1)
        self.assertIn("+0.48 s", off[0])

    def test_nearest_occurrence_and_unspoken_labels(self):
        w = self.words(self.WORDS)
        off, unmatched, n = measure.text_on_word(self.shots(("Paid by the lamp", 20.1), ("CITY HALL", 5.0)), w)
        self.assertEqual(off, [])                       # the "paid" at 20.0 s, not the one at 0.62 s
        self.assertEqual(len(unmatched), 1)
        self.assertIn("CITY HALL", unmatched[0])

    def test_dollar_and_bare_number_match(self):
        w = self.words([{"text": "300", "start": 8.0, "end": 8.4}])
        off, unmatched, _ = measure.text_on_word(self.shots(("$300", 8.05)), w)
        self.assertEqual((off, unmatched), ([], []))


class Scorecard(unittest.TestCase):
    def reports(self, d):
        paths = []
        for name, argv in (("script", ["script", SCRIPT, "--dna", DNA]),
                           ("plan", ["plan", PLAN, "--script", SCRIPT, "--dna", DNA]),
                           ("pvs", ["plan-vs-shots", PLAN, *SHOTS])):
            p = os.path.join(d, f"{name}.json")
            with redirect_stdout(io.StringIO()):
                measure.main(argv + ["--json", p])
            paths.append(p)
        render = {"mode": "render", "ok": False, "checks": [],
                  "gates": [{"name": "frozen", "ok": False, "detail": "S4 …"}, {"name": "pops", "ok": True, "detail": ""},
                            {"name": "text_on_word", "ok": True, "detail": ""}],
                  "measures": {"pops": 1, "frozen": 1, "text_off_word": 0, "energy_match_pct": 87.5}}
        audio = {"mode": "audio", "ok": True, "checks": [],
                 "gates": [{"name": "loudness", "ok": True, "detail": ""}, {"name": "true_peak", "ok": True, "detail": ""}],
                 "measures": {"integrated_lufs": -14.1, "true_peak_dbtp": -1.4, "sfx_count": 9, "sfx_per_min": 5.2}}
        for name, obj in (("render", render), ("audio", audio)):
            p = os.path.join(d, f"{name}.json")
            save(p, json.dumps(obj))
            paths.append(p)
        return paths

    def card(self, *extra):
        with tempfile.TemporaryDirectory() as d:
            paths = self.reports(d)
            code, card = run("scorecard", *paths, "--episode-id", "ep-1", "--version", "2", *extra)
        self.assertEqual(code, 0)
        return card

    def test_key_numbers_and_gate_names(self):
        card = self.card()
        self.assertEqual((card["episode_id"], card["version"]), ("ep-1", 2))
        k = card["metrics"]["key"]
        _, script = run("script", SCRIPT, "--dna", DNA)
        self.assertEqual(k["hook_question_s"], script["measures"]["first_question_s"])
        self.assertEqual(k["hook_promise_s"], script["measures"]["promise_s"])
        self.assertTrue(k["hook_question_s"] <= 5 and k["hook_promise_s"] <= 30)
        _, plan = run("plan", PLAN)
        self.assertEqual(k["longest_beat_gap_s"], plan["measures"]["longest_beat_gap_s"])   # the plan's, not the script's
        self.assertEqual(k["pops"], 1)                      # render 1, plan-vs-shots 0: the larger
        self.assertEqual((k["frozen_frames"], k["text_off_word"]), (1, 0))
        self.assertEqual((k["plan_adherence_pct"], k["energy_match_pct"]), (100.0, 87.5))
        self.assertEqual((k["loudness_lufs"], k["true_peak_dbtp"], k["sfx_per_min"]), (-14.1, -1.4, 5.2))
        self.assertIn("script.question", card["gates_passed"])
        self.assertIn("plan.script_promise", card["gates_passed"])
        self.assertIn("plan-vs-shots.no_pops", card["gates_passed"])
        self.assertIn("audio.loudness", card["gates_passed"])
        self.assertEqual(card["gates_failed"], ["render.frozen"])
        self.assertFalse(set(card["gates_passed"]) & set(card["gates_failed"]))
        self.assertEqual(set(card["metrics"]["reports"]), {"script", "plan", "plan-vs-shots", "render", "audio"})
        self.assertTrue(all(len(n) <= 80 for n in card["gates_passed"] + card["gates_failed"]))

    def test_cue_sheet_gives_the_real_hook_times(self):
        _, script = run("script", SCRIPT)
        m = script["measures"]
        ql, pl = m["first_question_line"], m["promise_line"]
        est = m["hook_lines"][ql]
        with tempfile.TemporaryDirectory() as d:
            cues = os.path.join(d, "cues.csv")
            rows = {ql: (1.0, 1.0 + 2 * (est["end"] - est["start"])), pl: (25.0, 28.4)}   # VO twice as slow on the question
            save(cues, "ID,Character,Start (s),End (s),Line\n" + "".join(f"{k},N,{a},{b},x\n" for k, (a, b) in rows.items()))
            card = self.card("--cues", cues)
        frac = (est["question_at"] - est["start"]) / (est["end"] - est["start"])
        self.assertAlmostEqual(card["metrics"]["key"]["hook_question_s"], round(1.0 + frac * 2 * (est["end"] - est["start"]), 2))
        self.assertEqual(card["metrics"]["key"]["hook_promise_s"], 28.4)
        self.assertEqual(card["metrics"]["sources"]["hook"], "VO cue sheet")

    def test_what_was_not_measured_is_left_out_or_null(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "audio.json")
            save(p, json.dumps({"mode": "audio", "ok": True, "checks": [], "gates": [],
                                "measures": {"integrated_lufs": float("-inf"), "true_peak_dbtp": -3.0}}))
            q = os.path.join(d, "render.json")
            save(q, json.dumps({"mode": "render", "ok": True, "checks": [], "gates": [],
                                "measures": {"pops": 0, "frozen": 0, "text_off_word": None, "energy_match_pct": 100.0}}))
            code, card = run("scorecard", p, q, "--episode-id", "e", "--version", "1")
        k = card["metrics"]["key"]
        self.assertIsNone(k["loudness_lufs"])                 # silence: -inf is not a number
        self.assertIsNone(k["text_off_word"])                 # no word timings
        self.assertNotIn("sfx_per_min", k)
        self.assertNotIn("hook_question_s", k)
        self.assertNotIn("plan_adherence_pct", k)

    def test_a_huge_report_is_trimmed_under_the_hub_limit(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "render.json")
            save(p, json.dumps({"mode": "render", "ok": True, "checks": [], "gates": [],
                                "measures": {"pops": 0, "scenes": ["x" * 200] * 2000}}))
            code, card = run("scorecard", p, "--episode-id", "e", "--version", "1")
        self.assertLess(len(json.dumps(card["metrics"])), 200_000)
        self.assertEqual(card["metrics"]["key"]["pops"], 0)

    def test_not_a_report_is_bad_input(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.json")
            save(p, json.dumps({"hello": 1}))
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                code = measure.main(["scorecard", p, "--episode-id", "e", "--version", "1", "--json", os.path.join(d, "o.json")])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
