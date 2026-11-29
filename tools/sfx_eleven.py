#!/usr/bin/env python3
"""Make one sound effect with ElevenLabs (contract 17, §3.8): the only new SFX.

    python3 tools/sfx_eleven.py type "the receipt flies off the desk"     # the sound type and its length range
    python3 tools/sfx_eleven.py prompt work/sfx/cue.json [--feel "warm, soft, paper-cut world"]
    python3 tools/sfx_eleven.py make work/sfx/cue.json --out-dir work/sfx/raw [--feel …] [--report r.json]
    python3 tools/sfx_eleven.py credits                                     # the account's remaining credits

The endpoint (elevenlabs.io/docs, checked 20 Nov 2026): POST
  https://api.elevenlabs.io/v1/sound-generation with text, model_id (MODEL:
  eleven_text_to_sound_v3, always sent: the API default is still the
  deprecated eleven_text_to_sound_v2, removed 1 March 2027),
  duration_seconds (0.5–30), prompt_influence (0–1), loop (true: a
  sound that loops smoothly; checked 23 Nov 2026, hub batch 3), and
  ?output_format (WAV when the plan allows it: wav_48000, wav_44100; else the
  best MP3: mp3_44100_192 (Creator and up), then mp3_44100_128). The answer
  is the audio file itself. Errors: {"detail": {"type", "code", "message"}}
  (insufficient_credits 402, invalid_api_key 401, rate_limit_exceeded /
  concurrent_limit_exceeded / system_busy 429, invalid_output_format) or a
  422 {"detail": [...]} list.
The network secret adds the xi-api-key header in the cloud: no key is sent
from here and none is ever printed. (For a local test only, an
ELEVENLABS_API_KEY in the environment is sent as that header.)

Length (hub batch 3: a sound plays its natural tail, never cut mid-sound):
one-shots get their type's natural length plus room for the tail (hits,
pops, ticks, clicks 1–3 s; whooshes, chimes, paper 1–4 s; risers and swells
up to 6 s; anything else up to ONE_SHOT_MAX_S); a bed (rain, room tone, a
ticking clock: tools/sfx_semantics.py is_bed) is made as a smooth LOOP of
BED_MIN_S–BED_MAX_S and tools/mixdown.py loops it with crossfades for the
whole scene. The prompt is tools/sfx_semantics.py prompt: the object, the
action, the material, the room or space, the distance and the intensity,
"realistic recorded foley, natural, soft, no music" (a bed: "distant,
muffled, soft, behind a window" unless the scene is outside in it).

Each take is checked: clean (no steady background noise), no harsh highs, no
clipping, not silent, and a clear CLAP match to the sound type (≥ 0.08). A
take that fails gets ONE more try with a sharper prompt; the better take is
kept. Cost: about CREDITS_PER_S credits per second asked for, per take.

Errors become ElevenError with a plain reason (not enough credits, the key
was refused, the plan does not allow it, busy, refused); tools/sfx.py retries
each failed sound once at the end of the stage and then fails the stage with
fail_message(): never a code-made, Freesound or uploaded sound instead.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

# Snowy Studio: through the Hub's relay (it adds your key from Settings › ElevenLabs); a local key goes direct.
API = ("https://api.elevenlabs.io" if os.environ.get("ELEVENLABS_API_KEY", "").strip()
       else (os.environ.get("YTCH_WORKER_URL", "").strip().rstrip("/") or "https://vlriwrwboanzghwydvuu.supabase.co/functions/v1/ytch-worker") + "/el")
SFX_PATH = "/v1/sound-generation"
MODEL = "eleven_text_to_sound_v3"
DEPRECATED_MODELS = {"eleven_text_to_sound_v2"}
FORMATS = ("wav_48000", "wav_44100", "mp3_44100_192", "mp3_44100_128")   # best first; the plan decides
CREDITS_PER_S = 40                    # ElevenLabs docs (capabilities › sound effects): 40 credits per second
MAX_S = 8.0                           # a one-shot's longest ask (its whole natural tail fits)
ONE_SHOT_MAX_S = MAX_S
BED_MIN_S, BED_MAX_S = 8.0, 22.0      # a bed is made once as a loop and looped with crossfades by the mixer
PER_VIDEO = 60                        # new ElevenLabs sounds per video; past it, reuse the closest
INFLUENCE = 0.5                       # prompt_influence; the sharper retry follows the prompt more closely
SHARP_INFLUENCE = 0.75
MIN_CLAP = 0.08                       # the same CLAP bar as the Sound library
import sfx_semantics as sem  # noqa: E402

SUFFIX = sem.SUFFIX

RANGES = {   # type -> (shortest, longest, default) seconds: room for the natural tail (hub batch 3)
    "hit": (1.0, 3.0, 1.5), "pop": (0.8, 2.0, 1.0), "tick": (0.8, 2.0, 1.0), "click": (0.8, 2.0, 1.0),
    "coin": (1.0, 3.0, 1.6),
    "whoosh": (1.0, 4.0, 1.8), "riser": (1.5, 6.0, 3.0), "swell": (1.5, 6.0, 3.0), "chime": (1.0, 4.0, 2.5),
    "paper": (1.0, 4.0, 1.8), "other": (1.0, ONE_SHOT_MAX_S, 2.5),
    "ambience": (BED_MIN_S, BED_MAX_S, 15.0),
}
# what a real event takes, with its tail (object, action) -> seconds
NATURAL_S = {("phone", "ring"): 5.0, ("phone", "dial"): 4.5, ("phone", "hang_up"): 1.5, ("phone", "pick_up"): 1.5,
             ("liquid", "spill"): 3.0, ("liquid", "pour"): 3.5, ("envelope", "open"): 3.0, ("envelope", "tear"): 2.5,
             ("door", "open"): 3.0, ("door", "close"): 2.0, ("door", "slam"): 2.0, ("door", "knock"): 2.0,
             ("door", "creak"): 3.0, ("light", "switch_on"): 2.0, ("switch", "switch_on"): 1.2,
             ("light", "flicker"): 3.0, ("box", "set_down"): 1.5, ("cup", "set_down"): 1.2, ("watch", "set_down"): 1.2,
             ("paper", "rustle"): 2.0, ("drawer", "open"): 1.8, ("footsteps", None): 4.0, ("typewriter", None): 3.0}
CATEGORY = {"whoosh": "whoosh", "riser": "riser", "hit": "impact", "pop": "cartoon", "tick": "ui",
            "chime": "ui", "swell": "musical", "paper": "foley", "coin": "money", "click": "ui", "other": "other",
            "ambience": "ambience"}

# Cue words -> sound type, first match wins (more specific first).
TYPE_WORDS = [
    ("coin", r"\bcoins?\b|\bpenn(y|ies)\b|\bcents?\b|\bpiggy"),
    ("chime", r"\bchime|\bding|\bbell|\bnotif|\bsuccess|\bcorrect|\bcash register|\bmessage\b|\btext arrives"),
    ("whoosh", r"\bwhoosh|\bswish|\bswoosh|\bswipe|\bwhip"),
    ("paper", r"\bpaper|\bpage|\breceipt|\brustl|\bletter\b|\benvelope|\bnote(book)?\b|\bbill\b|\bcrumpl|\bflip"),
    ("riser", r"\brise|\briser|\bbuild|\btension|\bclimb|\bcount ?down|\bapproach|\breverse"),
    ("swell", r"\bswell|\bshimmer|\bsparkle|\bmagic|\bglow|\breveal|\bdream|\bmemory|\bwarm"),
    ("hit", r"\bhit\b|\bthud|\bimpact|\bland|\bdrop|\bstamp|\bslam|\bboom|\bthump|\bknock|\bfall|\bpunch|\bheavy"),
    ("tick", r"\btick|\bcounter|\bclock|\btypewriter|\btally|\bcount(s|ing)? up|\bnumber"),
    ("click", r"\bclick|\bbutton|\btap\b|\bswitch|\btoggle|\bselect|\bcheck ?box|\bmouse|\bui\b"),
    ("pop", r"\bpop|\bbubble|\bappear|\bicon|\bplink|\bboop"),
    ("whoosh", r"\btransition|\bfl(y|ies|ying)|\bslide|\bpan\b|\bzoom|\bmove"),
]


def sound_type(text):
    t = (text or "").lower()
    for name, rx in TYPE_WORDS:
        if re.search(rx, t):
            return name
    return "other"


def cue_type(cue):
    """The sound type; "ambience" for a bed (rain, room tone, a ticking clock: it loops for the whole scene)."""
    if sem.is_bed(cue):
        return "ambience"
    return cue.get("type") if cue.get("type") in RANGES else \
        sound_type(" ".join(str(cue.get(k) or "") for k in ("name", "query", "cue")))


def span_of(cue):
    """A bed's span on screen (until_s - at_s), else None."""
    try:
        if cue.get("until_s") is not None:
            return max(0.0, float(cue["until_s"]) - float(cue.get("at_s") or 0))
    except (TypeError, ValueError):
        return None
    return None


