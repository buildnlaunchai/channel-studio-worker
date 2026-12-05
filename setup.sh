#!/usr/bin/env bash
# Cloud environment setup for caparison-hub-worker (Ubuntu, runs as root).
# Paste this file into the environment's "Setup script" field.
# Needs no secret: network secrets are not attached during setup anyway.
# Every step is best-effort; the tasks also run `npm install` themselves when
# node_modules is missing.
set -uo pipefail

echo "== system packages"
if command -v apt-get >/dev/null; then
  apt-get update -y -qq && apt-get install -y -qq --no-install-recommends ffmpeg fonts-dejavu-core espeak-ng \
    || echo "WARN: apt-get failed; ffmpeg from imageio-ffmpeg will be used instead"
fi

echo "== python packages"
PIP_FLAGS="-q"
python3 -m pip install --help 2>/dev/null | grep -q -- --break-system-packages && PIP_FLAGS="$PIP_FLAGS --break-system-packages"
# tools/analyze_video.py
python3 -m pip install $PIP_FLAGS imageio-ffmpeg opencv-python-headless numpy
# pipeline/vo and pipeline/audio, kit audio scripts
python3 -m pip install $PIP_FLAGS soundfile scipy fonttools pocketsphinx \
  || echo "WARN: some pipeline Python packages failed to install"
# tools/cutout.py: ISNet (Apache-2.0, from GitHub) on the CPU for the review's cut-outs; GrabCut when it cannot load
python3 -m pip install $PIP_FLAGS onnxruntime "huggingface_hub[hf_xet]" \
  || echo "WARN: onnxruntime failed to install; cut-outs use GrabCut"

if [ "${1:-}" = "full" ] && [ ! -f /tmp/cs-setup-full ]; then
# tools/sound_index.py: CLAP (laion/larger_clap_general, Apache-2.0) on CPU.
# torch from the CPU-only index first (small), PyPI as the fallback.
python3 -m pip install $PIP_FLAGS torch --index-url https://download.pytorch.org/whl/cpu \
  || python3 -m pip install $PIP_FLAGS torch \
  || echo "WARN: torch failed to install; sound indexing will not work"
python3 -m pip install $PIP_FLAGS transformers "huggingface_hub[hf_xet]" \
  || echo "WARN: transformers failed to install; sound indexing will not work"

# tasks/dna-draft.md: local transcription with faster-whisper (CPU).
python3 -m pip install $PIP_FLAGS kokoro misaki[en] \
  || echo "WARN: kokoro failed to install; voices then need an ElevenLabs key"   # Snowy Studio
python3 -m pip install $PIP_FLAGS faster-whisper \
  || echo "WARN: faster-whisper failed to install; DNA drafts cannot transcribe"

# contract 28: the character builder reads uploaded sheets (any picture format) with Pillow
python3 -m pip install $PIP_FLAGS pillow || echo "WARN: Pillow failed to install; parts sheets must then be PNG"

echo "== CLAP model (about 780 MB, cached in /opt/hf-cache)"
mkdir -p /opt/hf-cache && chmod -R a+rwX /opt/hf-cache
HF_HOME=/opt/hf-cache python3 - <<'PY' || echo "WARN: model download failed; the first sound-index run downloads it (needs huggingface.co and *.hf.co)"
from transformers import ClapModel, ClapProcessor
ClapProcessor.from_pretrained("laion/larger_clap_general")
ClapModel.from_pretrained("laion/larger_clap_general")
print("CLAP model ready")
PY

echo "== Whisper model small.en for DNA drafts (about 500 MB, cached in /opt/hf-cache)"
HF_HOME=/opt/hf-cache python3 - <<'PY' || echo "WARN: Whisper model download failed; the first DNA draft run downloads it"
from faster_whisper import WhisperModel
WhisperModel("small.en", device="cpu", compute_type="int8")
print("Whisper model ready")
PY
echo "== CLAP and Whisper from the Hub's copies (no Hugging Face needed), cached in /opt/models"
python3 tools/models.py check --fetch >/dev/null || echo "WARN: a model copy could not be downloaded; see tools/models.py check"
echo "== ISNet for cut-outs (179 MB from GitHub, cached in /opt/models)"
python3 tools/cutout.py --fetch || echo "WARN: ISNet download failed; the first cut-out downloads it (or uses GrabCut)"
chmod -R a+rwX /opt/models 2>/dev/null || true
chmod -R a+rwX /opt/hf-cache 2>/dev/null || true
touch /tmp/cs-setup-full
else
  echo "== heavy tools skipped (run: bash setup.sh full, once there is real work)"
fi

if ! command -v ffmpeg >/dev/null; then
  FF=$(python3 -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())' 2>/dev/null) \
    && ln -sf "$FF" /usr/local/bin/ffmpeg && echo "ffmpeg -> $FF"
fi

echo "== find the repo"
REPO=""
for c in "$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)" "$PWD"; do
  [ -f "$c/bin/hub" ] && [ -d "$c/kits" ] && REPO="$c" && break
done
if [ -z "$REPO" ]; then
  REPO=$(find / -maxdepth 5 -type f -path '*/bin/hub' 2>/dev/null | sed 's#/bin/hub$##' | while read -r d; do [ -d "$d/kits" ] && echo "$d" && break; done)
fi

if [ -n "$REPO" ]; then
  echo "repo: $REPO"
  echo "== npm install (pipeline + kits)"
  for d in "$REPO/pipeline/film" "$REPO"/kits/*/; do
    [ -f "$d/package.json" ] || continue
    (cd "$d" && npm install --no-audit --no-fund --loglevel=error) || echo "WARN: npm install failed in $d"
  done

  echo "== Chrome for Remotion"
  # The kits' remotion.config.ts use /usr/bin/google-chrome.
  if [ ! -x /usr/bin/google-chrome ]; then
    (cd "$REPO/pipeline/film" && npx --yes remotion browser ensure) || echo "WARN: remotion browser ensure failed"
    BIN=$(find "$REPO/pipeline/film/node_modules" -type f -name 'chrome-headless-shell' -perm -u+x 2>/dev/null | head -1)
    if [ -n "$BIN" ]; then
      ln -sf "$BIN" /usr/bin/google-chrome && echo "google-chrome -> $BIN"
    else
      echo "WARN: no Chrome found; renders will fail until one is installed (see SETUP.md)"
    fi
  fi
else
  echo "WARN: repo not found during setup; tasks will run npm install themselves"
fi

echo "== Rhubarb Lip Sync 1.14.0 (pinned, SHA-256 checked; contract 28: mouth shapes from the voice)"
if [ -n "$REPO" ]; then
  RHUBARB_HOME=/opt/rhubarb/1.14.0 python3 "$REPO/tools/lipsync.py" install --dir /opt/rhubarb/1.14.0 \
    && chmod -R a+rX /opt/rhubarb \
    || echo "WARN: Rhubarb did not install; lip sync falls back to the word times (tools/lipsync.py install retries)"
fi

if [ -n "$REPO" ] && [ -f "$REPO/kits/libraries/preview/package.json" ]; then
  echo "== npm install (kits/libraries/preview: the character previews, contract 28)"
  (cd "$REPO/kits/libraries/preview" && npm install --no-audit --no-fund --loglevel=error) || echo "WARN: npm install failed in kits/libraries/preview"
fi

chmod +x "${REPO:-.}/bin/hub" "${REPO:-.}/tools/analyze_video.py" 2>/dev/null || true
echo "== setup done"
exit 0
