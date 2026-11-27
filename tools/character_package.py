#!/usr/bin/env python3
"""tools/character_package.py — character packages from the command line (hub batch 7, ERP v46).

A character package is one built character in a .zip, to move it to another Hub (the SaaS) or keep as a backup. The
format is docs/character-package/FORMAT.md; the Hub writes the same packages (Export on a character; its code:
supabase/functions/_shared/hubCharacterPackage.ts in the ERP). The same character exported here or in the Hub has the
same package id when --hub-url is the address the Hub is opened at.

    bin/hub export_characters > work/chars.json                        # every built character (no voices)
    bin/hub export_characters channel_id=<id> > work/chars.json        # a channel's cast
    bin/hub export_characters repertory=true > work/chars.json         # the Repertory
    python3 tools/character_package.py export work/chars.json --out out/packages --hub-url https://<the Hub's address>
        [--collection "All characters"]     # one collection zip instead of one zip per character
    python3 tools/character_package.py verify out/packages/pip-1a2b3c4d.character.zip   # exit 1 when it would be refused

export reads each character's public files (files_base: parts.json and every file it lists, then rig.json,
build.json, library.json, the build sheet and the uploaded sheet when they exist) with plain HTTPS GETs — no key, no
Hub write — and writes manifest.json + checksums.sha256 + the files. A character-library figure (no built files) is
listed as left out. verify runs the Hub's own import checks (format and version, checksums, package id, the rig and
every file it needs). Python 3 standard library only.
"""
import argparse
import datetime as dt
import hashlib
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

FORMAT = "caparison.character-package"
FORMAT_VERSION = 1
COLLECTION_FORMAT = "caparison.character-collection"
MANIFEST = "manifest.json"
CHECKSUMS = "checksums.sha256"
COLLECTION = "collection.json"
MAX_PACKAGE_BYTES = 40 * 1024 * 1024
MAX_FILES = 600
MAX_FILE_BYTES = 15 * 1024 * 1024
RIG_SCHEMAS = ("caparison.rig/1",)
OPTIONAL = ("build.json", "library.json", "{character}/rig.json", "{sheet}", "source/sheet.png", "source/sheet.jpg", "source/sheet.webp",
            "source/design.json")
STYLE_NOTE = 'Drawn in its own outline and colors; a channel may restyle a Repertory character to its own (unless it chose "As drawn").'


class PackageError(Exception):
    pass


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def safe_path(p):
    return (isinstance(p, str) and 0 < len(p) <= 300 and not p.startswith("/") and "\\" not in p and not re.match(r"^[a-zA-Z]:", p)
            and not any(s in ("", ".", "..") for s in p.split("/")) and not re.search(r"[\x00-\x1f]", p))


def checksums_text(shas):
    """'<sha256>  <path>\\n' for every file but the checksum file itself, sorted by path (sha256sum's format)."""
    return "".join(f"{shas[p]}  {p}\n" for p in sorted(shas) if p != CHECKSUMS)


def parse_checksums(text):
    out = {}
    for line in text.split("\n"):
        if not line.strip():
            continue
        m = re.match(r"^([0-9a-f]{64}) [ *](.+)$", line.rstrip("\r"))
        if not m:
            raise PackageError(f"checksums.sha256 has a line the Hub cannot read: {line[:80]}")
        if m.group(2) in out:
            raise PackageError(f"checksums.sha256 names {m.group(2)} twice.")
        out[m.group(2)] = m.group(1)
    return out


def package_id(shas, source_url, character_id):
    """sha256 of the files' checksum lines (all but manifest.json and checksums.sha256, sorted by path), then the line
    'source <hub url> <character id>' (FORMAT.md › The package id)."""
    body = "".join(f"{shas[p]}  {p}\n" for p in sorted(shas) if p not in (MANIFEST, CHECKSUMS))
    return sha256(f"{body}source {source_url} {character_id}\n".encode())


def slug(s):
    s = re.sub(r"[^a-z0-9]+", "-", (s or "character").lower()).strip("-")[:40]
    return s or "character"


def character_of(parts, given=None):
    types = parts.get("types") or []
    root = next((t for t in types if t.get("root")), types[0] if types else {})
    tid = root.get("id", "character")
    allc = (parts.get("parts") or {}).get(tid)
    if not isinstance(allc, dict) or not allc:
        return None
    cid = given if given in allc else next(iter(allc))
    return cid, allc[cid]


