"""Reads and writes the env file that holds the credential. Always mode 600, written atomically."""

from __future__ import annotations

import os
import tempfile
from typing import List, Optional

from mmcli import paths


def _lines() -> List[str]:
    path = paths.env_file()
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def _write(lines: List[str]) -> None:
    path = paths.env_file()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".env-")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _set(lines: List[str], key: str, value: Optional[str]) -> List[str]:
    kept = [line for line in lines if not line.startswith(key + "=")]
    if value:
        kept.append(f"{key}={value}")
    return kept


def save_login(url: str, token: str, team: Optional[str]) -> None:
    lines = _set(_lines(), "MATTERMOST_URL", url)
    if team:
        lines = _set(lines, "MATTERMOST_TEAM", team)
    _write(_set(lines, "MATTERMOST_TOKEN", token))


def clear_token() -> bool:
    """Remove the stored token. Returns True when there was one."""
    lines = _lines()
    had = any(line.startswith("MATTERMOST_TOKEN=") for line in lines)
    if had:
        _write(_set(lines, "MATTERMOST_TOKEN", None))
    return had
