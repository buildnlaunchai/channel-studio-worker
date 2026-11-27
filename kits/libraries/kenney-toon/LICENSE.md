# Kenney Toon Characters: license

The PNG frames in `png/` are **Toon Characters** by Kenney
(https://www.kenney.nl), released under **CC0 1.0 Universal** (public
domain dedication): http://creativecommons.org/publicdomain/zero/1.0/

The pack's own license file (`~/Projects/dit-assets/kenney/License.txt`,
copied unchanged here as `License.txt`) says:

> Toon Characters
>
> Created/distributed by Kenney (www.kenney.nl)
> Creation date: 26-09-2019
>
> License: (Creative Commons Zero, CC0)
> http://creativecommons.org/publicdomain/zero/1.0/
>
> This content is free to use in personal, educational and commercial projects.
> Support us by crediting Kenney or www.kenney.nl (this is not mandatory)

So commercial use is allowed, and no credit is required. We credit anyway:
"Characters: Toon Characters by Kenney (kenney.nl), CC0".

What is here:

- `png/<character>/` holds, for each of the six characters (Female
  adventurer, Female person, Male adventurer, Male person, Robot, Zombie),
  the pack's 45 `PNG/Poses HD/` frames (192 x 256, palette PNGs with
  transparency): 270 PNGs, **copied unchanged** (byte for byte, checked with
  `cmp`). Only the folder names changed (`Male person` → `male-person`).
- Not copied: `Vector/*.svg` (one sheet per character with all 45 poses;
  Chrome, which renders the videos, draws its filters with grey halos,
  clipped ears and a seam down the middle, so the PNGs are used instead),
  `PNG/Poses/` (the same frames at 96 x 128; the HD ones scale down),
  `PNG/Parts/` and `PNG/Parts HD/` (loose body parts, not needed: the pack
  draws every pose), `Tilesheet/` (the same frames in one image),
  `Preview.png`, `Kenney.url` and `Patreon.url`.
- `parts.json` is generated from those files by `tools/rig_library.py build`
  (each frame's size, its opaque box, the foot line and the measured stride
  of the walk and run cycles). It is a derived work of CC0 material and is
  CC0 as well.
