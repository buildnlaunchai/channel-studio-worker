#!/usr/bin/env python3
"""tools/redo_video.py — what a Redo video version keeps and makes again (hub batch 4, v41).

A person pressed "Redo video" on a finished video (at Review, approved or uploaded): the card is a new version
(Video V2, V3 …) back at the stage they picked, with the channel's CURRENT Guide, Cast and system. get_episode
answers `video_version` {n, redo, redo_from, audio_only, note, guide_version, previous: [{n, final_render_url,
uploaded_at, youtube_url}]}; the Hub's note starts "Redo video V<n> (from: <from>)".

    python3 tools/redo_video.py plan work/episode.json [--stage <the stage this run claimed>]
        → JSON {redo, n, redo_from, audio_only, note, mode, start_stage, this_stage, keep, redo_parts, steps,
                picture_url, never}
          redo false = not a redo version (do the stage as usual).

redo_from: script | voice | build | render (make again from that stage on, reuse everything before it) |
sfx | music (audio only, at Render: new sound effects or new music cues remixed onto the previous version's
picture — never re-animate, never re-render a chunk). The earlier version's files, comments and YouTube upload are
never touched or deleted, and nothing is ever uploaded to YouTube.
"""
import argparse
import json
import sys

STANDARD = ["script", "plan", "plan_check", "voice", "animation", "render", "qc"]
REFERENCE = ["script", "voice", "build", "render", "qc"]
START = {"script": "script", "voice": "voice", "render": "render", "sfx": "render", "music": "render"}

NEVER = [
    "never delete, archive or overwrite an earlier version's files, notes or review comments",
    "never upload to YouTube or change the uploaded video (the Hub never does: a person uploads the new version)",
]


def start_stage(redo_from, mode):
    if redo_from == "build":
        return "build" if mode == "reference" else "animation"
    return START[redo_from]


def parts(redo_from, mode):
    """(keep, redo) for this redo."""
    ref = mode == "reference"
    if redo_from == "script":
        return (["the idea, the title and the look"],
                ["script", *([] if ref else ["plan", "plan check"]), "voice (every line)", "music",
                 "build" if ref else "animation (every chapter)", "sound effects", "render (every chunk)", "mix and master", "QC"])
    if redo_from == "voice":
        return (["script", *([] if ref else ["plan"])],
                ["voice (every line, the current cast voices and models)", "music",
                 "build" if ref else "animation (every chapter: new timings)", "sound effects", "render (every chunk)", "mix and master", "QC"])
    if redo_from == "build":
        return (["script", *([] if ref else ["plan"]), "voice", "music"],
                ["build" if ref else "animation (every chapter: the current cast, libraries, layout rules)", "sound effects",
                 "render (every chunk)", "mix and master", "QC"])
    if redo_from == "render":
        return (["script", *([] if ref else ["plan"]), "voice", "music", "the animation source", "the SFX cue list"],
                ["the bundle with the current pipeline and kit", "render (every chunk: no chunk of an earlier version is reused)",
                 "mix and master", "QC"])
    if redo_from == "sfx":
        return (["the picture (the previous version's final render)", "voice", "music", "every cue's time"],
                ["every sound effect (tools/sfx.py fill: the current sound system)", "mix and master", "mux onto the old picture", "QC"])
    if redo_from == "music":
        return (["the picture (the previous version's final render)", "voice", "sound effects"],
                ["the music cues (tools/music_cues.py: moods, loops, build)", "mix and master", "mux onto the old picture", "QC"])
    raise ValueError(f"unknown redo_from: {redo_from}")


