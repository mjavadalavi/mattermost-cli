"""Configuration: the env file (mode 600) overridden by environment variables.

Variables: MATTERMOST_URL, MATTERMOST_TEAM, MATTERMOST_TOKEN, MATTERMOST_TOKEN_COMMAND,
MATTERMOST_ENV_FILE, MATTERMOST_ALLOW_MUTATIONS, MM_MAX_SENDS_PER_HOUR, MM_TIMEZONE.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import urllib.parse
from dataclasses import dataclass
from typing import Dict, Optional

from mmcli import paths
from mmcli.errors import MMError

KEYS = ("MATTERMOST_URL", "MATTERMOST_TEAM", "MATTERMOST_TOKEN", "MATTERMOST_TOKEN_COMMAND")
# Tuning knobs that may also live in the env file; a real environment variable always wins.
TUNING_KEYS = ("MM_TIMEZONE", "MM_MAX_SENDS_PER_HOUR")


@dataclass
class Config:
    url: str
    token: str
    team: Optional[str] = None


def read_env_file() -> Dict[str, str]:
    path = paths.env_file()
    values: Dict[str, str] = {}
    if not path.exists():
        return values
    if path.stat().st_mode & 0o077:
        raise MMError(f"refusing to read {path}: mode must be 600")
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def check_url(url: str) -> str:
    url = url.rstrip("/")
    parsed = urllib.parse.urlparse(url)
    loopback = parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1")
    if parsed.scheme != "https" and not loopback:
        raise MMError("MATTERMOST_URL must be https")
    if not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query:
        raise MMError("MATTERMOST_URL must be the bare site origin, for example https://chat.example.com")
    return url


def _token_from_command(command: str) -> str:
    try:
        done = subprocess.run(shlex.split(command), capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MMError(f"MATTERMOST_TOKEN_COMMAND failed to run: {exc}") from exc
    token = done.stdout.strip()
    if done.returncode != 0 or not token:
        raise MMError("MATTERMOST_TOKEN_COMMAND did not print a token")
    return token


def load(team_override: Optional[str] = None, need_token: bool = True) -> Config:
    values = read_env_file()
    for key in KEYS:
        if os.environ.get(key):
            values[key] = os.environ[key]
    for key in TUNING_KEYS:
        if values.get(key):
            os.environ.setdefault(key, values[key])
    if not values.get("MATTERMOST_URL"):
        raise MMError("no server configured. Run `mm login`, or set MATTERMOST_URL.")
    token = values.get("MATTERMOST_TOKEN", "")
    if need_token and not token and values.get("MATTERMOST_TOKEN_COMMAND"):
        token = _token_from_command(values["MATTERMOST_TOKEN_COMMAND"])
    if need_token and not token:
        raise MMError("no token. Run `mm login` (access token or SSO), or set MATTERMOST_TOKEN.")
    return Config(
        url=check_url(values["MATTERMOST_URL"]), token=token, team=team_override or values.get("MATTERMOST_TEAM") or None
    )
