#!/usr/bin/env python3
"""ElevenLabs voice for samples and reference videos — checked against the
official API reference (elevenlabs.io/docs, read 20 Nov 2026; worker
contract 24, §3.15). It replaces the hand-written TTS calls that left the
last sample silent.

    python3 tools/eleven_tts.py voices [--json out.json] [--sync]
    python3 tools/eleven_tts.py models [--json out.json]          # hub batch 3: the account's TTS models + the default
    python3 tools/eleven_tts.py check-voice <voice_id>
    python3 tools/eleven_tts.py tidy <clip> <out.wav> [--words w.json]   # hub batch 3: the line-end fix (tools/vo_tidy.py)
    python3 tools/eleven_tts.py run work/vo/jobs.json --out-dir work/vo --clips-out work/vo/clips.json \\
        [--model auto] [--settings '{"stability": 0.5}'] [--names '{"<voice_id>": "Rosa"}'] \\
        [--sample S --claim C] [--channel CH --guide-version N] [--no-cache] [--concurrency 3] \\
        [--fail-json work/vo/fail.json] [--stats work/stats/tts.json]

voices — the account's own voices ("My Voices" and the default ones):
  GET /v2/voices?page_size=100[&next_page_token=…] → {voices[], has_more,
  next_page_token}; each kept as {voice_id, name, category, labels,
  description, preview_url}. --sync sends them to the Hub (bin/hub
  el_voices_sync) for the Studio's voice picker.
models — GET /v1/models (hub batch 3, checked 23 Nov 2026): the account's
  text-to-speech models (can_do_text_to_speech; never Flash, Turbo,
  conversational, speech-to-speech or voice design), newest first, and the
  DEFAULT = the newest expressive one (eleven_v3 or newer: eleven_v4 >
  eleven_v3), else the newest, else eleven_v3. `--model auto` (the default)
  resolves to it.
check-voice — GET /v1/voices/{voice_id}: exit 0 = the voice is in the
  account (usable for TTS), 1 = it is not (404 voice_not_found: a Voice
  Library voice must be ADDED first — POST /v1/voices/add/{public_user_id}/
  {voice_id} answers a NEW voice_id; a sample never uses a library voice),
  2 = ElevenLabs could not say (key, network).
run — one TTS call per job of tools/reference.py tts-plan (3 at a time):
  POST /v1/text-to-speech/{voice_id}/with-timestamps?output_format=mp3_44100_192
  (mp3_44100_128 when the plan does not offer 192 kbps) with {text, model_id,
  voice_settings (only when given), previous_text, next_text}. The answer is
  JSON, not audio: {audio_base64, alignment: {characters,
  character_start_times_seconds, character_end_times_seconds},
  normalized_alignment}; the audio is decoded from base64 and the
  characters become word times (a word = a run of non-space characters:
  its first character's start, its last character's end). Every clip is
  checked (it decodes, lasts ≥ 0.3 s, has speech: tools/speech.py clip).
  Each line is cached in R2 by sha256(["tts/1", voice_id, model, settings,
  text, previous_text, next_text]) (tools/asset_cache.py): a cached line
  costs nothing. Busy (429 rate_limit_exceeded, concurrent_limit_exceeded,
  system_busy) and 5xx are retried twice (2 s, then 6 s). Flash, Turbo and
  conversational models are refused (never for the voice-over).
  Hub batch 3: each job may carry its own `model_id` (the cast member's
  model, else the Guide's channel default; else --model). An EXPRESSIVE model
  (eleven_v3 or newer) speaks each line with the lines around it as plain
  `previous_text`/`next_text`, and the script's directions become audio tags
  (`direct`: [beat] → [short pause], [pause], [whispering] → [whispers],
  [nervously] → [nervously]; a long stage direction is dropped); the tags are
  never word times. Its voice_settings keep only what the model takes. Every
  clip, made or cached, is TIDIED (tools/vo_tidy.py): it ends after its last
  word (a trailing breath or partial sound removed, never inside the word),
  fades out and gets a soft room-tone tail.
  Writes <out-dir>/<line_id>.mp3 (as ElevenLabs sent it), <line_id>.wav (the
  tidied clip) and --clips-out in tools/reference.py
  assemble's shape ({clips: [{line_id, speaker, duration_s, file, words, mouth, model}],
  order}). Progress: tools/progress.py sample … voicing, "<name> · n of N
  lines".

Exit codes (run): 0 every line has audio · 5 a line has no audio (nothing
is ever left silent: --fail-json gets {error, suggestion, failed_lines} for
sample_fail / finish_stage) · 3 STOP (a person cancelled) · 2 bad
arguments (a Flash/Turbo model, no jobs).

The network secret adds the xi-api-key header in the cloud; no key is
sent from here and none is printed (an ELEVENLABS_API_KEY in the
environment is used only for a local test, as tools/sfx_eleven.py does).
"""
import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import asset_cache  # noqa: E402
import sfx_eleven as el  # noqa: E402
import kokoro_tts  # noqa: E402  (Channel Studio)