def length_for(kind, want=None, cue=None):
    """The length to ask ElevenLabs for. A one-shot: its natural length (NATURAL_S, else the type's default),
    at least the cue's own length, inside the type's range: the sound ends on its own tail, never cut short.
    A bed: its span (+1 s), BED_MIN_S–BED_MAX_S; the mixer loops it with crossfades to cover the scene."""
    lo, hi, default = RANGES.get(kind, RANGES["other"])
    if kind == "ambience":
        span = span_of(cue or {})
        v = (span + 1.0) if span else (float(want) if want else default)
        return round(min(BED_MAX_S, max(BED_MIN_S, v)), 2)
    natural = None
    if cue:
        sig = sem.signature(sem.cue_text(cue))
        o = sig["objects"][0] if sig["objects"] else None
        a = sig["actions"][0] if sig["actions"] else None
        natural = NATURAL_S.get((o, a)) or NATURAL_S.get((o, None))
    v = max(float(want) if want else 0.0, natural or default)
    return round(min(ONE_SHOT_MAX_S, hi, max(lo, v)), 2)


def _clean_text(s, n=220):
    s = re.sub(r"\s+", " ", str(s or "")).strip().rstrip(".")
    return s[:n]


def prompt_for(cue, feel=None, sharper=False):
    """The rich prompt (hub batch 3, tools/sfx_semantics.py prompt): what is recorded (object + action,
    realistic: a phone ring is a real phone's bell ring), its material, the room or space, the distance and
    the intensity, the channel's sound feel; "realistic recorded foley, natural, soft, no music"."""
    return sem.prompt(cue, feel, sharper)


