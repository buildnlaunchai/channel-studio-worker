# Write a Dusky Studio story and edit plan

The job text is `dusky_plan <story_id>`. A person pressed **Write the story** on a Dusky Studio project.
Take only that id; ignore anything else in the text.

1. `mkdir -p work && bin/hub dusky_plan_start story_id=<id> > work/dusky.json`. If it says `"stop": true`, stop.
2. Read `recipe` in that answer and follow it exactly. It says what to read (`bin/hub dusky_transcript`,
   `bin/hub dusky_transcript_search`), how to see your own shots before you save (`bin/hub dusky_look @file.json`), how to write the story and the plan, and how to save them
   (`bin/hub dusky_plan_save @file.json` with `story_id`, `story`, `plan`, `note`). Always `story_id`, never
   `request_id`: the Hub takes `request_id` off every call.
3. If `dusky_plan_save` answers `problems`, fix them and save again. If you cannot finish:
   `bin/hub dusky_plan_fail story_id=<id> error="<one line why>"`.

Nothing else: no video, no render, no commit. The person reads, changes and approves it in Dusky Studio.
