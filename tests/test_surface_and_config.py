"""The command surface and configuration rules that agents and scripts depend on."""

from __future__ import annotations

import pytest

COMMANDS = [
    "me",
    "ping",
    "teams",
    "channels",
    "channel",
    "posts",
    "thread",
    "search",
    "users",
    "user",
    "members",
    "dm",
    "download",
    "post",
    "send-dm",
    "react",
    "api",
]


def test_help_lists_every_command(cli):
    r = cli.run("--help")
    assert r.code == 0
    for name in COMMANDS:
        assert name in r.out


def test_me_prints_a_one_line_summary(cli, fake):
    r = cli.run("me")
    assert r.code == 0
    assert r.out.strip() == f"me ({'u' * 26}) roles=system_user"


def test_json_flag_prints_machine_readable_output(cli, fake):
    import json

    r = cli.run("--json", "me")
    assert json.loads(r.out)["username"] == "me"


def test_the_bearer_token_is_sent_and_never_printed(cli, fake):
    r = cli.run("me")
    assert fake.calls("GET", "/api/v4/users/me")[0].headers["authorization"] == "Bearer tok-secret"
    assert "tok-secret" not in r.out + r.err


def test_missing_token_stops_with_exit_2(cli):
    cli.write_env(token=None)
    r = cli.run("me")
    assert r.code == 2
    assert "token" in r.err.lower()


def test_an_env_file_readable_by_others_is_refused(cli):
    cli.write_env(mode=0o644)
    r = cli.run("me")
    assert r.code == 2
    assert "600" in r.err


def test_environment_variables_override_the_env_file(cli, fake):
    r = cli.run("me", env={"MATTERMOST_TOKEN": "from-env"})
    assert r.code == 0
    assert fake.calls("GET", "/api/v4/users/me")[0].headers["authorization"] == "Bearer from-env"


@pytest.mark.parametrize(
    "bad", ["http://example.com", "ftp://example.com", "https://user:pw@example.com", "https://example.com/sub"]
)
def test_the_server_url_must_be_a_bare_https_origin(cli, bad):
    cli.write_env(url=bad)
    r = cli.run("me")
    assert r.code == 2


def test_team_flag_overrides_the_configured_team(cli, fake):
    fake.on("GET", "/api/v4/teams/name/other", {"id": "t" * 26, "name": "other"})
    fake.on("GET", "/api/v4/users/me/teams/" + "t" * 26 + "/channels", [])
    r = cli.run("--team", "other", "channels")
    assert r.code == 0
    assert fake.calls("GET", "/api/v4/teams/name/other")