TTS_PATH = "/v1/text-to-speech/{voice_id}/with-timestamps"
VOICES_PATH = "/v2/voices"
VOICE_PATH = "/v1/voices/{voice_id}"
DEFAULT_MODEL = "auto"                            # hub batch 3: the newest expressive model on the account
FALLBACK_MODEL = "eleven_v3"
MODELS_PATH = "/v1/models"
FORMATS = ("mp3_44100_192", "mp3_44100_128")      # docs: 192 kbps needs Creator or above
BANNED = re.compile(r"flash|turbo|conversational")
RETRY_WAITS = (2.0, 6.0)                          # busy / 5xx / no answer: twice more
PAGE_SIZE = 100                                   # docs: page_size can not exceed 100
MAX_PAGES = 20
STOP, NO_AUDIO, BAD_ARGS = 3, 5, 2


class Stopped(Exception):
    pass


class TtsError(Exception):
    """A line ElevenLabs could not speak: error and suggestion are plain words (no key, no stack trace)."""

    def __init__(self, error, suggestion, status=None, code="", retry=False):
        super().__init__(error)
        self.error, self.suggestion, self.status, self.code, self.retry = error, suggestion, status, code, retry


PICK = "Pick another voice in the sample's Voice menu (My Voices), or add this voice to My Voices in ElevenLabs, then make the sample again."


def explain(status, body=b"", voice=None):
    """HTTP status + ElevenLabs' documented error body -> TtsError with a suggestion a person can act on."""
    code, msg = el.error_code(body)
    low = f"{code} {msg}"
    who = f'the voice "{voice}"' if voice else "this voice"
    if status == 402 or code in el.CREDIT_CODES or re.search(r"insufficient[_ ]credits|not enough credits", low):
        return TtsError("ElevenLabs is out of credits.", "Add ElevenLabs credits, or make the sample with No voice.", status, code)
    if status == 401 or code in el.KEY_CODES:
        return TtsError("ElevenLabs did not accept the key.", "An Admin checks the ElevenLabs key of the cloud environment, then make the sample again.",
                        status, code)
    if code == "voice_access_denied" or (status == 403 and "voice" in low):
        return TtsError(f"Your ElevenLabs account may not use {who}.", PICK, status, code)
    if status == 404 or code in ("voice_not_found", "invalid_voice_id"):
        if "model" in low:
            return TtsError("ElevenLabs does not know this model.", "Pick another model in Studio › Guide › Voice model (e.g. eleven_v3 or eleven_multilingual_v2).", status, code)
        return TtsError(f"{who[0].upper()}{who[1:]} is not in your ElevenLabs account (voice not found).", PICK, status, code)
    if code in ("unsupported_model", "model_not_found") or "model" in code:
        return TtsError("This ElevenLabs model can't speak text.", "Pick another model in Studio › Guide › Voice model (e.g. eleven_v3 or eleven_multilingual_v2).", status, code)
    if code in ("text_too_long", "max_character_limit_exceeded") or "too long" in low:
        return TtsError("A line is too long for the voice model.", "Split the long line into shorter ones, then make it again.", status, code)
    if status == 403:
        return TtsError("Your ElevenLabs plan does not allow this.", "Check the ElevenLabs plan, or make the sample with No voice.", status, code)
    if status == 429 or code in el.BUSY_CODES:
        return TtsError("ElevenLabs is busy (too many requests at once).", "Try again in a minute.", status, code, retry=True)
    if status is None:
        return TtsError("ElevenLabs did not answer.", "Try again in a few minutes.", None, code, retry=True)
    if status >= 500:
        return TtsError(f"ElevenLabs had a problem (HTTP {status}).", "Try again in a few minutes.", status, code, retry=True)
    safe = re.sub(r"\s+", " ", msg)[:160]
    return TtsError(f"ElevenLabs refused the line (HTTP {status}{': ' + safe if safe else ''}).",
                    "Check the line and the voice, then make it again.", status, code)


# ---------------------------------------------------------------- models (hub batch 3)

BANNED_LIST = re.compile(r"flash|turbo|conversational|_sts_|ttv|text_to_sound|music")


def model_rank(mid):
    m = re.match(r"^eleven_v(\d+)(?:_(\d+))?$", mid)
    if m:
        return int(m.group(1)) * 100 + int(m.group(2) or 0)
    g = re.search(r"_v(\d+)(?:_(\d+))?$", mid)
    return int(g.group(1)) * 10 + int(g.group(2) or 0) if g else 0


