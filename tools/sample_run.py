#!/usr/bin/env python3
"""A Studio sample's plumbing in one place (Quality unlock: the prompt is about art and story).

tasks/studio-sample.md tells Claude WHAT to make; this tool does the Hub, cache, voice, sound,
render and save steps in the right order with the right flags, and keeps the state in
$W/run.json so every step needs only the sample id.

    python3 tools/sample_run.py start <sample>                       # claim, snapshot, cast, voices -> $W/run.json, a brief
    python3 tools/sample_run.py step <sample> <step> [--part 0.5] [--detail "…"]   # progress; exit 3 = STOP
    python3 tools/sample_run.py voice <sample>                       # script check, voice check, TTS (cached), the VO stem
    python3 tools/sample_run.py sound <sample> [--music-mood "tense, curious"]      # SFX ($W/sfx/cues.json), music, mix, master
    python3 tools/sample_run.py review <sample> --project <dir> [--pass 1]          # Best: full-size stills + contact sheet
    python3 tools/sample_run.py render <sample> --project <dir> [--vertical]        # bundle -> your Mac/PC or the cloud
    python3 tools/sample_run.py check <sample>                       # the safety gates and the speech check
    python3 tools/sample_run.py save <sample> --title "…" --summary "…"             # upload, timings, sample_save, finish
    python3 tools/sample_run.py wordless <sample> [--reason "…"]      # no narrator, no dialogue: make it with No voice
    python3 tools/sample_run.py fail <sample> --error "…" --suggestion "…"          # sample_fail, finish
    python3 tools/sample_run.py stop <sample> --at <step>            # a person cancelled / a newer run took over

$W = work/sample-<sample> (the run's folder; deleted by save, fail and stop).

Exit codes (every subcommand):
    0  done, go on
    3  STOP: a person cancelled, or a newer run took over -> `stop` (never save, never fail)
    4  the step needs you (printed: e.g. voices to design, a script problem to fix); fix it and run the step again
    5  the sample cannot be made -> `fail` with the printed error and suggestion
    1  this tool broke (a bug or a missing file): read the message
The quality option: draft = Fast (720p, about 5 minutes), best = Best (1080p, about 20 minutes, two
still-review passes before the render; tools/stills_review.py), final = 1080p without the review.
"""
import argparse
import json
import re
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import ref_compare  # noqa: E402

REPO = os.path.dirname(HERE)
STOP, NEEDS, FAIL = 3, 4, 5
BEST_PASSES = 2
FAST_PASSES = 1          # 3 Dec 2026: a Fast sample looks at its frames once too
# 9 Dec 2026 (art first): the main subjects (animals, people, the backdrop, the card templates) are drawn big and
# put next to the reference's crops, and made better, before any shot is reviewed: Best 3 times, Fast once.
BEST_ASSET_PASSES = 3
FAST_ASSET_PASSES = 1
QUALITY_WORDS = {"draft": "Fast (720p)", "final": "Final (1080p)", "best": "Best (1080p, 2 still-review passes)"}


def _upload_failure(ans):
    """A computer's failure that happened after its render, at the upload (a storage or network error)."""
    msg = " ".join(str(ans.get(k) or "") for k in ("message", "error")).lower()
    return any(w in msg for w in ("upload refused", "upload failed", "econnreset", "socket hang up", "etimedout"))


class Exit(Exception):
    def __init__(self, code, message, **extra):
        super().__init__(message)
        self.code, self.message, self.extra = code, message, extra


def wdir(sample, root=None):
    return os.path.join(root or os.path.join(REPO, "work"), f"sample-{sample}")


def py(tool, *args):
    return [sys.executable, os.path.join(HERE, tool), *[str(a) for a in args]]


def _tiled_frames(path):
    """The computer's sample drawn as a repeated grid (tools/tile_check.py via chunk_render); [] when it cannot tell."""
    import chunk_render
    return chunk_render.tiled_frames(path)


