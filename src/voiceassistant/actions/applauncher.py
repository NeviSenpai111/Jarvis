"""Resolve a spoken app name to a runnable argv.

The voice assistant should be able to launch anything the user has installed,
not just the apps listed in `actions.app_aliases`. Resolution order:

  1. PATH binary with that exact name (`shutil.which`)
  2. XDG `.desktop` entry — covers Flatpaks, apps whose binary name doesn't
     match their display name (e.g. VS Code is `code`), and apps installed
     to non-standard prefixes.

The result is an argv list ready for `subprocess`. Returns None if nothing
matched, which the caller turns into a polite refusal.
"""
from __future__ import annotations

import logging
import os
import re
import shlex
import shutil
from pathlib import Path

log = logging.getLogger(__name__)

_FIELD_CODE_RE = re.compile(r"%[a-zA-Z]")


def _desktop_dirs() -> list[Path]:
    """Standard XDG application dirs, system + user + Flatpak."""
    home = Path.home()
    data_home = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share"))
    data_dirs = os.environ.get(
        "XDG_DATA_DIRS",
        "/usr/local/share:/usr/share",
    ).split(":")
    candidates = [data_home / "applications"]
    candidates.extend(Path(d) / "applications" for d in data_dirs if d)
    candidates.append(home / ".local" / "share" / "flatpak" / "exports" / "share" / "applications")
    candidates.append(Path("/var/lib/flatpak/exports/share/applications"))
    # De-dupe while keeping order.
    seen: set[Path] = set()
    out: list[Path] = []
    for p in candidates:
        if p in seen or not p.is_dir():
            continue
        seen.add(p)
        out.append(p)
    return out


def _parse_entry(path: Path) -> dict[str, str] | None:
    """Read the [Desktop Entry] section. Returns None on parse failure.

    Locale-suffixed keys (Name[de]=...) are ignored so the C/POSIX value wins."""
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    section: str | None = None
    fields: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            continue
        if section != "Desktop Entry":
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        # Skip locale variants like "Name[de_DE]".
        if "[" in key:
            continue
        if key in fields:
            continue
        fields[key] = value.strip()
    return fields


def _exec_args(exec_line: str) -> list[str]:
    """Drop XDG field codes (%U, %F, %i, %c, %k, ...) and tokenize."""
    stripped = _FIELD_CODE_RE.sub("", exec_line).strip()
    try:
        tokens = shlex.split(stripped)
    except ValueError:
        return []
    return [t for t in tokens if t]


def find_app(name: str) -> list[str] | None:
    """Look up a runnable command for *name*.

    Returns argv ready for subprocess, or None when nothing matched."""
    name = name.strip().lower()
    if not name:
        return None

    # Direct binary first — fast and the user's intent is unambiguous when
    # they say a name that's literally on PATH ("steam", "blender", "obs").
    if " " not in name and shutil.which(name):
        return [name]

    scored: list[tuple[int, str, list[str]]] = []
    for d in _desktop_dirs():
        try:
            entries = list(d.glob("*.desktop"))
        except OSError:
            continue
        for path in entries:
            stem = path.stem.lower()
            fields = _parse_entry(path)
            if not fields:
                continue
            if fields.get("NoDisplay", "").lower() == "true":
                continue
            if fields.get("Hidden", "").lower() == "true":
                continue
            entry_type = fields.get("Type", "Application")
            if entry_type != "Application":
                continue
            exec_line = fields.get("Exec", "")
            argv = _exec_args(exec_line)
            if not argv:
                continue
            display_name = fields.get("Name", "").lower()

            # Score by match quality — lowest score wins.
            score: int | None = None
            if stem == name:
                score = 0
            elif display_name == name:
                score = 1
            elif name in stem.split("."):
                # Reverse-DNS desktop files like "com.discordapp.Discord" should
                # match the spoken token "discord".
                score = 2
            elif name in display_name.split():
                score = 3
            elif name in stem:
                score = 4
            elif name in display_name:
                score = 5
            if score is not None:
                scored.append((score, stem, argv))

    if not scored:
        return None
    scored.sort(key=lambda s: (s[0], s[1]))
    return scored[0][2]
