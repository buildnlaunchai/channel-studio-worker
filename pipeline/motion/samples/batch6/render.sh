#!/usr/bin/env bash
# The batch 6 proof -> ~/Downloads/batch6-check/ (stills and 6 s clips, never a full video).
# Needs: Remotion in kits/libraries/preview/node_modules (node_modules is a link to it) and the built characters in
# public/built/{gus,rico,desmond,openai} (built-<id> folders from tools/character_build.py).
#   ONLY="talk poses" TAG=after ./render.sh
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../../.." && pwd)"
OUT="${OUT:-$HOME/Downloads/batch6-check}"
TAG="${TAG:-after}"
mkdir -p "$OUT"
[ -e "$HERE/node_modules" ] || ln -s "$REPO/kits/libraries/preview/node_modules" "$HERE/node_modules"
(cd "$HERE" && npx remotion bundle src/index.ts --out-dir "$HERE/.bundle" --log=error >/dev/null)
still() { (cd "$HERE" && npx remotion still "$HERE/.bundle" "$1" "$OUT/$2.png" --frame="$3" --image-format=png --log=error); }
clip() { (cd "$HERE" && npx remotion render "$HERE/.bundle" "$1" "$OUT/$2.mp4" --codec=h264 --crf=20 --log=error); }
only="${ONLY:-talk poses}"
case " $only " in *" talk "*) for w in mira gus rico desmond openai extra; do for v in front 3q; do clip "Talk-$w-$v" "talk-$w-$v-$TAG"; done; done;; esac
case " $only " in *" poses "*) for w in ${POSE_WHO:-mira rico gus openai}; do still "Poses-$w" "poses-$w-$TAG" 30; done;; esac
# v2: labelled before/after pictures from public/compare/poses-<who>-before|after.png (BEFORE = main, AFTER = fixed)
cmp() { (cd "$HERE" && npx remotion still "$HERE/.bundle" "$1" "$OUT/$2.png" --frame=0 --image-format=png --log=error --props="$3"); }
case " $only " in *" compare "*)
  for w in ${POSE_WHO:-rico gus mira openai}; do cmp Compare "$w-rest-walk-run-point" "{\"name\":\"poses-$w\",\"title\":\"$w: Rest, Walk, Run, Point (three-quarter)\"}"; done
  cmp CompareZoom "rico-hips-zoom-2x" '{"name":"poses-rico","title":"Rico: the hips in Walk, Run, Point (2x)"}';; esac
echo "$OUT"
