#!/usr/bin/env bash
# The natural walk proof (batch 2) -> out/natural-walk/:
#   <clip>-before.mp4 / <clip>-after.mp4 / <clip>-side-by-side.mp4   the same composition on main (the stored walk
#        cycle) and on this branch (rig-core's natural walk): RicoWalk, MiraWalk, GusWalk, RicoWalkDepth (Look: 2.5D
#        Depth ON), RicoRun, MiraRun
#   weight-energy.mp4   Mira heavy and slow / as she is / bouncy, one above the other (this branch only)
# Needs: Remotion in kits/libraries/preview/node_modules (node_modules is a link to it), ffmpeg, Rico
# (out/batch1/rico/built-rico-f4b5e7), Gus (out/character-system/freestyle/built-gus-69abeb) and the pizzeria
# background (out/batch1/backgrounds/pizzeria_street). MAIN = a checkout of main for the "before" (required).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../../.." && pwd)"
OUT="$REPO/out/natural-walk"
: "${MAIN:?set MAIN to a checkout of main (git worktree add <dir> main)}"
mkdir -p "$OUT"
prep() {
  local d="$1"
  mkdir -p "$d/public/built" "$d/public/locations"
  [ -e "$d/node_modules" ] || ln -s "$REPO/kits/libraries/preview/node_modules" "$d/node_modules"
  rsync -a "$REPO/out/batch1/rico/built-rico-f4b5e7" "$REPO/out/character-system/freestyle/built-gus-69abeb" "$d/public/built/"
  rsync -a "$REPO/out/batch1/backgrounds/pizzeria_street" "$d/public/locations/"
}
M="$MAIN/pipeline/motion/samples/natural-walk"
mkdir -p "$M"
rsync -a --exclude node_modules --exclude public "$HERE/" "$M/"
prep "$HERE"; prep "$M"
CPUS=$(node -e 'console.log(require("os").cpus().length)')
FLAGS=(--gl=angle --concurrency="$CPUS" --codec=h264 --crf=18 --muted --overwrite --log=error)
CLIPS=(RicoWalk MiraWalk GusWalk RicoWalkDepth RicoRun MiraRun)
(cd "$HERE" && npx remotion bundle src/index.ts --out-dir "$OUT/bundle-after" --log=error >/dev/null)
(cd "$M" && npx remotion bundle src/index.ts --out-dir "$OUT/bundle-before" --log=error >/dev/null)
for l in "BEFORE:main · the stored walk cycle" "AFTER:feat/batch-2 · the natural walk"; do
  (cd "$HERE" && npx remotion still "$OUT/bundle-after" Label "$OUT/label-${l%%:*}.png" --props="{\"text\":\"${l#*:}\"}" --image-format=png --log=error)
done
for c in "${CLIPS[@]}"; do
  (cd "$HERE" && npx remotion render "$OUT/bundle-after" "$c" "$OUT/$c-after.mp4" "${FLAGS[@]}")
  (cd "$M" && npx remotion render "$OUT/bundle-before" "$c" "$OUT/$c-before.mp4" "${FLAGS[@]}")
  ffmpeg -y -loglevel error -i "$OUT/$c-before.mp4" -i "$OUT/$c-after.mp4" -i "$OUT/label-BEFORE.png" -i "$OUT/label-AFTER.png" \
    -filter_complex "[0:v][2:v]overlay,scale=1280:720[a];[1:v][3:v]overlay,scale=1280:720[b];[a][b]hstack=inputs=2[v]" \
    -map "[v]" -c:v libx264 -crf 18 -pix_fmt yuv420p "$OUT/$c-side-by-side.mp4"
done
for c in MiraHeavy MiraWalk MiraBouncy; do
  (cd "$HERE" && npx remotion render "$OUT/bundle-after" "$c" "$OUT/style-$c.mp4" "${FLAGS[@]}")
done
ffmpeg -y -loglevel error -i "$OUT/style-MiraHeavy.mp4" -i "$OUT/style-MiraWalk.mp4" -i "$OUT/style-MiraBouncy.mp4" \
  -filter_complex "[0:v]scale=960:540[a];[1:v]scale=960:540[b];[2:v]scale=960:540[c];[a][b][c]vstack=inputs=3[v]" \
  -map "[v]" -c:v libx264 -crf 18 -pix_fmt yuv420p "$OUT/weight-energy.mp4"
rm -rf "$OUT/bundle-after" "$OUT/bundle-before"
ls -1 "$OUT"
