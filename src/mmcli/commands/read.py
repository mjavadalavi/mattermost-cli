"""Read-only commands: me, ping, teams, channels, channel, posts, dm, thread, search, users, user, members."""

from __future__ import annotations

import argparse
from typing import Any, Callable, Dict

from mmcli.client import Client, quote
from mmcli.render import emit_json, format_time, parse_since, render_posts


def add_parsers(sub: Any) -> None:
    sub.add_parser("me")
    sub.add_parser("ping")
    sub.add_parser("teams")
    p = sub.add_parser("channels", help="channels I belong to (default) or all public channels (--all)")
    p.add_argument("--all", action="store_true")
    p.add_argument("--search")
    p.add_argument("--type", choices=["O", "P", "D", "G"])
    p = sub.add_parser("channel", help="channel details + stats")
    p.add_argument("ref", help="channel name (URL name) or id")
    p = sub.add_parser("posts", help="recent posts of a channel (newest last)")
    p.add_argument("ref")
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--since", help="ISO date, epoch, 7d, 12h")
    p.add_argument("--page", type=int, default=0)
    p.add_argument("--ids", action="store_true")
    p = sub.add_parser("thread", help="a post and its replies")
    p.add_argument("post_id")
    p.add_argument("--ids", action="store_true")
    p = sub.add_parser("search", help="full-text search of posts in the team")
    p.add_argument("terms")
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--page", type=int, default=0)
    p.add_argument("--ids", action="store_true")
    p = sub.add_parser("users", help="search users")
    p.add_argument("--search", required=True)
    p.add_argument("--limit", type=int, default=20)
    p = sub.add_parser("user", help="user by username or id")
    p.add_argument("ref")
    p = sub.add_parser("members", help="members of a channel")
    p.add_argument("ref")
    p.add_argument("--limit", type=int, default=200)
    p = sub.add_parser(
        "dm", help="read a direct-message channel with a user (creates the empty DM channel if missing; sends nothing)"
    )
    p.add_argument("username")
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--since", help="ISO date, epoch, 7d, 12h")
    p.add_argument("--ids", action="store_true")


def me(c: Client, a: argparse.Namespace) -> None:
    u = c.req("GET", "/users/me")
    safe = {k: u.get(k) for k in ("id", "username", "first_name", "last_name", "roles", "locale")}
    emit_json(safe, a.json) or print(f"{safe['username']} ({safe['id']}) roles={safe['roles']}")


def ping(c: Client, a: argparse.Namespace) -> None:
    r = c.req("GET", "/system/ping")
    emit_json(r, a.json) or print(f"{c.base}: {r.get('status')}")


def teams(c: Client, a: argparse.Namespace) -> None:
    t = c.req("GET", "/users/me/teams")
    emit_json(t, a.json) or print("\n".join(f"{x['name']}\t{x['display_name']}\t{x['id']}" for x in t))


def channels(c: Client, a: argparse.Namespace) -> None:
    team = c.team_object()
    tid = quote(team["id"])
    if a.search:
        found = c.req("POST", f"/teams/{tid}/channels/search", data={"term": a.search})
    elif a.all:
        found, page = [], 0
        while True:
            batch = c.req("GET", f"/teams/{tid}/channels", params={"page": page, "per_page": 200}) or []
            found += batch
            if len(batch) < 200:
                break
            page += 1
    else:
        found = c.req("GET", f"/users/me/teams/{tid}/channels")
    if a.type:
        found = [x for x in found if x.get("type") == a.type]
    found.sort(key=lambda x: -(x.get("last_post_at") or 0))
    emit_json(found, a.json) or print(
        "\n".join(
            f"{x['type']}\t{format_time(x.get('last_post_at'))}\t{c.pretty_name(x)}\t{x.get('display_name', '')}\t{x['id']}"
            for x in found
        )
    )


