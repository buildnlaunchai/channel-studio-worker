#!/usr/bin/env python3
"""Listen to a sound file, or embed a text query, for the Hub's Sound library.

    python3 tools/sound_index.py measure <audio>            # numbers only, no model
    python3 tools/sound_index.py index <audio> [--kind sfx|music] [--tags 12]
    python3 tools/sound_index.py text "ice cracking under a boot" [--out q.json]

measure → {"duration_s", "loudness_lufs", "onset_s", "bpm" (music-like files), "sample_rate", "channels"}
index   → measure + {"embedding": [512 floats], "embedding_model", "tags": [[tag, score], ...]}
text    → {"embedding": [512 floats], "embedding_model"}   (for search_sounds)

Model: laion/larger_clap_general (Apache-2.0), 512-dim, 48 kHz input. Audio and
text share one embedding space, so a text cue finds matching sounds. Embeddings
are L2-normalised. Tags come from tools/sound_vocab.txt by zero-shot similarity.

Needs: numpy, imageio-ffmpeg (or ffmpeg on PATH); for index/text also torch and
transformers (setup.sh installs them and pre-downloads the model into HF_HOME).
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys

import numpy as np

MODEL_ID = "laion/larger_clap_general"
SR = 48000
CLAP_WINDOW_S = 10.0          # the model looks at 10 s at a time
MAX_WINDOWS = 3               # long files: up to 3 windows spread over the file, averaged
HERE = os.path.dirname(os.path.abspath(__file__))
VOCAB_FILE = os.path.join(HERE, "sound_vocab.txt")
CACHE_DIR = os.path.join(os.path.dirname(HERE), "work", "clap-cache")

if os.path.isdir("/opt/hf-cache"):
    os.environ.setdefault("HF_HOME", "/opt/hf-cache")


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return "ffmpeg"


def decode(path, sr=SR):
    """Mono float32 at `sr` Hz, any format ffmpeg reads."""
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-i", path, "-vn",
           "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    out = subprocess.run(cmd, capture_output=True)
    if out.returncode != 0:
        raise RuntimeError("ffmpeg could not read the file: " + out.stderr.decode("utf-8", "replace").strip()[-300:])
    audio = np.frombuffer(out.stdout, dtype=np.float32)
    if audio.size == 0:
        raise RuntimeError("The file has no audio.")
    return audio


def probe(path):
    out = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", path], capture_output=True)
    text = out.stderr.decode("utf-8", "replace")
    m = re.search(r"Audio: .*?(\d+) Hz, (mono|stereo|[\d.]+ channels|\d+ channels)", text)
    sr = int(m.group(1)) if m else None
    ch = None
    if m:
        ch = {"mono": 1, "stereo": 2}.get(m.group(2)) or int(re.match(r"[\d.]+", m.group(2)).group(0).split(".")[0])
    return sr, ch


def loudness_lufs(path):
    """Integrated loudness (EBU R128) from ffmpeg's ebur128 filter."""
    out = subprocess.run([ffmpeg_exe(), "-hide_banner", "-nostats", "-i", path, "-vn",
                          "-af", "ebur128=framelog=quiet", "-f", "null", "-"], capture_output=True)
    text = out.stderr.decode("utf-8", "replace")
    m = re.findall(r"I:\s+(-?[\d.]+|-inf)\s+LUFS", text)
    if not m or m[-1] == "-inf":
        return None
    return round(float(m[-1]), 1)


