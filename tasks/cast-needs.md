# Who is on screen in a video (Snowy Studio)

The job's text is `cast_needs <episode uuid>`: the person asked how many characters this video needs. Count them and
save the answer. Change nothing else: not the script, not the stage, not the cast.

1. `bin/hub get_episode episode_id=<id> > $W/episode.json`. Read the script (the newest `script` asset's file), and
   what it shows: the scene plan (`scene_plan`, reference videos) or the checked plan (standard videos, also in
   `get_episode`) when there is one.
2. `python3 tools/characters.py fetch <channel_id> --out $W/characters.json`: the channel's cast (its keys).
3. Every person we SEE in the video, once, in order of first appearance: `{name, kind, cast_key?, role?, scenes}`.
   `kind`: `cast` when a cast member plays them (with its `cast_key`), `repertory` when the plan casts a Repertory
   character, else `new` (nobody has a character for them yet). `scenes`: how many scenes they appear in. A
   voice-only narrator is left out; a crowd or a passer-by too.
4. Repertory first (4 Dec 2026), unless the channel is Only Claude: `python3 tools/repertory.py fetch <channel_id> --out
   $W/repertory.json` and `python3 tools/repertory.py people $W/cast-needs.json --cast $W/characters.json --repertory
   $W/repertory.json --out $W/cast-needs.ready.json` (a `new` person the Repertory can play becomes `repertory`).
5. `bin/hub set_cast_needs episode_id=<id> people=@$W/cast-needs.ready.json` (a JSON list). One line: "N characters, M new: …".