class Runner:
    """Runs the tools; `run`, `hub` and `tiled_fn` are swappable for tests."""

    def __init__(self, sample, root=None, run=None, hub=None, log=None):
        self.sample = sample
        self.w = wdir(sample, root)
        self.run_fn = run or (lambda cmd, **kw: subprocess.run(cmd, cwd=REPO, **kw))
        self.hub_fn = hub or _hub
        self.log = log or (lambda m: print(m, file=sys.stderr))
        self.tiled_fn = _tiled_frames

    # ---- state
    def path(self, *p):
        return os.path.join(self.w, *p)

    def state(self):
        try:
            with open(self.path("run.json"), encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            raise Exit(1, f"No run state at {self.path('run.json')}: run `sample_run.py start {self.sample}` first.")

    def save_state(self, st):
        with open(self.path("run.json"), "w", encoding="utf-8") as fh:
            json.dump(st, fh, indent=1)

    # ---- one command; exit 3 always means STOP
    def sh(self, cmd, ok=(0,), what=None, capture=True):
        r = self.run_fn(cmd, capture_output=capture, text=True)
        if r.returncode == STOP:
            raise Exit(STOP, f"{what or cmd[1]}: stopped by the Hub (a person cancelled, or a newer run took over).")
        if r.returncode not in ok:
            tail = ((r.stdout or "") + (r.stderr or "")).strip()[-800:]
            raise Exit(1, f"{what or ' '.join(map(str, cmd[:3]))} failed (exit {r.returncode}): {tail}", rc=r.returncode,
                       out=r.stdout)
        return r

    def progress(self, step, part=None, detail=None):
        st = self.state()
        args = ["sample", self.sample, st["claim"], step]
        if part is not None:
            args += ["--part", part]
        if detail:
            args += ["--detail", detail]
        self.sh(py("progress.py", *args), what=f"progress {step}")

    def share(self, part, path, ext=None):
        """3 Dec 2026: show the person what is ready while the sample is still being made (Hub › Make a sample, the
        filmstrip): uploads `smp-<sample>-<part>.<ext>` (kind=sample). A .wav goes up as a small .mp3. Never fails the
        sample: a missing tool or a refused upload only means that card stays empty."""
        try:
            st = self.state()
            if not path or not os.path.exists(path) or not st.get("channel"):
                return None
            ext = ext or os.path.splitext(path)[1].lstrip(".") or "bin"
            if ext == "wav":
                mp3 = os.path.splitext(path)[0] + ".share.mp3"
                r = self.run_fn(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", path, "-ac", "1", "-b:a", "96k", mp3],
                                capture_output=True, text=True)
                if getattr(r, "returncode", 1) != 0 or not os.path.exists(mp3):
                    return None
                path, ext = mp3, "mp3"
            up = self.hub_fn("upload_url", {"file_name": f"smp-{self.sample}-{part}.{ext}", "kind": "sample", "channel_id": st["channel"]})
            r = self.run_fn(["curl", "-sf", "-X", "PUT", "-H", f"Content-Type: {up['contentType']}", "--upload-file", path, up["signedUrl"]],
                            capture_output=True, text=True)
            return up.get("publicUrl") if getattr(r, "returncode", 1) == 0 else None
        except Exception as e:  # noqa: BLE001 - sharing is a courtesy, never a failure
            self.log(f"share {part}: {e}")
            return None

    def tool_flags(self, st):
        return ["--sample", self.sample, "--claim", st["claim"]]

    # ---- start
    def start(self, session_url=None):
        for d in ("stats", "vo", "sfx", "build", "review", "music"):
            os.makedirs(self.path(d), exist_ok=True)
        run_id = str(self.hub_fn("start_run", {"task_name": "studio-sample"}) or "").strip('"')
        try:
            claim = self.hub_fn("sample_claim", {"sample_id": self.sample, **({"session_url": session_url} if session_url else {})})
        except RuntimeError as e:          # a refusal: cancelled, already done, another run has it
            self.hub_fn("finish_run", {"run_id": run_id, "result": f"Sample {self.sample}: nothing to do ({e})."})
            shutil.rmtree(self.w, ignore_errors=True)
            raise Exit(STOP, f"Nothing to do: {e}")
        with open(self.path("claim.json"), "w", encoding="utf-8") as fh:
            json.dump(claim, fh, indent=1)
        s = claim["sample"]
        o = s.get("options") or {}
        st = {"sample": self.sample, "run": run_id, "claim": s["claim_id"], "channel": s["channel_id"],
              "guide_version": s["guide_version"], "options": o, "quality": o.get("quality") or "draft",
              "voice_mode": (o.get("voice") or {}).get("mode", "cast"), "idea": s.get("idea"), "reuse": s.get("reuse"),
              "render": s.get("render") or claim.get("render") or {}, "started": time.time(), "w": self.w}
        # 20 Dec 2026: a wordless Guide (no narrator, no dialogue) or the person's wordless note wins over the Voice
        # option: the sample is made with No voice (and saved as one) instead of failing at the save.
        if st["voice_mode"] != "none":
            why = _wordless_reason(claim.get("snapshot"), st["idea"])
            if why:
                st.update(voice_asked=st["voice_mode"], voice_mode="none", wordless=why)
        self.save_state(st)
        # 31 Dec 2026: the person's story can be of any length: the whole of it in a file, never only in what is printed
        if st["idea"]:
            with open(self.path("idea.md"), "w", encoding="utf-8") as fh:
                fh.write(st["idea"] + "\n")
        self.sh(py("reference.py", "snapshot", self.path("claim.json"), "--json", self.path("guide.json")), what="snapshot")
        self.run_fn(py("eleven_tts.py", "voices", "--sync"), capture_output=True, text=True)      # never blocks
        cast = self.run_fn(py("characters.py", "fetch", st["channel"], "--guide", self.path("claim.json"),
                              "--out", self.path("characters.json")), capture_output=True, text=True)
        if cast.returncode != 0:
            self.log("characters.py fetch failed: the clip has silhouettes or no one on screen")
        # 13 Dec 2026: a sample casts like a video: the channel's own cast, then the shared Repertory (the character
        # library) for everyone else, then Claude draws whoever nobody can play. Never blocks.
        rep = self.run_fn(py("repertory.py", "fetch", st["channel"], "--out", self.path("repertory.json")),
                          capture_output=True, text=True)
        if rep.returncode != 0:
            self.log("repertory.py fetch failed: people not in the cast are drawn by Claude")
            with open(self.path("repertory.json"), "w", encoding="utf-8") as fh:
                json.dump({"supporting_repertory": False, "repertory": []}, fh)
        # 052: the channel's accepted Character style (every person Claude draws follows it); none = design from the story
        # Hub 141 (30 Dec 2026): a sample that tries a ready style is drawn in that style, so not in the channel's own.
        style = None
        trial = claim.get("trial") if isinstance(claim.get("trial"), dict) else None
        try:
            style = None if trial else self.hub_fn("character_style_get", {"channel_id": st["channel"]})
        except Exception as e:  # noqa: BLE001 - an older Hub: no style
            self.log(f"character_style_get: {e}")
        with open(self.path("character_style.json"), "w", encoding="utf-8") as fh:
            json.dump(style, fh, indent=1)
        # 071 (9 Dec 2026): Improve this sample: the parent's script, project and the person's notes
        imp = o.get("improve") if isinstance(o.get("improve"), dict) else None
        if imp:
            st["improve"] = self._improve_setup(imp)
        else:
            fl = self._floor(self.path("claim.json"))       # 072: the approved sample to beat (an improve starts from its parent)
            if fl:
                st["floor"] = fl
        if trial:
            st["trial"] = trial
        # 110 (18 Dec 2026): Retry from this step: what the stopped run had finished comes back (its checkpoint)
        res = o.get("resume") if isinstance(o.get("resume"), dict) else None
        if res:
            st["resume"] = self._resume_setup(res, st)
        import toolchain
        import depth_look
        st["can_3d"] = toolchain.can_3d(claim)
        st["look_depth"] = depth_look.look_of(claim)          # Look: 2.5D Depth (contract 29), default off
        import space_3d
        st["space_3d"] = space_3d.is_on(st["channel"], claim, self.hub_fn)      # Look options › Space = 3D (a trial: the style's), default off
        world = space_3d.brief([] if st.get("improve") or trial else space_3d.recent(st["channel"], self.sample, hub_fn=self.hub_fn)) if st["space_3d"] else None
        self.save_state(st)
        # 19 Dec 2026: an improve (or a retry that kept the script) never writes a script: say so at once, so the
        # person sees Script done and the run go straight on, instead of "Writing the 30 s script".
        kept = self._script_kept_detail(st)
        if kept:
            self.progress("writing_script", part=1, detail=kept)
        return {"w": self.w, "run": run_id, "quality": st["quality"], "quality_words": QUALITY_WORDS.get(st["quality"]),
                "voice": st["voice_mode"], "sfx": bool(o.get("sfx", True)), "music": bool(o.get("music", True)),
                **({"wordless": f"Made with No voice ({st['wordless']}), though the Voice option was {st['voice_asked']}: "
                                "no script lines to voice; tell the story with mime, faces and sound (tasks/studio-sample.md)."}
                   if st.get("wordless") else {}),
                **self._idea_brief(st["idea"]), "reuse": bool(st["reuse"]), "can_3d": st["can_3d"],
                "look_depth": st["look_depth"],
                **({"depth": "Look: 2.5D Depth is ON: give every recipe shot a `depth` block (tools/depth_look.py check), build every "
                             "scene in a real 3D space with <DepthSpace> (CLAUDE.md › Look: 2.5D Depth, the real camera: a real camera "
                             "move per shot, things at their own depth, a real floor, no foreground crossing by rule; the older "
                             "<DepthStage> with <DepthPlane>s still works), light library people with <LitFigure> and finish with "
                             "<DepthFinish> (pipeline/motion/README.md › Look: 2.5D Depth)."}
                   if st["look_depth"] else {}),
                **({"space_3d": world} if world else {}),
                "places": self._places(st["channel"], st.get("options")),
                "people": self._people_brief(),
                "character_style": (f"Character style v{style.get('version')} is accepted for this channel: every person YOU draw "
                                    "follows it exactly ($W/character_style.json: spec.summary, traits, palette, rules, and spec.svg "
                                    "= the accepted sheet's drawing code; reuse its body-part groups as your model). New people, same style."
                                    if isinstance(style, dict) and style.get("spec") else
                                    "No Character style for this channel: design the people from the Guide's Look and the story."),
                **({"improve": st["improve"]} if st.get("improve") else {}),
                **({"floor": st["floor"]} if st.get("floor") else {}),
                **({"trial": self._trial_brief(trial, claim)} if trial else {}),
                **({"resume": st["resume"]} if st.get("resume") else {}),
                "review_passes": 1 if (st.get("improve") or (st.get("resume") or {}).get("reviewed")) else (BEST_PASSES if st["quality"] == "best" else FAST_PASSES),
                "checks": "The Guide's Style is the brief (tasks/studio-sample.md). Look at your stills next to the reference "
                          "frames (review) and fix what does not look like it before render.",
                "files": {"claim": self.path("claim.json"), "guide": self.path("guide.json"), "character_style": self.path("character_style.json"),
                          "characters": self.path("characters.json"), "repertory": self.path("repertory.json"),
                          "script": self.path("script.md"),
                          "recipe": self.path("build", "recipe.json"), "sfx_cues": self.path("sfx", "cues.json")}}

    def _idea_brief(self, idea):
        """The idea as it is; a long one (a whole story) by its first words and the file that has all of it."""
        if not idea or len(idea) <= 600:
            return {"idea": idea}
        return {"idea": idea[:300].rstrip() + " …",
                "story": f"The person wrote a whole story ({len(idea)} characters). Read ALL of {self.path('idea.md')} before the script, "
                         "in parts when it is long, and follow its details (tasks/studio-sample.md › The person's own story)."}

    def _trial_brief(self, trial, claim):
        """Hub 141: the channel tries a ready style: what comes from the style and what stays the channel's own."""
        whole = trial.get("take") == "whole"
        return {"style": trial.get("style"), "take": trial.get("take"), "look_options": (claim.get("look") or {}).get("look_options"),
                "do": (f"The person tries the ready style \"{trial.get('style')}\" on this channel and will put this sample next to the "
                       "channel's own. The Guide in claim.json already holds the style's words. The floor is the STYLE's approved sample, "
                       "not this channel's: " + ("match its drawing, light, camera, captions, pacing and sound, and beat them. " if whole else
                       "take ONLY its drawing: line, colours, texture, fonts and light. Camera, movement, pacing, captions and sound come "
                       "from this channel's Guide, not from the floor. ") +
                       "Never its story, its characters or its people: the cast, voices, Musts and story are this channel's, the cast "
                       "redrawn in the style. Use look_options here, not the channel's from has_work. With `reuse`, keep that script word for word, so "
                       "the person compares the same story.")}

    def _script_kept_detail(self, st):
        """19 Dec 2026: the progress line when this run writes no script (an improve, or a retry that kept it), else None."""
        if st.get("improve") and os.path.isfile(self.path("script.md")):
            return "Script kept from the sample being improved"
        if (st.get("resume") or {}).get("script_kept"):
            return "Script kept from the stopped run"
        return None

    def _people_brief(self):
        """13 Dec 2026: who can play the people of this sample (tasks/studio-sample.md › People)."""
        try:
            with open(self.path("repertory.json"), encoding="utf-8") as fh:
                rep = json.load(fh)
        except (OSError, ValueError):
            rep = {}
        try:
            with open(self.path("characters.json"), encoding="utf-8") as fh:
                cast = json.load(fh)
        except (OSError, ValueError):
            cast = {}
        n_cast = len((cast or {}).get("characters") or [])
        lib = [r for r in (rep or {}).get("repertory") or [] if isinstance(r, dict)]
        if not (rep or {}).get("supporting_repertory"):
            return (f"Cast: {n_cast} character(s). This channel does not use the Repertory (Only Claude, or the switch is off): "
                    "anyone not in the cast is drawn by you in code.")
        names = ", ".join(f"{r.get('name')} ({', '.join((r.get('roles') or [])[:2])})" for r in lib[:30])
        return (f"Cast: {n_cast} character(s); Repertory: {len(lib)} character(s) for everyone else ({names}). "
                "Cast first, then the Repertory, then you draw them (tasks/studio-sample.md › People): run "
                "tools/repertory.py people on your who-is-on-screen list, never mark someone new whom the Repertory can play.")

    def _improve_setup(self, imp):
        """The sample to improve: its script goes to script.md as it is, its project is unpacked in $W/project (when
        it was kept), and the notes are the whole job. Never raises: a parent without a kept project is rebuilt from
        its script and the look pack, as close to the parent as possible."""
        out = {"of": imp.get("of"), "notes": imp.get("notes") or [], "project": None, "parent_url": None}
        try:
            par = self.hub_fn("sample_source", {"sample_id": imp.get("of")}) or {}
        except Exception as e:  # noqa: BLE001
            self.log(f"sample_source: {e}")
            par = {}
        out["parent_url"] = par.get("url")
        out["title"] = par.get("title")
        if par.get("script"):
            with open(self.path("script.md"), "w", encoding="utf-8") as fh:
                fh.write(par["script"])
        src = par.get("source_url")
        if src:
            proj = self.path("project")
            os.makedirs(proj, exist_ok=True)
            tgz = self.path("parent-source.tgz")
            r = self.run_fn(["curl", "-sfL", "--max-time", "600", "-o", tgz, src], capture_output=True, text=True)
            if getattr(r, "returncode", 1) == 0 and os.path.exists(tgz):
                x = self.run_fn(["tar", "-xzf", tgz, "-C", proj, "--no-same-owner"], capture_output=True, text=True)
                if getattr(x, "returncode", 1) == 0:
                    out["project"] = proj
                    out["audio_kept"] = self._restore_audio(proj)
        out["redo"] = self._redo_of(out["notes"])
        out["notes"] = self._note_files(out["notes"], out["parent_url"])
        out["do"] = ("Improve this sample: the parent's script is in script.md (keep it word for word, so the voice comes "
                     "from the cache), " + (f"its project is in {out['project']} (npm install there, then change ONLY what the "
                     "notes ask, at their times; every other shot stays exactly as it is)" if out["project"] else
                     "its project was not kept (an older sample): rebuild it from the look pack as close to the parent as you can "
                     f"(watch it: {out['parent_url']}), then make the notes' changes") +
                     ". One review pass, then render. The summary lists each note and what you changed for it."
                     " 9 Dec 2026, a review like a video's: a note's `frame` is the parent's frame at its time with the person's"
                     " marked spot in yellow (`box`, 0-1 of the frame): look at it before you change the shot. `kind` says what"
                     " to change (shot, text, sound, character, other), but it is only the app's guess from the words: THE WORDS"
                     " WIN, do everything they ask (a shot's note may also want a sound, music or a voice line). "
                     + ref_compare.RULES + " `remember` = it is now a Guide rule too."
                     + (" The parent's voice and sound are kept: `voice` and `sound` return at once (keep the timing);"
                        " only a note about a voice line or the sound makes them again." if out.get("audio_kept") else ""))
        return out

    def _note_files(self, notes, parent_url):
        """072: each review note's own picture, downloaded, and the parent's frame at its time with the marked spot drawn
        in yellow. Best effort: a file that does not come down only loses its `local` / `frame`."""
        d = self.path("improve")
        os.makedirs(d, exist_ok=True)
        parent = None
        out = []
        for i, n in enumerate(notes if isinstance(notes, list) else [], 1):
            n = dict(n) if isinstance(n, dict) else {"text": str(n)}
            files = []
            for k, f in enumerate(ref_compare.files_of(n)):
                name = re.sub(r"[^A-Za-z0-9._-]+", "-", str(f.get("name") or "file"))[-60:] or "file"
                dst = os.path.join(d, f"note{i}-{name}" if k == 0 else f"note{i}-{k + 1}-{name}")
                r = self.run_fn(["curl", "-sfL", "--max-time", "300", "-o", dst, f["url"]], capture_output=True, text=True)
                if getattr(r, "returncode", 1) == 0 and os.path.exists(dst):
                    f = {**f, "local": dst, **ref_compare.ready(dst, f, run=self.run_fn)}
                else:
                    f = {**f, "missing": "it could not be downloaded: say so in the summary"}
                files.append(f)
            if files:
                n["files"] = files
                if isinstance(n.get("file"), dict):
                    n["file"] = files[0]
            if isinstance(n.get("at_s"), (int, float)) and parent_url:
                if parent is None:
                    parent = os.path.join(d, "parent.mp4")
                    r = self.run_fn(["curl", "-sfL", "--max-time", "600", "-o", parent, parent_url], capture_output=True, text=True)
                    if getattr(r, "returncode", 1) != 0 or not os.path.exists(parent):
                        parent = ""
                if parent:
                    png = os.path.join(d, f"note{i}.png")
                    vf = []
                    b = n.get("box") if isinstance(n.get("box"), dict) else None
                    if b and all(isinstance(b.get(k), (int, float)) for k in ("x", "y", "w", "h")):
                        vf = ["-vf", f"drawbox=x=iw*{b['x']}:y=ih*{b['y']}:w=iw*{b['w']}:h=ih*{b['h']}:color=yellow@0.95:t=6"]
                    r = self.run_fn(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(n["at_s"]), "-i", parent, "-frames:v", "1", *vf, png],
                                    capture_output=True, text=True)
                    if getattr(r, "returncode", 1) == 0:
                        n["frame"] = png
            out.append(n)
        return out

    def _floor(self, snap_file):
        """072/073: the floor, an approved sample in the Guide (golden.floor): its clip, stills and project
        (tools/floor.py). A new sample starts from its project (in $W/project) and must be at least as good, with its
        own story. None when the Guide has no floor."""
        import floor as floor_tool
        try:
            with open(snap_file, encoding="utf-8") as fh:
                fl = floor_tool.floor_of(json.load(fh))
        except (OSError, ValueError):
            return None
        if not fl:
            return None
        return floor_tool.fetch(fl, self.path("floor"), project=self.path("project"), run=self.run_fn, hub_fn=self.hub_fn)

    def _places(self, channel, options=None):
        """3 Dec 2026: how this sample makes its sets. Nothing is kept or reused from other samples or videos; Claude
        designs every set in code unless an admin's Compare (or the channel's set maker, with Paid models on) names a
        paid maker (set_maker.py make; exit 4 = draw it in code)."""
        o = options or {}
        maker = o.get("set_maker") if o.get("set_maker") in ("recraft_vector", "flux2", "nano_banana", "openai") else "claude"
        do = ("Draw every backdrop and set in code, in the Guide's Style (its Look, Depth and light, Reference frames). "
              "Story events (fire, water, cracks) are drawn by you with the story.tsx blocks.")
        if maker != "claude":
            do += (f" This sample's set maker is {maker} (an admin's compare): make each set's still back with "
                   f"`python3 tools/set_maker.py make <channel> --maker {maker} --key <set> --prompt-file … --sample {self.sample} "
                   "--out <kit>/public/places/<key>` (exit 4 = draw it in code), cut it with place_cut.py, then the same checks.")
        return {"maker": maker, "do": do}

    # ---- voice
    def voice(self, model=None):
        st = self.state()
        imp = st.get("improve") or {}
        res = st.get("resume") or {}
        if res.get("voice_kept"):
            self.progress("voicing", part=1, detail="Voice kept from the stopped run")
            return {"vo": self.path("vo", "vo.wav"), "timeline": self.path("vo", "timeline.json"), "clips": self.path("vo", "clips.json"),
                    "kept": True}
        if imp.get("audio_kept") and not (imp.get("redo") or {}).get("voice"):
            self.progress("voicing", part=1, detail="Voice kept from the sample being improved")
            return {"vo": self.path("vo", "vo.wav"), "timeline": self.path("vo", "timeline.json"), "clips": self.path("vo", "clips.json"),
                    "kept": True}
        self.progress("voicing", detail="No voice" if st["voice_mode"] == "none" else None)
        if st["voice_mode"] == "none":
            self.checkpoint("voicing")
            return {"voice": "none"}
        claim = self.path("claim.json")
        r = self.run_fn(py("reference.py", "script", self.path("script.md"), "--episode", claim, "--json", self.path("speakers.json")),
                        capture_output=True, text=True)
        if r.returncode != 0:
            raise Exit(NEEDS, "The script has problems; fix script.md and run voice again: " + (r.stdout or r.stderr)[-800:])
        with open(self.path("speakers.json"), encoding="utf-8") as fh:
            speakers = json.load(fh)
        if speakers.get("voices_to_make"):
            raise Exit(NEEDS, "Design these voices with ElevenLabs Voice Design (tasks/reference-build.md › Voice), save each "
                              "with `bin/hub cast_set_voice`, add it to snapshot.cast in claim.json, then run voice again.",
                       voices_to_make=speakers["voices_to_make"])
        v = (st["options"].get("voice") or {})
        if st["voice_mode"] == "voice":
            r = self.run_fn(py("eleven_tts.py", "check-voice", v.get("voice_id", "")), capture_output=True, text=True)
            if r.returncode == 1:
                raise Exit(FAIL, f"The voice {v.get('name') or v.get('voice_id')} is not in your ElevenLabs account.",
                           suggestion="Pick another voice in the sample's Voice menu (My Voices), then Make sample.")
        self.sh(py("reference.py", "tts-plan", self.path("script.md"), "--episode", claim, "--json", self.path("vo", "jobs.json")),
                what="tts-plan")
        names = {c["voice"]["voice_id"]: c.get("name", "") for c in (_load(claim).get("snapshot") or {}).get("cast", [])
                 if isinstance(c.get("voice"), dict) and c["voice"].get("voice_id")}
        r = self.run_fn(py("eleven_tts.py", "run", self.path("vo", "jobs.json"), "--out-dir", self.path("vo"),
                           "--clips-out", self.path("vo", "clips.json"), "--model", model or "auto",
                           "--names", json.dumps(names), *self.tool_flags(st), "--channel", st["channel"],
                           "--guide-version", st["guide_version"], "--fail-json", self.path("vo", "fail.json"),
                           "--stats", self.path("stats", "tts.json")), capture_output=True, text=True)
        if r.returncode == STOP:
            raise Exit(STOP, "voicing: stopped.")
        if r.returncode == 5:
            f = _load(self.path("vo", "fail.json")) or {}
            raise Exit(FAIL, f.get("error") or "A line has no audio.", suggestion=f.get("suggestion") or
                       "Check the ElevenLabs credits, or pick No voice, then Make sample.")
        if r.returncode != 0:
            raise Exit(1, f"eleven_tts run failed (exit {r.returncode}): {(r.stdout or '')[-400:]}{(r.stderr or '')[-400:]}")
        r = self.run_fn(py("reference.py", "assemble", self.path("vo", "clips.json"), "--gap", "0.25", "--json",
                           self.path("vo", "timeline.json"), "--wav", self.path("vo", "vo.wav")), capture_output=True, text=True)
        if r.returncode != 0:
            raise Exit(FAIL, "No voiceover: a line has no audio (" + (r.stdout or r.stderr or "").strip()[-200:] + ").",
                       suggestion="Make sample again; if it repeats, pick another voice.")
        lines = len((_load(self.path("vo", "clips.json")) or {}).get("clips") or [])
        lip = (_load(self.path("stats", "tts.json")) or {}).get("lipsync") or {}
        self.progress("voicing", part=1, detail=f"Voice ready · {lines} lines" + (
            "" if not lip or not lip.get("words") else f" · {lip['words']} with the simple mouth"))
        self.share("script", self.path("script.md"), "txt")
        self.share("voice", self.path("vo", "vo.wav"))
        self.checkpoint("voicing")
        return {"vo": self.path("vo", "vo.wav"), "timeline": self.path("vo", "timeline.json"), "clips": self.path("vo", "clips.json")}

    # ---- sound
    def sound(self, music_mood=None, feel=None, music_style=None):
        st = self.state()
        o = st["options"]
        imp = st.get("improve") or {}
        if (st.get("resume") or {}).get("sound_kept"):
            self.progress("sound", part=1, detail="Sound and music kept from the stopped run")
            return {"master": self.path("master.wav"), "kept": True}
        if imp.get("audio_kept") and not (imp.get("redo") or {}).get("sound"):
            self.progress("sound", part=1, detail="Sound and music kept from the sample being improved")
            return {"master": self.path("master.wav"), "kept": True}
        self.progress("sound")
        cues = None
        if o.get("sfx", True) and os.path.exists(self.path("sfx", "cues.json")):
            r = self.run_fn(py("sfx_cache.py", "fill", self.path("sfx", "cues.json"), "--out-dir", self.path("sfx"),
                               "--cues-out", self.path("sfx_cues.json"), "--out", self.path("sfx", "fill.json"),
                               "--feel", feel or "", *self.tool_flags(st), "--channel", st["channel"],
                               "--guide-version", st["guide_version"], "--fail-json", self.path("sfx", "fail.json"),
                               "--stats", self.path("stats", "sfx.json")), capture_output=True, text=True)
            if r.returncode == STOP:
                raise Exit(STOP, "sound: stopped.")
            if r.returncode == 4:
                f = _load(self.path("sfx", "fail.json")) or {}
                raise Exit(FAIL, f.get("error") or "A sound effect could not be made.",
                           suggestion=f.get("suggestion") or "Turn SFX off for the sample, then Make sample.")
            if r.returncode != 0:
                raise Exit(1, f"sfx_cache fill failed (exit {r.returncode}): {(r.stdout or '')[-400:]}")
            self.run_fn(py("sfx.py", "log", self.path("sfx", "fill.json"), "--library-only"), capture_output=True, text=True)
            cues = self.path("sfx_cues.json")
        elif o.get("sfx", True):
            self.log("SFX is on but there is no sfx/cues.json: no sound effects in this sample")
        length = _vo_length(self.path("vo", "timeline.json")) or 30.0
        music = None
        if o.get("music", True):
            t0 = time.time()
            # 13 Dec 2026 (every sample had the same code-made bed): Settings › Music = ElevenLabs makes this
            # sample's own music from its mood, its story's music style and the Guide's sound; code only when it fails
            music = self._eleven_bed(music_mood, music_style, feel, length + 2.0)
            if not music:
                plan = {"scenes": [{"id": "S1", "start_s": 0, "end_s": round(length, 2), "energy": 3,
                                    "music_cue": music_mood or "curious, warm"}]}
                with open(self.path("music", "plan.json"), "w") as fh:
                    json.dump(plan, fh)
                self.sh(py("music.py", "compose", "--plan", self.path("music", "plan.json"), "--length", round(length + 1.5, 2),
                           "--out", self.path("music", "bed.wav")), what="music compose")
                music = self.path("music", "bed.wav")
            self.sh(py("sample_timings.py", "mark", self.path("stats"), "music", "--seconds", round(time.time() - t0, 1)), what="mark")
        has_vo = st["voice_mode"] != "none"
        if not (has_vo or music or cues):
            st["silent"] = True
            self.save_state(st)
            self.checkpoint("sound")
            return {"mix": None, "note": "nothing is heard (no voice, SFX or music)"}
        t0 = time.time()
        cmd = py("mixdown.py", "mix", "--narration", "planned" if has_vo else "none")
        if has_vo:
            cmd += ["--vo", self.path("vo", "vo.wav")]
        if music:
            cmd += ["--music", music]
        if cues:
            cmd += ["--cues", cues]
        cmd += ["--out", self.path("mix.wav"), "--stems", self.path("stems")]
        r = self.run_fn(cmd, capture_output=True, text=True)
        if r.returncode == 5:
            raise Exit(FAIL, "No voiceover: the voice-over has no speech.", suggestion="Make sample again; if it repeats, pick another voice.")
        if r.returncode != 0:
            raise Exit(1, f"mixdown mix failed (exit {r.returncode}): {(r.stdout or '')[-400:]}{(r.stderr or '')[-300:]}")
        self.sh(py("mixdown.py", "master", self.path("mix.wav"), self.path("master.wav")), what="master")
        self.sh(py("sample_timings.py", "mark", self.path("stats"), "mix", "--seconds", round(time.time() - t0, 1)), what="mark")
        names = [c.get("name") or c.get("what") or c.get("prompt") for c in ((_load(cues) or {}).get("cues") or []) if isinstance(c, dict)] if cues else []
        with open(self.path("sound-share.json"), "w", encoding="utf-8") as fh:
            json.dump({"sfx": [n for n in names if n][:20], "music": music_mood or (bool(music) and "music bed") or None}, fh)
        self.share("sound", self.path("sound-share.json"), "json")
        self.share("mix", self.path("master.wav"))
        self.checkpoint("sound")
        return {"master": self.path("master.wav"), "music": music, "sfx_cues": cues}

    # ---- Best: look at the frames
    def window(self):
        r = self.sh(py("reference.py", "sample-window", self.path("build", "recipe.json")), what="sample-window")
        try:
            w = json.loads(r.stdout)
            return [int(w["frames"][0]), int(w["frames"][1])] if "frames" in w else [int(round(w["start_s"] * 30)), int(round(w["end_s"] * 30)) - 1]
        except (ValueError, KeyError, TypeError):
            raise Exit(1, f"sample-window answered no window: {r.stdout[:300]}")

    def _depth(self, project, st):
        """The project's switch file (src/depth-look.ts) from the claim; ON -> the render gate (exit 4 when the project
        does not build on the depth stage). OFF changes nothing."""
        import depth_look
        claim = _load(self.path("claim.json")) or {}
        on = depth_look.look_of(claim)
        if not on and not os.path.exists(os.path.join(project, "src", "depth-look.ts")):
            return
        depth_look.write_project_flag(project, on)
        g = depth_look.gate(project, claim)
        if not g["ok"]:
            raise Exit(NEEDS, " ".join(g["problems"]))
        recipe = _load(self.path("build", "recipe.json"))
        if on and recipe:
            res = depth_look.check(recipe)
            if not res["ok"]:
                raise Exit(NEEDS, "The recipe's depth blocks break the Look: 2.5D Depth rules: " + "; ".join(res["problems"]))

    def _space3d(self, project, st, stills=None):
        """Space = 3D: every scene is 3D and, once there are stills, its world is not an earlier video's (exit 4)."""
        if not st.get("space_3d"):
            return
        import space_3d
        world = self.path("build", "world.json")
        if stills and not st.get("improve"):       # an improve keeps its parent's world on purpose
            g = space_3d.full_check(project, world, stills, st["channel"], self.sample, hub_fn=self.hub_fn, lens=True)
        else:
            g = space_3d.gate(project, _load(world) or {}, lens=not st.get("improve"))
        if not g["ok"]:
            raise Exit(NEEDS, " ".join(g["problems"]))

    def review(self, project, pass_no=1, count=8):
        st = self.state()
        self._asset_gate(st)
        self._depth(project, st)
        self._space3d(project, st)
        lo, hi = self.window()
        self.progress("building", part=0.6 + 0.15 * (pass_no - 1), detail=f"Looking at the frames (pass {pass_no} of {BEST_PASSES})")
        out = self.path("review", f"pass{pass_no}")
        # 1 Jan 2027: a note with a reference is judged beside it, at its own moment
        notes = (st.get("improve") or {}).get("notes") or []
        also = ref_compare.frames_of(notes, lo, hi)
        self.sh(py("stills_review.py", "shoot", "--project", project, "--composition", "Sample", "--frames", f"{lo}-{hi}",
                   "--recipe", self.path("build", "recipe.json"), "--count", count, "--out", out, "--pass", pass_no,
                   *(["--also", ",".join(map(str, also))] if also else [])),
                what="stills review")
        compared = ref_compare.after_review(notes, out, pass_no, lo, hi, run=self.run_fn)
        # Snowy Studio: the same stills next to the Guide's pictures and the reference frames (never blocks)
        self.run_fn(py("ref_review.py", "run", "--stills", out, "--guide", self.path("claim.json"), "--out", os.path.join(out, "ref")),
                    capture_output=True, text=True)
        self.share(f"stills{pass_no}", os.path.join(out, "sheet.png"))
        st.setdefault("reviews", [])
        if pass_no not in st["reviews"]:
            st["reviews"].append(pass_no)
        st["project"] = project
        self.save_state(st)
        self.checkpoint("building")
        return {"sheet": os.path.join(out, "sheet.png"), "notes": os.path.join(out, f"pass{pass_no}.md"),
                "reference_sheet": os.path.join(out, "ref", "sheet.png"), "reference_notes": os.path.join(out, "ref", "ref-notes.md"),
                "check": _load(os.path.join(out, "check.json")),
                **({"compare": compared} if compared else {}),
                "next": ("Open every picture in `compare` FIRST (the person's reference, the shot before, the shot now): what the "
                         "note asks must be plain to see in the shot now. " if compared else "")
                        + "Open the sheet and every still, write the notes, fix the project"
                        + (f", then review --pass {pass_no + 1}." if pass_no < BEST_PASSES else ", then render.")}

    def _eleven_bed(self, mood, style, feel, length):
        """This sample's own music from ElevenLabs (Settings › Music = ElevenLabs), else None (code makes it)."""
        import music_cues
        try:
            if music_cues.music_maker() != "elevenlabs":
                return None
            out = self.path("music", "eleven.mp3")
            res = music_cues.story_bed(mood or "curious, warm", out, length, style=style, feel=feel, seed=self.sample)
            ok, why = music_cues.check_loop(out, want_s=length)
            if not ok and not str(why).startswith("not steady"):     # a sample's piece may grow with the story
                self.log(f"ElevenLabs music for the sample was not usable ({why}): composed in code instead")
                return None
            with open(self.path("music", "eleven.json"), "w") as fh:
                json.dump(res, fh, indent=1)
            return out
        except Exception as e:  # noqa: BLE001 - music always exists: code makes it when ElevenLabs cannot
            self.log(f"ElevenLabs music failed for the sample ({str(e)[:200]}): composed in code instead")
            return None

    PEOPLE_RE = re.compile(r"<(LibraryActor|LibraryRig|FigureActor|FigureRig)\b|castActor\(")

    def _people_motion(self, project, lo, hi):
        """13 Dec 2026 (Horror sample 4: a girl slid across a field with her feet still): before the render, a small
        frame every 0.5 s of the window, the characters' own trace read (LibraryRig), and a person who travels with no
        walk, run, pose or puppet move carrying them stops the render (exit 4, with the times). Only when the project
        draws rig characters; a scan that cannot run here never stops the sample."""
        src = os.path.join(project, "src")
        uses = False
        for root, _dirs, files in os.walk(src):
            for f in files:
                if f.endswith((".tsx", ".ts")):
                    try:
                        with open(os.path.join(root, f), encoding="utf-8") as fh:
                            if self.PEOPLE_RE.search(fh.read()):
                                uses = True
                                break
                    except OSError:
                        continue
            if uses:
                break
        if not uses:
            return None
        import stills_review
        self.progress("building", part=0.9, detail="Checking how the people move")
        rep = stills_review.scan(project, "Sample", self.path("review", "motion"), every=0.5, run=self.run_fn, log=self.log,
                                 frames=list(range(lo, hi + 1, 15)), scale=0.2)
        with open(self.path("review", "motion", "motion.json"), "w") as fh:
            json.dump(rep, fh, indent=1)
        sl = rep.get("slides") or []
        if sl:
            where = "; ".join(f"{x['who']} {x['start_s'] - lo / 30:.1f}-{x['end_s'] - lo / 30:.1f} s of the sample" for x in sl[:6])
            raise Exit(NEEDS, f"A person slides across the floor with their feet still ({where}): move them with their own "
                              "body (motion walk_to / run_to, or a pose or puppet move with x), never by animating the "
                              "SpaceItem's x or a div's left around them; a camera you wrote yourself goes on a div with "
                              "data-camera. Then render again.")
        return rep

    # ---- assets (9 Dec 2026, art first)
    def assets(self, project, pass_no=1):
        """Render the project's `Assets` composition (one frame per main subject, drawn big on its backdrop; the list in
        build/assets.json: [{"name", "ref": "<a reference crop or frame URL>"}]) and put each next to its reference
        picture: assets/passN/<name>.png and passN.md to fill in."""
        st = self.state()
        lst = _load(self.path("build", "assets.json"))
        if not isinstance(lst, list) or not lst or not all(isinstance(a, dict) and a.get("name") for a in lst):
            raise Exit(NEEDS, "Write build/assets.json first: [{\"name\": \"orca\", \"ref\": \"<the reference crop URL>\"}, ...] "
                              "(every main subject, the backdrop and each card template), and an `Assets` composition with one "
                              "frame per entry, in that order, each subject big on its backdrop.")
        need = BEST_ASSET_PASSES if st["quality"] == "best" else FAST_ASSET_PASSES
        self.progress("building", part=0.15 + 0.1 * (pass_no - 1), detail=f"Drawing the main subjects (pass {pass_no} of {need})")
        out = self.path("assets", f"pass{pass_no}")
        import stills_review
        try:
            stills = stills_review.shoot(project, "Assets", list(range(len(lst))), out, run=self.run_fn, log=self.log)
        except SystemExit as e:
            raise Exit(NEEDS, f"The Assets composition did not render: {e}")
        pairs = []
        for i, a in enumerate(lst):
            name = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in str(a["name"]))[:40] or f"asset{i}"
            pair = os.path.join(out, f"{name}.png")
            _side_by_side(a.get("ref"), stills[i] if i < len(stills) else None, pair)
            pairs.append(pair)
        notes = os.path.join(out, f"pass{pass_no}.md")
        if not os.path.exists(notes):
            with open(notes, "w", encoding="utf-8") as fh:
                fh.write(f"# Assets, pass {pass_no}\n\nOpen each picture at full size: the reference on the left, yours on the "
                         "right. Write what is weaker than the reference (shape, anatomy, line, shading, texture, colour, "
                         "detail) and what you change. Change it in the kit, then run the next pass.\n\n")
                for a in lst:
                    fh.write(f"## {a['name']}\n\n- Weak:\n- Change:\n\n")
        st.setdefault("asset_passes", [])
        if pass_no not in st["asset_passes"]:
            st["asset_passes"].append(pass_no)
        st["project"] = project
        self.save_state(st)
        self.share(f"assets{pass_no}", pairs[0]) if pairs else None
        return {"pictures": pairs, "notes": notes,
                "next": "Open every picture, write the notes, improve the subjects in the kit"
                        + (f", then assets --pass {pass_no + 1}." if pass_no < need else ", then build the shots and review.")}

    def _keep_source(self, st):
        """071: keep this sample's project (its source, without node_modules and renders) so it can be improved later.
        Never fails the sample."""
        proj = st.get("project")
        if not proj or not os.path.isdir(proj):
            return None
        try:
            self._stash_audio(proj)
            tgz = self.path("source.tgz")
            r = self.run_fn(["tar", "-czf", tgz, "-C", proj, "--exclude=node_modules", "--exclude=out", "--exclude=build",
                             "--exclude=.cache", "--exclude=dist", "--exclude=*.mp4", "--exclude=./public/*.wav", "--exclude=./src/*.wav", "."], capture_output=True, text=True)
            if getattr(r, "returncode", 1) != 0 or not os.path.exists(tgz):
                self.log("keep source: tar failed")
                return None
            up = self.hub_fn("upload_url", {"file_name": f"sample-{self.sample}-source.tgz", "kind": "sample", "channel_id": st["channel"]})
            put = self.run_fn(["curl", "-sf", "-X", "PUT", "-H", f"Content-Type: {up['contentType']}", "--upload-file", tgz, up["signedUrl"]],
                              capture_output=True, text=True)
            if getattr(put, "returncode", 1) != 0:
                self.log("keep source: upload failed")
                return None
            return self.hub_fn("sample_source_save", {"sample_id": self.sample, "claim_id": st["claim"], "r2_key": up["key"],
                                                       "r2_url": up["publicUrl"]})
        except Exception as e:  # noqa: BLE001
            self.log(f"keep source: {e}")
            return None

    AUDIO_KEEP = ("vo", "sfx", "music", "stems", "master.wav", "mix.wav", "sfx_cues.json", "sound-share.json")

    def _stash_audio(self, proj):
        """9 Dec 2026: the sample's voice and sound go with its project (_sample_audio/), so an improve reuses them
        instead of making them again."""
        dst = os.path.join(proj, "_sample_audio")
        shutil.rmtree(dst, ignore_errors=True)
        os.makedirs(dst, exist_ok=True)
        for name in self.AUDIO_KEEP:
            src = self.path(name)
            if os.path.isdir(src):
                shutil.copytree(src, os.path.join(dst, name), dirs_exist_ok=True)
            elif os.path.isfile(src):
                shutil.copy2(src, os.path.join(dst, name))

    def _restore_audio(self, proj):
        """The parent's voice and sound back into $W; True when its voice and master came back."""
        src = os.path.join(proj, "_sample_audio")
        if not os.path.isdir(src):
            return False
        for name in self.AUDIO_KEEP:
            p = os.path.join(src, name)
            if os.path.isdir(p):
                shutil.copytree(p, self.path(name), dirs_exist_ok=True)
            elif os.path.isfile(p):
                shutil.copy2(p, self.path(name))
        return os.path.isfile(self.path("master.wav"))

    # ---- 110 (18 Dec 2026): checkpoints, so a stopped sample carries on from its last finished step
    RESUME_FILES = ("script.md", "speakers.json", "people.json", "people.ready.json", os.path.join("build", "recipe.json"),
                    os.path.join("build", "assets.json"), os.path.join("build", "fonts.json"), os.path.join("build", "shots.json"),
                    os.path.join("build", "brief.json"), os.path.join("build", "sets.json"), os.path.join("build", "world.json"))

    def checkpoint(self, step, final=False):
        """Keep what this run has finished on the Hub (the sample's source, the same place 071 keeps a finished
        sample's project): the script, the voice and sound (_sample_audio/), the shot list and notes (_resume/), and
        the Remotion project once there is one. A Retry from this step (ytch_studio_sample_resume) starts from it.
        Best effort: a checkpoint that does not go up only means a retry makes that part again."""
        try:
            st = self.state()
            done = st.setdefault("done", [])
            if step not in done:
                done.append(step)
            self.save_state(st)
            proj = st.get("project") if st.get("project") and os.path.isdir(st.get("project")) else None
            base = proj or self.path("checkpoint")
            os.makedirs(base, exist_ok=True)
            self._stash_audio(base)
            rd = os.path.join(base, "_resume")
            shutil.rmtree(rd, ignore_errors=True)
            os.makedirs(rd, exist_ok=True)
            for rel in self.RESUME_FILES:
                src = self.path(rel)
                if os.path.isfile(src):          # flat names: the tar leaves out every folder called build
                    shutil.copy2(src, os.path.join(rd, rel.replace(os.sep, "__")))
            for kind, passes in (("assets", st.get("asset_passes") or []), ("review", st.get("reviews") or [])):
                for n in passes:
                    md = self.path(kind, f"pass{n}", f"pass{n}.md")
                    if os.path.isfile(md):
                        os.makedirs(os.path.join(rd, kind, f"pass{n}"), exist_ok=True)
                        shutil.copy2(md, os.path.join(rd, kind, f"pass{n}", f"pass{n}.md"))
            with open(os.path.join(rd, "resume.json"), "w", encoding="utf-8") as fh:
                json.dump({"sample": self.sample, "done": done, "step": step, "final": bool(final), "project": bool(proj),
                           "asset_passes": st.get("asset_passes") or [], "reviews": st.get("reviews") or [],
                           "silent": bool(st.get("silent")), "at": time.time()}, fh, indent=1)
            tgz = self.path("checkpoint.tgz")
            r = self.run_fn(["tar", "-czf", tgz, "-C", base, "--exclude=node_modules", "--exclude=out", "--exclude=build",
                             "--exclude=.cache", "--exclude=dist", "--exclude=*.mp4", "--exclude=./public/*.wav", "--exclude=./src/*.wav", "."],
                            capture_output=True, text=True)
            if getattr(r, "returncode", 1) != 0 or not os.path.exists(tgz):
                self.log("checkpoint: tar failed")
                return None
            up = self.hub_fn("upload_url", {"file_name": f"sample-{self.sample}-source.tgz", "kind": "sample", "channel_id": st["channel"]})
            put = self.run_fn(["curl", "-sf", "-X", "PUT", "-H", f"Content-Type: {up['contentType']}", "--upload-file", tgz, up["signedUrl"]],
                              capture_output=True, text=True)
            if getattr(put, "returncode", 1) != 0:
                self.log("checkpoint: upload failed")
                return None
            return self.hub_fn("sample_source_save", {"sample_id": self.sample, "claim_id": st["claim"], "r2_key": up["key"],
                                                       "r2_url": up["publicUrl"]})
        except Exception as e:  # noqa: BLE001 - a checkpoint never fails the sample
            self.log(f"checkpoint {step}: {e}")
            return None

    def _resume_setup(self, res, st):
        """110: Retry from this step. The stopped sample's checkpoint (else the first sample of a chain of retries)
        comes back: the script word for word, the voice and sound when they were finished, the shot list, the asset
        and review notes, and the Remotion project in $W/project. Never raises: no checkpoint = the sample is made
        as new, from the same idea and options."""
        out = {"of": res.get("of"), "step": res.get("step"), "auto": bool(res.get("auto")), "done": [], "project": None,
               "script_kept": False, "voice_kept": False, "sound_kept": False, "reviewed": False}
        tmp = self.path("resume-src")
        got = None
        for sid in [x for x in (res.get("of"), res.get("first")) if x]:
            try:
                par = self.hub_fn("sample_source", {"sample_id": sid}) or {}
            except Exception as e:  # noqa: BLE001
                self.log(f"sample_source {sid}: {e}")
                continue
            out["step"] = out["step"] or par.get("stopped_at_step")
            src = par.get("source_url")
            if not src:
                continue
            shutil.rmtree(tmp, ignore_errors=True)
            os.makedirs(tmp, exist_ok=True)
            tgz = self.path("resume-source.tgz")
            r = self.run_fn(["curl", "-sfL", "--max-time", "600", "-o", tgz, src], capture_output=True, text=True)
            if getattr(r, "returncode", 1) != 0 or not os.path.exists(tgz):
                continue
            x = self.run_fn(["tar", "-xzf", tgz, "-C", tmp, "--no-same-owner"], capture_output=True, text=True)
            if getattr(x, "returncode", 1) == 0 and os.path.isfile(os.path.join(tmp, "_resume", "resume.json")):
                got = sid
                break
        if not got:
            out["do"] = ("Retry from this step: the stopped run kept nothing this run can use (it stopped before its first "
                         "checkpoint, or it is an older sample). Make the sample as new, from the same idea and options.")
            return out
        rd = os.path.join(tmp, "_resume")
        meta = _load(os.path.join(rd, "resume.json")) or {}
        out["from"] = got
        out["done"] = [d for d in meta.get("done") or [] if isinstance(d, str)]
        for rel in self.RESUME_FILES:
            p = os.path.join(rd, rel.replace(os.sep, "__"))
            if os.path.isfile(p):
                os.makedirs(os.path.dirname(self.path(rel)) or self.w, exist_ok=True)
                shutil.copy2(p, self.path(rel))
        out["script_kept"] = os.path.isfile(self.path("script.md")) and "voicing" in out["done"]
        audio = self._restore_audio(tmp)
        if os.path.isdir(os.path.join(tmp, "_sample_audio", "vo")) or "voicing" in out["done"]:
            out["voice_kept"] = "voicing" in out["done"] and (os.path.isfile(self.path("vo", "vo.wav")) or st.get("voice_mode") == "none")
        out["sound_kept"] = "sound" in out["done"] and (audio or bool(meta.get("silent")))
        if meta.get("silent"):
            st["silent"] = True
        for kind, key in (("assets", "asset_passes"), ("review", "reviews")):
            passes = [n for n in meta.get(key) or [] if isinstance(n, int)]
            for n in passes:
                md = os.path.join(rd, kind, f"pass{n}", f"pass{n}.md")
                if os.path.isfile(md):
                    os.makedirs(self.path(kind, f"pass{n}"), exist_ok=True)
                    shutil.copy2(md, self.path(kind, f"pass{n}", f"pass{n}.md"))
            st[key] = sorted(set((st.get(key) or []) + passes))
        if meta.get("project"):
            proj = self.path("project")
            shutil.rmtree(proj, ignore_errors=True)
            shutil.copytree(tmp, proj, ignore=shutil.ignore_patterns("_resume"))
            out["project"] = proj
            st["project"] = proj
            out["reviewed"] = bool(st.get("reviews")) and bool(meta.get("final"))
        shutil.rmtree(tmp, ignore_errors=True)
        kept = [w for w, k in (("the script", out["script_kept"]), ("the voice", out["voice_kept"]),
                               ("the sound and music", out["sound_kept"]), ("the visuals so far", bool(out["project"]))) if k]
        out["do"] = ("Retry from this step: the stopped run " + (f"(stopped at {out['step']}) " if out["step"] else "") +
                     "finished " + (", ".join(kept) if kept else "nothing yet") + "; carry on from there and make only what is missing. " +
                     ("script.md is the stopped run's script: keep it word for word (the voice is kept). " if out["script_kept"] else "") +
                     ("`voice` and `sound` return at once with what was kept. " if out["sound_kept"] else
                      "`voice` returns at once with the kept voice. " if out["voice_kept"] else "") +
                     (f"Its project is in {out['project']}: npm install there and go on building in it (the subjects were drawn and "
                      "compared already: no asset passes; the shot list is build/recipe.json). " +
                      ("It was ready to render: one review pass, then render. " if out["reviewed"] else
                       "Finish the shots, review, then render. ") if out["project"] else "") +
                     "Say in the summary that it carried on from the stopped run.")
        return out

    @staticmethod
    def _redo_of(notes):
        """What an improve must make again: the voice (a note about a voice line) and the sound (a note about sound or
        music). Everything else keeps the parent's."""
        voice = sound = False
        for n in notes or []:
            t = str((n or {}).get("text") or "").lower()
            if t.startswith("voice line") or "voice line:" in t[:40]:
                voice = True
            if (n or {}).get("kind") == "sound":
                sound = True
            heard = ref_compare.heard(t)      # 1 Jan 2027: no kind buttons, a shot's note may ask for a sound too
            voice, sound = voice or heard["voice"], sound or heard["sound"]
        return {"voice": voice, "sound": sound or voice}

    def _asset_gate(self, st):
        if st.get("improve"):
            return                      # 071: the subjects are the parent's; only the notes change
        if (st.get("resume") or {}).get("project") and st.get("asset_passes"):
            return                      # 110: the stopped run drew and compared them; its project is here
        need = BEST_ASSET_PASSES if st["quality"] == "best" else FAST_ASSET_PASSES
        if (st.get("floor") or {}).get("project"):
            need = 1                    # 073: the floor's subjects are already approved; check the new ones once
        done = [p for p in st.get("asset_passes", []) if _notes_written(self.path("assets", f"pass{p}", f"pass{p}.md"))]
        if len(done) < need:
            raise Exit(NEEDS, f"Draw the main subjects first and compare them with the reference {need} time(s) "
                              f"(asset passes with notes: {sorted(done) or 'none'}): assets --pass N, then write passN.md.")

    # ---- render
    @staticmethod
    def _computer_failed(ans):
        """Render on = a computer (the person's choice): it could not render, and the cloud is never used instead."""
        return Exit(FAIL, ans.get("message") or ans.get("error") or "The computer you chose to render on could not render this sample.",
                    suggestion=ans.get("suggestion") or "Turn on the computer and open its render agent, or choose Render on › Cloud, then Make sample.")

    def render(self, project, vertical=False):
        st = self.state()
        need = 1 if (st.get("improve") or (st.get("resume") or {}).get("reviewed")) else (BEST_PASSES if st["quality"] == "best" else FAST_PASSES)
        st["project"] = project
        self.save_state(st)
        done = [p for p in st.get("reviews", []) if _notes_written(self.path("review", f"pass{p}", f"pass{p}.md"))]
        if len(done) < need:
            raise Exit(NEEDS, f"A {'Best' if need > 1 else 'Fast'} sample looks at its frames {need} time(s) before it renders "
                              f"(passes with notes: {sorted(done) or 'none'}). Run review --pass N and write passN.md.")
        # 8 Dec 2026 (reference first): the shot and set checks are advice for a sample, never a gate; the person
        # judges the sample and the Guide's Style is the brief. A text out of its box is still worth fixing.
        last = max(done)
        if os.path.isfile(self.path("build", "shots.json")):
            chk = self.run_fn(py("shot_check.py", self.path("build", "shots.json"), "--stills", self.path("review", f"pass{last}")),
                              capture_output=True, text=True)
            if getattr(chk, "returncode", 0) != 0:
                self.log("Shot check (advice, not a gate):\n" + (getattr(chk, "stdout", "") or "")[-1500:])
        self._depth(project, st)
        self._space3d(project, st, self.path("review", f"pass{last}"))
        lo, hi = self.window()
        self._people_motion(project, lo, hi)
        self.checkpoint("building", final=True)
        self.progress("rendering")
        cmd = py("render_job.py", "bundle", "--project", project, "--composition", "Sample", "--frames", f"{lo}-{hi}",
                 "--quality", st["quality"], "--out", self.path("bundle.tgz"), "--json", self.path("render.json"),
                 "--stats", self.path("stats", "bundle.json"))
        if vertical:
            cmd.append("--vertical")
        if not st.get("silent"):
            cmd += ["--audio", self.path("master.wav")]
        self.sh(cmd, what="bundle")
        r = self.run_fn(py("render_job.py", "create", "--bundle", self.path("bundle.tgz"), *self.tool_flags(st),
                           "--channel", st["channel"], "--guide-version", st["guide_version"], "--json", self.path("job.json"),
                           "--stats", self.path("stats", "upload.json")), capture_output=True, text=True)
        if r.returncode == STOP:
            raise Exit(STOP, "rendering: stopped.")
        if r.returncode == 11:
            raise self._computer_failed(_load(self.path("job.json")) or {})
        if r.returncode not in (0, 10):
            raise Exit(1, f"render_job create failed (exit {r.returncode}): {(r.stdout or '')[-400:]}")
        job = (_load(self.path("job.json")) or {}).get("job_id")
        st["job"] = job
        moved = False
        if r.returncode == 0:
            w = self.run_fn(py("render_job.py", "wait", "--job", job, *self.tool_flags(st), "--download", self.path("sample.mp4"),
                               "--json", self.path("wait.json"), "--stats", self.path("stats", "wait.json")),
                            capture_output=True, text=True)
            if w.returncode == STOP:
                raise Exit(STOP, "rendering: stopped.")
            if w.returncode == 0:
                bad = self.tiled_fn(self.path("sample.mp4"))
                if not bad:
                    st["where"], st["output_key"] = "agent", (_load(self.path("wait.json")) or {}).get("output_key")
                    self.save_state(st)
                    return {"where": "agent", "mp4": self.path("sample.mp4")}
                # 4 Dec 2026: a render agent older than 1.2.0 draws a 2.5D Depth sample in several tabs of one browser
                # and the frames come out as a repeated grid. This renderer (one tab per browser) renders it again.
                st["tiled_on_computer"] = len(bad)
                self.log(f"the computer's sample came out tiled ({len(bad)} checked frames, first at {bad[0]['t']} s); "
                         "rendering the same bundle in the cloud. Update the render agent on the computer.")
            elif w.returncode == 11:
                ans = _load(self.path("wait.json")) or {}
                if not _upload_failure(ans):
                    raise self._computer_failed(ans)
                # 3 Dec 2026: the computer RENDERED the sample but could not upload it (storage answered 500):
                # render the same bundle here instead of failing a sample that is otherwise done.
                self.log("the computer rendered but could not upload; rendering the same bundle in the cloud")
            if w.returncode not in (0, 10, 11):
                raise Exit(1, f"render_job wait failed (exit {w.returncode}): {(w.stdout or '')[-400:]}")
            moved = True
        for attempt in (1, 2):
            cmd = py("render_job.py", "render-here", "--bundle", self.path("bundle.tgz"), "--out", self.path("sample.mp4"),
                     *self.tool_flags(st), "--remotion-dir", project, "--stats", self.path("stats", "render.json"))
            if moved:
                cmd.append("--moved")
            h = self.run_fn(cmd, capture_output=True, text=True)
            if h.returncode == STOP:
                raise Exit(STOP, "rendering: stopped.")
            if h.returncode == 0:
                break
            if attempt == 2:
                raise Exit(FAIL, "The render failed twice: " + ((h.stdout or "") + (h.stderr or "")).strip()[-300:],
                           suggestion="Make sample again; if it repeats, tell Claude in the Studio chat what the sample should show.")
            self.log("render-here failed once; trying again")
        st["where"], st["moved"] = "cloud", moved
        self.save_state(st)
        return {"where": "cloud", "moved": moved, "mp4": self.path("sample.mp4")}

    # ---- check
    def check(self):
        st = self.state()
        self.progress("checking")
        mp4 = self.path("sample.mp4")
        cmd = py("reference.py", "qc", mp4, "--episode", self.path("claim.json"), "--recipe", self.path("build", "recipe.json"))
        if st.get("silent"):
            cmd += ["--no-audio"]
        else:
            self.sh(py("measure.py", "audio", mp4, "--json", self.path("audio.json")), ok=(0, 1), what="audio")
            cmd += ["--audio", self.path("audio.json")]
        if st["voice_mode"] == "none":
            cmd += ["--narration", "none"]
        else:
            cmd += ["--words", self.path("vo", "timeline.json"), "--narration", "planned", "--vo-stem", self.path("stems", "vo.wav")]
        if os.path.exists(self.path("sfx_cues.json")):
            cmd += ["--cues", self.path("sfx_cues.json")]
        cmd += ["--json", self.path("safety.json")]
        r = self.run_fn(cmd, capture_output=True, text=True)
        rep = _load(self.path("safety.json")) or {}
        speech = rep.get("speech") or {}
        if st["voice_mode"] != "none" and speech.get("speech_present") is False:
            raise Exit(FAIL, f"No voiceover in the final mix: {speech.get('lines_voiced', 0)} of {speech.get('lines', 0)} lines are heard.",
                       suggestion="Make sample again; if it repeats, pick another voice.")
        if r.returncode != 0:
            # the fix (a new mix or a new render) takes longer than the check's quiet limit: say so on the panel, as
            # "building", so the Hub waits for it instead of stopping the sample
            try:
                self.progress("building", detail="Fixing what the check found, then rendering again")
            except Exit as e:
                if e.code == STOP:
                    raise
            raise Exit(NEEDS, "A safety gate failed; fix it once (the mix: sound again; the picture: the project, then render) "
                              "and check again. While you fix it, report every few minutes: python3 tools/sample_run.py step "
                              f"{self.sample} building --detail \"Fixing …\". " + (r.stdout or "")[-600:], report=rep)
        return {"ok": True, "speech": speech, "seconds": rep.get("duration_s")}

    # ---- wordless: the person's note (or the Guide) asks for no voice at all, after start
    def wordless(self, reason):
        st = self.state()
        if st["voice_mode"] == "none":
            return {"voice": "none", "wordless": st.get("wordless")}
        why = _wordless_reason((_load(self.path("claim.json")) or {}).get("snapshot"), st.get("idea"))
        if not why and not (reason or "").strip():
            raise Exit(NEEDS, "Say why the sample has no voice: --reason \"<the Guide's or the person's words>\".")
        st.update(voice_asked=st["voice_mode"], voice_mode="none", wordless=why or reason.strip()[:300])
        self.save_state(st)
        return {"voice": "none", "wordless": st["wordless"], "voice_asked": st["voice_asked"]}

    # ---- save / fail / stop
    def save(self, title, summary, script_text=None):
        st = self.state()
        self.progress("uploading")
        if st.get("where") == "agent" and st.get("output_key"):
            key = st["output_key"]
        else:
            up = self.hub_fn("upload_url", {"file_name": f"sample-{self.sample}.mp4", "kind": "sample", "channel_id": st["channel"]})
            self.sh(["curl", "-sf", "-X", "PUT", "-H", f"Content-Type: {up['contentType']}", "--upload-file", self.path("sample.mp4"),
                     up["signedUrl"]], what="upload")
            key = up["key"]
        self.sh(py("sample_timings.py", "collect", self.path("stats"), "--json", self.path("timings.json")), what="timings")
        self.progress("uploading", part=1, detail="Saving")
        rep = _load(self.path("safety.json")) or {}
        qc = rep.get("speech") or ({"narration": "none"} if st["voice_mode"] == "none" else {})
        if st.get("wordless"):
            qc = dict(qc, narration="none", wordless=True, wordless_reason=st["wordless"][:300], voice_asked=st.get("voice_asked"))
        if script_text is None:
            p = self.path("script.md")
            script_text = open(p, encoding="utf-8").read() if os.path.exists(p) else ""
        if not script_text.strip() and st["voice_mode"] == "none":
            script_text = "(No spoken lines: a wordless sample.)"
        # 9 Dec 2026: a font the Guide names that could not be loaded never fails the sample: the person is told
        fonts = [f for f in (_load(self.path("build", "fonts.json")) or []) if isinstance(f, dict) and f.get("family") and not f.get("loaded")]
        if fonts:
            note = "Font: " + "; ".join(f"{f['family']} could not be loaded" + (f", {f['used_instead']} was used instead" if f.get("used_instead") else "")
                                        for f in fonts) + ". "
            summary = note + summary
            qc = dict(qc, font_warnings=[f["family"] for f in fonts])
        body = {"sample_id": self.sample, "claim_id": st["claim"], "r2_key": key,
                "duration_s": rep.get("duration_s") or _probe(self.path("sample.mp4")), "title": title[:120],
                "script": script_text[:20000], "summary": summary[:2000], "qc": qc,
                "timings": _load(self.path("timings.json")) or {}, "render_job_id": st.get("job")}
        try:
            self.hub_fn("sample_save", body)
        except RuntimeError as e:
            m = str(e)
            if "cancelled" in m or "Another run" in m:
                raise Exit(STOP, m)
            raise Exit(NEEDS, f"sample_save refused: {m}")
        if st.get("space_3d") and st.get("project"):       # the next videos make another world than this one
            import space_3d
            last = self.path("review", f"pass{max(st.get('reviews') or [1])}")
            space_3d.keep(st["channel"], title, space_3d.sign(st["project"], _load(self.path("build", "world.json")), space_3d.stills_in(last)),
                          sample_id=self.sample, hub_fn=self.hub_fn)
        self._keep_source(st)
        total = round(time.time() - st.get("started", time.time()))
        where = "your computer" if st.get("where") == "agent" else ("the cloud (moved)" if st.get("moved") else "the cloud")
        self.hub_fn("finish_run", {"run_id": st["run"], "result": f"Sample {self.sample} ready: {title}, {body['duration_s']} s, "
                                   f"Guide v{st['guide_version']}, {total} s in all ({where}, {QUALITY_WORDS.get(st['quality'])})."})
        shutil.rmtree(self.w, ignore_errors=True)
        return {"saved": True, "r2_key": key}

    def fail(self, error, suggestion):
        st = self.state()
        try:
            self.hub_fn("sample_fail", {"sample_id": self.sample, "claim_id": st["claim"], "error": error[:500],
                                        "suggestion": suggestion[:500]})
        except RuntimeError as e:
            if "cancelled" in str(e):
                return self.stop("fail", str(e))
            raise
        self.hub_fn("finish_run", {"run_id": st["run"], "error": error[:500]})
        shutil.rmtree(self.w, ignore_errors=True)
        return {"failed": True}

    def stop(self, at, why=None):
        st = self.state()
        self.hub_fn("finish_run", {"run_id": st["run"], "result": f"Sample {self.sample}: stopped at {at} — "
                                   f"{why or 'cancelled by a person or a newer run took over'}; nothing saved."})
        shutil.rmtree(self.w, ignore_errors=True)
        return {"stopped": True}


