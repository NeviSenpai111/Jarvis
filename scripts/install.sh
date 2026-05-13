#!/usr/bin/env bash
#
# Idempotent installer for voiceassistant on Arch Linux.
#   - installs system packages (pacman)
#   - creates a uv-managed virtualenv at .venv/
#   - downloads STT / TTS / wake-word models
#   - pulls the Ollama model
#   - installs the systemd --user service

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

log() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!! \033[0m%s\n' "$*"; }
die() { printf '\033[1;31m!! \033[0m%s\n' "$*" >&2; exit 1; }

[[ -f /etc/arch-release ]] || warn "Not Arch — pacman steps will be skipped."

if [[ -f /etc/arch-release ]]; then
    log "Installing system packages…"
    sudo pacman -S --needed --noconfirm \
        python \
        uv \
        libnotify \
        wireplumber \
        brightnessctl \
        piper-tts \
        ollama \
        xdg-utils
fi

log "Setting up Python environment with uv…"
if ! command -v uv >/dev/null; then
    die "uv not found; install it first (pacman -S uv)."
fi
# openwakeword's tflite-runtime dep only ships wheels up to cp312, but Arch
# ships Python 3.14 system-wide. Pin the venv to 3.11 via uv-managed Python.
if [[ -d "$PROJECT_DIR/.venv" ]]; then
    venv_py=$("$PROJECT_DIR/.venv/bin/python" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")' 2>/dev/null || echo "")
    if [[ "$venv_py" != "3.11" ]]; then
        warn "Existing .venv uses Python $venv_py; recreating with 3.11."
        rm -rf "$PROJECT_DIR/.venv"
    fi
fi
uv python install 3.11
uv sync --python 3.11 --extra dev

log "Downloading models…"
bash "$PROJECT_DIR/scripts/download-models.sh"

if command -v ollama >/dev/null; then
    log "Starting Ollama (user service) and pulling NLU model…"
    systemctl --user enable --now ollama.service 2>/dev/null || \
        warn "ollama user service not found; assuming a system instance is running"
    OLLAMA_MODEL=$(awk '/^nlu:/,/^[a-z]+:/{ if ($1=="model:") print $2 }' \
        "$PROJECT_DIR/config/default.yaml" | head -n1 | tr -d '\r')
    OLLAMA_MODEL="${OLLAMA_MODEL:-qwen2.5:3b-instruct}"
    ollama pull "$OLLAMA_MODEL"
else
    warn "ollama not installed — install via pacman -S ollama, then rerun."
fi

log "Installing systemd --user unit…"
UNIT_SRC="$PROJECT_DIR/systemd/voiceassistant.service"
UNIT_DST_DIR="$HOME/.config/systemd/user"
mkdir -p "$UNIT_DST_DIR"
# Render PROJECT_DIR into the unit so it doesn't depend on cwd.
sed "s|@PROJECT_DIR@|$PROJECT_DIR|g" "$UNIT_SRC" > "$UNIT_DST_DIR/voiceassistant.service"
systemctl --user daemon-reload

cat <<EOF

Install complete.

Start it:
    systemctl --user enable --now voiceassistant.service

Watch logs:
    journalctl --user -fu voiceassistant.service

Say "hey jarvis" and try:
    "set a timer for ten seconds"
    "open firefox"
    "set volume to 30 percent"
EOF
