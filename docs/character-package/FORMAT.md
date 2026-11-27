# Character package format (version 1)

A **character package** is one built character in a `.zip` file. You use it to move the character to another Hub (the SaaS monorepo with its own Supabase) or to keep it as a backup. A **collection** is several packages in one zip ("Export all").

This file is the contract. Any importer that follows it can read packages made by the Hub or by the worker's command line. Two implementations write and read it today, and their tests check each other's output:

| | Writes | Reads and checks |
|---|---|---|
| The Hub (browser and `ytch-app`) | `supabase/functions/_shared/hubCharacterPackage.ts` `exportPackage`, `exportCollection` | `readPackage`, `splitCollection` |
| The worker (command line) | `tools/character_package.py export` | `tools/character_package.py verify` |

The source of this file is the ERP repository (`docs/character-package/FORMAT.md`). The worker repository keeps an identical copy.

## The zip

- A standard zip: no zip64, no encryption. Files are stored (method 0) or deflated (method 8). The Hub and the worker write stored files, because the pictures are already PNGs. Readers must accept both methods.
- Paths use forward slashes, are relative, have no empty part, no `.` or `..`, no drive letter and no control characters, and are at most 300 characters. Each path appears once. Folder entries (names ending in `/`) are ignored.
- A package has at most 600 files. Each file is at most 15 MB and the whole package at most 40 MB. Every file must match its own CRC-32.

## What is in a package

```
manifest.json          what this is (below)
checksums.sha256       "<sha256>  <path>" for every other file, sorted by path
parts.json             the built character's library manifest (rig kind, version 2)
<files parts.json lists in "files">   its pieces, thumbs, props and custom actions (e.g. pip/pieces/head-front.png)
<character>/rig.json   the rig on its own              (optional; the rig is also inside parts.json)
build.json             the builder's record            (optional: rig_core it was built with, checks, warnings, proportions)
library.json           the library's source record     (optional)
sheet.png              the sheet from the build        (optional; its path is manifest.files.sheet)
source/sheet.<png|jpg|webp>  the uploaded parts sheet  (optional)
source/design.json     a Freestyle design              (optional)
```

