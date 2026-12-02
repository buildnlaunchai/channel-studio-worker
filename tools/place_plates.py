#!/usr/bin/env python3
"""Places (Snowy Studio, Hub 037): a place a video needs, reused when the channel has it, else made once and saved.

Every scene's art direction brief (tools/art_brief.py) names its place. Before drawing it:

    python3 tools/place_plates.py find <channel_id> --name "Records archive" --words "basement, steel shelves, one bulb" \
        [--key records_archive] [--episode <id> | --sample <id>] --out $W/place.json
        -> {"status": "reuse", "key", "location"}   the channel's own Place: use it (backgrounds.py fetch --public)
        -> {"status": "make", "maker": "openai"|"claude", "key", "reason"}

    "claude" (the default, or OpenAI unavailable: no key, the cap reached): draw the place in code, as always.
    Hub 041, OpenAI for this video or sample (--episode / --sample; else the channel's): "saved" = reuse a saved
    place, a new one is drawn in code; "off" = never a painted place, not even a saved one ("make", maker "claude"):
    every place is drawn in code with 2.5D Depth.
    "openai": paint it once with the channel's switch on, in the Guide's style:

    python3 tools/place_plates.py make <channel_id> --key records_archive --name "Records archive" \
        --words "basement, steel shelves, one bulb" --guide $W/claim.json --brief $W/build/brief.json --scene S2 \
        [--episode <id> | --sample <id>] [--public <kit>/public] --out $W/place.json
        -> the picture (OpenAI, the Guide's style pictures as references), split into depth plates
           (tools/depth_planes.py split), uploaded, saved as a Place (location_save), copied to
           <kit>/public/locations/<key>/. Exit 4 = OpenAI was not used (the reason is printed): draw it in code.

    python3 tools/place_plates.py upgrade <channel_id> --key <key> [--public <kit>/public]   # a place painted before depth:
        # real depth layers (tools/place_depth.py) + a first animation map, saved as its next version (no OpenAI)
    python3 tools/place_plates.py save <channel_id> --folder <place folder> [--public <kit>/public]  # after editing
        # its animation map (tools/place_anim.py apply): uploaded and saved as the next version
    python3 tools/place_plates.py prompt --name … --words … --guide $W/claim.json [--brief … --scene S2]  # the prompt only

Every place made here gets REAL depth (tools/place_depth.py: depth layers + a z grid) and a first animation map; Claude
then writes the full animation map once (tools/place_anim.py). `find` says needs_depth / needs_life for an older one.

A different ANGLE of a known place is its own key next to it (`office` and `office_desk`): the same words, the
camera somewhere else. A place is never painted twice: `find` first, always. Draw it with <SpaceLocation> (2.5D
Depth on) or <DepthLocation>/<LocationScene>, people and props on top in code.
"""
import argparse
import json
import os
import re
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
STOP = {"a", "an", "the", "of", "in", "at", "on", "and", "with", "to", "by", "for", "from", "inside", "outside", "night", "day"}
LOOK_KEYS = ("Look", "look", "Art style", "Visual style", "Style", "Palette", "palette", "Line", "Texture", "Lighting", "Colors", "Colours")
NOT_LOOK = re.compile(r"^(sound|music|audio|camera|motion|pacing|hook|text|voice|narration|length|structure|characters?|people|figures)\b", re.I)


class PlaceError(RuntimeError):
    pass


def _hub(tool, args):
    import sfx
    return sfx.hub(tool, args)


def slug(s):
    k = re.sub(r"[^a-z0-9]+", "_", str(s or "").lower()).strip("_")[:40].strip("_")
    if not k or not k[0].isalpha():
        k = ("place_" + k)[:40].strip("_")
    return k


def _words(s):
    return {w for w in re.sub(r"[^a-z0-9 ]+", " ", str(s or "").lower()).split() if w not in STOP and len(w) > 2}