def onset_s(audio, sr):
    """First moment the sound gets within 30 dB of its loudest 10 ms."""
    hop = int(sr * 0.01)
    if audio.size < hop:
        return 0.0
    frames = audio[: audio.size // hop * hop].reshape(-1, hop)
    rms = np.sqrt((frames ** 2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    above = np.nonzero(db >= db.max() - 30)[0]
    return round(float(above[0] * hop / sr), 3) if above.size else 0.0


def bpm(audio, sr):
    """Rough tempo from the autocorrelation of an onset-strength envelope.
    Returns None when the file is too short or has no steady pulse."""
    if audio.size < sr * 8:
        return None
    hop = 512
    n = audio.size // hop
    frames = audio[: n * hop].reshape(n, hop)
    energy = np.log1p((frames ** 2).sum(axis=1) * 1000)
    flux = np.maximum(0, np.diff(energy))
    if flux.size < 64 or flux.std() == 0:
        return None
    flux = (flux - flux.mean()) / flux.std()
    ac = np.correlate(flux, flux, mode="full")[flux.size - 1:]
    fps = sr / hop
    lo, hi = int(fps * 60 / 200), int(fps * 60 / 60)          # 60–200 BPM
    if hi >= ac.size:
        return None
    lag = lo + int(np.argmax(ac[lo:hi]))
    strength = ac[lag] / ac[0] if ac[0] > 0 else 0
    if strength < 0.1:
        return None
    return round(60 * fps / lag, 1)


def measure(path, kind=None):
    audio = decode(path)
    sr_src, channels = probe(path)
    out = {
        "duration_s": round(audio.size / SR, 3),
        "loudness_lufs": loudness_lufs(path),
        "onset_s": onset_s(audio, SR),
        "sample_rate": sr_src,
        "channels": channels,
    }
    if kind == "music" or (kind is None and audio.size >= SR * 20):
        out["bpm"] = bpm(audio, SR)
    return out, audio


# ── CLAP ────────────────────────────────────────────────────────────────────

_model = None


def clap():
    global _model
    if _model is None:
        import torch  # noqa: F401
        from transformers import ClapModel, ClapProcessor
        src = MODEL_ID
        try:                                          # 6 Dec 2026: the Hub's copy first (cloud runs cannot reach HF)
            sys.path.insert(0, HERE)
            import models
            src = models.local("clap") or MODEL_ID
        except Exception:  # noqa: BLE001
            pass
        try:
            proc = ClapProcessor.from_pretrained(src)
            model = ClapModel.from_pretrained(src)
        except Exception as e:  # noqa: BLE001 — Snowy Studio: no model here (network): CLAP is skipped
            raise ImportError(f"CLAP model not available here: {str(e)[:120]}")
        model.eval()
        _model = (proc, model)
    return _model


def _vectors(out):
    """get_*_features returns a tensor in transformers 4 and an output object
    in transformers 5; take the projected 512-dim embeddings either way."""
    if hasattr(out, "cpu"):
        arr = out
    else:
        arr = None
        for name in ("text_embeds", "audio_embeds", "pooler_output"):
            v = getattr(out, name, None)
            if v is not None and v.shape[-1] == 512:
                arr = v
                break
        if arr is None:
            raise RuntimeError("The CLAP model returned no 512-dim embedding.")
    arr = arr.detach().cpu().numpy()
    if arr.shape[-1] != 512:
        raise RuntimeError(f"Expected 512-dim embeddings, got {arr.shape[-1]}.")
    return arr


def _norm(v):
    v = np.asarray(v, dtype=np.float64)
    n = np.linalg.norm(v)
    return (v / n) if n > 0 else v


def embed_text(texts):
    import computer  # Snowy Studio: the person's computer first (017 agent jobs)
    texts = list(texts)
    out = []
    for i in range(0, len(texts), 64):
        got = computer.run("clap_text", {"texts": texts[i:i + 64]})
        if got is None:
            out = None
            break
        out.extend(_norm(e) for e in got["embeddings"])
    if out is not None:
        return out
    import torch
    proc, model = clap()
    inputs = proc(text=texts, return_tensors="pt", padding=True)
    with torch.no_grad():
        feats = model.get_text_features(**inputs)
    return [_norm(f) for f in _vectors(feats)]


def embed_audio(audio, url=None):
    """Average of up to MAX_WINDOWS 10-second windows spread over the file."""
    if url:  # Snowy Studio: the person's computer embeds the uploaded file
        import computer
        got = computer.run("clap_audio", {"url": url})
        if got is not None:
            return _norm(got["embedding"])
    import torch
    proc, model = clap()
    win = int(CLAP_WINDOW_S * SR)
    if audio.size <= win:
        chunks = [audio]
    else:
        k = min(MAX_WINDOWS, int(math.ceil(audio.size / win)))
        starts = np.linspace(0, audio.size - win, k).astype(int)
        chunks = [audio[s:s + win] for s in starts]
    try:
        inputs = proc(audio=chunks, sampling_rate=SR, return_tensors="pt")      # transformers >= 4.5x / 5
    except (TypeError, ValueError):
        inputs = proc(audios=chunks, sampling_rate=SR, return_tensors="pt")     # older transformers
    with torch.no_grad():
        feats = model.get_audio_features(**inputs)
    return _norm(np.mean([_norm(f) for f in _vectors(feats)], axis=0))


def vocab(kind):
    """(tag, prompt) pairs from sound_vocab.txt for this kind (sfx, music or both)."""
    tags, section = [], None
    with open(VOCAB_FILE, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                section = line[1:].strip().lower()
                continue
            if kind and section and section != kind:
                continue
            tags.append(line)
    prompt = "music that is {}" if kind == "music" else "the sound of {}"
    return [(t, prompt.format(t)) for t in tags]


def vocab_embeddings(kind):
    os.makedirs(CACHE_DIR, exist_ok=True)
    pairs = vocab(kind)
    path = os.path.join(CACHE_DIR, f"vocab-{kind or 'all'}-{len(pairs)}.npy")
    if os.path.exists(path):
        return pairs, np.load(path)
    embs = []
    for i in range(0, len(pairs), 64):
        embs.extend(embed_text([p for _, p in pairs[i:i + 64]]))
    arr = np.vstack(embs)
    np.save(path, arr)
    return pairs, arr


def suggest_tags(emb, kind, k):
    pairs, arr = vocab_embeddings(kind)
    sims = arr @ np.asarray(emb)
    order = np.argsort(-sims)[:k]
    return [[pairs[i][0], round(float(sims[i]), 3)] for i in order]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure"); m.add_argument("audio"); m.add_argument("--kind", choices=["sfx", "music"])
    i = sub.add_parser("index"); i.add_argument("audio"); i.add_argument("--kind", choices=["sfx", "music"])
    i.add_argument("--tags", type=int, default=12)
    t = sub.add_parser("text"); t.add_argument("query"); t.add_argument("--out")
    a = ap.parse_args()

    try:
        if a.cmd == "measure":
            out, _ = measure(a.audio, a.kind)
        elif a.cmd == "index":
            out, audio = measure(a.audio, a.kind)
            emb = embed_audio(audio)
            out["embedding"] = [round(float(x), 6) for x in emb]
            out["embedding_model"] = MODEL_ID
            out["tags"] = suggest_tags(emb, a.kind, a.tags)
        else:
            emb = embed_text([a.query])[0]
            out = {"embedding": [round(float(x), 6) for x in emb], "embedding_model": MODEL_ID}
            if a.out:
                with open(a.out, "w", encoding="utf-8") as f:
                    json.dump(out, f)
                out = {"saved": a.out, "embedding_model": MODEL_ID}
    except Exception as e:  # noqa: BLE001 — one clear line for the task to report
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        sys.exit(1)
    print(json.dumps(out))


if __name__ == "__main__":
    main()