def is_expressive(mid):
    """eleven_v3 and newer: audio tags, line by line."""
    m = re.match(r"^eleven_v(\d+)", mid or "")
    return bool(m) and int(m.group(1)) >= 3 and not BANNED.search(mid)


def models_from(rows):
    """GET /v1/models rows -> the TTS models a voice-over may use, newest first."""
    out = []
    for r in rows if isinstance(rows, list) else []:
        mid = (r or {}).get("model_id") or ""
        if not re.match(r"^eleven_[a-z0-9_]{1,50}$", mid) or BANNED_LIST.search(mid) or r.get("can_do_text_to_speech") is False:
            continue
        out.append({"model_id": mid, "name": r.get("name") or mid, "expressive": is_expressive(mid),
                    "max_chars": r.get("maximum_text_length_per_request")})
    return sorted(out, key=lambda m: (-model_rank(m["model_id"]), m["model_id"]))


def pick_default(models):
    return next((m["model_id"] for m in models if m["expressive"]), None) or (models[0]["model_id"] if models else FALLBACK_MODEL)


def list_models(get_fn=None):
    get_fn = get_fn or get
    status, data = get_fn(MODELS_PATH, None)
    if status != 200:
        raise explain(status, data)
    return models_from(json.loads(data))


def resolve_model(model, get_fn=None, cache=None):
    """"auto" (or nothing) -> the account's newest expressive model (GET /v1/models; eleven_v3 when it cannot say)."""
    m = (model or "auto").strip()
    if m != "auto":
        return m
    cache = cache if cache is not None else {}
    if "auto" not in cache:
        try:
            cache["auto"] = pick_default(list_models(get_fn))
        except (TtsError, ValueError):
            cache["auto"] = FALLBACK_MODEL
    return cache["auto"]


# script directions -> audio tags (eleven_v3 and newer; elevenlabs.io/docs best practices: no SSML breaks there)
TAG_MAP = [(re.compile(r"^(beat|a beat|short beat)$"), "[short pause]"), (re.compile(r"^(pause|a pause)$"), "[pause]"),
           (re.compile(r"^(long pause|long beat)$"), "[long pause]"), (re.compile(r"^(short pause|brief pause)$"), "[short pause]"),
           (re.compile(r"^whisper(s|ing|ed)?$|^(in a )?whisper$"), "[whispers]"), (re.compile(r"^sigh(s|ing)?$"), "[sighs]"),
           (re.compile(r"^laugh(s|ing)?$"), "[laughs]"), (re.compile(r"^chuckl(e|es|ing)$"), "[chuckles]"),
           (re.compile(r"^exhal(e|es|ing)$"), "[exhales]"), (re.compile(r"^inhal(e|es|ing)$"), "[inhales deeply]"),
           (re.compile(r"^clears? (her|his|their)? ?throat$"), "[clears throat]")]
DIRECTION = re.compile(r"\[([^\]]{1,80})\]|^\(([^)]{1,60})\)\s*")


def _tag(words):
    w = re.sub(r"\s+", " ", words.strip().lower()).strip(" .,:;")
    for rx, tag in TAG_MAP:
        if rx.match(w):
            return tag
    # a short delivery note ("nervously", "dry amusement", "quietly, firm") is a tag as it is; a stage
    # direction ("Mira picks up the watch") is not spoken and is dropped
    if 1 <= len(w.split()) <= 3 and re.fullmatch(r"[a-z][a-z ,'-]*", w) and not re.search(r"\b(picks?|walks?|opens?|turns?|"
                                                                                           r"looks?|enters?|exits?|sits?|stands?)\b", w):
        return f"[{w}]"
    return ""


def direct(raw, model):
    """The words to send. An expressive model: the script's directions as audio tags; any other: the plain line."""
    raw = re.sub(r"\s+", " ", raw or "").strip()
    if not is_expressive(model):
        return re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", " ", raw)).strip()
    out = DIRECTION.sub(lambda m: f" {_tag(m.group(1) or m.group(2))} ", raw)
    out = re.sub(r"\s+", " ", out).strip()
    out = re.sub(r"(\[[^\]]+\])(\s*\1)+", r"\1", out)                 # one tag, not two in a row
    return out


def settings_for(model, settings):
    """Only the voice_settings the model takes: eleven_v4 and newer: stability, similarity (no style, no speed);
    eleven_v3: no style."""
    if not settings:
        return settings
    s = dict(settings)
    m = re.match(r"^eleven_v(\d+)", model or "")
    if m and int(m.group(1)) >= 4:
        s = {k: v for k, v in s.items() if k in ("stability", "similarity_boost", "use_speaker_boost")}
    elif m and int(m.group(1)) == 3:
        s.pop("style", None)
    return s or None


