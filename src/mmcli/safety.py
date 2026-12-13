"""Rules every send must pass: no mass mentions, allow-lists, a rate limit, safe attachments, an audit log."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import time
from typing import Any, Dict, Iterable

from mmcli import paths
from mmcli.errors import REFUSED, USAGE, MMError

MASS_MENTION = re.compile(r"(?<![\w])@(channel|all|here)\b", re.I)
MAX_FILES = 5
MAX_FILE_BYTES = 50 * 1024 * 1024


def load_rules() -> Dict[str, Any]:
    path = paths.rules_file()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        raise MMError(f"{path} is not valid JSON; refusing to send", USAGE) from None


def check_message(text: str) -> None:
    if not text or not text.strip():
        raise MMError("empty message", USAGE)
    if MASS_MENTION.search(text):
        raise MMError("message contains @channel/@all/@here; refused", REFUSED)


def check_files(files: Iterable[str]) -> None:
    files = list(files)
    if len(files) > MAX_FILES:
        raise MMError(f"at most {MAX_FILES} attachments", USAGE)
    for path in files:
        if not os.path.isfile(path) or os.path.islink(path):
            raise MMError(f"attachment {path} is not a regular file", USAGE)
        size = os.path.getsize(path)
        if size == 0:
            raise MMError(f"attachment {path} is empty", USAGE)
        if size > MAX_FILE_BYTES:
            raise MMError(f"attachment {path} is larger than {MAX_FILE_BYTES // 1048576} MB", USAGE)


def check_recipient(username: str, rules: Dict[str, Any]) -> None:
    if "allowed_recipients" in rules and username not in rules["allowed_recipients"]:
        raise MMError(f"recipient {username} is not in allowed_recipients ({paths.rules_file()})", REFUSED)


def check_channel(channel: Dict[str, Any], rules: Dict[str, Any]) -> None:
    allowed = rules.get("allowed_channels")
    if allowed is not None and channel["name"] not in allowed and channel["id"] not in allowed:
        raise MMError(f"channel {channel['name']} is not in allowed_channels ({paths.rules_file()})", REFUSED)


def _recent_sends() -> int:
    path = paths.audit_file()
    if not path.exists():
        return 0
    cutoff = time.time() - 3600
    count = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            if json.loads(line).get("epoch", 0) >= cutoff:
                count += 1
        except Exception:
            pass
    return count


def check_rate() -> None:
    limit = int(os.environ.get("MM_MAX_SENDS_PER_HOUR", "10"))
    if _recent_sends() >= limit:
        raise MMError(f"rate limit: {limit} sends in the last hour; wait or raise MM_MAX_SENDS_PER_HOUR", REFUSED)


def audit(kind: str, target: str, post: Dict[str, Any], message: str, files: Iterable[str] = ()) -> None:
    paths.state_dir().mkdir(mode=0o700, parents=True, exist_ok=True)
    record = {
        "time": dt.datetime.now(dt.timezone.utc).isoformat(),
        "epoch": time.time(),
        "kind": kind,
        "target": target,
        "post_id": post.get("id"),
        "files": [os.path.basename(f) for f in files],
        "sha256": hashlib.sha256(message.encode()).hexdigest()[:16],
        "message": message,
    }
    fd = os.open(paths.audit_file(), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