def channel(c: Client, a: argparse.Namespace) -> None:
    ch = c.channel(a.ref)
    stats = c.req("GET", f"/channels/{quote(ch['id'])}/stats")
    info = {k: ch.get(k) for k in ("id", "name", "display_name", "type", "header", "purpose", "last_post_at", "total_msg_count")}
    info["member_count"] = stats.get("member_count")
    emit_json(info, a.json) or print("\n".join(f"{k}: {format_time(v) if k == 'last_post_at' else v}" for k, v in info.items()))


def posts(c: Client, a: argparse.Namespace) -> None:
    if a.cmd == "dm":
        other = c.user(a.username)
        ch = c.req("POST", "/channels/direct", data=[c.me()["id"], other["id"]])
    else:
        ch = c.channel(a.ref)
    params: Dict[str, Any] = {"per_page": min(a.limit, 200), "page": getattr(a, "page", 0)}
    since = parse_since(getattr(a, "since", None))
    if since:
        params = {"since": since}
    r = c.req("GET", f"/channels/{quote(ch['id'])}/posts", params=params)
    order = [p for p in reversed(r.get("order", [])) if not r["posts"][p].get("delete_at")]
    if since:
        order = sorted(order, key=lambda p: r["posts"][p]["create_at"])[-a.limit :]
    payload = {"channel": ch["name"], "channel_id": ch["id"], "posts": [r["posts"][p] for p in order]}
    emit_json(payload, a.json) or print(
        f"# {ch.get('display_name') or c.pretty_name(ch)} ({len(order)} posts)\n" + render_posts(c, r["posts"], order, a.ids)
    )


def thread(c: Client, a: argparse.Namespace) -> None:
    r = c.req("GET", f"/posts/{quote(a.post_id)}/thread")
    order = sorted(r["order"], key=lambda p: r["posts"][p]["create_at"])
    emit_json(r, a.json) or print(render_posts(c, r["posts"], order, a.ids))


def search(c: Client, a: argparse.Namespace) -> None:
    team = c.team_object()
    r = c.req(
        "POST",
        f"/teams/{quote(team['id'])}/posts/search",
        data={"terms": a.terms, "is_or_search": False, "page": a.page, "per_page": min(a.limit, 100)},
    )
    order = sorted(r.get("order", []), key=lambda p: r["posts"][p]["create_at"])
    names: Dict[str, str] = {}
    for p in order:
        cid = r["posts"][p]["channel_id"]
        if cid not in names:
            try:
                names[cid] = c.pretty_name(c.req("GET", f"/channels/{quote(cid)}"))
            except Exception:
                names[cid] = cid
        r["posts"][p]["message"] = f"[#{names[cid]}] " + (r["posts"][p].get("message") or "")
    emit_json(r, a.json) or print(render_posts(c, r["posts"], order, a.ids) if order else "(no results)")


def users(c: Client, a: argparse.Namespace) -> None:
    found = c.req("POST", "/users/search", data={"term": a.search, "limit": a.limit})
    emit_json(found, a.json) or print(
        "\n".join(f"{u['username']}\t{u.get('first_name', '')} {u.get('last_name', '')}\t{u['id']}" for u in found)
    )


def user(c: Client, a: argparse.Namespace) -> None:
    u = c.user(a.ref)
    safe = {k: u.get(k) for k in ("id", "username", "first_name", "last_name", "nickname", "position", "roles")}
    emit_json(safe, a.json) or print("\n".join(f"{k}: {v}" for k, v in safe.items()))


def members(c: Client, a: argparse.Namespace) -> None:
    ch = c.channel(a.ref)
    found = c.req("GET", f"/channels/{quote(ch['id'])}/members", params={"per_page": min(a.limit, 200)})
    names = c.usernames([m["user_id"] for m in found])
    emit_json(found, a.json) or print("\n".join(sorted(names[m["user_id"]] for m in found)))


HANDLERS: Dict[str, Callable[[Client, argparse.Namespace], None]] = {
    "me": me,
    "ping": ping,
    "teams": teams,
    "channels": channels,
    "channel": channel,
    "posts": posts,
    "dm": posts,
    "thread": thread,
    "search": search,
    "users": users,
    "user": user,
    "members": members,
}