def steps(redo_from, mode, this_stage, n):
    """The commands for the stage this run claimed (a redo's later stages run as usual, with no reuse of the
    previous version's outputs for what the redo makes again)."""
    if redo_from == "sfx" and this_stage == "render":
        return [
            "Download the newest 'Animation source:' (work/sfx_cues.json) and the kind=vo and kind=music assets.",
            "python3 tools/sfx.py fill work/sfx/cues.json --episode work/episode.json --items work/sfx/items.json --cues-out work/sfx_cues.json   # every planned cue again, the current system (work/sfx/cues.json from the animation source)",
            "python3 tools/sfx.py log work/sfx/fill.json",
            "python3 tools/mixdown.py mix --vo work/vo.wav --music work/music.wav --cues work/sfx_cues.json --out work/mix.wav --stems work/stems",
            "python3 tools/mixdown.py master work/mix.wav work/master.wav",
            "python3 tools/measure.py audio work/master.wav --vo work/stems/vo.wav --sfx work/stems/sfx.wav --sfx-cues work/sfx_cues.json",
            "curl -sfo work/old-render.mp4 <picture_url>; python3 tools/sfx.py mux work/old-render.mp4 work/master.wav work/render.mp4",
            f"upload_url kind=render + log_asset kind=render (Video V{n}'s render), the 'Mix stems:' note, log_music_use; finish_stage (no chunks, no concat)",
        ]
    if redo_from == "music" and this_stage == "render":
        return [
            "Download the newest 'Animation source:' (work/sfx_cues.json), the kind=vo asset and work/plan/final_plan.json.",
            "python3 tools/music_cues.py plan work/plan/final_plan.json --length <s> --write   # moods and cues again, the current system",
            "python3 tools/music_cues.py loops work/plan/final_plan.json --channel <channel_id> --episode-id <id> --out-dir work/music   # the channel's loop of a mood first",
            "python3 tools/music_cues.py build work/plan/final_plan.json --loops work/music/loops.json --length <s> --out work/music.wav",
            "python3 tools/music_cues.py save work/plan/final_plan.json --loops work/music/loops.json --episode-id <id>",
            "python3 tools/mixdown.py mix --vo work/vo.wav --music work/music.wav --cues work/sfx_cues.json --out work/mix.wav --stems work/stems",
            "python3 tools/mixdown.py master work/mix.wav work/master.wav; python3 tools/measure.py audio work/master.wav --vo work/stems/vo.wav --music work/stems/music.wav",
            "curl -sfo work/old-render.mp4 <picture_url>; python3 tools/sfx.py mux work/old-render.mp4 work/master.wav work/render.mp4",
            f"upload_url kind=render + log_asset kind=render (Video V{n}'s render) and kind=music, log_music_use; finish_stage (no chunks, no concat)",
        ]
    if this_stage == "render":
        return ["Render as usual, but render every chunk again (never reuse a chunk of an earlier version), then mix, master, mux."]
    if this_stage in ("animation", "build"):
        return ["Fetch the cast fresh (tools/characters.py fetch) and build every chapter again with the current libraries, layout rules and SFX system; "
                "reuse only what the redo keeps."]
    if this_stage == "voice":
        return ["Voice every line again with the current cast voices and models (tools/eleven_tts.py run; the cache reuses a clip only when "
                "its text, voice and model are the same), then Voice › Music."]
    return [f"Do the {this_stage} stage as usual, from what the redo keeps."]


def plan(ep, this_stage=None):
    v = ep.get("video_version") or {}
    n = int(v.get("n") or 1)
    frm = v.get("redo_from")
    if n <= 1 or not frm:
        return {"redo": False, "n": n}
    mode = ep.get("mode") or "standard"
    order = REFERENCE if mode == "reference" else STANDARD
    start = start_stage(frm, mode)
    stage = this_stage or (ep.get("card") or {}).get("stage") or start
    keep, redo = parts(frm, mode)
    prev = v.get("previous") or []
    picture = prev[0].get("final_render_url") if prev else None
    out = {
        "redo": True, "n": n, "redo_from": frm, "audio_only": frm if frm in ("sfx", "music") else None,
        "note": v.get("note"), "mode": mode, "start_stage": start, "this_stage": stage,
        "after_start": stage in order and order.index(stage) > order.index(start),
        "keep": keep, "redo_parts": redo, "steps": steps(frm, mode, stage, n),
        "picture_url": picture if frm in ("sfx", "music") else None,
        "never": NEVER,
    }
    if out["audio_only"] and not picture:
        out["problem"] = ("The previous version has no render left to put the new audio on: fail the stage with "
                          "suggestion retry … or ask for Redo video from Render.")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="redo_video.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("episode")
    p.add_argument("--stage")
    a = ap.parse_args(argv)
    with open(a.episode, encoding="utf-8") as fh:
        ep = json.load(fh)
    print(json.dumps(plan(ep, a.stage), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
