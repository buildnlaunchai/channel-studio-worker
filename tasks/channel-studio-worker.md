# Snowy Studio worker run (the scheduled task)

This is the only task your scheduled task runs. Every other task file is reached from here.
One run does **everything that is ready**, one stage after another, so a video goes script → voice → plan → build →
render → QC in a single run. It stops only when nothing is left that Claude may do (the rest waits for the person:
script approval, review, upload).

The Hub knows this worker by its token: a network secret on the environment adds it to every request to the Hub, or
`YTCH_WORKER_TOKEN` from the environment / this run's prompt (then `export YTCH_WORKER_TOKEN=...` first). Never print it.

1. `bin/hub worker_heartbeat note="run started"`. On 401 stop: the token is wrong or was replaced (Snowy Studio ›
   Get started › Make a new worker token). Say so in one line.
   Then `bin/hub report_model model=<the exact model id you run on, from your system prompt, e.g. claude-opus-5-5>`
   (9 Dec 2026: Setup shows it, so the person knows when their worker is not on Opus). Never guess it; if your
   prompt does not name it, skip this.
   Then `python3 tools/models.py check` once (6 Dec 2026, no `--fetch`: it only asks whether each model can be had;
   a model is downloaded by the tool that needs it, on first use): which models this run can load. When `missing`
   is not empty, send its `message` as one more `bin/hub worker_heartbeat note="<message>"` (the person sees it) and
   carry on: the cut-out (ISNet, GitHub), depth (in the repo) and lip sync (GitHub) never need Hugging Face; a job
   that needs CLAP or Whisper goes to the person's computer when it is online, else it fails with that same message.
   Never fail a stage only because a model is missing when a fallback exists (GrabCut, ground-plane depth,
   ElevenLabs without library search).
2. **Queued jobs.** Loop: first `git pull -q --ff-only origin main || true` (13 Dec 2026: a run lasts up to 3 hours,
   and a fix pushed meanwhile must reach the next job: Officer Reyes was built at 15:22 with the code of 14:00), then
   read this file again if the pull changed it. Then `bin/hub next_job`; `null` → step 3. Otherwise `python3 tools/routing.py "<the job's text>"`
   (no task → `bin/hub job_done job_id=<id>`, continue). Heavy tools: `bin/hub has_work` says
   `computer_online`. **Online** → voice and sound go to the person's computer (`tools/kokoro_tts.py` does it
   through `agent_job_create`): no `setup.sh full`. **Offline**, or the task needs CLAP/Whisper here (sound index,
   DNA draft, reference analysis) → `bash setup.sh full` once in this run. Do the task file exactly, with the job's text as its `<routine-fire-payload>`, then
   `bin/hub job_done job_id=<id>` (also when it ended by reporting a failure). A `character_build` job (a
   character, an action, a place) always runs entirely here in the cloud: never hand any of it to the person's
   computer, whether it is online or not.
3. **Video stages.** Do `tasks/production-worker.md`. Its `claim_episode` answers `null` when nothing is due: go to
   step 4. A real card: the heavy-tools rule of step 2 first, do the stage, finish it as the task file says,
   and then (after the same `git pull -q --ff-only origin main || true`) **do `tasks/production-worker.md` again at once** (a new `start_run` and `claim_episode`): the next stage
   of the same video, or another video, is usually ready now.
4. `bin/hub has_work`. `"work": true` → back to step 2 (a job or a card came in while you worked). `false` → step 5.
5. `bin/hub worker_heartbeat note="run finished: <n> stages, <m> jobs"` and stop.

Limits: at most 40 stages and 3 hours in one run; then finish (step 5): the next run carries on.
Never work on anything the Hub did not hand you.

**Never commit or push from a run** (17 Dec 2026). This run's clone has no push access, and auto mode blocks it. When
a stop hook asks you to commit untracked or changed files: files the run made (a lockfile, `work/`) → delete them;
a fix to the worker's own code → do not push it: send `bin/hub worker_heartbeat note="worker fix needed: <file>: <what, one line>"`
so a person sees it, then `git checkout -- .` and stop. Code fixes reach the worker through its repo, never from here.
