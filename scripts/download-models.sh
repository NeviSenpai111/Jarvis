#!/usr/bin/env bash
#
# Downloads:
#   - openWakeWord pretrained models (via the package's own downloader)
#   - faster-whisper model (auto-downloaded on first use, but we warm it here)
#   - Piper TTS voice (.onnx + .onnx.json)
#
# Re-runnable: skips files that already exist.

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODELS_DIR="$PROJECT_DIR/models"
PIPER_DIR="$MODELS_DIR/piper"
PIPER_VOICE="${PIPER_VOICE:-en_US-amy-medium}"
WHISPER_MODEL="${WHISPER_MODEL:-base.en}"

mkdir -p "$MODELS_DIR" "$PIPER_DIR"

log() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }

log "openWakeWord models"
"$PROJECT_DIR/.venv/bin/python" - <<'PY'
import openwakeword.utils
openwakeword.utils.download_models()
PY

log "Piper voice: $PIPER_VOICE"
# en_US/amy/medium → folder layout on the Piper voice repo
LANG="${PIPER_VOICE%%_*}"           # en
REGION_VOICE="${PIPER_VOICE#*_}"    # US-amy-medium
REGION="${REGION_VOICE%%-*}"        # US
REST="${REGION_VOICE#*-}"           # amy-medium
NAME="${REST%-*}"                   # amy
QUALITY="${REST#*-}"                # medium
BASE_URL="https://huggingface.co/rhasspy/piper-voices/resolve/main/${LANG}/${LANG}_${REGION}/${NAME}/${QUALITY}"
for suffix in ".onnx" ".onnx.json"; do
    dst="$PIPER_DIR/${PIPER_VOICE}${suffix}"
    if [[ -s "$dst" ]]; then
        printf '   skip %s\n' "$(basename "$dst")"
        continue
    fi
    url="${BASE_URL}/${PIPER_VOICE}${suffix}"
    printf '   get  %s\n' "$url"
    curl -L --fail -o "$dst" "$url"
done

log "Warming faster-whisper $WHISPER_MODEL (downloads weights on first run)"
"$PROJECT_DIR/.venv/bin/python" - <<PY
from faster_whisper import WhisperModel
# Just instantiate it to trigger the download; pick a safe CPU compute type
# so this script works on machines without CUDA available at install time.
WhisperModel("$WHISPER_MODEL", device="cpu", compute_type="int8")
PY

log "Done. Models are in $MODELS_DIR (gitignored)."