def match(name, words, locations, key=None):
    """The channel's Place that IS this place: the same key, else the name's words mostly the same and the
    description overlapping. -> (location row, score) or (None, best score). Never a loose match: a wrong place
    is worse than a new one."""
    best, score = None, 0.0
    nm = _words(name)
    wd = nm | _words(words)
    for L in locations or []:
        if key and L.get("key") == key:
            return L, 1.0
        ln = _words(L.get("name")) | _words(L.get("key", "").replace("_", " "))
        lw = ln | _words(L.get("words"))
        if not nm or not ln:
            continue
        name_j = len(nm & ln) / len(nm | ln)
        all_j = len(wd & lw) / max(1, len(wd | lw))
        s = 0.7 * name_j + 0.3 * all_j
        if s > score:
            best, score = L, s
    return (best, score) if score >= 0.6 else (None, score)


def guide_look(claim):
    """The Guide's Look as lines (the style section's look fields only) and its style picture URLs."""
    lines, pics = [], []
    text = json.dumps(claim)
    for m in re.finditer(r"https://[^\s\"'<>]+?\.(?:png|jpe?g|webp)", text, re.I):
        if m.group(0) not in pics:
            pics.append(m.group(0))

    def walk(o):
        if isinstance(o, dict):
            if o.get("kind") == "style" or o.get("id") == "style":
                for k, v in (o.get("fields") or o.get("data") or o).items():
                    if isinstance(v, str) and v.strip() and not NOT_LOOK.match(k.strip()) and k not in ("kind", "id", "title"):
                        lines.append(f"{k}: {v.strip()}")
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(claim)
    seen, out = set(), []
    for x in lines:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out[:12], pics


def scene_brief(brief, scene):
    for s in (brief or {}).get("scenes") or []:
        if str(s.get("id")) == str(scene):
            return s
    return None


PERSON = re.compile(r"\b(he|she|they|him|her|man|men|woman|women|boy|girl|kid|child|person|people|crowd|someone)\b", re.I)


def _is_person(x):
    """A brief item that is a person (they are drawn in code on top, never painted): a person word, or a name."""
    first = x.strip().split()[0] if x.strip() else ""
    return bool(PERSON.search(x)) or (first[:1].isupper() and first not in ("A", "An", "The", "One", "Two", "Three", "Some", "Old", "Tall", "Low"))


def prompt(name, words, look_lines, b=None):
    """The picture's prompt: the place in the Guide's style, empty of people and letters, staged for depth."""
    parts = [f"A background painting for an animated video: {name}." + (f" {words}." if words else "")]
    if b:
        det = [d for d in (b.get("details") or []) if isinstance(d, str)][:15]
        if det:
            parts.append("The place holds: " + "; ".join(det) + ".")
        lights = [f"{L.get('source')} ({L.get('color', '')}, from the {L.get('side', 'side')})" for L in b.get("light") or [] if isinstance(L, dict)]
        if lights:
            parts.append("Light: " + "; ".join(lights) + ".")
        for k, lab in (("far", "Far away"), ("mid", "In the middle distance"), ("near", "Close to the camera, at the edges only")):
            v = [x for x in (b.get(k) or []) if isinstance(x, str) and not _is_person(x)]
            if v:
                parts.append(f"{lab}: " + "; ".join(v) + ".")
    parts.append("Style, follow exactly: " + (" ".join(look_lines) if look_lines else "the style of the reference pictures") + ".")
    parts.append("Composition: a wide establishing view at eye level, 16:9; the horizon or the back wall's base at about half the "
                 "height; a clear floor in the lower half with open space in the middle for characters to stand; depth from near "
                 "to far; atmosphere and light that make it feel lived in.")
    parts.append("No people, no animals, no characters, no faces. No text, letters, numbers, signs with words, logos or watermarks.")
    return "\n".join(parts)


def _locations(channel_id, hub_fn):
    ans = hub_fn("channel_locations", {"channel_id": channel_id})
    return (ans or {}).get("locations") or [] if isinstance(ans, dict) else []


def budget(channel_id, episode=None, sample=None, hub_fn=None):
    """The channel's OpenAI answer for this video or sample (Hub 041: openai_use on | saved | off). {} on an older Hub."""
    hub_fn = hub_fn or _hub
    args = {"channel_id": channel_id}
    if episode:
        args["episode_id"] = episode
    if sample:
        args["sample_id"] = sample
    try:
        return hub_fn("openai_budget", args) or {}
    except Exception as e:  # noqa: BLE001 — an older Hub: no places switch
        return {"error": str(e)[:80]}


