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

### Productivity

| Intent | Example phrasings | What it does |
|---|---|---|
| `set_timer` | "set a timer for ten minutes" • "timer five seconds" • "start a one hour timer" | Stores the timer in SQLite; fires a critical notification and a spoken "your timer is up" when due. Max 24 h. |
| `set_reminder` | "remind me to call mom at 3pm" • "remind me in two hours to take the bread out" | Same storage as timers but with text; speaks the reminder text when due. Rejects past times. |
| `manage_scheduled` | "list my timers" • "what are my reminders" • "cancel the timer" • "cancel all my reminders" • "how long left on my timer" | List/cancel/query pending timers and reminders. `kind` slot can scope to `timer` or `reminder`; `operation` is one of `list`, `cancel`, `cancel_all`, `time_left`. |
| `take_note` | "take a note buy groceries" • "note that the heater is making noise" | Appends a timestamped line to `~/notes/voice.md` (override via `actions.notes_path`). |
| `read_note` | "read my last note" • "what was my last note" • "read my last three notes" | Speaks the most recent note (or up to 5). Strips the leading timestamp. |

### Information

| Intent | Example phrasings | What it does |
|---|---|---|
| `get_time` | "what time is it" • "tell me the time" | Speaks the current local time, e.g. "It's 3:42 pm." |
| `get_date` | "what's the date" • "what day is it today" | Speaks the current date, e.g. "Today is Thursday, May 14." |

### Media & system

| Intent | Example phrasings | What it does |
|---|---|---|
| `media_control` | "play" • "pause" • "skip this song" • "next track" • "previous" • "stop" | `playerctl <action>`; works with Spotify, mpv, Firefox, and any MPRIS player. Returns "Nothing's playing" if no player is active. |
| `set_volume` | "set volume to thirty percent" • "volume forty" | `wpctl set-volume @DEFAULT_AUDIO_SINK@`. Clamped to 0–100. |
| `set_brightness` | "set brightness to fifty percent" • "brightness twenty" | `brightnessctl set <n>%`. |
| `launch_app` | "open firefox" • "open steam" • "launch discord" • "open obs" • "open visual studio code" | Resolves via: configured alias (`actions.app_aliases`) → binary on `PATH` → XDG `.desktop` file (handles Flatpaks and apps with non-obvious binary names). Default aliases: `firefox`, `browser`, `terminal`, `editor`, `files`, `music`. |
| `open_url` | "open github dot com" • "open https://news.ycombinator.com" | `xdg-open`; bare domains get `https://` prepended. Only `http`/`https` allowed. |
| `take_screenshot` | "take a screenshot" • "screenshot" | `grim` (Wayland) or `maim` (X11); saves to `~/Pictures/Screenshot-<timestamp>.png`. |
| `lock_screen` | "lock the screen" • "lock it" | `loginctl lock-session`. |
| `suspend_system` | "go to sleep" • "suspend the computer" | `systemctl suspend`. Speaks "Going to sleep." before the machine goes down. |
| `run_shell` | "run echo hello" | **Disabled by default.** Requires `actions.allow_shell: true` *and* the first token to be on `actions.shell_allowlist`. |
| _(unknown)_ | anything else | Speaks "I didn't catch that"; never falls through to shell execution. |

Output channels for every successful command: desktop notification via `notify-send`, spoken confirmation via Piper, and a short "done" earcon. Failures get an "error" earcon plus a low-urgency notification.

> Phrasings are interpreted by a local Ollama model (`qwen2.5:3b-instruct` by default) in JSON mode, so paraphrases work — you don't need to match the examples literally.

### Required system packages

A few intents shell out to standard Arch tools. Install whichever ones you care about:

```bash
sudo pacman -S playerctl grim   # media + Wayland screenshots
# or: sudo pacman -S playerctl maim   # if you're on X11
```

`wpctl`, `brightnessctl`, `loginctl`, `xdg-open`, `notify-send`, and `systemctl` are already pulled in by `scripts/install.sh`.

## Develop

```bash
uv python install 3.11     # openwakeword's tflite-runtime caps at cp311
uv sync --python 3.11 --extra dev
.venv/bin/pytest
```

> Note: Arch ships Python 3.14 system-wide, but `openwakeword` requires
> `tflite-runtime` which has no wheels past cp311. The repo's
> `.python-version` pins the venv to 3.11; `install.sh` enforces this.
