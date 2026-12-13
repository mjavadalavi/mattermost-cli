"""Every send is gated: explicit flag + env switch, dry-run, mass-mention refusal, rate limit, rules, audit."""

from __future__ import annotations

import json

ALICE = {"id": "a" * 26, "username": "alice"}
DM = {"id": "d" * 26, "name": "x__y", "type": "D"}
TEAM = {"id": "t" * 26, "name": "acme"}
CHAN = {"id": "c" * 26, "name": "dev", "type": "O"}


def _ready(fake):
    fake.on("GET", "/api/v4/users/username/alice", ALICE)
    fake.on("POST", "/api/v4/channels/direct", DM)
    fake.on("POST", "/api/v4/posts", {"id": "newpost", "create_at": 1_700_000_000_000})
    fake.on("GET", "/api/v4/teams/name/acme/channels/name/dev", CHAN)


def posts(fake):
    return fake.calls("POST", "/api/v4/posts")


def test_dry_run_prints_the_exact_message_and_sends_nothing(cli, fake):
    _ready(fake)
    r = cli.run("send-dm", "alice", "--message", "hello", "--dry-run")
    assert r.code == 0
    assert "DRY RUN (nothing sent)" in r.out and "to: dm:alice" in r.out and "hello" in r.out
    assert posts(fake) == []


def test_sending_without_yes_is_refused(cli, fake):
    _ready(fake)
    r = cli.run("send-dm", "alice", "--message", "hello", mutate=True)
    assert r.code == 3
    assert posts(fake) == []


def test_sending_without_the_environment_switch_is_refused(cli, fake):
    _ready(fake)
    r = cli.run("send-dm", "alice", "--message", "hello", "--yes")
    assert r.code == 3
    assert posts(fake) == []


def test_an_approved_dm_is_sent_and_audited(cli, fake):
    _ready(fake)
    r = cli.run("send-dm", "alice", "--message", "hello there", "--yes", mutate=True)
    assert r.code == 0
    assert r.out.startswith("sent newpost to dm:alice")
    body = posts(fake)[0].json()
    assert body["channel_id"] == "d" * 26 and body["message"] == "hello there"
    rec = json.loads(cli.audit_file.read_text().splitlines()[-1])
    assert rec["kind"] == "send-dm" and rec["target"] == "dm:alice" and rec["post_id"] == "newpost"
    assert rec["message"] == "hello there"
    assert oct(cli.audit_file.stat().st_mode & 0o777) == "0o600"


def test_a_channel_post_can_reply_to_a_thread(cli, fake):
    _ready(fake)
    r = cli.run("post", "dev", "--message", "re", "--reply-to", "root1", "--yes", mutate=True)
    assert r.code == 0
    assert posts(fake)[0].json()["root_id"] == "root1"


def test_mass_mentions_are_refused(cli, fake):
    _ready(fake)
    for text in ("hi @channel", "@all hands", "ping @here now"):
        r = cli.run("send-dm", "alice", "--message", text, "--yes", mutate=True)
        assert r.code == 3, text
    assert posts(fake) == []


def test_an_empty_message_is_refused(cli, fake):
    _ready(fake)
    assert cli.run("send-dm", "alice", "--message", "   ", "--yes", mutate=True).code == 2


def test_the_send_rate_limit_is_enforced(cli, fake):
    _ready(fake)
    env = {"MM_MAX_SENDS_PER_HOUR": "2"}
    for _ in range(2):
        assert cli.run("send-dm", "alice", "--message", "m", "--yes", mutate=True, env=env).code == 0
    r = cli.run("send-dm", "alice", "--message", "m", "--yes", mutate=True, env=env)
    assert r.code == 3 and "rate limit" in r.err
    assert len(posts(fake)) == 2


def test_the_recipient_allowlist_blocks_other_people(cli, fake):
    _ready(fake)
    rules = cli.home / ".config" / "mattermost" / "rules.json"
    rules.write_text(json.dumps({"allowed_recipients": ["bob"]}))
    r = cli.run("send-dm", "alice", "--message", "hi", "--yes", mutate=True)
    assert r.code == 3 and "allowed_recipients" in r.err
    assert posts(fake) == []


def test_the_channel_allowlist_blocks_other_channels(cli, fake):
    _ready(fake)
    (cli.home / ".config" / "mattermost" / "rules.json").write_text(json.dumps({"allowed_channels": ["ops"]}))
    r = cli.run("post", "dev", "--message", "hi", "--yes", mutate=True)
    assert r.code == 3 and "allowed_channels" in r.err


def test_a_reaction_needs_yes_and_the_switch(cli, fake):
    fake.on("POST", "/api/v4/reactions", {})
    assert cli.run("react", "p1", ":+1:", mutate=True).code == 3
    assert cli.run("react", "p1", ":+1:", "--yes").code == 3
    r = cli.run("react", "p1", ":+1:", "--yes", mutate=True)
    assert r.code == 0
    assert fake.calls("POST", "/api/v4/reactions")[0].json()["emoji_name"] == "+1"