def made_for(episode=None, sample=None):
    """Hub 046: the video or sample a new place is made for ('episode:<id>' | 'sample:<id>')."""
    return f"episode:{episode}" if episode else f"sample:{sample}" if sample else None


def reusable(locations, episode=None, sample=None, fresh=False):
    """Hub 046 (3 Dec 2026): every video makes its own sets. Reused: the places a person KEPT (pinned) and the ones made
    earlier for THIS video or sample (the same place looks the same in every scene). fresh (an admin's Compare set
    makers): only this sample's own. An older Hub without `pinned`: every place, as before."""
    mine = made_for(episode, sample)
    if not any("pinned" in L for L in locations):
        return [] if fresh else list(locations)
    return [L for L in locations if (mine and L.get("made_for") == mine) or (not fresh and L.get("pinned"))]


def new_key(base, locations):
    """A key for a new set that never lands on a kept place (the Hub refuses to overwrite one)."""
    taken = {L.get("key") for L in locations if L.get("pinned")}
    if base not in taken:
        return base
    for i in range(2, 100):
        k = f"{base[:36]}_{i}"
        if k not in taken:
            return k
    return f"{base[:30]}_{len(locations)}"


SET_MAKERS = ("claude", "recraft_vector", "flux2", "nano_banana", "openai", "mix")


def find(channel_id, name, words="", key=None, hub_fn=None, episode=None, sample=None, set_maker=None, fresh=False):
    hub_fn = hub_fn or _hub
    b = budget(channel_id, episode, sample, hub_fn)
    mode = b.get("openai_use") or "on"
    every = _locations(channel_id, hub_fn)
    if mode == "off":   # Hub 041: no OpenAI pictures at all, not even a saved painted place
        return {"status": "make", "maker": "claude", "openai_use": "off", "key": new_key(key or slug(name), every),
                "reason": "pictures are off for this video: draw the place in code (2.5D Depth), never a painted place"}
    pool = every if mode == "saved" else reusable(every, episode, sample, fresh)
    L, score = match(name, words, pool, key)
    if L:
        loc = L.get("location") or {}
        res = {"status": "reuse", "key": L["key"], "name": L.get("name"), "score": round(score, 2), "location": L, "openai_use": mode,
               "kept": bool(L.get("pinned"))}
        painted = bool(loc.get("synthetic")) or (loc.get("source") or {}).get("maker") in ("openai", "recraft_vector", "flux2", "nano_banana")
        if painted and not (loc.get("depth") or {}).get("layers"):
            res["needs_depth"] = True      # painted before depth existed: place_plates.py upgrade (no OpenAI, once)
        if painted and not (loc.get("life") or {}).get("spots"):
            res["needs_life"] = True       # no animation map yet: write it once (LIFE_TODO)
        if res.get("needs_depth") or res.get("needs_life"):
            res["do"] = (f"python3 tools/place_plates.py upgrade {channel_id} --key {L['key']} --public <kit>/public"
                         + (f" --sample {sample}" if sample else "") + " (depth + a first "
                         "animation map, saved as its next version), then " + LIFE_TODO)
        return res
    k = new_key(key or slug(name), every)
    sm = set_maker if set_maker in SET_MAKERS else None
    maker, reason = "claude", "the channel draws its sets with Claude (Guide › Pictures and sets)"
    if b.get("error"):
        reason = f"the Hub has no places switch yet ({b['error']})"
    elif mode == "saved":
        reason = "pictures are on saved only for this video: a new place is drawn in code"
    elif float(b.get("cap_usd") or 0) and float(b.get("cap_usd") or 0) - float(b.get("spent_usd") or 0) < 0.25:
        reason = "the monthly picture limit is reached: draw it in code"
    elif sm and sm not in ("claude", "mix"):
        maker, reason = sm, f"the set maker is {sm}: make the still set with tools/set_maker.py, cut it, save it"
    elif sm == "mix":
        maker, reason = "mix", "you choose: a picture (tools/set_maker.py) for a big place, code for a simple one"
    elif b.get("places_maker") == "openai":
        maker, reason = "openai", "the channel paints new places with OpenAI"
    res = {"status": "make", "maker": maker, "key": k, "reason": reason, "closest": round(score, 2), "openai_use": mode,
           "made_for": made_for(episode, sample)}
    if maker not in ("claude", "mix", "openai"):
        mf = f" --episode {episode}" if episode else f" --sample {sample}" if sample else ""
        res["do"] = (f"python3 tools/set_maker.py make {channel_id} --maker {maker} --key {k} --prompt-file <prompt>{mf} "
                     f"--out <kit>/public/places/{k}; place_cut.py cut; place_anim.py; "
                     f"python3 tools/place_plates.py save {channel_id} --folder <kit>/public/places/{k}{mf}")
    return res


