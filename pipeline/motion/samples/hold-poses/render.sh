#!/usr/bin/env bash
# The hold proof (hub batch 3, phase 3) -> out/hold-poses/*.png and contact.png (stills only, no video).
# Needs: Remotion in kits/libraries/preview/node_modules (node_modules is a link to it) and Gus
# (out/character-system/freestyle/built-gus-69abeb).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../../.." && pwd)"
OUT="$REPO/out/hold-poses"
mkdir -p "$OUT" "$HERE/public/built"
[ -e "$HERE/node_modules" ] || ln -s "$REPO/kits/libraries/preview/node_modules" "$HERE/node_modules"
rsync -a "$REPO/out/character-system/freestyle/built-gus-69abeb" "$HERE/public/built/"
(cd "$HERE" && npx remotion bundle src/index.ts --out-dir "$OUT/bundle" --log=error >/dev/null)
shot() { (cd "$HERE" && npx remotion still "$OUT/bundle" "Hold-$1" "$OUT/$1-$2.png" --frame="$2" --image-format=png --log=error); }
for f in 0 20 34 46 58; do shot carry "$f"; done
for f in 40; do shot carryFront "$f"; done
for f in 20 60 110 160 175 190 215; do shot watch "$f"; done
for f in 40 90; do shot phone "$f"; done
for f in 20 60 140; do (cd "$HERE" && npx remotion still "$OUT/bundle" LayoutProof "$OUT/layout-$f.png" --frame="$f" --image-format=png --log=error); done
ffmpeg -y -loglevel error -pattern_type glob -i "$OUT/[cpw]*-*.png" -vf "scale=640:-1,tile=4x4" -frames:v 1 "$OUT/contact.png"
echo "$OUT"