def required_files(parts):
    return ["parts.json"] + [f for f in (parts.get("files") or []) if isinstance(f, str) and f != "parts.json"]


def zip_files(files, when=None):
    """Stored (the pictures are PNGs already), in the order given."""
    when = when or dt.datetime(1980, 1, 1)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for name, data in files:
            if not safe_path(name):
                raise PackageError(f"Not a safe path in a package: {name}")
            info = zipfile.ZipInfo(name, date_time=when.timetuple()[:6])
            info.compress_type = zipfile.ZIP_STORED
            z.writestr(info, data)
    return buf.getvalue()


def unzip_files(data):
    """{path: bytes} of a zip (stored or deflated), each checked (CRC, a safe path, the limits)."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise PackageError("This is not a zip file (or it is damaged).")
    infos = [i for i in z.infolist() if not i.filename.endswith("/")]
    if len(infos) > MAX_FILES:
        raise PackageError(f"The zip has {len(infos)} files; a package has at most {MAX_FILES}.")
    out = {}
    for i in infos:
        if i.flag_bits & 1:
            raise PackageError("An encrypted zip is not supported.")
        if not safe_path(i.filename):
            raise PackageError(f"The zip has an unsafe path: {i.filename[:80]}")
        if i.filename in out:
            raise PackageError(f"The zip has {i.filename} twice.")
        if i.file_size > MAX_FILE_BYTES:
            raise PackageError(f"{i.filename} is too big.")
        try:
            out[i.filename] = z.read(i)
        except (zipfile.BadZipFile, OSError, EOFError, ValueError, NotImplementedError):
            raise PackageError(f"The zip is damaged: {i.filename} does not match its own check.")
    return out


# ---------------------------------------------------------------- export

def fetch_url(url, max_bytes=MAX_FILE_BYTES):
    """A public file (https), or None when it is not there."""
    if not url.startswith("https://"):
        return None
    req = urllib.request.Request(url, headers={"User-Agent": "caparison-hub-worker character_package"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            b = r.read(max_bytes + 1)
            return b if len(b) <= max_bytes else None
    except (urllib.error.URLError, OSError, ValueError):
        return None


def export_package(c, hub_url, rig_core=None, fetch=None, now=None, hub_name="Caparison Hub", channel=None):
    """One character record (bin/hub export_characters) -> (zip bytes, manifest, file name, files)."""
    fetch = fetch or fetch_url
    rig = c.get("rig") or {}
    if not rig.get("files_base") or not rig.get("manifest_url"):
        raise PackageError(f"{c.get('name')} is a character-library figure (no built files): only built characters can be exported.")
    base = rig["files_base"] if rig["files_base"].endswith("/") else rig["files_base"] + "/"
    pb = fetch(rig["manifest_url"])
    if pb is None:
        raise PackageError(f"{c['name']}'s parts.json could not be read.")
    try:
        parts = json.loads(pb)
    except ValueError:
        raise PackageError(f"{c['name']}'s parts.json is not JSON.")
    ch = character_of(parts, (c.get("parts") or {}).get("character"))
    if not ch:
        raise PackageError(f"{c['name']}'s parts.json has no character.")
    files = [("parts.json", pb)]
    req = required_files(parts)
    missing = []
    for f in req[1:]:
        b = fetch(base + f)
        if b is None:
            missing.append(f)
        else:
            files.append((f, b))
    if missing:
        raise PackageError(f"{c['name']}: {len(missing)} of its files could not be read ({', '.join(missing[:3])}{', …' if len(missing) > 3 else ''}).")
    prev = rig.get("preview_url") or ""
    sheet_rel = prev[len(base):] if prev.startswith(base) else None
    optional = []
    for f in OPTIONAL:
        f = f.format(character=ch[0], sheet=sheet_rel or "sheet.png")
        if f not in optional and safe_path(f) and f not in req:
            optional.append(f)
    have = []
    for f in optional:
        b = fetch(base + f)
        if b is not None:
            files.append((f, b))
            have.append(f)
    build = {}
    for f, b in files:
        if f == "build.json":
            try:
                build = json.loads(b)
            except ValueError:
                build = {}
    shas = {f: sha256(b) for f, b in files}
    now = now or dt.datetime.now(dt.timezone.utc)
    rep = {"shared": bool(c.get("repertory")), "roles": c.get("repertory_roles") or [], "tags": c.get("repertory_tags") or [],
           "description": c.get("repertory_description")}
    sheet = sheet_rel or "sheet.png"
    manifest = {
        "format": FORMAT, "format_version": FORMAT_VERSION, "package_id": package_id(shas, hub_url, c["id"]),
        "exported_at": now.isoformat().replace("+00:00", "Z"),
        "source_hub": {"name": hub_name, "url": hub_url, "character_id": c["id"], "channel": channel},
        "character": {
            "name": c["name"], "role": c.get("role"), "library": c["library"], "parts": dict(c.get("parts") or {}), "poses": c.get("poses") or {},
            "expression": c.get("expression"), "tint": c.get("tint"), "seed": c.get("seed", 1), "flip": bool(c.get("flip")),
            "sway": float(c.get("sway", 1)), "notes": c.get("notes"), "look": c.get("look"), "aliases": c.get("aliases") or [],
            "source": rig.get("source") or c.get("source") or "upload", "locked": c.get("locked") is not False, "version": c.get("rig_version"),
            "repertory": rep, "voice": None,
        },
        "build": {"build_id": rig.get("build_id") or c.get("build_id") or build.get("build_id"), "schema": build.get("schema"),
                  "checks": build.get("checks") if isinstance(build.get("checks"), dict) else ((c.get("build") or {}).get("checks") or {}),
                  "warnings": [w for w in (build.get("warnings") or []) if isinstance(w, str)], "body": build.get("body"),
                  "proportions": build.get("proportions")},
        "rig_core": {"built_with": build.get("rig_core"), "exported_with": rig_core},
        "style": {"tint": c.get("tint"), "library_tint": parts.get("tint"), "silhouette": parts.get("silhouette"), "note": STYLE_NOTE},
        "files": {"required": req, "optional": have, "bytes": sum(len(b) for _, b in files), "character": ch[0], "manifest": "parts.json",
                  "sheet": sheet if sheet in have else None, "source_sheet": next((f for f in have if f.startswith("source/sheet.")), None)},
    }
    mb = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()
    shas[MANIFEST] = sha256(mb)
    allf = [(MANIFEST, mb), (CHECKSUMS, checksums_text(shas).encode())] + files
    return zip_files(allf, now), manifest, f"{slug(c['name'])}-{manifest['package_id'][:8]}.character.zip", allf


def export_collection(packages, hub_url, title, now=None, hub_name="Caparison Hub"):
    """[(zip, manifest, name, files)] -> one collection zip (collection.json + characters/<folder>/…)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    used, entries, files = set(), [], []
    for _z, m, _n, fl in packages:
        folder = f"{slug(m['character']['name'])}-{m['package_id'][:8]}"
        k = 2
        while folder in used:
            folder = f"{slug(m['character']['name'])}-{m['package_id'][:8]}-{k}"
            k += 1
        used.add(folder)
        entries.append({"folder": f"characters/{folder}", "name": m["character"]["name"], "package_id": m["package_id"]})
        files += [(f"characters/{folder}/{f}", b) for f, b in fl]
    head = {"format": COLLECTION_FORMAT, "format_version": FORMAT_VERSION, "title": title, "exported_at": now.isoformat().replace("+00:00", "Z"),
            "source_hub": {"name": hub_name, "url": hub_url}, "characters": entries}
    return zip_files([(COLLECTION, (json.dumps(head, indent=2, ensure_ascii=False) + "\n").encode())] + files, now)