def _put(up, path):
    import subprocess
    r = subprocess.run(["curl", "-sf", "-X", "PUT", "-H", f"Content-Type: {up['contentType']}", "--upload-file", path, up["signedUrl"]],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise PlaceError(f"the upload of {os.path.basename(path)} failed")


def make(channel_id, key, name, words="", claim=None, brief=None, scene=None, episode=None, public=None, work="work/places",
         hub_fn=None, put_fn=None, download_fn=None, log=print, sample=None):
    import characters as chars
    import depth_planes
    hub_fn = hub_fn or _hub
    if not KEY_RE.match(key or ""):
        raise PlaceError("A place key is lowercase letters, digits and _, starting with a letter.")
    look, pics = guide_look(claim or {})
    p = prompt(name, words, look, scene_brief(brief, scene) if scene else None)
    args = {"channel_id": channel_id, "prompt": p, "place": name[:60], "references": [u for u in pics if "/ytch/" in u][:3]}
    if episode:
        args["episode_id"] = episode
    if sample:
        args["sample_id"] = sample
    note(sample, f"Place {name[:40]}: painting it with OpenAI")
    img = hub_fn("place_image", args)
    if not isinstance(img, dict) or not img.get("url"):
        raise PlaceError("place_image answered no picture")
    os.makedirs(work, exist_ok=True)
    pic = os.path.join(work, f"{key}-openai.png")
    chars._get(img["url"], pic, download_fn)
    folder, loc = depth_planes.split(pic, work, key, name=name, words=words, log=log)
    import shutil
    shutil.copy(pic, os.path.join(folder, "still.png"))
    loc["source"] = {"maker": "openai", "cost_usd": img.get("cost_usd"), "model": img.get("model")}
    with open(os.path.join(folder, "location.json"), "w", encoding="utf-8") as fh:
        json.dump(loc, fh, indent=1)
    note(sample, f"Place {name[:40]}: depth map")
    loc = deepen(folder, log)
    note(sample, f"Place {name[:40]}: saving")
    saved, base, preview = save(channel_id, key, name, words, folder, hub_fn, put_fn, public, made=made_for(episode, sample))
    log(f"place {key}: painted with OpenAI (about ${img.get('cost_usd')}), saved as version {(saved or {}).get('version')}")
    return {"status": "made", "key": key, "base": f"locations/{key}", "files_base": base, "location": loc, "saved": saved,
            "cost_usd": img.get("cost_usd"), "folder": folder, "life_todo": LIFE_TODO}


LIFE_TODO = ("Write this place's animation map once (in a sample, first: python3 tools/sample_run.py step <sample> building "
             "--detail \"Place <key>: animation map\", so the Hub sees it working): python3 tools/place_anim.py sheet <folder> --out $W/sheet.png, LOOK at it, "
             "write $W/anim.json (every lamp, window, fire, flag, tree, water, smoke, steam, the weather), place_anim.py check, "
             "place_anim.py apply <folder> $W/anim.json, then place_plates.py save <channel> --folder <folder>.")


class Stopped(Exception):
    """A person cancelled the sample (tools/progress.py exit 3): stop, save nothing."""


def note(sample, detail):
    """A sample's progress line while places are made (they take minutes; the Hub stops a sample that is quiet too
    long). Exit 3 from the Hub = a person cancelled: Stopped. Anything else never stops the work."""
    if not sample:
        return
    import subprocess
    try:
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_run.py"), "step",
                            sample, "building", "--detail", detail[:120]], capture_output=True, text=True, timeout=120)
    except Exception:  # noqa: BLE001
        return
    if r.returncode == 3:
        raise Stopped(detail)


