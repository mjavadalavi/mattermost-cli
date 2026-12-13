"""Turning server data into text: timestamps, --since parsing, post rendering."""

from __future__ import annotations

import datetime as dt
import json
import os
import time
from typing import Any, Dict, List, Optional

from mmcli.client import Client
from mmcli.errors import USAGE, MMError


def format_time(ms: Optional[int]) -> str:
    """Format epoch milliseconds in ``MM_TIMEZONE`` (an IANA name) or the machine's local zone."""
    if not ms:
        return "-"
    moment = dt.datetime.fromtimestamp(ms / 1000, tz=dt.timezone.utc)
    zone_name = os.environ.get("MM_TIMEZONE")
    try:
        if zone_name:
            from zoneinfo import ZoneInfo

            return moment.astimezone(ZoneInfo(zone_name)).strftime("%Y-%m-%d %H:%M")
    except Exception:
        pass
    return moment.astimezone().strftime("%Y-%m-%d %H:%M")


def emit_json(obj: Any, as_json: bool) -> bool:
    """Print ``obj`` as JSON when asked; returns True when it did."""
    if as_json:
        print(json.dumps(obj, ensure_ascii=False, indent=1))
        return True
    return False


def parse_since(value: Optional[str]) -> Optional[int]:
    if not value:
        return None
    if value.isdigit():
        return int(value) if len(value) > 10 else int(value) * 1000
    try:
        if value.endswith("d"):
            return int((time.time() - int(value[:-1]) * 86400) * 1000)
        if value.endswith("h"):
            return int((time.time() - int(value[:-1]) * 3600) * 1000)
        moment = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=dt.timezone.utc)
        return int(moment.timestamp() * 1000)
    except Exception:
        raise MMError(f"bad --since {value!r}; use ISO date, epoch, 7d or 12h", USAGE) from None


def render_posts(client: Client, posts: Dict[str, Any], order: List[str], show_ids: bool = False) -> str:
    names = client.usernames([posts[p]["user_id"] for p in order])
    lines = []
    for pid in order:
        post = posts[pid]
        head = f"[{format_time(post['create_at'])}] {names.get(post['user_id'], '?')}"
        if post.get("root_id"):
            head += f" (reply to {post['root_id'][:8]})"
        if show_ids:
            head += f" #{pid}"
        message = (post.get("message") or "").strip().replace("\r", "")
        files = post.get("metadata", {}).get("files") or []
        if files:
            message += "\n    📎 " + ", ".join(f"{f.get('name')} ({f.get('id')})" for f in files)
        lines.append(head + "\n    " + message.replace("\n", "\n    "))
    return "\n".join(lines)
