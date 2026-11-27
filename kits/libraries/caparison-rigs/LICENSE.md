# Caparison Rigs: license

These characters are **Caparison's own art**. Mira Hale's sheets were made
for Caparison with ChatGPT and handed over by the owner with no license
limits ("our own art … no license limits"). Caparison may use them in any
video, commercial or not, with no credit required.

What is here, per character (`<character>/`):

- `source/`: the original art sheets from `~/Projects/dit-assets/<character>/`,
  **copied unchanged** (byte for byte, checked with `cmp`). Mira Hale:
  `full-look.png` (the reference: front, three-quarter, side), `body-legs.png`,
  `arms.png`, `head-face.png`, `coat-34.png`.
- `pieces/`: every piece cut out of those sheets by `tools/rig_cutout.py cut`
  (transparent PNGs at the sheets' full resolution, the dark outline kept,
  skin and the coat's mustard matched across sheets, the joint caps' circles
  painted out where they cross a limb); `cutout.json` says where each one
  came from. `pieces/cut.json` is the cut's report.
- `rig.json`: the rig (piece scales and pivots, bones per view, draw order,
  poses, walk and run cycles, idle, expressions, blink, mouth shapes).
- `thumbs/`: one picture per view, rendered from the rig (the Hub's builder
  shows them).

Nothing here comes from a third-party pack.
