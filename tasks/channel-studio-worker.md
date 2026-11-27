# Channel Studio worker run (the scheduled task)

This is the only task your scheduled task runs. Every other task file is reached from here.

1. `bin/hub worker_heartbeat note="run started"`. If it fails with 401, stop: the token in this task's environment
   (`YTCH_WORKER_TOKEN`) is wrong or was replaced. Say so in one line.
2. Loop:
   - `bin/hub next_job`. `null` → go to step 3.
   - `python3 tools/routing.py "<the job's text>"`. No task → `bin/hub job_done job_id=<id>` and continue.
   - Do that task file exactly as written, with the job's text as its `<routine-fire-payload>`.
   - `bin/hub job_done job_id=<id>` (also when the task ended by reporting a failure to the Hub).
3. Nothing queued: do `tasks/production-worker.md` once (it claims whatever stage is due, or stops).
4. `bin/hub worker_heartbeat note="run finished"` and stop.

Never work on anything the Hub did not hand you. Never print the token.
