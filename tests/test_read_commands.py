"""Read-only commands: what they request and how they print it."""

from __future__ import annotations

import json

TEAM = {"id": "t" * 26, "name": "acme", "display_name": "Acme"}
CHAN = {"id": "c" * 26, "name": "town-square", "display_name": "Town Square", "type": "O", "last_post_at": 1_700_000_000_000}


def _posts_reply():
    posts = {
        "p1": {"id": "p1", "user_id": "a" * 26, "create_at": 1_700_000_000_000, "message": "first"},
        "p2": {
            "id": "p2",
            "user_id": "b" * 26,
            "create_at": 1_700_000_100_000,
            "message": "second",
            "root_id": "p1" + "x" * 24,
            "metadata": {"files": [{"id": "f1", "name": "doc.pdf"}]},
        },
        "p3": {"id": "p3", "user_id": "a" * 26, "create_at": 1_700_000_200_000, "message": "gone", "delete_at": 5},
    }
    return {"order": ["p3", "p2", "p1"], "posts": posts}


def _prepare(fake):
    fake.on("GET", "/api/v4/teams/name/acme", TEAM)
    fake.on("GET", "/api/v4/teams/name/acme/channels/name/town-square", CHAN)
    fake.on("GET", f"/api/v4/channels/{'c' * 26}/posts", _posts_reply())
    fake.on("POST", "/api/v4/users/ids", [{"id": "a" * 26, "username": "alice"}, {"id": "b" * 26, "username": "bob"}])


def test_posts_prints_oldest_first_skips_deleted_and_lists_attachments(cli, fake):
    _prepare(fake)
    r = cli.run("posts", "town-square")
    assert r.code == 0
    assert r.out.startswith("# Town Square (2 posts)")
    assert r.out.index("first") < r.out.index("second")
    assert "gone" not in r.out
    assert "alice" in r.out and "bob" in r.out
    assert "(reply to p1" in r.out
    assert "📎 doc.pdf (f1)" in r.out


def test_posts_ids_flag_shows_post_ids(cli, fake):
    _prepare(fake)
    assert "#p1" in cli.run("posts", "town-square", "--ids").out


def test_posts_limit_and_since_are_sent_to_the_server(cli, fake):
    _prepare(fake)
    cli.run("posts", "town-square", "--limit", "5")
    assert "per_page=5" in fake.calls("GET", f"/api/v4/channels/{'c' * 26}/posts")[-1].query
    cli.run("posts", "town-square", "--since", "1700000000")
    assert "since=1700000000000" in fake.calls("GET", f"/api/v4/channels/{'c' * 26}/posts")[-1].query


def test_a_bad_since_value_is_rejected(cli, fake):
    _prepare(fake)
    r = cli.run("posts", "town-square", "--since", "nonsense")
    assert r.code == 2


def test_channels_lists_my_channels_newest_activity_first(cli, fake):
    fake.on("GET", "/api/v4/teams/name/acme", TEAM)
    older = {**CHAN, "id": "d" * 26, "name": "older", "display_name": "Older", "last_post_at": 1_600_000_000_000}
    fake.on("GET", f"/api/v4/users/me/teams/{'t' * 26}/channels", [older, CHAN])
    r = cli.run("channels")
    lines = r.out.strip().splitlines()
    assert lines[0].split("\t")[2] == "town-square"
    assert lines[1].split("\t")[2] == "older"


def test_channel_json_has_the_member_count(cli, fake):
    _prepare(fake)
    fake.on("GET", f"/api/v4/channels/{'c' * 26}/stats", {"member_count": 7})
    r = cli.run("--json", "channel", "town-square")
    assert json.loads(r.out)["member_count"] == 7


def test_users_search_prints_username_name_and_id(cli, fake):
    fake.on("POST", "/api/v4/users/search", [{"id": "a" * 26, "username": "alice", "first_name": "Al", "last_name": "Ice"}])
    r = cli.run("users", "--search", "ali")
    assert r.out.strip() == f"alice\tAl Ice\t{'a' * 26}"
    assert fake.calls("POST", "/api/v4/users/search")[0].json() == {"term": "ali", "limit": 20}


def test_dm_reads_the_direct_channel_and_never_posts(cli, fake):
    fake.on("GET", "/api/v4/users/username/alice", {"id": "a" * 26, "username": "alice"})
    fake.on("POST", "/api/v4/channels/direct", {"id": "d" * 26, "name": f"{'a' * 26}__{'u' * 26}", "type": "D"})
    fake.on("GET", f"/api/v4/channels/{'d' * 26}/posts", {"order": [], "posts": {}})
    fake.on("POST", "/api/v4/users/ids", [{"id": "a" * 26, "username": "alice"}])
    r = cli.run("dm", "alice")
    assert r.code == 0
    assert fake.calls("POST", "/api/v4/posts") == []


def test_thread_and_search_render_posts(cli, fake):
    fake.on("GET", "/api/v4/posts/p1/thread", _posts_reply())
    fake.on("POST", "/api/v4/users/ids", [{"id": "a" * 26, "username": "alice"}, {"id": "b" * 26, "username": "bob"}])
    assert "first" in cli.run("thread", "p1").out
    fake.on("GET", "/api/v4/teams/name/acme", TEAM)
    fake.on(
        "POST",
        f"/api/v4/teams/{'t' * 26}/posts/search",
        {"order": ["p1"], "posts": {"p1": {**_posts_reply()["posts"]["p1"], "channel_id": "c" * 26}}},
    )
    fake.on("GET", f"/api/v4/channels/{'c' * 26}", CHAN)
    out = cli.run("search", "first").out
    assert "[#town-square] first" in out