Every file keeps the path it had beside `parts.json` in the source Hub. A reader can therefore put all of them in one folder (the character's new `files_base`) and point the character at `<files_base>parts.json`. Nothing inside the files needs rewriting.

**Required:** `manifest.json`, `checksums.sha256`, `parts.json`, and every path in `parts.json`'s `files` list. Everything else is optional.

## manifest.json

```jsonc
{
  "format": "caparison.character-package",
  "format_version": 1,
  "package_id": "<64 hex>",                       // see "The package id"
  "exported_at": "2026-11-27T10:00:00.000Z",
  "source_hub": {
    "name": "Caparison Hub",
    "url": "https://<the address the Hub is opened at>",
    "character_id": "<uuid in the source Hub>",
    "channel": { "id": "<uuid>", "name": "Kids Stories", "key": "leo" }   // or null (exported outside a channel)
  },
  "character": {
    "name": "Leo", "role": "schoolboy",
    "library": "built-leo-1a2b3c",                // always built-…; equals parts.json "library"
    "parts": { "character": "leo", "view": "three-quarter" },
    "poses": {}, "expression": null, "tint": null, "seed": 3, "flip": false, "sway": 1,
    "notes": "…", "look": "Age 8, slim, …", "aliases": [],
    "source": "upload",                           // upload | freestyle | openai
    "locked": true,
    "version": 2,                                 // the version in use in the source Hub (or null)
    "repertory": { "shared": true, "roles": ["schoolboy"], "tags": ["boy", "child"], "description": "…" },
    "voice": null                                 // never exported: a voice belongs to the source's ElevenLabs account
  },
  "build": { "build_id": "<uuid or null>", "schema": "caparison.character_build/1", "checks": { "neck": "drawn-gaits" },
             "warnings": [], "body": "biped", "proportions": { … } },
  "rig_core": { "built_with": "8edcb739e44e", "exported_with": "8edcb739e44e" },   // 12 hex each, or null
  "style": { "tint": null, "library_tint": { … }, "silhouette": "…", "note": "…" },  // colors: the character's tint and its library's tint fills
  "files": { "required": ["parts.json", "…"], "optional": ["build.json", "…"], "bytes": 196000,
             "character": "leo", "manifest": "parts.json", "sheet": "sheet.png", "source_sheet": "source/sheet.png" }
}
```

A reader must tolerate keys it does not know.

## checksums.sha256

The format is `sha256sum`'s: one line per file, `<64 lowercase hex><two spaces><path>\n`, sorted by path (byte order). The list covers every file in the package except `checksums.sha256` itself, including `manifest.json`. `sha256sum -c checksums.sha256` checks an unzipped package.

## The package id

```
package_id = sha256( lines + "source " + source_hub.url + " " + source_hub.character_id + "\n" )
lines      = for every file except manifest.json and checksums.sha256, sorted by path:
             "<sha256 of the file>  <path>\n"
```

The id says *these files, from that Hub's character*. If the same character is exported again (same files, same Hub address), it gets the same id, so importing it again is skipped. A copy that shares the files (an adopted copy) gets a different id. Use the address the Hub is opened at as `source_hub.url`. The browser uses `location.origin`, so pass the same address to `tools/character_package.py export --hub-url`, and both exports then give the same id.

Test vector: for the files `parts.json` = `{"kind": "rig"}`, `pip/pieces/head-front.png` = `PNG-head` and `manifest.json` = anything, with source `https://hub.example` / `c1`, the id is `a3425619b5abc8b6d2c589ec735bdcf94f4eca31f3a8634ef4c2d8ff68a2910c`.

## Checking a package (what an importer must refuse)

Refuse the package with a plain reason in any of these cases:

1. It is not a zip, it is damaged (a CRC mismatch, cut short), it uses zip64 or encryption, it has an unsafe or repeated path, or it exceeds a limit.
2. `manifest.json` is missing or not JSON, `format` ≠ `caparison.character-package`, or `format_version` is not a number. `format_version` > 1 means "made by a newer Hub". The `package_id`, the `source_hub` `url`/`character_id`, the character's name (1–60), its `built-…` library, `parts.character` or the `files.required` list is missing.
3. `checksums.sha256` is missing or unreadable, a listed file is missing, a file does not match its checksum, a file is not listed, or `manifest.json` is not covered.
4. The recomputed package id ≠ `manifest.package_id`.
5. `parts.json` is missing or not JSON, or it is not `kind: "rig"`, `version: 2`. Also refuse it when it has no character `manifest.character.parts.character` (under its root type), the character has no `rig`, the rig's `schema` is not one the reader draws (today `caparison.rig/1`), or its `library` differs from the manifest's. Finally, refuse it when any file in its `files` list is missing.

Warn, but import, in these cases: `rig_core.exported_with` differs from the reader's rig-core, it is missing, the package has no build sheet, or the build had check warnings. Rig-core versions are hashes, not ordered numbers. A different one means "check the live preview", never "refuse".

A **collection** has `collection.json` instead of `manifest.json`:

```json
{ "format": "caparison.character-collection", "format_version": 1, "title": "Repertory characters", "exported_at": "…",
  "source_hub": { "name": "…", "url": "…" },
  "characters": [ { "folder": "characters/leo-1a2b3c4d", "name": "Leo", "package_id": "…" } ] }
```

Each `folder` holds one complete package. The files under it, with the folder prefix removed, are checked as above. The Hub splits a collection and imports one package at a time.

## Importing (how this Hub does it; the SaaS may differ)

- The character is always created as a **new** character, never written over another one. If another live character has the same name (case-insensitive), the new one is called `Name (2)`, `Name (3)`, and so on.
- **The same package id again is skipped** and the message says where the earlier import is. A unique index on the package id makes this hold even when two imports run at once. A deleted character does not count.
- Its files are written under a fresh folder (`ytch/characters/imports/<package id, first 12>-<random 8>/`). The character's `rig` is `{source, files_base, manifest_url: files_base + "parts.json", preview_url: files_base + files.sheet}`.
- It comes in **locked**, with no voice, as version 1 "Imported from …". It goes into the Library (Repertory, with its roles, tags and description) or into one channel's cast. Its origin is kept in `ytch_characters.import` (package id, source Hub, its id there, exported_at, format version, rig-core, scope, when, by whom).
- The browser checks the package only to show its preview. The server (`ytch-app` `character_import`) reads the uploaded zip back and checks it again before it writes anything. The database (`ytch_character_import`, a member function run as the person) accepts only files under the import folder.

## Exporting from the command line (migration scripts)

```bash
bin/hub export_characters > work/chars.json                  # every built character (never a voice)
bin/hub export_characters channel_id=<id> > work/chars.json  # a channel's cast
bin/hub export_characters repertory=true > work/chars.json   # the Repertory
python3 tools/character_package.py export work/chars.json --out out/packages --hub-url https://<the Hub's address> [--collection "All characters"]
python3 tools/character_package.py verify out/packages/*.zip  # exit 1 if any would be refused
```

The export reads only the characters' public files (plain HTTPS GETs) and writes nothing to the Hub. A character-library figure (Open Peeps, Humaaans, …) has no built files: it is listed as left out, and in the new Hub it is rebuilt from its library and parts.
