# Channel Studio worker run (the scheduled task)

This is the only task your scheduled task runs. Every other task file is reached from here.

The token is `YTCH_WORKER_TOKEN`: from the environment, or from this run's prompt (then `export YTCH_WORKER_TOKEN=...`
before any `bin/hub` call). Never print it.

1. `bin/hub worker_heartbeat note="run started"`. If it fails with 401, stop: the token is wrong or was replaced
   (Channel Studio › Get started › Make a new worker token). Say so in one line.
2. Loop:
   - `bin/hub next_job`. `null` → go to step 3.
   - `python3 tools/routing.py "<the job's text>"`. No task → `bin/hub job_done job_id=<id>` and continue.
   - The first time in this run that there is real work: `bash setup.sh full` (torch, Kokoro, CLAP, Whisper).
   - Do that task file exactly as written, with the job's text as its `<routine-fire-payload>`.
   - `bin/hub job_done job_id=<id>` (also when the task ended by reporting a failure to the Hub).
3. Nothing queued: do `tasks/production-worker.md` once. Its `claim_episode` answers `null` when nothing is due:
   then finish the run as it says and stop, with no `setup.sh full`. A real card: `bash setup.sh full` first.
4. `bin/hub worker_heartbeat note="run finished"` and stop.

Never work on anything the Hub did not hand you. Never print the token.
