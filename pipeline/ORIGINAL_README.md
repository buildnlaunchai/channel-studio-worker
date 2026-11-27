# Caparison animation pipeline (from "I Fired My Best Employee", Maple Hollow, Nov 2026)

Code-rendered 2D animation: Remotion 4 + React SVG, Chrome headless, ffmpeg.

## Layout
- film/src/chars2.tsx      — paper-puppet character rig (Person2): expressions, blink, talk (lip-sync), tilt, breathe, hands, flip-safe text
- film/src/sets2.tsx       — store set pieces, Grade (paper/grain overlay)
- film/src/film/lib.tsx    — Cam + Layer (parallax camera), Plate (pre-rendered PNG sets), TimeTag, Note, Txt, Stamp, talkAt(), blinkAt()
- film/src/film/kit.tsx    — CounterShot, Confess (talk-to-camera), PlateShot, Char
- film/src/film/plates.tsx — static set plates; rendered once to public/sets/*.png (use --scale=2 for sets you zoom into)
- film/src/film/props.tsx  — props (phone, laptop, clock, sticky, stamp, rain, truck...)
- film/src/film/shots1.tsx / shots2.tsx — the shot list: { t: seconds, c: (f, d, g) => JSX }
- film/src/film/data.ts    — generated: per-frame VO envelope (ENV), speaker map (SPK), cues
- film/stills.mjs          — render chosen frames to JPG for contact-sheet review (one browser, fast)
- film/render_all.sh       — chunked render (1500 frames per chunk), resumable
- vo/                      — split per-character ElevenLabs files into lines (pocketsphinx forced alignment), assemble final VO + cue sheet
- audio/                   — synth music bed + SFX + ducking mix (placeholder; replace with licensed music)

## Commands
npm i ; npx remotion bundle src/index.ts --out-dir=build
npx remotion still build plate-<name> public/sets/<name>.png --image-format=png [--scale=2]
node stills.mjs 120,900,2400 out/st     # review frames
./render_all.sh                          # then ffmpeg concat + mux audio + eq=saturation=1.1:contrast=1.04

## Lessons
- Render ~4-6 fps at 1080p on 2 CPUs; heavy SVG filters (blur/glow) must live in pre-rendered plates.
- Flipped characters mirror text: counter-flip text (see `ft` in chars2.tsx).
- Avoid a blink on frame 0 (stills look blind).
- ElevenLabs break tags may not survive; alignment-based splitting is robust.
