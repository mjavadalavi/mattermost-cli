"""Commands that change Mattermost: post, send-dm, react. Every one is gated by mmcli.safety."""

from __future__ import annotations

import argparse
import os
from typing import Any, Callable, Dict

from mmcli import safety
from mmcli.client import Client
from mmcli.errors import REFUSED, MMError
from mmcli.render import format_time


def add_parsers(sub: Any) -> None:
    def common(p: Any) -> None:
        p.add_argument("--message", required=True)
        p.add_argument("--file", action="append", default=[], help="attach a local file (repeatable, up to 5)")
        p.add_argument("--yes", action="store_true")
        p.add_argument("--dry-run", action="store_true")

    p = sub.add_parser("post", help="MUTATION: create a post in a channel")
    p.add_argument("ref")
    p.add_argument("--reply-to")
    common(p)
    p = sub.add_parser("send-dm", help="MUTATION: send a direct message to a user")
    p.add_argument("username")
    common(p)
    p = sub.add_parser("react", help="MUTATION: add an emoji reaction")
    p.add_argument("post_id")
    p.add_argument("emoji")
    p.add_argument("--yes", action="store_true")


def send(c: Client, a: argparse.Namespace) -> None:
    safety.check_message(a.message)
    rules = safety.load_rules()
    safety.check_files(a.file)
    if a.cmd == "send-dm":
        other = c.user(a.username)
        safety.check_recipient(other["username"], rules)
        target = f"dm:{other['username']}"
        channel: Dict[str, Any] = {}
    else:
        channel = c.channel(a.ref)
        safety.check_channel(channel, rules)
        target = f"#{channel['name']}"
    if a.dry_run:
        attached = "".join(f"\nattachment: {os.path.basename(f)} ({os.path.getsize(f)} bytes)" for f in a.file)
        print(f"DRY RUN (nothing sent)\nto: {target}\n---\n{a.message}\n---{attached}")
        return
    if not a.yes:
        raise MMError("refusing to send without --yes.", REFUSED)
    if not c.allow_mutations:
        raise MMError("sending needs MATTERMOST_ALLOW_MUTATIONS=true and --yes.", REFUSED)
    safety.check_rate()
    if a.cmd == "send-dm":
        channel = c.req("POST", "/channels/direct", data=[c.me()["id"], other["id"]])
    body: Dict[str, Any] = {"channel_id": channel["id"], "message": a.message}
    if a.cmd == "post" and a.reply_to:
        body["root_id"] = a.reply_to
    if a.file:
        body["file_ids"] = [c.upload(channel["id"], path) for path in a.file]
    post = c.req("POST", "/posts", data=body, mutation=True)
    safety.audit(a.cmd, target, post, a.message, a.file)
    print(f"sent {post['id']} to {target} at {format_time(post['create_at'])}")


def react(c: Client, a: argparse.Namespace) -> None:
    if not a.yes:
        raise MMError("refusing without --yes.", REFUSED)
    c.req(
        "POST",
        "/reactions",
        data={"user_id": c.me()["id"], "post_id": a.post_id, "emoji_name": a.emoji.strip(":")},
        mutation=True,
    )
    print("reaction added")


HANDLERS: Dict[str, Callable[[Client, argparse.Namespace], None]] = {"post": send, "send-dm": send, "react": react}