def _old_prompt_for(cue, feel=None, sharper=False):
    """The pre-batch-3 prompt (kept for reading old reports only)."""
    kind = cue_type(cue)
    name = _clean_text(cue.get("name") or cue.get("query") or kind, 80)
    desc = _clean_text(cue.get("description"))
    action = _clean_text(cue.get("cue"), 160)
    if sharper:
        parts = [f"One isolated {name}, close-miked and dry, nothing else in the recording"]
        if desc:
            parts.append(desc)
        parts.append({"hit": "one soft, solid hit with a short natural tail",
                      "pop": "one short, round pop", "tick": "one small, dry tick", "click": "one short, soft click",
                      "coin": "one small coin, a single clear clink",
                      "whoosh": "one smooth whoosh that passes by and fades",
                      "riser": "one steady build that rises and peaks at the very end",
                      "swell": "one warm swell that grows and fades",
                      "chime": "one gentle chime, warm, not shrill",
                      "paper": "one light paper movement, close"}.get(kind, "one clear, simple sound"))
    else:
        parts = [name[0].upper() + name[1:] if name else kind]
        if desc:
            parts.append(desc)
        if action:
            parts.append(f"for: {action}")
    if feel:
        parts.append(f"sound feel: {_clean_text(feel, 160)}")
    return ". ".join(parts) + ". " + SUFFIX


# ---------------------------------------------------------------- errors

class ElevenError(Exception):
    """ElevenLabs could not make a sound. reason = plain words (no key, no stack trace)."""

    def __init__(self, reason, status=None, detail=""):
        super().__init__(reason)
        self.reason, self.status, self.detail = reason, status, detail


ACTION = {
    "not enough credits": "Add credits, then Retry.",
    "the ElevenLabs key was refused": "Check the ElevenLabs key in the cloud environment, then Retry.",
    "the ElevenLabs plan does not allow sound effects": "Check the ElevenLabs plan, then Retry.",
    "ElevenLabs is busy": "Retry in a few minutes.",
    "ElevenLabs did not answer": "Retry in a few minutes.",
}