# ---------------------------------------------------------------- verify (the Hub's import checks)

def _manifest_problems(m):
    if not isinstance(m, dict):
        return ["manifest.json is not an object."]
    out = []
    if m.get("format") != FORMAT:
        out.append(f"manifest.json is not a character package (format {json.dumps(m.get('format'))}).")
    v = m.get("format_version")
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        out.append("manifest.json has no format_version.")
    elif v > FORMAT_VERSION:
        out.append(f"This package was made by a newer Hub (format {v}; this Hub reads up to {FORMAT_VERSION}).")
    elif v < 1:
        out.append(f"Unknown package format version {v}.")
    if not re.match(r"^[0-9a-f]{64}$", str(m.get("package_id") or "")):
        out.append("manifest.json has no package_id.")
    sh = m.get("source_hub")
    if not isinstance(sh, dict) or not isinstance(sh.get("url"), str) or not isinstance(sh.get("character_id"), str):
        out.append("manifest.json does not say which Hub and character it came from.")
    c = m.get("character")
    if not isinstance(c, dict):
        out.append("manifest.json has no character.")
    else:
        if not isinstance(c.get("name"), str) or not c["name"].strip() or len(c["name"].strip()) > 60:
            out.append("The character needs a name of 1–60 characters.")
        if not re.match(r"^built-[a-z0-9-]{1,33}$", str(c.get("library") or "")):
            out.append("The character is not a built character (library built-…).")
        if not isinstance(c.get("parts"), dict) or not isinstance(c["parts"].get("character"), str):
            out.append("The character's parts name no character.")
    if not isinstance(m.get("files"), dict) or not isinstance(m["files"].get("required"), list):
        out.append("manifest.json has no file list.")
    return out


