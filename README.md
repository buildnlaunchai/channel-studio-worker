# Snowy Studio worker

The worker behind [Snowy Studio](https://buildnlaunchai.com): your own Claude makes your videos with it, as a
scheduled task in your Claude account. It started as Caparison Studio's YT Channel Hub worker.

Set it up from Snowy Studio › **Get started** › **Worker**: it gives you the prompt and your worker token.
The scheduled task runs `tasks/channel-studio-worker.md` in this repo with two environment variables:

- `YTCH_WORKER_TOKEN` — your workspace's worker token (`ytcw_…`), from Get started;
- `YTCH_WORKER_URL` — optional; defaults to `https://vlriwrwboanzghwydvuu.supabase.co/functions/v1/ytch-worker`.

Rendering on your own Mac or PC: `ytch-render-agent/` (pair it in the Hub: a channel's Studio › Render agents).

On-demand runs are routed by `tools/routing.py` (for example `publish_kit <uuid>`, a video's Publish kit › Regenerate, runs `tasks/publish-kit.md`).

Rules for Claude: `CLAUDE.md`. The Hub's side of every tool: `docs/WORKER_CONTRACT.md`.