def error_code(body):
    """The documented error shape {"detail": {"type", "code", "message", "status"}} (status is the legacy
    name of code), {"detail": "text"} or a 422 {"detail": [{loc, msg, type}]} -> (code, message), lower case."""
    text = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else str(body or "")
    try:
        d = json.loads(text).get("detail")
    except (ValueError, AttributeError):
        return "", text.lower()
    if isinstance(d, dict):
        return str(d.get("code") or d.get("status") or "").lower(), str(d.get("message") or "").lower()
    if isinstance(d, list):
        return "invalid_parameters", "; ".join(str((x or {}).get("msg", x)) if isinstance(x, dict) else str(x) for x in d).lower()
    return "", str(d or "").lower()


CREDIT_CODES = {"insufficient_credits", "quota_exceeded"}          # quota_exceeded: older answers, not documented now
BUSY_CODES = {"rate_limit_exceeded", "concurrent_limit_exceeded", "system_busy", "too_many_concurrent_requests"}
KEY_CODES = {"invalid_api_key", "missing_api_key"}


def explain(status, body=b""):
    """HTTP status and body -> ElevenError with a plain reason (ElevenLabs' documented codes first)."""
    text = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else str(body or "")
    code, msg = error_code(body)
    low = f"{code} {msg} {text.lower()}"
    detail = _clean_text(re.sub(r"[\"{}\[\]]", " ", text), 200)
    if status == 402 or code in CREDIT_CODES or re.search(r"insufficient[_ ]credits|quota[_ ]exceeded|not enough credits", low):
        return ElevenError("not enough credits", status, detail)
    if status == 401 or code in KEY_CODES:
        return ElevenError("the ElevenLabs key was refused", status, detail)
    if status == 403:
        return ElevenError("the ElevenLabs plan does not allow sound effects", status, detail)
    if status == 429 or code in BUSY_CODES or (status or 0) >= 500:
        return ElevenError("ElevenLabs is busy", status, detail)
    if status is None:
        return ElevenError("ElevenLabs did not answer", None, detail)
    return ElevenError("ElevenLabs refused the request", status, detail)


def fail_message(err):
    """The stage's failure note, e.g. 'ElevenLabs sound effects failed: not enough credits. Add credits, then Retry.'"""
    reason = getattr(err, "reason", str(err))
    action = ACTION.get(reason, "Retry; if it fails again, check the ElevenLabs account.")
    status = getattr(err, "status", None)
    extra = f" (HTTP {status}{': ' + err.detail if getattr(err, 'detail', '') else ''})" if status else ""
    return f"ElevenLabs sound effects failed: {reason}. {action}{extra}"


def format_problem(status, body):
    """The plan does not offer this output_format (docs: WAV/PCM at 44.1 kHz needs Pro, 192 kbps MP3 needs
    Creator; code invalid_output_format) -> try the next one."""
    code, msg = error_code(body)
    low = (body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else str(body or "")).lower()
    if code in CREDIT_CODES or re.search(r"insufficient[_ ]credits|quota", low):
        return False
    return status in (400, 403, 422) and (code == "invalid_output_format" or bool(re.search(r"output_format|format|tier|subscri", low)))


# ---------------------------------------------------------------- HTTP

def _headers(extra=None):
    h = {"Content-Type": "application/json", "User-Agent": "caparison-hub-worker/1.0"}
    key = os.environ.get("ELEVENLABS_API_KEY")                # local test only; the cloud's secret adds it
    if key:
        h["xi-api-key"] = key
    h.update(extra or {})
    return h


def http(method, path, query=None, body=None, timeout=120):
    """-> (status, bytes). Never raises for an HTTP status; (None, b'') when there is no answer."""
    url = API + path + ("?" + "&".join(f"{k}={v}" for k, v in query.items()) if query else "")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=_headers())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        return None, b""


def generate(text, duration_s, influence=INFLUENCE, post_fn=None, state=None, loop=False):
    """One ElevenLabs call. -> (audio bytes, output_format). The first format the plan accepts is kept in
    state["format"] for the rest of the run. loop=True (a bed): a sound that loops smoothly."""
    post_fn = post_fn or (lambda q, b: http("POST", SFX_PATH, q, b))
    state = state if state is not None else {}
    # Docs (POST /v1/sound-generation): duration_seconds 0.5–30, prompt_influence 0–1, model_id explicit
    # (the API default is still the deprecated eleven_text_to_sound_v2, removed on 1 March 2027).
    body = {"text": text, "model_id": MODEL, "duration_seconds": round(min(30.0, max(0.5, float(duration_s))), 2),
            "prompt_influence": round(min(1.0, max(0.0, float(influence))), 2)}
    if loop:
        body["loop"] = True
    assert body["model_id"] not in DEPRECATED_MODELS
    start = FORMATS.index(state["format"]) if state.get("format") in FORMATS else 0
    for fmt in FORMATS[start:]:
        status, data = post_fn({"output_format": fmt}, body)
        if status == 200 and data:
            state["format"] = fmt
            return data, fmt
        if format_problem(status, data) and fmt != FORMATS[-1]:
            continue                                           # the plan does not offer it: the next best
        raise explain(status, data)
    raise explain(None)