def read_package(data, rig_core=None):
    """-> {ok, problems, warnings, manifest, files, character} (the same checks, in the same order, as the Hub's readPackage)."""
    out = {"ok": False, "problems": [], "warnings": [], "manifest": None, "files": {}, "character": None}
    p = out["problems"]
    if len(data) > MAX_PACKAGE_BYTES:
        p.append(f"The package is {round(len(data) / 1048576)} MB; at most {MAX_PACKAGE_BYTES // 1048576} MB.")
        return out
    try:
        files = unzip_files(data)
    except PackageError as e:
        p.append(str(e))
        return out
    out["files"] = files
    if COLLECTION in files and MANIFEST not in files:
        p.append("This is a collection of characters: choose which to import (the Hub splits it).")
        return out
    if MANIFEST not in files:
        p.append("manifest.json is missing: this is not a character package.")
        return out
    try:
        m = json.loads(files[MANIFEST])
    except ValueError:
        p.append("manifest.json is not JSON.")
        return out
    p += _manifest_problems(m)
    if p:
        return out
    out["manifest"] = m
    if CHECKSUMS not in files:
        p.append("checksums.sha256 is missing.")
        return out
    try:
        listed = parse_checksums(files[CHECKSUMS].decode("utf-8"))
    except (PackageError, UnicodeDecodeError) as e:
        p.append(str(e))
        return out
    shas = {f: sha256(b) for f, b in files.items() if f != CHECKSUMS}
    bad = [f for f in listed if f in shas and shas[f] != listed[f]]
    gone = [f for f in listed if f not in files]
    extra = [f for f in shas if f not in listed]
    if bad:
        p.append(f"{len(bad)} file{'s do' if len(bad) > 1 else ' does'} not match the checksum list ({', '.join(bad[:3])}): the package was changed or damaged.")
    if gone:
        p.append(f"{len(gone)} listed file{'s are' if len(gone) > 1 else ' is'} missing ({', '.join(gone[:3])}).")
    if extra:
        p.append(f"{len(extra)} file{'s are' if len(extra) > 1 else ' is'} not in the checksum list ({', '.join(extra[:3])}).")
    if MANIFEST not in listed:
        p.append("checksums.sha256 does not cover manifest.json.")
    if p:
        return out
    if package_id(shas, m["source_hub"]["url"], m["source_hub"]["character_id"]) != m["package_id"]:
        p.append("The package id does not match its files: the package was changed.")
        return out
    if "parts.json" not in files:
        p.append("parts.json is missing.")
        return out
    try:
        parts = json.loads(files["parts.json"])
    except ValueError:
        p.append("parts.json is not JSON.")
        return out
    if parts.get("kind") != "rig" or parts.get("version") != 2:
        p.append(f"parts.json is not a rig this Hub draws (kind {json.dumps(parts.get('kind'))}, version {json.dumps(parts.get('version'))}).")
    want = m["character"]["parts"]["character"]
    ch = character_of(parts, want)
    if not ch or ch[0] != want:
        p.append(f'parts.json has no character "{want}".')
    else:
        out["character"] = ch[0]
        rig = ch[1].get("rig")
        if not isinstance(rig, dict):
            p.append("The character has no rig.")
        elif isinstance(rig.get("schema"), str) and rig["schema"] not in RIG_SCHEMAS:
            p.append(f"The rig's format {rig['schema']} is not one this Hub draws.")
    if isinstance(parts.get("library"), str) and parts["library"] != m["character"]["library"]:
        p.append("parts.json and manifest.json name different libraries.")
    need = [f for f in required_files(parts) if f not in files]
    if need:
        p.append(f"{len(need)} part file{'s are' if len(need) > 1 else ' is'} missing ({', '.join(need[:3])}).")
    if p:
        return out
    exp = (m.get("rig_core") or {}).get("exported_with")
    if rig_core and exp and exp != rig_core:
        out["warnings"].append(f"Exported with rig-core {exp}; this Hub draws with {rig_core}. The preview below is drawn with this Hub's: check it.")
    if not exp:
        out["warnings"].append("The package does not say which rig-core it was exported with: check the preview.")
    if not (m.get("files") or {}).get("sheet"):
        out["warnings"].append("No sheet from the build in the package (the live preview is drawn from the parts).")
    nw = len((m.get("build") or {}).get("warnings") or [])
    if nw:
        out["warnings"].append(f"Its build had {nw} check warning{'s' if nw > 1 else ''}.")
    out["ok"] = True
    return out


