# Animation pipeline

Shared code-rendered 2D animation pipeline: Remotion 4 + React SVG, headless
Chrome, ffmpeg. The original notes are in `ORIGINAL_README.md` (layout,
commands, lessons) — read them before a production stage.

| Folder | Used in stage |
|---|---|
| `motion/` | Animation (and Shorts) — the shared motion library every kit imports as `'@motion'`: entrances and exits, kinetic text, transitions, camera, living frames, character helpers. See `motion/README.md` |
| `film/` | Animation, Render — shot list, character rig, plates, stills, chunked render |
| `vo/` | Voice — split per-character ElevenLabs audio into lines (forced alignment), assemble final VO + cue sheet |
| `audio/` | Old example of a music bed + synthesized SFX mix. **Not used any more**: its raw noise sounds are never used. SFX come only from ElevenLabs (`tools/sfx.py`: reused from the Sound library or made with `tools/sfx_eleven.py`), processed and mixed with `tools/mixdown.py`; its composed-bed idea lives on in `tools/music.py compose`, the bed every video gets unless a person's music request replaces it |

Notes for the worker
- `film/render_all.sh` has a hard-coded path (`/home/claude/film`) and frame
  count from the episode it came from. Use it as the pattern for chunked,
  resumable renders; do not run it as-is.
- `vo/lines.py` holds the line table of that same episode; build a new one per
  episode from the script.
- Render speed is about 4–6 fps at 1080p on 2 CPUs. Heavy SVG filters belong
  in pre-rendered plates.
- Python packages: `numpy soundfile scipy fonttools pocketsphinx` (installed by
  `setup.sh`).