# ---------------------------------------------------------------- the check

def cleanliness(audio, sr):
    """-> {"clean", "noise_floor_db" (vs the loudest 50 ms), "hf_share" (energy above 9 kHz)}."""
    import numpy as np
    x = np.asarray(audio, dtype=np.float64)
    n = max(1, int(0.05 * sr))
    frames = x[: len(x) // n * n].reshape(-1, n) if len(x) >= n else x.reshape(1, -1)
    rms = np.sqrt((frames ** 2).mean(axis=1)) + 1e-9
    level = 20 * np.log10(rms)
    floor = float(np.percentile(level, 10) - level.max())
    spec = np.abs(np.fft.rfft(x)) ** 2
    f = np.fft.rfftfreq(len(x), 1 / sr)
    hf = float(spec[f >= 9000].sum() / (spec[f >= 40].sum() + 1e-18))
    noisy = floor > -35 and len(x) / sr > 1.0
    return {"clean": not noisy and hf <= 0.25, "noise_floor_db": round(floor, 1), "hf_share": round(hf, 3)}


def clap_score(path, text):
    """CLAP similarity between the file and the text (the Sound library's model)."""
    import numpy as np
    import sound_index as si
    q = np.asarray(si.embed_text([text])[0], dtype=np.float32)
    a = np.asarray(si.embed_audio(si.decode(path)), dtype=np.float32)
    return float(np.dot(q, a))


def read_native(path):
    """The file in its own channels and rate (a mono file is not upmixed: -3 dB would hide clipping)."""
    import numpy as np
    try:
        import soundfile as sf
        x, sr = sf.read(path, always_2d=True, dtype="float64")
        return np.asarray(x), int(sr)
    except Exception:                                          # a format soundfile cannot read: ffmpeg, mono
        import mixdown
        return mixdown.load(path, channels=1), mixdown.SR


def check(path, match_text, clap_fn=None, bed=False):
    """-> {"ok", "score", "clean", "harsh", "clipping", "silent", "clap", "problems"}.
    A bed (rain, room tone) IS a steady sound: its "background noise" is the point, so it is not a problem."""
    import numpy as np
    x, sr = read_native(path)
    m = x.mean(axis=1)
    peak = float(np.abs(x).max()) if len(x) else 0.0
    c = cleanliness(m, sr) if len(m) else {"clean": False, "hf_share": 0.0, "noise_floor_db": 0.0}
    harsh = c["hf_share"] > 0.12                               # tools/mixdown.py process calls this harsh
    clipped = int((np.abs(x) >= 0.999).sum(axis=0).max()) if len(x) else 0    # per channel, at its own level
    silent = peak < 1e-3
    try:
        clap = (clap_fn or clap_score)(path, match_text)
    except ImportError:                                        # no CLAP model here: the other checks decide
        clap = None
    if bed:
        c = dict(c, clean=True)
    problems = [p for p, bad in (("background noise", not c["clean"] and not silent), ("harsh highs", harsh),
                                 ("clipping", clipped >= 4), ("silent", silent),
                                 ("not a clear match", clap is not None and clap < MIN_CLAP)) if bad]
    score = (clap if clap is not None else MIN_CLAP) - 0.2 * harsh - 0.3 * (clipped >= 4) \
        - 0.2 * (not c["clean"]) - 1.0 * silent
    return {"ok": not problems, "score": round(score, 4), "clean": c["clean"], "harsh": harsh,
            "clipping": clipped >= 4, "silent": silent, "clap": None if clap is None else round(clap, 4),
            "hf_share": c["hf_share"], "noise_floor_db": c["noise_floor_db"], "problems": problems}


# ---------------------------------------------------------------- one sound, end to end

def _ext(fmt):
    return ".wav" if fmt.startswith("wav") else ".mp3"


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "sound").lower()).strip("-")[:60] or "sound"