def check_model(model):
    m = (model or "").strip()
    if not re.match(r"^eleven_[a-z0-9_]{1,50}$", m):
        raise TtsError(f'"{model}" is not an ElevenLabs model id.', "Pick another model in Studio › Guide › Voice model (e.g. eleven_v3 or eleven_multilingual_v2).")
    if BANNED.search(m):
        raise TtsError(f"{m} is a Flash, Turbo or conversational model; the voice-over never uses one.",
                       "Pick another model in Studio › Guide › Voice model (eleven_v3 or eleven_multilingual_v2).")
    return m


# ---------------------------------------------------------------- HTTP

def post(path, query, body):
    return el.http("POST", path, query, body, timeout=180)


def get(path, query=None):
    return el.http("GET", path, query, None, timeout=60)


def request_body(job, model, settings=None):
    """The documented body: text, model_id, voice_settings only when given, previous_text / next_text when there.
    Hub batch 3: the text is direct(raw, model) (audio tags for an expressive model); the context stays plain."""
    body = {"text": direct(job.get("raw") or job["text"], model) or job["text"], "model_id": model}
    settings = settings_for(model, settings)
    if settings:
        body["voice_settings"] = settings
    for k in ("previous_text", "next_text"):
        if job.get(k):
            body[k] = job[k]
    return body


def speak(job, model, settings=None, post_fn=None, sleep_fn=time.sleep, state=None, voice_name=None):
    """One line -> (audio bytes, output_format, alignment|None). Raises TtsError."""
    if model == "kokoro" or kokoro_tts.is_kokoro_voice(job.get("voice_id")):  # Channel Studio
        try:
            return kokoro_tts.speak(job)
        except Exception as e:  # noqa: BLE001
            raise TtsError(f"Kokoro could not voice this line: {e}", "Make it again; if it repeats, add an ElevenLabs key in Settings.")
    post_fn = post_fn or post
    state = state if state is not None else {}
    path = TTS_PATH.format(voice_id=job["voice_id"])
    body = request_body(job, model, settings)
    start = FORMATS.index(state["format"]) if state.get("format") in FORMATS else 0
    fmt_i = start
    tries = 0
    while True:
        fmt = FORMATS[fmt_i]
        status, data = post_fn(path, {"output_format": fmt}, body)
        if status == 200:
            try:
                ans = json.loads(data)
                audio = base64.b64decode(ans.get("audio_base64") or "")
            except (ValueError, TypeError, AttributeError):
                raise TtsError("ElevenLabs answered without readable audio (not the documented JSON).",
                               "Try again; if it keeps happening, check the ElevenLabs status page.", 200)
            if not audio:
                raise TtsError("ElevenLabs answered with empty audio.", "Try again in a minute.", 200)
            state["format"] = fmt
            return audio, fmt, ans.get("alignment") or ans.get("normalized_alignment")
        if el.format_problem(status, data) and fmt_i < len(FORMATS) - 1:
            fmt_i += 1
            continue
        err = explain(status, data, voice_name)
        if err.retry and tries < len(RETRY_WAITS):
            sleep_fn(RETRY_WAITS[tries])
            tries += 1
            continue
        raise err


def words_from_alignment(al):
    """{characters, character_start_times_seconds, character_end_times_seconds} -> [{word, start, end}]."""
    if not isinstance(al, dict):
        return []
    chars = al.get("characters") or []
    st = al.get("character_start_times_seconds") or []
    en = al.get("character_end_times_seconds") or []
    words, cur, depth = [], None, 0
    for i, ch in enumerate(chars):
        if i >= len(st) or i >= len(en):
            break
        if ch in "[<":                                    # an audio tag ([whispers]) is never a spoken word
            depth += 1
            if cur:
                words.append(cur)
                cur = None
            continue
        if ch in "]>" and depth:
            depth -= 1
            continue
        if depth:
            continue
        if ch.isspace():
            if cur:
                words.append(cur)
                cur = None
            continue
        if cur is None:
            cur = {"word": ch, "start": round(float(st[i]), 3), "end": round(float(en[i]), 3)}
        else:
            cur["word"] += ch
            cur["end"] = round(float(en[i]), 3)
    if cur:
        words.append(cur)
    return words


def tts_key(job, model, settings):
    text = direct(job.get("raw") or job["text"], model) or job["text"]
    return asset_cache.key("tts", job["voice_id"], model, settings_for(model, settings) or {}, text,
                           job.get("previous_text") or "", job.get("next_text") or "")


