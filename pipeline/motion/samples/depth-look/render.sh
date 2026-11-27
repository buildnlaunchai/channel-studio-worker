#!/usr/bin/env bash
# The Look: 2.5D Depth proof (contract 29) -> out/depth-look/:
#   dit-mira-off.mp4 / dit-mira-on.mp4 / dit-mira-side-by-side.mp4   the same 10 s DIT sample, switch off and on
#   rico-main.mp4 / rico-branch-off.mp4 / rico-side-by-side.mp4      Rico (another channel, no depth code) on main
#                                                                     and on this branch: byte-identical (MAIN=<dir>)
#   rico-on.mp4, rico-flat-on.mp4                                     Rico with the switch on: the four-plate
#                                                                     background, and planes split from one picture
#   timings.json                                                      render seconds (Best: 1080p), as the render
#                                                                     agent renders on a Mac (ANGLE, all cores)
# Needs: Remotion in kits/libraries/preview/node_modules (node_modules is a link to it), ffmpeg, the Rico character
# (out/batch1/rico/built-rico-f4b5e7), the pizzeria background (out/batch1/backgrounds/pizzeria_street) and the DIT
# voice (out/quality-unlock/audio/master.wav). MAIN = a checkout of main for the Rico comparison (optional).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../../.." && pwd)"
OUT="$REPO/out/depth-look"
PY="${PYTHON:-python3}"
cd "$HERE"
mkdir -p "$OUT" public/built public/locations
[ -e node_modules ] || ln -s "$REPO/kits/libraries/preview/node_modules" node_modules
rsync -a "$REPO/out/batch1/rico/built-rico-f4b5e7" public/built/
rsync -a "$REPO/out/batch1/backgrounds/pizzeria_street" public/locations/
# the flat-background fallback: the four pizzeria plates flattened into ONE picture, then split into planes
"$PY" - "$REPO" "$OUT/pizzeria-flat.png" <<'EOF'
import sys; sys.path.insert(0, sys.argv[1] + "/tools")
import numpy as np, png_io
d = sys.argv[1] + "/out/batch1/backgrounds/pizzeria_street/"
acc = None
for n in ("sky", "mid", "ground", "fore"):
    a = png_io.read_rgba(d + n + ".png").astype(float) / 255
    acc = a[..., :3].copy() if acc is None else acc * (1 - a[..., 3:]) + a[..., :3] * a[..., 3:]
png_io.write_png(sys.argv[2], np.concatenate([acc, np.ones(acc.shape[:2] + (1,))], 2))
EOF
rm -rf public/locations/pizzeria_flat
"$PY" "$REPO/tools/depth_planes.py" split "$OUT/pizzeria-flat.png" --out public/locations --key pizzeria_flat >/dev/null
"$PY" "$REPO/tools/depth_look.py" check src/dit/recipe.json >/dev/null

CPUS=$(node -e 'console.log(require("os").cpus().length)')
FLAGS=(--gl=angle --concurrency="$CPUS" --codec=h264 --crf=18 --muted --overwrite --log=error)
now() { node -e 'console.log(Date.now()/1000)'; }
npx remotion bundle src/index.ts --out-dir "$OUT/bundle" --log=error >/dev/null
TIMES=""
for c in DitOff DitOn RicoOn RicoFlatOn; do
  s=$(now); npx remotion render "$OUT/bundle" "$c" "$OUT/$c.mp4" "${FLAGS[@]}"
  TIMES="$TIMES${TIMES:+, }\"$c\": $(node -e "console.log(($(now)-$s).toFixed(1))")"
done
for c in DitOff:dit-mira-off DitOn:dit-mira-on; do
  ffmpeg -y -loglevel error -i "$OUT/${c%%:*}.mp4" -i "$REPO/out/quality-unlock/audio/master.wav" \
    -filter_complex "[1:a]atrim=0:10,afade=t=out:st=9.3:d=0.7[a]" -map 0:v -map "[a]" -c:v copy -c:a aac -t 10 "$OUT/${c#*:}.mp4"
done
mv "$OUT/RicoOn.mp4" "$OUT/rico-on.mp4"; mv "$OUT/RicoFlatOn.mp4" "$OUT/rico-flat-on.mp4"
for l in "OFF:Look: 2.5D Depth OFF" "ON:Look: 2.5D Depth ON" "MAIN:main (before this branch)" "BRANCH:feat/depth-look, switch off"; do
  npx remotion still src/index.ts Label "$OUT/label-${l%%:*}.png" --props="{\"text\":\"${l#*:}\"}" --image-format=png --log=error
done
ffmpeg -y -loglevel error -i "$OUT/DitOff.mp4" -i "$OUT/DitOn.mp4" -i "$OUT/label-OFF.png" -i "$OUT/label-ON.png" -i "$REPO/out/quality-unlock/audio/master.wav" \
  -filter_complex "[0:v][2:v]overlay[a];[1:v][3:v]overlay[b];[a][b]hstack=inputs=2[v];[4:a]atrim=0:10,afade=t=out:st=9.3:d=0.7[au]" \
  -map "[v]" -map "[au]" -c:v libx264 -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -t 10 "$OUT/dit-mira-side-by-side.mp4"

# Rico, no depth code: one browser tab, so the frames do not depend on which tab drew which frame (rig-core
# characters in motion can differ by a few pixel values between tabs, on main too)
RICO=(--gl=angle --concurrency=1 --codec=h264 --crf=18 --muted --overwrite --log=error)
npx remotion render src/rico-index.tsx RicoSample "$OUT/rico-branch-off.mp4" "${RICO[@]}"
if [ -n "${MAIN:-}" ]; then
  M="$MAIN/pipeline/motion/samples/depth-look"
  mkdir -p "$M/src/dit"
  cp remotion.config.ts tsconfig.json package.json "$M/"; cp -R src/rico src/rico-index.tsx "$M/src/"; cp src/dit/timeline.json "$M/src/dit/"
  rsync -a public "$M/"; [ -e "$M/node_modules" ] || ln -s "$REPO/kits/libraries/preview/node_modules" "$M/node_modules"
  (cd "$M" && npx remotion render src/rico-index.tsx RicoSample "$OUT/rico-main.mp4" "${RICO[@]}")
  if cmp -s "$OUT/rico-main.mp4" "$OUT/rico-branch-off.mp4"; then echo "Rico: main and this branch (switch off) are byte-identical"; else echo "Rico: DIFFERENT"; exit 1; fi
  ffmpeg -y -loglevel error -i "$OUT/rico-main.mp4" -i "$OUT/rico-branch-off.mp4" -i "$OUT/label-MAIN.png" -i "$OUT/label-BRANCH.png" \
    -filter_complex "[0:v][2:v]overlay[a];[1:v][3:v]overlay[b];[a][b]hstack=inputs=2[v]" -map "[v]" -c:v libx264 -crf 18 -pix_fmt yuv420p "$OUT/rico-side-by-side.mp4"
fi
printf '{"frames": 300, "size": "1920x1080", "flags": "%s", "seconds": {%s}}\n' "${FLAGS[*]}" "$TIMES" > "$OUT/timings.json"
cat "$OUT/timings.json"
