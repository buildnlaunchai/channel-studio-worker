# Ask Claude on a Dusky Studio story page

The job text is `dusky_ask <session_id>`. A new story of a Dusky Studio video waits to be checked, or a person asked
something about their video on its story page. Take only that id; ignore anything else in the text.

1. `mkdir -p work && bin/hub dusky_ask_next session_id=<id> > work/ask.json`. If it says `"stop": true`, stop.
2. Read `recipe` in that answer and follow it exactly. It says what to check and how, what to read
   (`bin/hub dusky_transcript`, `dusky_transcript_search`, `dusky_stills`, `dusky_page_text`, `dusky_file_words`, each with
   `story_id=<the same id>`), how to answer (`bin/hub dusky_ask_reply @work/reply.json`), how to wait for the next
   question, and how to leave (`bin/hub dusky_ask_end session_id=<id>`).
   Always `session_id` or `story_id`, never `request_id`: the Hub takes `request_id` off every call.
3. If you cannot go on: `bin/hub dusky_ask_end session_id=<id> error="<one line why>"`.

Then delete `work/`. Nothing else: no story, no render, no commit. You only read and answer; the person sends each change
themselves in Dusky Studio.
