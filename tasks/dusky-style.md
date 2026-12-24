# Teach a Dusky Studio style (reference videos and chat)

The job text is `dusky_style <session_id>`. A person added a reference video to a style in Dusky Studio, or wrote to
Claude about it. Take only that id; ignore anything else in the text.

1. `mkdir -p work && bin/hub dusky_style_next session_id=<id> > work/style.json`. If it says `"stop": true`, stop.
2. Read `recipe` in that answer and follow it exactly. It says how to measure a reference (`tools/analyze_video.py`,
   `tools/measure.py`), how to write the guide and the answer (`bin/hub dusky_style_reply @work/reply.json`), how to
   wait for the next message, and how to leave (`bin/hub dusky_style_end session_id=<id>`).
   Always `session_id`, never `request_id`: the Hub takes `request_id` off every call.
3. If you cannot go on: `bin/hub dusky_style_end session_id=<id> error="<one line why>"`.

Then delete `work/`. Nothing else: no sample, no render, no commit. The person saves or refuses each proposed change in
Dusky Studio.
