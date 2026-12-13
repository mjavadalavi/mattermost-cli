"""Signing in (access token and SSO), signing out, and configuration without company defaults."""

from __future__ import annotations

import stat

import pytest

TEAM_A = {"id": "a" * 26, "name": "alpha", "display_name": "Alpha"}
TEAM_B = {"id": "b" * 26, "name": "beta", "display_name": "Beta"}


@pytest.fixture()
def fresh(tmp_path, fake):
    """A user who has never signed in: no env file at all."""
    from conftest import Cli

    return Cli(tmp_path, fake.url)


def test_login_with_an_access_token_validates_then_saves_it(fresh, fake):
    r = fresh.run("login", "--url", fake.url, "--team", "acme", "--token-stdin", stdin="pat-123\n")
    assert r.code == 0
    assert "signed in" in r.out and "as me" in r.out
    assert "pat-123" not in r.out + r.err
    assert fake.calls("GET", "/api/v4/users/me")[0].headers["authorization"] == "Bearer pat-123"
    assert stat.S_IMODE(fresh.env_file.stat().st_mode) == 0o600
    saved = fresh.env_file.read_text()
    assert f"MATTERMOST_URL={fake.url}" in saved and "MATTERMOST_TOKEN=pat-123" in saved and "MATTERMOST_TEAM=acme" in saved
    assert fresh.run("me").code == 0


def test_a_rejected_token_is_not_saved(fresh, fake):
    fake.on("GET", "/api/v4/users/me", (401, {"message": "Invalid or expired session"}))
    r = fresh.run("login", "--url", fake.url, "--token-stdin", stdin="bad\n")
    assert r.code == 4
    assert not fresh.env_file.exists()


def test_sso_login_explains_the_browser_steps_and_saves_the_session_token(fresh, fake):
    r = fresh.run("login", "--sso", "--no-browser", "--url", fake.url, "--token-stdin", stdin="session-xyz\n")
    assert r.code == 0
    assert "MMAUTHTOKEN" in r.err and "SSO" in r.err
    assert "MATTERMOST_TOKEN=session-xyz" in fresh.env_file.read_text()


def test_login_keeps_other_settings_in_the_env_file(cli, fake):
    cli.write_env(extra="MATTERMOST_TOKEN_COMMAND=true\n")
    cli.run("login", "--token-stdin", "--no-browser", stdin="new-token\n")
    text = cli.env_file.read_text()
    assert "MATTERMOST_TOKEN=new-token" in text and "MATTERMOST_TOKEN=tok-secret" not in text
    assert "MATTERMOST_TOKEN_COMMAND=true" in text
    assert text.count("MATTERMOST_URL=") == 1


def test_login_needs_a_server_address_on_first_use(fresh):
    r = fresh.run("login", "--token-stdin", stdin="t\n")
    assert r.code == 2 and "--url" in r.err


def test_login_refuses_a_plain_http_server(fresh):
    r = fresh.run("login", "--url", "http://chat.example.com", "--token-stdin", stdin="t\n")
    assert r.code == 2


def test_an_empty_token_is_refused(fresh, fake):
    assert fresh.run("login", "--url", fake.url, "--token-stdin", stdin="\n").code == 2


def test_logout_removes_only_the_token(cli):
    r = cli.run("logout")
    assert r.code == 0
    text = cli.env_file.read_text()
    assert "MATTERMOST_TOKEN" not in text and "MATTERMOST_URL=" in text
    assert cli.run("logout").out.strip() == "no stored token."


def test_there_is_no_built_in_server_default(fresh):
    r = fresh.run("me")
    assert r.code == 2 and "mm login" in r.err


def test_a_token_command_supplies_the_token_when_none_is_stored(cli, fake, tmp_path):
    cli.write_env(token=None, extra="MATTERMOST_TOKEN_COMMAND=echo from-command\n")
    assert cli.run("me").code == 0
    assert fake.calls("GET", "/api/v4/users/me")[0].headers["authorization"] == "Bearer from-command"


def test_a_failing_token_command_stops_with_a_clear_error(cli):
    cli.write_env(token=None, extra="MATTERMOST_TOKEN_COMMAND=false\n")
    r = cli.run("me")
    assert r.code == 2 and "MATTERMOST_TOKEN_COMMAND" in r.err


def test_without_a_configured_team_a_single_team_is_used(cli, fake):
    cli.env_file.write_text(f"MATTERMOST_URL={fake.url}\nMATTERMOST_TOKEN=t\n")
    cli.env_file.chmod(0o600)
    fake.on("GET", "/api/v4/users/me/teams", [TEAM_A])
    fake.on("GET", f"/api/v4/users/me/teams/{'a' * 26}/channels", [])
    assert cli.run("channels").code == 0


def test_without_a_configured_team_several_teams_need_a_choice(cli, fake):
    cli.env_file.write_text(f"MATTERMOST_URL={fake.url}\nMATTERMOST_TOKEN=t\n")
    cli.env_file.chmod(0o600)
    fake.on("GET", "/api/v4/users/me/teams", [TEAM_A, TEAM_B])
    r = cli.run("channels")
    assert r.code == 2 and "--team" in r.err


@pytest.mark.parametrize(("zone", "expected"), [("UTC", "2023-11-14 22:13"), ("Asia/Tehran", "2023-11-15 01:43")])
def test_times_use_the_configured_timezone(cli, fake, zone, expected):
    fake.on("GET", "/api/v4/teams/name/acme/channels/name/town", {"id": "c" * 26, "name": "town", "display_name": "Town"})
    fake.on(
        "GET",
        f"/api/v4/channels/{'c' * 26}/posts",
        {"order": ["p"], "posts": {"p": {"id": "p", "user_id": "a" * 26, "create_at": 1_700_000_000_000, "message": "hi"}}},
    )
    fake.on("POST", "/api/v4/users/ids", [{"id": "a" * 26, "username": "alice"}])
    r = cli.run("posts", "town", env={"MM_TIMEZONE": zone})
    assert f"[{expected}] alice" in r.out


def test_the_timezone_can_be_set_in_the_env_file(cli, fake):
    cli.write_env(extra="MM_TIMEZONE=Asia/Tehran\n")
    fake.on("GET", "/api/v4/teams/name/acme/channels/name/town", {"id": "c" * 26, "name": "town", "display_name": "Town"})
    fake.on(
        "GET",
        f"/api/v4/channels/{'c' * 26}/posts",
        {"order": ["p"], "posts": {"p": {"id": "p", "user_id": "a" * 26, "create_at": 1_700_000_000_000, "message": "hi"}}},
    )
    fake.on("POST", "/api/v4/users/ids", [{"id": "a" * 26, "username": "alice"}])
    assert "[2023-11-15 01:43] alice" in cli.run("posts", "town").out
