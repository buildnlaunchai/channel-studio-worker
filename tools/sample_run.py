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
    python3 tools/sample_run.py save <sample> --title "…" --summary "…" [--lessons $W/lessons.json]   # upload, timings, sample_save, finish
    python3 tools/sample_run.py fail <sample> --error "…" --suggestion "…"          # sample_fail, finish
    python3 tools/sample_run.py stop <sample> --at <step>            # a person cancelled / a newer run took over

$W = work/sample-<sample> (the run's folder; deleted by save, fail and stop).

Exit codes (every subcommand):
    0  done, go on
    3  STOP: a person cancelled, or a newer run took over -> `stop` (never save, never fail)
    4  the step needs you (printed: e.g. voices to design, a script problem to fix); fix it and run the step again
    5  the sample cannot be made -> `fail` with the printed error and suggestion
    1  this tool broke (a bug or a missing file): read the message
6 Dec 2026 (Hub 063): a sample is about 60 s. A NEW VERSION of a sample (claim sample.revision: the version the person
reviewed and their comments) unpacks that version's source into $W/previous/ and draws each marked comment on its frame
($W/marks/c<N>.png); render keeps this version's source and save sends it (qc.source_url) with what you learned from
the comments ($W/lessons.json: [{"area": "look|shots|sound|voice|text|pacing|story", "text": "…"}] -> qc.lessons).

The quality option: draft = Fast (720p, about 10 minutes), best = Best (1080p, about 35 minutes, two
still-review passes before the render; tools/stills_review.py), final = 1080p without the review.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
STOP, NEEDS, FAIL = 3, 4, 5
BEST_PASSES = 2
FAST_PASSES = 1          # 3 Dec 2026: a Fast sample looks at its frames once too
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
        self.save_state(st)
        self.sh(py("reference.py", "snapshot", self.path("claim.json"), "--json", self.path("guide.json")), what="snapshot")
        self.run_fn(py("eleven_tts.py", "voices", "--sync"), capture_output=True, text=True)      # never blocks
        cast = self.run_fn(py("characters.py", "fetch", st["channel"], "--guide", self.path("claim.json"),
                              "--out", self.path("characters.json")), capture_output=True, text=True)
        if cast.returncode != 0:
            self.log("characters.py fetch failed: the clip has silhouettes or no one on screen")
        # 052: the channel's accepted Character style (every person Claude draws follows it); none = design from the story
        style = None
        try:
            style = self.hub_fn("character_style_get", {"channel_id": st["channel"]})
        except Exception as e:  # noqa: BLE001 - an older Hub: no style
            self.log(f"character_style_get: {e}")
        with open(self.path("character_style.json"), "w", encoding="utf-8") as fh:
            json.dump(style, fh, indent=1)
        rev = self._revision(s.get("revision"))
        if rev:
            st["revision"] = {"version": rev["version"], "from_version": rev["from_version"], "comments": len(rev["comments"])}
        import toolchain
        import depth_look
        st["can_3d"] = toolchain.can_3d(claim)
        st["look_depth"] = depth_look.look_of(claim)          # Look: 2.5D Depth (contract 29), default off
        self.save_state(st)
        return {"w": self.w, "run": run_id, "quality": st["quality"], "quality_words": QUALITY_WORDS.get(st["quality"]),
                "voice": st["voice_mode"], "sfx": bool(o.get("sfx", True)), "music": bool(o.get("music", True)),
                "idea": st["idea"], "reuse": bool(st["reuse"]), "can_3d": st["can_3d"],
                "look_depth": st["look_depth"],
                **({"depth": "Look: 2.5D Depth is ON: give every recipe shot a `depth` block (tools/depth_look.py check), build every "
                             "scene in a real 3D space with <DepthSpace> (CLAUDE.md › Look: 2.5D Depth, the real camera: a real camera "
                             "move per shot, things at their own depth, a real floor, no foreground crossing by rule; the older "
                             "<DepthStage> with <DepthPlane>s still works), light library people with <LitFigure> and finish with "
                             "<DepthFinish> (pipeline/motion/README.md › Look: 2.5D Depth)."}
                   if st["look_depth"] else {}),
                "places": self._places(st["channel"], st.get("options")),
                "character_style": (f"Character style v{style.get('version')} is accepted for this channel: every person YOU draw "
                                    "follows it exactly ($W/character_style.json: spec.summary, traits, palette, rules, and spec.svg "
                                    "= the accepted sheet's drawing code; reuse its body-part groups as your model). New people, same style."
                                    if isinstance(style, dict) and style.get("spec") else
                                    "No Character style for this channel: design the people from the Guide's Look and the story."),
                **({"revision": rev} if rev else {}),
                "review_passes": BEST_PASSES if st["quality"] == "best" else FAST_PASSES,
                "checks": "Before render: `python3 tools/shot_check.py $W/build/shots.json --stills <review dir>` must pass "
                          "(CLAUDE.md › Snowy Studio, 3 Dec 2026: shot sizes, the main person up close, people facing who "
                          "they talk to, no empty or washed-out frames, props in hands).",
                "files": {"claim": self.path("claim.json"), "guide": self.path("guide.json"), "character_style": self.path("character_style.json"),
                          "characters": self.path("characters.json"), "script": self.path("script.md"),
                          "recipe": self.path("build", "recipe.json"), "sfx_cues": self.path("sfx", "cues.json")}}

    def _revision(self, revision):
        """063: a new version of a sample. Writes $W/revision.json (the comments), unpacks the reviewed version's source
        into $W/previous/ (when it was kept) and draws each marked comment on its frame ($W/marks/c<N>.png). Never fails:
        a missing source means you build the scenes again from its script and summary."""
        if not isinstance(revision, dict):
            return None
        comments = revision.get("comments") or []
        out = {"version": revision.get("version"), "from_version": revision.get("from_version"),
               "from_url": revision.get("from_url"), "keep_script": revision.get("keep_script", True),
               "from_script": self.path("previous_script.md"), "comments": [], "previous": None, "warnings": []}
        with open(self.path("previous_script.md"), "w", encoding="utf-8") as fh:
            fh.write(revision.get("from_script") or "")
        src = revision.get("from_source_url")
        if src:
            tgz = self.path("previous.tgz")
            r = self.run_fn(["curl", "-sfL", "-o", tgz, src], capture_output=True, text=True)
            if getattr(r, "returncode", 1) == 0 and os.path.exists(tgz):
                os.makedirs(self.path("previous"), exist_ok=True)
                t = self.run_fn(["tar", "-xzf", tgz, "-C", self.path("previous")], capture_output=True, text=True)
                if getattr(t, "returncode", 1) == 0:
                    out["previous"] = self.path("previous")
            if not out["previous"]:
                out["warnings"].append("the reviewed version's source could not be fetched: build its scenes again from its script")
        else:
            out["warnings"].append("the reviewed version kept no source (an older sample): build its scenes again from its script")
        import review_media
        os.makedirs(self.path("marks"), exist_ok=True)
        for n, c in enumerate(comments, 1):
            a = c.get("annotation") or {}
            item = {"n": n, "at_s": c.get("at_seconds"), "end_s": c.get("end_seconds"), "kind": (c.get("details") or {}).get("kind"),
                    "body": c.get("body"), "files": (c.get("details") or {}).get("files") or [], "scope": (c.get("details") or {}).get("scope")}
            box = a.get("rect") if isinstance(a.get("rect"), dict) else None
            point = {"x": a["x"], "y": a["y"]} if not box and isinstance(a.get("x"), (int, float)) and isinstance(a.get("y"), (int, float)) else None
            if (box or point) and out["from_url"] and c.get("at_seconds") is not None:
                try:
                    raw = review_media.grab_frame(out["from_url"], float(c["at_seconds"]), self.path("marks", f"raw{n}.png"))
                    item["marked_frame"] = review_media.draw_mark(raw, self.path("marks", f"c{n}.png"), box=box, point=point, label=f"#{n}")
                except Exception as e:  # noqa: BLE001 - only a warning: the words still say what to change
                    out["warnings"].append(f"comment #{n}: its frame could not be drawn ({e})")
            out["comments"].append(item)
        with open(self.path("revision.json"), "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1)
        out["file"] = self.path("revision.json")
        out["do"] = ("A NEW VERSION (tasks/studio-sample.md › A new version): start from $W/previous/ (the reviewed version's "
                     "project), change ONLY what each comment asks (look at $W/marks/c<N>.png first), keep the script unless a "
                     "comment asks to change words, then review, render and save with $W/lessons.json (what the comments "
                     "teach for every later video).")
        return out

    def _places(self, channel, options=None):
        """3 Dec 2026: how this sample makes its sets. Nothing is kept or reused from other samples or videos; Claude
        designs every set in code unless an admin's Compare (or the channel's set maker, with Paid models on) names a
        paid maker (set_maker.py make; exit 4 = draw it in code)."""
        o = options or {}
        maker = o.get("set_maker") if o.get("set_maker") in ("recraft_vector", "flux2", "nano_banana", "openai") else "claude"
        do = ("SET DESIGN before any scene (CLAUDE.md › Snowy Studio, 3 Dec 2026): write $W/build/brief.json "
              "(tools/art_brief.py check) and $W/build/sets.json (every set of this sample, its scenes and framings, "
              "15+ specific objects over 3+ layers for a main set, its key light), pass `python3 tools/set_design.py check "
              "$W/build/sets.json`, draw each set in code in layers, shoot set-<key>-wide/-medium/-close stills, pass "
              "`python3 tools/set_design.py stills <dir>`, then build the scenes. Nothing from earlier samples or videos is "
              "reused. Blur, haze and rim light are your call per shot. Story events (fire, water, cracks) are drawn by you "
              "with the story.tsx blocks.")
        if maker != "claude":
            do += (f" This sample's set maker is {maker} (an admin's compare): make each set's still back with "
                   f"`python3 tools/set_maker.py make <channel> --maker {maker} --key <set> --prompt-file … --sample {self.sample} "
                   "--out <kit>/public/places/<key>` (exit 4 = draw it in code), cut it with place_cut.py, then the same checks.")
        return {"maker": maker, "do": do}

    # ---- voice
    def voice(self, model=None):
        st = self.state()
        self.progress("voicing", detail="No voice" if st["voice_mode"] == "none" else None)
        if st["voice_mode"] == "none":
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
        return {"vo": self.path("vo", "vo.wav"), "timeline": self.path("vo", "timeline.json"), "clips": self.path("vo", "clips.json")}

    # ---- sound
    def sound(self, music_mood=None, feel=None):
        st = self.state()
        o = st["options"]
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
            plan = {"scenes": [{"id": "S1", "start_s": 0, "end_s": round(length, 2), "energy": 3,
                                "music_cue": music_mood or "curious, warm"}]}
            with open(self.path("music", "plan.json"), "w") as fh:
                json.dump(plan, fh)
            t0 = time.time()
            self.sh(py("music.py", "compose", "--plan", self.path("music", "plan.json"), "--length", round(length + 1.5, 2),
                       "--out", self.path("music", "bed.wav")), what="music compose")
            self.sh(py("sample_timings.py", "mark", self.path("stats"), "music", "--seconds", round(time.time() - t0, 1)), what="mark")
            music = self.path("music", "bed.wav")
        has_vo = st["voice_mode"] != "none"
        if not (has_vo or music or cues):
            st["silent"] = True
            self.save_state(st)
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

    def review(self, project, pass_no=1, count=8):
        st = self.state()
        self._depth(project, st)
        lo, hi = self.window()
        self.progress("building", part=0.6 + 0.15 * (pass_no - 1), detail=f"Looking at the frames (pass {pass_no} of {BEST_PASSES})")
        out = self.path("review", f"pass{pass_no}")
        self.sh(py("stills_review.py", "shoot", "--project", project, "--composition", "Sample", "--frames", f"{lo}-{hi}",
                   "--recipe", self.path("build", "recipe.json"), "--count", count, "--out", out, "--pass", pass_no),
                what="stills review")
        # Snowy Studio: the same stills next to the Guide's pictures and the reference frames (never blocks)
        self.run_fn(py("ref_review.py", "run", "--stills", out, "--guide", self.path("claim.json"), "--out", os.path.join(out, "ref")),
                    capture_output=True, text=True)
        self.share(f"stills{pass_no}", os.path.join(out, "sheet.png"))
        st.setdefault("reviews", [])
        if pass_no not in st["reviews"]:
            st["reviews"].append(pass_no)
        self.save_state(st)
        return {"sheet": os.path.join(out, "sheet.png"), "notes": os.path.join(out, f"pass{pass_no}.md"),
                "reference_sheet": os.path.join(out, "ref", "sheet.png"), "reference_notes": os.path.join(out, "ref", "ref-notes.md"),
                "check": _load(os.path.join(out, "check.json")),
                "next": "Open the sheet and every still, write the notes, fix the project"
                        + (f", then review --pass {pass_no + 1}." if pass_no < BEST_PASSES else ", then render.")}

    # ---- render
    @staticmethod
    def _computer_failed(ans):
        """Render on = a computer (the person's choice): it could not render, and the cloud is never used instead."""
        return Exit(FAIL, ans.get("message") or ans.get("error") or "The computer you chose to render on could not render this sample.",
                    suggestion=ans.get("suggestion") or "Turn on the computer and open its render agent, or choose Render on › Cloud, then Make sample.")

    def render(self, project, vertical=False):
        st = self.state()
        need = BEST_PASSES if st["quality"] == "best" else FAST_PASSES
        done = [p for p in st.get("reviews", []) if _notes_written(self.path("review", f"pass{p}", f"pass{p}.md"))]
        if len(done) < need:
            raise Exit(NEEDS, f"A {'Best' if need > 1 else 'Fast'} sample looks at its frames {need} time(s) before it renders "
                              f"(passes with notes: {sorted(done) or 'none'}). Run review --pass N and write passN.md.")
        for f, tool, what in ((self.path("build", "sets.json"), "set_design.py", "set design"),
                              (self.path("build", "shots.json"), "shot_check.py", "shot check")):
            if not os.path.isfile(f):
                raise Exit(NEEDS, f"Write {f} and pass tools/{tool} before rendering ({what}, CLAUDE.md › Snowy Studio, 3 Dec 2026).")
        last = max(done)
        chk = self.run_fn(py("shot_check.py", self.path("build", "shots.json"), "--stills", self.path("review", f"pass{last}")),
                          capture_output=True, text=True)
        if getattr(chk, "returncode", 0) != 0:
            raise Exit(NEEDS, "The shot check found mistakes; fix the shots, review again, then render:\n"
                       + (getattr(chk, "stdout", "") or "")[-1500:])
        sd = self.run_fn(py("set_design.py", "check", self.path("build", "sets.json")), capture_output=True, text=True)
        if getattr(sd, "returncode", 0) != 0:
            raise Exit(NEEDS, "The set design check found mistakes; fix sets.json and the sets, then render:\n"
                       + (getattr(sd, "stdout", "") or "")[-1500:])
        self._depth(project, st)
        lo, hi = self.window()
        self.progress("rendering")
        cmd = py("render_job.py", "bundle", "--project", project, "--composition", "Sample", "--frames", f"{lo}-{hi}",
                 "--quality", st["quality"], "--out", self.path("bundle.tgz"), "--json", self.path("render.json"),
                 "--stats", self.path("stats", "bundle.json"))
        if vertical:
            cmd.append("--vertical")
        if not st.get("silent"):
            cmd += ["--audio", self.path("master.wav")]
        self.sh(cmd, what="bundle")
        self._keep_source(project)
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
    def _keep_source(self, project):
        """063: this version's project (without node_modules and build output), so the next version starts from it."""
        tgz = self.path("source.tgz")
        r = self.run_fn(["tar", "-czf", tgz, "--exclude=node_modules", "--exclude=.cache", "--exclude=out", "--exclude=build",
                         "--exclude=dist", "--exclude=*.mp4", "--exclude=*.wav", "-C", project, "."], capture_output=True, text=True)
        st = self.state()
        if getattr(r, "returncode", 1) == 0 and os.path.exists(tgz) and os.path.getsize(tgz) < 200 * 1024 * 1024:
            st["source_tgz"] = tgz
        else:
            self.log("the project source could not be kept: the next version builds its scenes again")
            st.pop("source_tgz", None)
        self.save_state(st)

    def _send_source(self, st):
        """Upload the kept source (kind=sample) -> its URL, or None (only a warning)."""
        tgz = st.get("source_tgz")
        if not tgz or not os.path.exists(tgz):
            return None
        try:
            up = self.hub_fn("upload_url", {"file_name": f"smp-{self.sample}-source.tgz", "kind": "sample", "channel_id": st["channel"]})
            r = self.run_fn(["curl", "-sf", "-X", "PUT", "-H", f"Content-Type: {up['contentType']}", "--upload-file", tgz, up["signedUrl"]],
                            capture_output=True, text=True)
            return up.get("publicUrl") if getattr(r, "returncode", 1) == 0 else None
        except Exception as e:  # noqa: BLE001
            self.log(f"the source was not kept: {e}")
            return None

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

    # ---- save / fail / stop
    def save(self, title, summary, script_text=None, lessons_path=None):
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
        qc = dict(rep.get("speech") or ({"narration": "none"} if st["voice_mode"] == "none" else {}))
        src = self._send_source(st)
        if src:
            qc["source_url"] = src
        lessons = _lessons(lessons_path or self.path("lessons.json"))
        if lessons:
            qc["lessons"] = lessons
        if script_text is None:
            p = self.path("script.md")
            script_text = open(p, encoding="utf-8").read() if os.path.exists(p) else ""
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


def _load(p):
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _lessons(path):
    """$W/lessons.json -> [{area, text}] (at most 20, each 1–300 characters); a missing or bad file -> []."""
    data = _load(path)
    if isinstance(data, dict):
        data = data.get("lessons")
    out = []
    for x in data if isinstance(data, list) else []:
        if isinstance(x, str):
            x = {"area": "other", "text": x}
        if not isinstance(x, dict):
            continue
        t = " ".join(str(x.get("text") or "").split())
        if 1 <= len(t) <= 300:
            out.append({"area": str(x.get("area") or "other").strip().lower()[:20] or "other", "text": t})
    return out[:20]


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
    p.add_argument("--feel")
    p = sub.add_parser("review")
    p.add_argument("sample")
    p.add_argument("--project", required=True)
    p.add_argument("--pass", dest="pass_no", type=int, default=1)
    p.add_argument("--count", type=int, default=8)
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
    p.add_argument("--lessons", help="what the comments taught ([{area, text}]; default $W/lessons.json)")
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
            out = r.sound(a.music_mood, a.feel)
        elif a.cmd == "review":
            out = r.review(os.path.abspath(a.project), a.pass_no, a.count)
        elif a.cmd == "render":
            out = r.render(os.path.abspath(a.project), a.vertical)
        elif a.cmd == "check":
            out = r.check()
        elif a.cmd == "save":
            out = r.save(a.title, a.summary, lessons_path=a.lessons)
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
