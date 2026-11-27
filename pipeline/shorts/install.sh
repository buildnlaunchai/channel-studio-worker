#!/usr/bin/env bash
# Adds the vertical Short composition to a kit, as new files only:
#   kits/<kit>/src/shorts/{Vertical.tsx, ShortsRoot.tsx, index.ts, ShortScene.tsx}
# The kit's Root.tsx and its long compositions are not touched. Safe to run
# again: Vertical.tsx, ShortsRoot.tsx and index.ts are refreshed; an existing
# ShortScene.tsx (a run's own scene) is kept.
# Usage: pipeline/shorts/install.sh kits/<kit>
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
kit="${1:?usage: install.sh kits/<kit>}"
[ -f "$kit/package.json" ] || { echo "not a kit: $kit" >&2; exit 1; }
dst="$kit/src/shorts"
mkdir -p "$dst"
cp "$here/Vertical.tsx" "$dst/Vertical.tsx"
cp "$here/template/ShortsRoot.tsx" "$dst/ShortsRoot.tsx"
cp "$here/template/index.ts" "$dst/index.ts"
[ -f "$dst/ShortScene.tsx" ] || cp "$here/template/ShortScene.tsx" "$dst/ShortScene.tsx"
echo "Short composition ready in $dst (render: npx remotion render src/shorts/index.ts Short out/short.mp4)"
