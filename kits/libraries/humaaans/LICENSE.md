# Humaaans: license

The SVG files in `svg/` are **Humaaans** by Pablo Stanley
(https://www.humaaans.com), released under **CC0 1.0 Universal** (public
domain dedication): https://creativecommons.org/publicdomain/zero/1.0/

The downloaded pack (`~/Projects/dit-assets/humaaans/`) has **no license
file**. The license comes from the pack's own site, humaaans.com, which says
(read 20 Nov 2026):

> "CC0 Free for commercial or personal use by Pablo Stanley."
>
> "Free for commercial or personal use. CC0 Public Domain License Made by Pablo Stanley."

(both link to https://creativecommons.org/share-your-work/public-domain/cc0/).
So commercial use is allowed, and no credit is required. We credit anyway:
"Characters: Humaaans by Pablo Stanley (humaaans.com), CC0".

What is here:

- `svg/` holds the original files from the pack's `Flat Assets/Single Pieces/`:
  `Body/` → `svg/body/` (10), `Bottom/Standing/` → `svg/bottom/standing/` (8),
  `Bottom/Sitting/` → `svg/bottom/sitting/` (4), `Head/Front/` → `svg/head/`
  (18): 40 SVGs, **copied unchanged** (byte for byte). Not copied: the PNGs,
  the composed `Humaaans/` figures (used only to measure where the pieces
  join), `Scene/` (backgrounds, not characters), `Objects/Seat/` (every
  sitting bottom already draws its own seat), `__MACOSX` and `.DS_Store`.
- `parts.json` is generated from those files by `tools/rig_library.py build`
  (each file as a checked element tree, the join points from `library.json`).
  It is a derived work of CC0 material and is CC0 as well.