def job_model(job, model, cache=None, get_fn=None):
    """The model for one line: the job's own (the cast member's / the Guide's), else the run's; "auto" resolved."""
    return check_model(resolve_model(job.get("model_id") or model, get_fn, cache))


def _tidy(path, words):
    """tools/vo_tidy.py: the clip ends after its last word, fades, and gets a room-tone tail. -> (wav, info)."""
    import vo_tidy
    out = os.path.splitext(path)[0] + ".wav"
    info = vo_tidy.tidy(path, out, words)
    return out, info


# ---------------------------------------------------------------- voices

def _voice_row(v):
    labels = v.get("labels") if isinstance(v.get("labels"), dict) else {}
    return {"voice_id": v.get("voice_id"), "name": (v.get("name") or v.get("voice_id") or "")[:120],
            "category": v.get("category"), "labels": {k: str(x)[:80] for k, x in labels.items() if x is not None},
            "description": (v.get("description") or None) and str(v["description"])[:500], "preview_url": v.get("preview_url")}


def list_voices(get_fn=None):
    """Every voice of the account (GET /v2/voices, 100 a page, next_page_token)."""
    if not kokoro_tts.has_eleven_key():  # Channel Studio: no key → the free Kokoro voices for the picker
        return kokoro_tts.voice_rows()
    get_fn = get_fn or get
    out, token = [], None
    for _ in range(MAX_PAGES):
        q = {"page_size": str(PAGE_SIZE), "include_total_count": "false"}
        if token:
            q["next_page_token"] = urllib.parse.quote(str(token), safe="")
        status, data = get_fn(VOICES_PATH, q)
        if status != 200:
            raise explain(status, data)
        page = json.loads(data)
        out.extend(_voice_row(v) for v in page.get("voices") or [] if v.get("voice_id"))
        token = page.get("next_page_token")
        if not page.get("has_more") or not token:
            break
    return out


def check_voice(voice_id, get_fn=None):
    """-> {"ok": True, name, category} | {"ok": False, "missing": True|False, error, suggestion}."""
    get_fn = get_fn or get
    status, data = get_fn(VOICE_PATH.format(voice_id=voice_id), None)
    if status == 200:
        v = json.loads(data)
        return {"ok": True, "voice_id": voice_id, "name": v.get("name"), "category": v.get("category")}
    e = explain(status, data)
    return {"ok": False, "voice_id": voice_id, "missing": status == 404 or e.code == "voice_not_found", "error": e.error,
            "suggestion": e.suggestion}


# ---------------------------------------------------------------- run

def _clip_check(path):
    import speech
    return speech.clip(path)


