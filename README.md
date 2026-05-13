# voiceassistant

Local-first, wake-word activated voice assistant for Arch Linux. Runs as a
`systemd --user` daemon. Everything happens on your machine — STT
(faster-whisper on CUDA), intent parsing (Ollama), and TTS (Piper).

Wake phrase: **"hey jarvis"**.

## Install

```bash
bash scripts/install.sh
```

This installs system packages, creates a virtualenv, downloads models
(Whisper, Piper voice, openWakeWord), pulls the Ollama model, and registers
the systemd user unit.

## Run

```bash
systemctl --user enable --now voiceassistant.service
journalctl --user -fu voiceassistant
```

## Config

`config/default.yaml` is the shipped config. Override per-user by copying it
to `~/.config/voiceassistant/config.yaml`.

## Built-in commands

Say the wake phrase, wait for the ding, then any of these:

| Intent | Example phrasings | What it does |
|---|---|---|
| `set_timer` | "set a timer for ten minutes" • "timer five seconds" • "start a one hour timer" | Stores the timer in SQLite; fires a critical notification and a spoken "your timer is up" when due. Max 24 h. |
| `set_reminder` | "remind me to call mom at 3pm" • "remind me in two hours to take the bread out" | Same storage as timers but with text; speaks the reminder text when due. Rejects past times. |
| `take_note` | "take a note buy groceries" • "note that the heater is making noise" | Appends a timestamped line to `~/notes/voice.md` (override via `actions.notes_path`). |
| `launch_app` | "open firefox" • "open browser" • "launch terminal" • "open editor" | Spawns the binary mapped in `actions.app_aliases`. Default aliases: `firefox`, `browser`, `terminal`, `editor`, `files`, `music`. |
| `set_volume` | "set volume to thirty percent" • "volume forty" | `wpctl set-volume @DEFAULT_AUDIO_SINK@`. Clamped to 0–100. |
| `set_brightness` | "set brightness to fifty percent" • "brightness twenty" | `brightnessctl set <n>%`. |
| `lock_screen` | "lock the screen" • "lock it" | `loginctl lock-session`. |
| `open_url` | "open github dot com" • "open https://news.ycombinator.com" | `xdg-open`; bare domains get `https://` prepended. Only `http`/`https` allowed. |
| `run_shell` | "run echo hello" | **Disabled by default.** Requires `actions.allow_shell: true` *and* the first token to be on `actions.shell_allowlist`. |
| _(unknown)_ | anything else | Speaks "I didn't catch that"; never falls through to shell execution. |

Output channels for every successful command: desktop notification via `notify-send`, spoken confirmation via Piper, and a short "done" earcon. Failures get an "error" earcon plus a low-urgency notification.

> Phrasings are interpreted by a local Ollama model (`qwen2.5:3b-instruct` by default) in JSON mode, so paraphrases work — you don't need to match the examples literally.

## Develop

```bash
uv python install 3.11     # openwakeword's tflite-runtime caps at cp311
uv sync --python 3.11 --extra dev
.venv/bin/pytest
```

> Note: Arch ships Python 3.14 system-wide, but `openwakeword` requires
> `tflite-runtime` which has no wheels past cp311. The repo's
> `.python-version` pins the venv to 3.11; `install.sh` enforces this.
