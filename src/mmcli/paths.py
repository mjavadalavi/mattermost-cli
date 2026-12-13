"""Where the CLI keeps its files. Resolved on every call so tests can point HOME elsewhere."""

from __future__ import annotations

import os
from pathlib import Path


def config_dir() -> Path:
    return Path(os.path.expanduser("~/.config/mattermost"))


def env_file() -> Path:
    override = os.environ.get("MATTERMOST_ENV_FILE")
    return Path(override) if override else config_dir() / "env"


def rules_file() -> Path:
    return config_dir() / "rules.json"


def state_dir() -> Path:
    return Path(os.path.expanduser("~/.local/state/mm"))


def audit_file() -> Path:
    return state_dir() / "sent.jsonl"
