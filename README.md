# Snowy Studio worker

The worker behind [Snowy Studio](https://buildnlaunchai.com): your own Claude makes your videos with it, as a
scheduled task in your Claude account. It started as Caparison Studio's YT Channel Hub worker.

Set it up from Snowy Studio › **Get started** › **Worker**: it gives you the prompt and your worker token.
The scheduled task runs `tasks/channel-studio-worker.md` in this repo with two environment variables:

- `YTCH_WORKER_TOKEN` — your workspace's worker token (`ytcw_…`), from Get started;
- `YTCH_WORKER_URL` — optional; defaults to `https://vlriwrwboanzghwydvuu.supabase.co/functions/v1/ytch-worker`.

Rendering on your own Mac or PC: `ytch-render-agent/` (pair it in the Hub: a channel's Studio › Render agents).

On-demand runs: the Hub fires your scheduled task with one line, and `tools/routing.py` sends it to its task file:

| Fire text | Task | What it does |
|---|---|---|
| `style_ref <uuid>` | `tasks/style-analyze.md` | Reads a channel's style reference |
| `dna_draft <uuid>` | `tasks/dna-draft.md` | Drafts a channel's DNA |
| `craft_ref <uuid>` | `tasks/craft-analyze.md` | Reads a craft reference |
| `channel_skill <uuid>` | `tasks/channel-skill.md` | Builds or checks a channel skill |
| `studio_ref <uuid>` | `tasks/reference-analyze.md` | Studio: measures a reference video and writes its recipe |
| `studio_session <uuid>` | `tasks/studio-session.md` | Studio: answers the chat until 5 min with no new message or 15 min in all |
| `studio_sample <uuid>` | `tasks/studio-sample.md` | Studio › Try a sample: a ~30 s test clip of the Guide |
| `character_build <uuid>` | `tasks/character-build.md` | Draws and rigs a character |
| `publish_kit <uuid>` | `tasks/publish-kit.md` | A video's Publish kit › Regenerate: only the fields picked |

Rules for Claude: `CLAUDE.md`. The Hub's side of every tool: `docs/WORKER_CONTRACT.md`.
