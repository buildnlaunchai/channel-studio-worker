#!/usr/bin/env python3
"""Kokoro voice (Apache-2.0, runs on the worker's CPU, no key) — Snowy Studio's default when the person has no
ElevenLabs key (Onboarding & Setup Plan, 27 Nov 2026). tools/eleven_tts.py calls speak() for every line when
all_kokoro(jobs) is true, so the rest of the voice path (cache, clip check, tidy, word times, lip sync) is unchanged.

    python3 tools/kokoro_tts.py voices            # the voices this worker can use, as Studio voice rows
    python3 tools/kokoro_tts.py say "Hello there." out.mp3 [--voice kokoroafheart]

Which lines: a Kokoro voice id ("kokoro" + the voice without "_", e.g. kokoroafheart: the Hub's voice ids are
[A-Za-z0-9]{8,64}) always; any other voice id only when ELEVENLABS_API_KEY is not set (then
it is mapped to a Kokoro voice, the same one every time for the same id). English only (American and British).
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

# Kokoro-82M v1.0 English voices (hexgrad/Kokoro-82M VOICES.md): id -> (name, gender, accent)
VOICES = {
    "af_heart": ("Heart", "female", "american"), "af_bella": ("Bella", "female", "american"),
    "af_nicole": ("Nicole", "female", "american"), "af_sarah": ("Sarah", "female", "american"),
    "am_michael": ("Michael", "male", "american"), "am_fenrir": ("Fenrir", "male", "american"),
    "am_puck": ("Puck", "male", "american"), "am_adam": ("Adam", "male", "american"),
    "bf_emma": ("Emma", "female", "british"), "bf_isabella": ("Isabella", "female", "british"),
    "bm_george": ("George", "male", "british"), "bm_fable": ("Fable", "male", "british"),
}
PREFIX = "kokoro"


def voice_id_of(k):
    return PREFIX + k.replace("_", "")


BY_ID = {voice_id_of(k): k for k in VOICES}
RATE = 24000
FORMAT = "mp3_44100_192"


_HAS_EL = None


def has_eleven_key():
    """True when ElevenLabs can be used: a local ELEVENLABS_API_KEY, or the person's key in Snowy Studio
    (Settings › ElevenLabs), asked once per run through the Hub's relay. Only a missing or refused key is False:
    a key without some permission still counts (that call's own error says why)."""
    global _HAS_EL
    if os.environ.get("ELEVENLABS_API_KEY", "").strip():
        return True
    if _HAS_EL is None:
        try:
            import sfx_eleven as el
            status, body = el.http("GET", "/v1/models", timeout=20)
            code, _ = el.error_code(body) if status and status != 200 else ("", "")
            _HAS_EL = status == 200 or (status in (401, 403) and code not in ("missing_api_key", "invalid_api_key"))
        except Exception:
            _HAS_EL = False
    return _HAS_EL


def is_kokoro_voice(voice_id):
    return str(voice_id or "") in BY_ID


def all_kokoro(jobs):
    """True when every line is spoken by Kokoro (then no ElevenLabs model lookup happens)."""
    return bool(jobs) and all(is_kokoro_voice(j.get("voice_id")) or not has_eleven_key() for j in jobs)


def voice_for(voice_id, speaker=None):
    """A Kokoro voice for any voice id: a Kokoro id as is, else a stable pick (same id → same voice)."""
    v = str(voice_id or "")
    if v in BY_ID:
        return BY_ID[v]
    keys = sorted(VOICES)
    h = int(hashlib.sha256((v or str(speaker or "")).encode()).hexdigest(), 16)
    return keys[h % len(keys)]


_pipes = {}


def _pipeline(voice):
    lang = "b" if voice.startswith("b") else "a"
    if lang not in _pipes:
        from kokoro import KPipeline  # pip install kokoro soundfile (setup.sh)
        _pipes[lang] = KPipeline(lang_code=lang)
    return _pipes[lang]


def synth(text, voice):
    """-> (float32 samples at 24 kHz, [{word, start, end}]) — word times from Kokoro's own token timestamps."""
    import numpy as np
    pipe = _pipeline(voice)
    chunks, words, offset = [], [], 0.0
    for res in pipe(text, voice=voice, speed=1.0):
        audio = res.audio.detach().cpu().numpy() if hasattr(res.audio, "detach") else np.asarray(res.audio)
        for t in (res.tokens or []):
            if t.start_ts is None or t.end_ts is None or not str(t.text).strip():
                continue
            if not any(c.isalnum() for c in str(t.text)):
                continue
            words.append({"word": str(t.text), "start": round(offset + float(t.start_ts), 3), "end": round(offset + float(t.end_ts), 3)})
        chunks.append(audio.astype("float32"))
        offset += len(audio) / RATE
    if not chunks:
        raise RuntimeError("Kokoro made no audio for this line.")
    return np.concatenate(chunks), words


def to_mp3(samples):
    import soundfile as sf
    ffmpeg = _ffmpeg()
    with tempfile.TemporaryDirectory() as d:
        wav, mp3 = os.path.join(d, "a.wav"), os.path.join(d, "a.mp3")
        sf.write(wav, samples, RATE)
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", wav, "-ar", "44100", "-b:a", "192k", mp3], check=True)
        return open(mp3, "rb").read()


def alignment(words):
    """Word times as the ElevenLabs alignment shape, so eleven_tts.words_from_alignment reads them back."""
    chars, st, en = [], [], []
    for i, w in enumerate(words):
        if i:
            chars.append(" "); st.append(w["start"]); en.append(w["start"])
        for c in w["word"]:
            chars.append(c); st.append(w["start"]); en.append(w["end"])
    return {"characters": chars, "character_start_times_seconds": st, "character_end_times_seconds": en}


def _hub(tool, args):
    """bin/hub <tool> '<json>' → its JSON answer, or raises with the Hub's words."""
    here = os.path.dirname(os.path.abspath(__file__))
    p = subprocess.run([sys.executable, os.path.join(here, "..", "bin", "hub"), tool, json.dumps(args)],
                       capture_output=True, text=True, env={**os.environ, "HUB_RETRIES": "3"})
    try:
        ans = json.loads(p.stdout or "null")
    except ValueError:
        ans = None
    if p.returncode != 0:
        err = (ans or {}).get("error") if isinstance(ans, dict) else None
        raise RuntimeError(err or (p.stdout or p.stderr or "bin/hub failed").strip()[-300:])
    return ans


class NoComputer(RuntimeError):
    pass


def speak_on_computer(job, wait_s=600, poll_s=2):
    """The line is voiced on the person's own computer (render agent, 017). → (mp3 bytes, format, alignment)."""
    import time
    import urllib.request
    try:
        made = _hub("agent_job_create", {"kind": "tts", "input": {
            "text": str(job.get("text") or ""), "voice_id": job.get("voice_id"), "speaker": job.get("speaker")}})
    except RuntimeError as e:
        if "No computer is online" in str(e):
            raise NoComputer(str(e))
        raise
    job_id = made["job_id"]
    t0 = time.monotonic()
    while True:
        st = _hub("agent_job_get", {"job_id": job_id}) or {}
        if st.get("status") == "done":
            out = st.get("output") or {}
            break
        if st.get("status") == "failed":
            raise RuntimeError(st.get("error") or "The computer could not voice this line.")
        if time.monotonic() - t0 > wait_s:
            raise RuntimeError("The computer did not voice this line within 10 minutes (is it asleep?).")
        time.sleep(poll_s)
    with tempfile.TemporaryDirectory() as d:
        wav = os.path.join(d, "line.wav")
        from fetch_url import download_to  # a browser-like User-Agent: Cloudflare refuses urllib's own with 403
        download_to(out["url"], wav, timeout=120)
        mp3 = os.path.join(d, "line.mp3")
        subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-i", wav, "-ar", "44100", "-b:a", "192k", mp3], check=True)
        data = open(mp3, "rb").read()
    return data, FORMAT, alignment(out.get("words") or [])


def _ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return "ffmpeg"


def speak(job):
    """One line, the eleven_tts.speak way: -> (mp3 bytes, output_format, alignment).
    On the person's computer when its agent is online (installed once there); else here (needs setup.sh full)."""
    try:
        return speak_on_computer(job)
    except NoComputer:
        pass
    samples, words = synth(str(job.get("text") or ""), voice_for(job.get("voice_id"), job.get("speaker")))
    return to_mp3(samples), FORMAT, alignment(words)


def voice_rows():
    """Studio voice picker rows (bin/hub el_voices_sync) for the Kokoro voices."""
    return [{"voice_id": voice_id_of(k), "name": f"{n} (Kokoro, free)", "category": "kokoro",
             "labels": {"gender": g, "accent": a}, "description": "Free voice made on the worker, no key needed.",
             "preview_url": None} for k, (n, g, a) in sorted(VOICES.items())]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["voices"]:
        print(json.dumps(voice_rows(), indent=1))
        return 0
    if argv[:1] == ["say"] and len(argv) >= 3:
        voice = argv[argv.index("--voice") + 1] if "--voice" in argv else voice_id_of("af_heart")
        audio, _, al = speak({"text": argv[1], "voice_id": voice})
        open(argv[2], "wb").write(audio)
        print(json.dumps({"file": argv[2], "words": len([c for c in al["characters"] if c == " "]) + 1}))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
