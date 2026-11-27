#!/usr/bin/env bash
# The batch 5 proof -> ~/Downloads/batch5-check/ (stills and short clips only, never a full video).
# Needs: Remotion in kits/libraries/preview/node_modules (node_modules is a link to it) and the built characters:
#   BUILT=<dir with rico/, gus/, maya/ (each a built-<id> folder from tools/character_build.py)>
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../../.." && pwd)"
OUT="${OUT:-$HOME/Downloads/batch5-check}"
BUILT="${BUILT:?set BUILT to the folder of built characters}"
mkdir -p "$OUT" "$HERE/public/built"
[ -e "$HERE/node_modules" ] || ln -s "$REPO/kits/libraries/preview/node_modules" "$HERE/node_modules"
for c in "$BUILT"/*/; do n=$(basename "$c"); rsync -a --delete "$c"/built-*/ "$HERE/public/built/$n/"; done
(cd "$HERE" && npx remotion bundle src/index.ts --out-dir "$HERE/.bundle" --log=error >/dev/null)
still() { (cd "$HERE" && npx remotion still "$HERE/.bundle" "$1" "$OUT/$2.png" --frame="$3" --image-format=png --log=error); }
clip() { (cd "$HERE" && npx remotion render "$HERE/.bundle" "$1" "$OUT/$2.mp4" --codec=h264 --crf=20 --log=error); }
only="${ONLY:-phone walk expr crowd}"
case " $only " in *" phone "*) for w in mira gus rico; do for v in front 3q; do still "Phone-$w-$v" "phone-$w-$v" 40; done; done;; esac
case " $only " in *" walk "*) clip Walk-3q walk-3q-4s; clip Walk-front walk-front-4s;; esac
case " $only " in *" crowd "*) still Crowd-neutral extras-crowd-neutral 12; still Crowd-channel extras-crowd-channel-style 12;; esac
case " $only " in *" expr "*) for w in maya rico; do for v in front 3q; do still "Expr-$w-$v" "expressions-$w-$v" 10; done; done;; esac
echo "$OUT"