def run(jobs, out_dir, model=DEFAULT_MODEL, settings=None, names=None, use_cache=True, hub_fn=None, put_fn=None,
        download_fn=None, post_fn=None, sleep_fn=time.sleep, progress_fn=None, concurrency=3, channel_id=None,
        guide_version=None, clip_check=None, get_fn=None, tidy_fn=None):
    """-> {"clips", "order", "failed", "stats"}. Raises Stopped when progress_fn says stop."""
    mcache = {}
    if kokoro_tts.all_kokoro(jobs):  # Channel Studio: no ElevenLabs key, or Kokoro voices only
        model = "kokoro"
        models = {j["line_id"]: "kokoro" for j in jobs}
    else:
        model = check_model(resolve_model(model, get_fn, mcache))
        models = {j["line_id"]: job_model(j, model, mcache, get_fn) for j in jobs}
    names = names or {}
    clip_check = clip_check or _clip_check
    tidy_fn = tidy_fn or _tidy
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.monotonic()
    keys = {j["line_id"]: tts_key(j, models[j["line_id"]], settings) for j in jobs}
    hits = asset_cache.get("tts", list(keys.values()), hub_fn) if use_cache and jobs else {}
    state, clips, failed = {}, {}, []
    stats = {"lines": len(jobs), "cached": 0, "made": 0, "chars": 0, "models": sorted(set(models.values())), "tidied": 0,
             "trimmed": []}
    total = len(jobs)

    def name_of(job):
        return names.get(job["voice_id"]) or (job.get("speaker") or "voice").title()

    def one(job):
        lid = job["line_id"]
        path = os.path.join(out_dir, f"{lid}.mp3")
        jm = models[lid]
        hit = hits.get(keys[lid])
        if hit and isinstance(hit.get("meta"), dict):
            try:
                asset_cache.fetch(hit, path, download_fn)
                chk = clip_check(path)
                if chk["ok"]:
                    m = hit["meta"]
                    return finish({"line_id": lid, "speaker": job.get("speaker"), "duration_s": float(m.get("duration_s") or chk["duration_s"]),
                                   "file": path, "words": m.get("words") or [], "cached": True, "model": jm})
            except Exception:  # noqa: BLE001 — a broken cache entry: make the line again
                pass
        audio, fmt, al = speak(job, jm, settings, post_fn, sleep_fn, state, name_of(job))
        with open(path, "wb") as f:
            f.write(audio)
        chk = clip_check(path)
        if not chk["ok"]:
            raise TtsError(f"Line {lid} ({name_of(job)}) came back from ElevenLabs without speech: {chk['problem']}.",
                           "Make the sample again; if it repeats, pick another voice in the sample's Voice menu.")
        words = words_from_alignment(al)
        clip = {"line_id": lid, "speaker": job.get("speaker"), "duration_s": float(chk["duration_s"]), "file": path,
                "words": words, "cached": False, "format": fmt, "model": jm}
        if use_cache:
            asset_cache.put("tts", keys[lid], path, {"words": words, "duration_s": clip["duration_s"], "model": jm,
                                                     "voice_id": job["voice_id"], "format": fmt, "line": lid},
                            hub_fn, put_fn, channel_id, guide_version)
        return finish(clip)

    def finish(clip):
        """Hub batch 3: every clip ends after its last word, fades out and gets a room-tone tail (vo_tidy)."""
        wav, info = tidy_fn(clip["file"], clip.get("words"))
        end = float(info["duration_s"])
        clip.update(file=wav, duration_s=end, tidy={k: info[k] for k in ("cut_s", "trimmed_s", "tail_s", "reason") if k in info},
                    words=[w for w in clip.get("words") or [] if float(w.get("start", 0)) < end])
        return clip

    done = 0
    with ThreadPoolExecutor(max_workers=max(1, int(concurrency))) as pool:
        futs = {pool.submit(one, j): j for j in jobs}
        try:
            for fut in as_completed(futs):
                job = futs[fut]
                try:
                    c = fut.result()
                    clips[c["line_id"]] = c
                    stats["cached" if c["cached"] else "made"] += 1
                    stats["tidied"] += 1
                    if (c.get("tidy") or {}).get("trimmed_s", 0) > 0.05:
                        stats["trimmed"].append({"line_id": c["line_id"], **c["tidy"]})
                    if not c["cached"]:
                        stats["chars"] += len(job["text"])
                except TtsError as e:
                    failed.append({"line_id": job["line_id"], "speaker": job.get("speaker"), "voice": name_of(job),
                                   "error": e.error, "suggestion": e.suggestion, "status": e.status, "code": e.code})
                except Exception as e:  # noqa: BLE001 — a line that broke here is a line without audio, never silence
                    failed.append({"line_id": job["line_id"], "speaker": job.get("speaker"), "voice": name_of(job),
                                   "error": f"Line {job['line_id']} could not be made ({type(e).__name__}: {str(e)[:160]}).",
                                   "suggestion": "Make the sample again.", "status": None, "code": ""})
                done += 1
                if progress_fn and progress_fn(done / total, f"{name_of(job)} · {done} of {total} lines") == "stop":
                    for f in futs:
                        f.cancel()
                    raise Stopped()
        except Stopped:
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    order = [j["line_id"] for j in jobs]
    stats["seconds"] = round(time.monotonic() - t0, 2)
    return {"clips": [{k: clips[i][k] for k in ("line_id", "speaker", "duration_s", "file", "words", "model", "tidy") if k in clips[i]}
                      for i in order if i in clips],
            "order": order, "failed": sorted(failed, key=lambda f: order.index(f["line_id"])), "stats": stats}


def fail_summary(failed, total):
    """The plain message for sample_fail / finish_stage: the first reason, how many lines, and the suggestion."""
    first = failed[0]
    lines = ", ".join(f["line_id"] for f in failed[:8]) + (" …" if len(failed) > 8 else "")
    return {"error": f"No voice-over: {first['error']} {len(failed)} of {total} lines have no audio ({lines}).",
            "suggestion": first["suggestion"], "failed_lines": failed}


# ---------------------------------------------------------------- CLI

def _dump(obj, path):
    if path:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1, ensure_ascii=False)


def _hub_sync(voices, hub_fn=None):
    hub_fn = hub_fn or asset_cache.hub
    return hub_fn("el_voices_sync", {"voices": voices[:1000], "source": "worker"})


VOICE_SHARE = 0.8        # of the voicing step: the lines; the rest is lip sync


def mouth_key(job, model, settings):
    """The cache hash of a line's Rhubarb mouth: the line's own TTS key and the pinned Rhubarb."""
    import lipsync
    return asset_cache.key("tts", "mouth", lipsync.RHUBARB["version"], tts_key(job, model, settings))