def _hub(tool, args):
    import sfx
    return sfx.hub(tool, args)


def _wordless_reason(snap, idea):
    sys.path.insert(0, HERE)
    import reference
    try:
        return reference.wordless_reason(snap if isinstance(snap, dict) else {}, idea if isinstance(idea, str) else None)
    except Exception:  # noqa: BLE001 - never blocks a sample
        return None


def _load(p):
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _vo_length(timeline):
    t = _load(timeline)
    if not t:
        return None
    for k in ("duration_s", "end_s", "length_s"):
        if isinstance(t.get(k), (int, float)):
            return float(t[k])
    ends = [float(x.get("end_s", x.get("end", 0))) for x in (t.get("lines") or t.get("clips") or []) if isinstance(x, dict)]
    return max(ends) if ends else None


def _probe(mp4):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4],
                           capture_output=True, text=True, timeout=60)
        return round(float(r.stdout.strip()), 2)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _side_by_side(ref_url, mine, out, h=540):
    """The reference picture (left) next to our still (right), each scaled to the same height; a missing one is a grey
    panel with a word on it. Never raises."""
    try:
        import cv2
        import numpy as np
        import urllib.request

        def panel(img, word):
            if img is None:
                img = np.full((h, int(h * 16 / 9), 3), 60, np.uint8)
                cv2.putText(img, word, (30, h // 2), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (200, 200, 200), 3)
                return img
            return cv2.resize(img, (max(1, int(img.shape[1] * h / img.shape[0])), h))
        ref = None
        if isinstance(ref_url, str) and ref_url.startswith("https://"):
            try:
                data = urllib.request.urlopen(ref_url, timeout=30).read()
                ref = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            except Exception:  # noqa: BLE001 - a missing reference picture only shows as a grey panel
                ref = None
        me = cv2.imread(mine) if mine and os.path.exists(mine) else None
        row = np.hstack([panel(ref, "no reference"), np.full((h, 12, 3), 255, np.uint8), panel(me, "not drawn")])
        cv2.imwrite(out, row)
    except Exception as e:  # noqa: BLE001
        print(f"side-by-side failed for {out}: {e}", file=sys.stderr)


def _notes_written(p):
    """A review pass counts once its notes say something under every frame ("- Weak:" filled in)."""
    try:
        text = open(p, encoding="utf-8").read()
    except OSError:
        return False
    weak = [ln for ln in text.splitlines() if ln.strip().startswith("- Weak:")]
    return bool(weak) and all(len(ln.split(":", 1)[1].strip()) >= 3 for ln in weak)


def main(argv=None, runner=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start")
    p.add_argument("sample")
    p.add_argument("--session-url")
    p = sub.add_parser("step")
    p.add_argument("sample")
    p.add_argument("step")
    p.add_argument("--part", type=float)
    p.add_argument("--detail")
    p = sub.add_parser("voice")
    p.add_argument("sample")
    p.add_argument("--model")
    p = sub.add_parser("sound")
    p.add_argument("sample")
    p.add_argument("--music-mood")
    p.add_argument("--music-style", help="this sample's music in a sentence (its place, era, instruments, what it carries)")
    p.add_argument("--feel")
    p = sub.add_parser("review")
    p.add_argument("sample")
    p.add_argument("--project", required=True)
    p.add_argument("--pass", dest="pass_no", type=int, default=1)
    p.add_argument("--count", type=int, default=8)
    p = sub.add_parser("assets")
    p.add_argument("sample")
    p.add_argument("--project", required=True)
    p.add_argument("--pass", dest="pass_no", type=int, default=1)
    p = sub.add_parser("render")
    p.add_argument("sample")
    p.add_argument("--project", required=True)
    p.add_argument("--vertical", action="store_true")
    p = sub.add_parser("check")
    p.add_argument("sample")
    p = sub.add_parser("save")
    p.add_argument("sample")
    p.add_argument("--title", required=True)
    p.add_argument("--summary", required=True)
    p = sub.add_parser("wordless")
    p.add_argument("sample")
    p.add_argument("--reason", default="")
    p = sub.add_parser("fail")
    p.add_argument("sample")
    p.add_argument("--error", required=True)
    p.add_argument("--suggestion", required=True)
    p = sub.add_parser("stop")
    p.add_argument("sample")
    p.add_argument("--at", required=True)
    a = ap.parse_args(argv)
    r = runner or Runner(a.sample)
    try:
        if a.cmd == "start":
            out = r.start(a.session_url)
        elif a.cmd == "step":
            r.progress(a.step, a.part, a.detail)
            out = {"ok": True}
        elif a.cmd == "voice":
            out = r.voice(a.model)
        elif a.cmd == "sound":
            out = r.sound(a.music_mood, a.feel, a.music_style)
        elif a.cmd == "review":
            out = r.review(os.path.abspath(a.project), a.pass_no, a.count)
        elif a.cmd == "assets":
            out = r.assets(os.path.abspath(a.project), a.pass_no)
        elif a.cmd == "render":
            out = r.render(os.path.abspath(a.project), a.vertical)
        elif a.cmd == "check":
            out = r.check()
        elif a.cmd == "save":
            out = r.save(a.title, a.summary)
        elif a.cmd == "wordless":
            out = r.wordless(a.reason)
        elif a.cmd == "fail":
            out = r.fail(a.error, a.suggestion)
        else:
            out = r.stop(a.at)
        print(json.dumps(out, indent=1, default=str))
        return 0
    except Exit as e:
        print(json.dumps({"exit": e.code, "message": e.message, **{k: v for k, v in e.extra.items() if k != "out"}}, indent=1, default=str))
        return e.code


if __name__ == "__main__":
    sys.exit(main())
