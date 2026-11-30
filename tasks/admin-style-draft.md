# Draft a Quick Start style from its references (Snowy Studio Admin)

The job text is `admin_style_draft <draft_id>`. An admin of Snowy Studio added reference pictures and videos to a
Quick Start style and asked you to write the style from them. Users will pick this style to make whole videos, so
write it so another Claude can draw any story in it and every video looks like the references.

1. `bin/hub style_draft_get draft_id=<id>`: the style so far (`style`), the admin's `note`, the `refs`
   (`kind` image | video | link, `url`, `note`) and what each field means (`fields`).
2. Look at every reference. Images: download them (`curl -sL <url> -o ref_N.<ext>`) and look at them. Videos: download
   and take 8 to 12 frames with `ffmpeg -i ref.mp4 -vf fps=1/3 -frames:v 12 f_%02d.jpg`, then look at the frames; listen
   for the music and sound if it has audio. A page link: open it if you can; if you can't, say so in `error` only when
   no other reference is usable.
3. Write the fields in plain, concrete words (what to draw, not adjectives): `look`, `figures` (how people and
   animals are drawn: body, head size, eyes and face, hands, clothes, how many colours), `motion`, `text`, `sound`,
   `avoid`, `tagline` (under 60 letters), `characters` (`drawn` unless the references only show narration and
   graphics: `none`), `palette` (5 hex colours taken from the references: background, deep shade, three accents),
   `fonts` `{heading, body}` (Google Fonts that match the lettering), `family` and `anim` for the gallery card.
   Follow the admin's `note`. Never name a film, studio, artist, brand or character, and never describe a famous
   character's look: describe only the drawing technique.
4. `bin/hub style_draft_save draft_id=<id> result='<json object with those fields>'`. If the references can't be
   used at all: `bin/hub style_draft_save draft_id=<id> error="<one line why>"`.

Nothing else: no video, no channel, no commit. The admin reviews the draft in Admin › Quick Start styles.
