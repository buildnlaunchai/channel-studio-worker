#!/usr/bin/env python3
"""tools/rig_version.py — the renderer's version: sha256 of kits/libraries/rig-core.tsx, 12 hex (hub batch 6).

The Hub's character previews draw with its synced copy of rig-core (npm run sync-libraries writes the same 12 hex
into components/ytChannelHub/characters/rigCoreVersion.ts as RIG_CORE_VERSION, their cache key), so a rig-core change
always shows there. A build stamps the version its still sheet was drawn with into build.json (`rig_core`).

    python3 tools/rig_version.py            # the current version
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RIG_CORE = os.path.join(ROOT, "kits", "libraries", "rig-core.tsx")


def current(path=RIG_CORE):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:12]


if __name__ == "__main__":
    print(current())
    sys.exit(0)