def split_collection(data):
    """A collection -> [(name, package zip bytes)], or None when it is not one."""
    files = unzip_files(data)
    if COLLECTION not in files:
        return None
    head = json.loads(files[COLLECTION])
    if head.get("format") != COLLECTION_FORMAT:
        raise PackageError("collection.json is not a character collection.")
    out = []
    for e in head.get("characters") or []:
        folder = str(e.get("folder") or "").rstrip("/")
        if not safe_path(folder):
            continue
        inner = [(f[len(folder) + 1:], b) for f, b in files.items() if f.startswith(folder + "/")]
        if inner:
            out.append((e.get("name") or folder, zip_files(inner)))
    return out


# ---------------------------------------------------------------- the command line

def _records(path):
    if path == "-":
        data = json.load(sys.stdin)
    else:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    rows = data.get("characters") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise SystemExit("the file is bin/hub export_characters' answer ({characters: [...]}) or a list of characters")
    return rows, (data.get("library_figures_left_out", 0) if isinstance(data, dict) else 0), (data.get("channel") if isinstance(data, dict) else None)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export", help="bin/hub export_characters' answer -> packages")
    e.add_argument("records", help="the JSON file (or - for stdin)")
    e.add_argument("--out", required=True, help="the folder to write the .zip files to")
    e.add_argument("--hub-url", default=os.environ.get("YTCH_HUB_URL"), help="the address the Hub is opened at (as the browser export uses it)")
    e.add_argument("--collection", help="write ONE collection zip with this title instead of a zip per character")
    v = sub.add_parser("verify", help="check a package (or every package of a collection) as the Hub's import does")
    v.add_argument("zips", nargs="+")
    a = ap.parse_args(argv)
    if a.cmd == "export":
        if not a.hub_url or not a.hub_url.startswith("https://"):
            raise SystemExit("--hub-url https://… is required (or YTCH_HUB_URL): the address the Hub is opened at, so a package's id is the "
                             "same as the Hub's own export of that character")
        import rig_version
        rows, figs, chname = _records(a.records)
        os.makedirs(a.out, exist_ok=True)
        done, left = [], [f"{figs} character-library figure(s)"] if figs else []
        for c in rows:
            ch = next((x for x in c.get("channels") or [] if chname and x.get("channel_name") == chname), None)
            try:
                done.append(export_package(c, a.hub_url.rstrip("/"), rig_core=rig_version.current(),
                                           channel={"id": ch["channel_id"], "name": ch["channel_name"], "key": ch["key"]} if ch else None))
            except PackageError as err:
                left.append(f"{c.get('name')}: {err}")
        written = []
        if a.collection and done:
            name = f"{slug(a.collection)}-{dt.date.today().isoformat()}.characters.zip"
            with open(os.path.join(a.out, name), "wb") as fh:
                fh.write(export_collection(done, a.hub_url.rstrip("/"), a.collection))
            written.append(name)
        else:
            for z, _m, name, _f in done:
                with open(os.path.join(a.out, name), "wb") as fh:
                    fh.write(z)
                written.append(name)
        print(json.dumps({"exported": [m["character"]["name"] for _z, m, _n, _f in done], "files": written, "left_out": left}, indent=1))
        return 0 if done or not rows else 1
    import rig_version
    bad = 0
    report = []
    for path in a.zips:
        with open(path, "rb") as fh:
            data = fh.read()
        try:
            parts = split_collection(data)
        except PackageError as err:
            report.append({"file": path, "ok": False, "problems": [str(err)]})
            bad += 1
            continue
        for name, z in parts if parts is not None else [(os.path.basename(path), data)]:
            r = read_package(z, rig_core=rig_version.current())
            report.append({"file": path, "character": (r["manifest"] or {}).get("character", {}).get("name", name), "ok": r["ok"],
                           "package_id": (r["manifest"] or {}).get("package_id"), "problems": r["problems"], "warnings": r["warnings"]})
            bad += 0 if r["ok"] else 1
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