def _mouth_file(out_dir, lid):
    return os.path.join(out_dir, f"{lid}.mouth.json")


def mouths_cached(mkeys, out_dir, hub_fn=None):
    """{line_id: cues} known already: this run's own files first, then the Hub's cache (hub_fn False = local only)."""
    import lipsync
    out = {}
    for lid, k in mkeys.items():
        doc = _load_json(_mouth_file(out_dir, lid))
        if isinstance(doc, dict) and doc.get("key") == k:
            try:
                out[lid] = lipsync.check_cues(doc.get("mouth") or [])
            except lipsync.LipSyncError:
                pass
    missing = {k: lid for lid, k in mkeys.items() if lid not in out}
    if missing and hub_fn is not False:
        for k, entry in (asset_cache.get("tts", list(missing), hub_fn) or {}).items():
            try:
                out[missing[k]] = lipsync.check_cues(((entry or {}).get("meta") or {}).get("mouth") or [])
            except (lipsync.LipSyncError, KeyError, TypeError, ValueError):
                pass
    return out


def mouths_store(clips, mkeys, cached, out_dir, hub_fn=None, put_fn=None, channel_id=None, guide_version=None, beat=None):
    """Each new mouth: kept next to the clip (a retry in this run reuses it) and in the Hub's cache (the next
    sample's retry reuses it). Never fails; -> how many went to the Hub. beat(done, total), when given, is called
    before each Hub write so the panel keeps getting news; it answers "stop" to end the writes (a person cancelled)."""
    import lipsync
    stored = 0
    todo = [c for c in clips if c.get("mouth") and c.get("line_id") not in cached and c.get("line_id") in mkeys]
    sent = set()
    for i, c in enumerate(todo):
        lid, cues = c.get("line_id"), c.get("mouth")
        path = _mouth_file(out_dir, lid)
        _dump({"key": mkeys[lid], "rhubarb": lipsync.RHUBARB["version"], "mouth": cues}, path)
        # hub batch 5: two lines with the same words, voice and model share one key: the Hub gets it once
        if hub_fn is False or mkeys[lid] in sent:
            continue
        if beat and beat(i, len(todo)) == "stop":
            return stored
        sent.add(mkeys[lid])
        try:
            if asset_cache.put("tts", mkeys[lid], path, {"mouth": cues, "rhubarb": lipsync.RHUBARB["version"], "line": lid},
                               hub_fn, put_fn, channel_id, guide_version):
                stored += 1
        except Exception as e:  # noqa: BLE001 — the cache never stops the work
            print(f"lip sync cache: {lid}: {e}", file=sys.stderr)
    return stored


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def main(argv=None, hub_fn=None, post_fn=None, get_fn=None, progress=None, lipsync_fn=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("voices")
    v.add_argument("--json")
    v.add_argument("--sync", action="store_true")
    c = sub.add_parser("check-voice")
    c.add_argument("voice_id")
    mo = sub.add_parser("models")
    mo.add_argument("--json")
    td = sub.add_parser("tidy")
    td.add_argument("clip")
    td.add_argument("out")
    td.add_argument("--words")
    r = sub.add_parser("run")
    r.add_argument("jobs")
    r.add_argument("--out-dir", required=True)
    r.add_argument("--clips-out", required=True)
    r.add_argument("--model", default=DEFAULT_MODEL)
    r.add_argument("--settings", help="voice_settings JSON (stability, similarity_boost, style, speed, use_speaker_boost)")
    r.add_argument("--names", help='{"<voice_id>": "<name>"} for the progress and the messages')
    r.add_argument("--sample")
    r.add_argument("--claim")
    r.add_argument("--channel")
    r.add_argument("--guide-version", dest="guide_version", type=int)
    r.add_argument("--no-cache", dest="no_cache", action="store_true")
    r.add_argument("--concurrency", type=int, default=3)
    r.add_argument("--fail-json", dest="fail_json")
    r.add_argument("--stats")
    r.add_argument("--no-lipsync", dest="no_lipsync", action="store_true",
                   help="skip Rhubarb (contract 28); the lines keep only their word times")
    a = ap.parse_args(argv)

    if a.cmd == "voices":
        try:
            voices = list_voices(get_fn)
        except TtsError as e:
            print(json.dumps({"error": e.error, "suggestion": e.suggestion}))
            return 1
        _dump(voices, a.json)
        res = {"count": len(voices), "json": a.json}
        if a.sync:
            try:
                res["sync"] = _hub_sync(voices, hub_fn)
            except Exception as e:  # noqa: BLE001
                res["sync_error"] = str(e)[:300]
        print(json.dumps(res, indent=1))
        return 0 if "sync_error" not in res else 1
    if a.cmd == "models":
        try:
            models = list_models(get_fn)
        except TtsError as e:
            print(json.dumps({"error": e.error, "suggestion": e.suggestion, "default": FALLBACK_MODEL}))
            return 1
        res = {"models": models, "default": pick_default(models)}
        _dump(res, a.json)
        print(json.dumps(res, indent=1))
        return 0
    if a.cmd == "tidy":
        import vo_tidy
        return vo_tidy.main([a.clip, a.out] + (["--words", a.words] if a.words else []))
    if a.cmd == "check-voice":
        res = check_voice(a.voice_id, get_fn)
        print(json.dumps(res, indent=1))
        return 0 if res["ok"] else (1 if res.get("missing") else 2)

    with open(a.jobs, encoding="utf-8") as f:
        d = json.load(f)
    jobs = d.get("jobs", d) if isinstance(d, dict) else d
    if not jobs:
        print(json.dumps({"error": "No TTS jobs (tools/reference.py tts-plan writes them)."}))
        return BAD_ARGS
    try:
        settings = json.loads(a.settings) if a.settings else None
        names = json.loads(a.names) if a.names else None
        if a.model != "auto":
            check_model(a.model)
    except (ValueError, TtsError) as e:
        msg = {"error": getattr(e, "error", str(e)), "suggestion": getattr(e, "suggestion", "Fix the arguments.")}
        _dump(msg, a.fail_json)
        print(json.dumps(msg))
        return BAD_ARGS

    progress_fn = None
    if a.sample and a.claim:
        if progress is None:
            import progress as progress_mod
            progress = progress_mod

        def progress_fn(part, detail):
            ans = progress.report_sample(a.sample, a.claim, "voicing", part, detail)
            if isinstance(ans, dict) and ans.get("stop") is True:
                print(json.dumps(ans))
                return "stop"
            return None
    # The voicing bar: the lines are its first 80 %, lip sync the rest (it used to sit at "10 of 10 lines").
    lines_fn = (lambda part, detail: progress_fn(part * VOICE_SHARE, detail)) if progress_fn else None
    try:
        res = run(jobs, a.out_dir, a.model, settings, names, not a.no_cache, hub_fn=hub_fn, post_fn=post_fn,
                  progress_fn=lines_fn, concurrency=a.concurrency, channel_id=a.channel, guide_version=a.guide_version,
                  get_fn=get_fn)
    except Stopped:
        return STOP
    except TtsError as e:
        msg = {"error": e.error, "suggestion": e.suggestion}
        _dump(msg, a.fail_json)
        print(json.dumps(msg))
        return BAD_ARGS
    if res["failed"]:
        _dump(res["stats"], a.stats)
        msg = fail_summary(res["failed"], len(jobs))
        _dump(msg, a.fail_json)
        print(json.dumps(msg, indent=1, ensure_ascii=False))
        return NO_AUDIO
    if not a.no_lipsync:
        # contract 28: Rhubarb per line -> `mouth` (A-H, X); a line it cannot read, or that does not fit the
        # lip-sync budget, keeps its word times (never fails the voice). Cached per line, like the voice.
        import lipsync as lipsync_mod
        if lipsync_fn is None:
            lipsync_fn = lipsync_mod.annotate
        line_model = {c["line_id"]: c.get("model") or a.model for c in res["clips"]}
        mkeys = {j["line_id"]: mouth_key(j, line_model.get(j["line_id"], a.model), settings) for j in jobs}
        cached = mouths_cached(mkeys, a.out_dir, hub_fn if not a.no_cache else False)

        def lip_progress(done, total):
            if not progress_fn:
                return None
            return progress_fn(VOICE_SHARE + (1 - VOICE_SHARE) * (done / max(1, total)), f"Lip sync · {done} of {total} lines")

        lip = lipsync_fn(res["clips"], {j["line_id"]: j.get("text") for j in jobs}, progress=lip_progress, cached=cached)
        res["stats"]["lipsync"] = lip
        if isinstance(lip, dict) and lip.get("stopped"):
            return STOP
        stop = []

        def store_beat(done, total):
            if progress_fn and progress_fn(1.0, f"Lip sync · saving {done + 1} of {total}") == "stop":
                stop.append(True)
                return "stop"
            return None

        mouths_store(res["clips"], mkeys, cached, a.out_dir, hub_fn if not a.no_cache else False, channel_id=a.channel,
                     guide_version=a.guide_version, beat=store_beat)
        if stop:
            return STOP
    _dump(res["stats"], a.stats)
    _dump({"clips": res["clips"], "order": res["order"]}, a.clips_out)
    print(json.dumps({"lines": len(res["clips"]), "clips": a.clips_out, "stats": res["stats"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