def deepen(folder, log=print):
    """Real depth (tools/place_depth.py) and a first animation map (warm lights as glows) for a place folder. Never
    fails the work: without them the place is drawn as one flat picture, as before."""
    with open(os.path.join(folder, "location.json"), encoding="utf-8") as fh:
        loc = json.load(fh)
    try:
        import place_depth
        loc = place_depth.make(folder, log=log)
    except Exception as e:  # noqa: BLE001
        log(f"place {loc.get('key')}: no depth layers ({str(e)[:160]}); it is drawn as one flat picture")
    try:
        if not (loc.get("life") or {}).get("spots"):
            import place_anim
            first = place_anim.auto(folder)
            if first["spots"]:
                loc = place_anim.apply(folder, first)
    except Exception as e:  # noqa: BLE001
        log(f"place {loc.get('key')}: no first animation map ({str(e)[:120]})")
    return loc


def save(channel_id, key, name, words, folder, hub_fn=None, put_fn=None, public=None, made=None):
    """Every file of a place folder uploaded into a new Hub folder, then location_save (the same key = a new version).
    -> (saved, files_base, preview_url)."""
    import uuid as _uuid
    hub_fn = hub_fn or _hub
    with open(os.path.join(folder, "location.json"), encoding="utf-8") as fh:
        loc = json.load(fh)
    build = str(_uuid.uuid4())
    base, preview = None, None
    for f in sorted(os.listdir(folder)):
        if not re.match(r"^[a-z0-9_.-]+\.(png|json)$", f):
            continue
        up = hub_fn("upload_url", {"file_name": f"{build}/places/{key}/{f}", "kind": "character", "channel_id": channel_id})
        (put_fn or _put)(up, os.path.join(folder, f))
        if f == "location.json":
            base = up["publicUrl"][: -len("location.json")]
        if f in ("still.png",) or (f == "base.png" and not preview):
            preview = up["publicUrl"]
    if not base:
        raise PlaceError("location.json was not uploaded")
    saved = hub_fn("location_save", {"channel_id": channel_id, "key": key, "name": name or loc.get("name") or key,
                                     "words": (words or loc.get("words") or "")[:300], "files_base": base, "location": loc,
                                     "preview_url": preview, **({"made_for": made} if made else {})})
    if public:
        import shutil
        dest = os.path.join(public, "locations", key)
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        shutil.copytree(folder, dest)
    return saved, base, preview