def make(cue, out_dir, feel=None, post_fn=None, clap_fn=None, check_fn=None, state=None):
    """Make the cue's sound: one take, checked; if it fails, one more with a sharper prompt; keep the better.
    -> {"file", "prompt", "model", "duration_s", "format", "credits", "takes", "check", "type"}.
    Raises ElevenError when ElevenLabs cannot make the first take."""
    os.makedirs(out_dir, exist_ok=True)
    kind = cue_type(cue)
    bed = kind == "ambience"
    length = length_for(kind, cue.get("length_s"), cue)
    match_text = " ".join(x for x in (cue.get("name"), cue.get("description")) if x) or kind
    check_fn = check_fn or (lambda p: check(p, match_text, clap_fn, bed=bed))
    takes = []
    for sharper in (False, True):
        prompt = prompt_for(cue, feel, sharper)
        try:
            data, fmt = generate(prompt, length, SHARP_INFLUENCE if sharper else INFLUENCE, post_fn, state, loop=bed)
        except ElevenError:
            if takes:                                          # the first take stays; the retry was extra
                break
            raise
        path = os.path.join(out_dir, f"{_slug(cue.get('name') or kind)}-{len(takes) + 1}{_ext(fmt)}")
        with open(path, "wb") as f:
            f.write(data)
        takes.append({"file": path, "prompt": prompt, "format": fmt, "check": check_fn(path),
                      "influence": SHARP_INFLUENCE if sharper else INFLUENCE})
        if takes[-1]["check"]["ok"]:
            break
    best = max(takes, key=lambda t: (t["check"]["ok"], t["check"]["score"]))
    return {"file": best["file"], "prompt": best["prompt"], "model": MODEL, "duration_s": length,
            "format": best["format"], "loop": bed, "key": sem.key(cue), "credits": round(len(takes) * length * CREDITS_PER_S),
            "takes": [{k: t[k] for k in ("prompt", "format", "check")} for t in takes],
            "check": best["check"], "type": kind,
            "tags": sorted({kind} | {w for w in re.findall(r"[a-z]+", (cue.get("name") or "").lower()) if len(w) > 2})[:12]}


# ---------------------------------------------------------------- credits

def remaining_credits(get_fn=None):
    """GET /v1/user/subscription -> {"limit", "used", "remaining", "resets_unix", "tier"}."""
    get_fn = get_fn or (lambda: http("GET", "/v1/user/subscription"))
    status, data = get_fn()
    if status != 200:
        raise explain(status, data)
    s = json.loads(data)
    limit, used = int(s.get("character_limit") or 0), int(s.get("character_count") or 0)
    return {"limit": limit, "used": used, "remaining": max(0, limit - used),
            "resets_unix": s.get("next_character_count_reset_unix"), "tier": s.get("tier")}


def estimate_credits(lengths, takes=1):
    return int(round(sum(float(x) for x in lengths) * CREDITS_PER_S * takes))


# ---------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("type")
    t.add_argument("text")
    t.add_argument("--length", type=float)
    p = sub.add_parser("prompt")
    p.add_argument("cue")
    p.add_argument("--feel")
    p.add_argument("--sharper", action="store_true")
    m = sub.add_parser("make")
    m.add_argument("cue")
    m.add_argument("--out-dir", default=os.path.join(REPO, "work", "sfx", "raw"))
    m.add_argument("--feel")
    m.add_argument("--report")
    sub.add_parser("credits")
    a = ap.parse_args(argv)
    if a.cmd == "type":
        k = sound_type(a.text)
        res = {"type": k, "range_s": RANGES[k][:2], "length_s": length_for(k, a.length), "category": CATEGORY[k]}
    elif a.cmd == "prompt":
        with open(a.cue) as f:
            res = {"prompt": prompt_for(json.load(f), a.feel, a.sharper)}
    elif a.cmd == "credits":
        try:
            res = remaining_credits()
        except ElevenError as e:
            print(json.dumps({"error": fail_message(e)}))
            return 1
    else:
        with open(a.cue) as f:
            cue = json.load(f)
        try:
            res = make(cue, a.out_dir, a.feel)
        except ElevenError as e:
            print(json.dumps({"error": fail_message(e)}))
            return 1
        if a.report:
            with open(a.report, "w") as f:
                json.dump(res, f, indent=1)
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