def upgrade(channel_id, key, work="work/places", public=None, hub_fn=None, put_fn=None, download_fn=None, log=print, sample=None):
    """A saved place painted before depth existed: its files downloaded, real depth and a first animation map made,
    saved again as its next version (same key). The picture is never painted again (no OpenAI)."""
    import characters as chars
    hub_fn = hub_fn or _hub
    L = next((x for x in _locations(channel_id, hub_fn) if x.get("key") == key), None)
    if not L:
        raise PlaceError(f"the channel has no place {key}")
    base = L.get("files_base") or ""
    loc = L.get("location") or {}
    if not base.startswith("https://") or not base.endswith("/"):
        raise PlaceError(f"the place {key} has no files folder")
    folder = os.path.join(work, key)
    os.makedirs(folder, exist_ok=True)
    note(sample, f"Place {key}: getting its picture")
    files = [x.get("file") for x in loc.get("layers") or []] + ["location.json"]
    for f in files:
        if not f or f.startswith("/") or ".." in f.split("/"):
            raise PlaceError(f"the place {key} has an unsafe file name")
        chars._get(base + f, os.path.join(folder, f), download_fn)
    try:
        chars._get(base + "still.png", os.path.join(folder, "still.png"), download_fn)
    except Exception:  # noqa: BLE001 — an older place without its still: the plates are stacked instead
        pass
    note(sample, f"Place {key}: depth map")
    loc = deepen(folder, log)
    note(sample, f"Place {key}: saving")
    saved, fb, _p = save(channel_id, key, L.get("name"), L.get("words"), folder, hub_fn, put_fn, public)
    log(f"place {key}: depth {((loc.get('depth') or {}).get('source'))}, {len((loc.get('life') or {}).get('spots') or [])} life spot(s), "
        f"saved as version {(saved or {}).get('version')}")
    return {"status": "upgraded", "key": key, "folder": folder, "files_base": fb, "location": loc, "saved": saved, "life_todo": LIFE_TODO}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find")
    f.add_argument("channel_id")
    for s in (f,):
        s.add_argument("--name", required=True)
        s.add_argument("--words", default="")
        s.add_argument("--key")
        s.add_argument("--out")
        s.add_argument("--episode", help="the video (Hub 041: its own OpenAI choice)")
        s.add_argument("--sample", help="the Studio sample (Hub 041: its own OpenAI choice)")
        s.add_argument("--set-maker", choices=SET_MAKERS, help="Hub 045: who makes a NEW set (has_work set_makers, or the sample's own)")
        s.add_argument("--fresh", action="store_true", help="Hub 046: an admin's Compare set makers sample: reuse nothing but its own")
    m = sub.add_parser("make")
    m.add_argument("channel_id")
    m.add_argument("--key", required=True)
    m.add_argument("--name", required=True)
    m.add_argument("--words", default="")
    m.add_argument("--guide")
    m.add_argument("--brief")
    m.add_argument("--scene")
    m.add_argument("--episode")
    m.add_argument("--sample")
    m.add_argument("--public")
    m.add_argument("--work", default="work/places")
    m.add_argument("--out")
    u = sub.add_parser("upgrade")
    u.add_argument("channel_id")
    u.add_argument("--key", required=True)
    u.add_argument("--public")
    u.add_argument("--work", default="work/places")
    u.add_argument("--out")
    u.add_argument("--sample", help="a Studio sample: its progress line says which place (the Hub never thinks it stalled)")
    sv = sub.add_parser("save")
    sv.add_argument("channel_id")
    sv.add_argument("--folder", required=True)
    sv.add_argument("--public")
    sv.add_argument("--episode", help="Hub 046: the video this place was made for")
    sv.add_argument("--sample", help="Hub 046: the sample this place was made for")
    sv.add_argument("--out")
    pr = sub.add_parser("prompt")
    pr.add_argument("--name", required=True)
    pr.add_argument("--words", default="")
    pr.add_argument("--guide")
    pr.add_argument("--brief")
    pr.add_argument("--scene")
    a = ap.parse_args(argv)

    def load(p):
        if not p:
            return None
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)

    try:
        if a.cmd == "find":
            res = find(a.channel_id, a.name, a.words, a.key, episode=a.episode, sample=a.sample, set_maker=a.set_maker, fresh=a.fresh)
        elif a.cmd == "upgrade":
            try:
                res = upgrade(a.channel_id, a.key, a.work, a.public, sample=a.sample)
            except Stopped:
                print(json.dumps({"status": "stopped"}))
                return 3
            except Exception as e:  # noqa: BLE001 — never fails a video: the place is drawn as one flat picture
                print(json.dumps({"status": "flat", "reason": str(e)[:300] or type(e).__name__}))
                return 4
        elif a.cmd == "save":
            with open(os.path.join(a.folder, "location.json"), encoding="utf-8") as fh:
                loc = json.load(fh)
            saved, fb, _p = save(a.channel_id, loc.get("key") or os.path.basename(os.path.normpath(a.folder)), loc.get("name"),
                                 loc.get("words"), a.folder, public=a.public, made=made_for(a.episode, a.sample))
            res = {"status": "saved", "key": loc.get("key"), "files_base": fb, "saved": saved}
        elif a.cmd == "prompt":
            look, _ = guide_look(load(a.guide) or {})
            print(prompt(a.name, a.words, look, scene_brief(load(a.brief), a.scene) if a.scene else None))
            return 0
        else:
            try:
                res = make(a.channel_id, a.key, a.name, a.words, load(a.guide), load(a.brief), a.scene, a.episode, a.public, a.work,
                           sample=a.sample)
            except Stopped:
                print(json.dumps({"status": "stopped"}))
                return 3
            except Exception as e:  # noqa: BLE001 — a video never fails for a place: draw it in code
                print(json.dumps({"status": "claude", "reason": str(e)[:300] or type(e).__name__}))
                return 4
    except PlaceError as e:
        print(json.dumps({"error": str(e)}))
        return 1
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != "location"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
