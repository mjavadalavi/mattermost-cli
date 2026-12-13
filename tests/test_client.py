"""HTTP client guarantees: redirects are refused, errors are explained, reads retry, sends do not."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


def test_a_redirect_is_refused_and_the_token_is_not_forwarded(cli, fake):
    other_hits: list[dict] = []

    class Other(BaseHTTPRequestHandler):
        def do_GET(self):
            other_hits.append(dict(self.headers))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass

    other = HTTPServer(("127.0.0.1", 0), Other)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    fake.on("GET", "/api/v4/users/me", (302, {}, {"Location": f"http://127.0.0.1:{other.server_port}/steal"}))
    r = cli.run("me")
    other.shutdown()
    assert r.code == 4
    assert "redirect" in r.err.lower()
    assert other_hits == []


def test_an_http_error_is_reported_with_the_server_message(cli, fake):
    fake.on("GET", "/api/v4/users/me", (401, {"message": "Invalid or expired session"}))
    r = cli.run("me")
    assert r.code == 4
    assert "HTTP 401" in r.err
    assert "Invalid or expired session" in r.err


def test_a_rate_limited_read_is_retried(cli, fake):
    state = {"n": 0}

    def reply(_rec):
        state["n"] += 1
        if state["n"] == 1:
            return (429, {"message": "slow down"}, {"Retry-After": "1"})
        return {"id": "u" * 26, "username": "me", "roles": "r"}

    fake.on("GET", "/api/v4/users/me", reply)
    r = cli.run("me")
    assert r.code == 0
    assert state["n"] == 2


def test_ping_shows_the_server_status(cli, fake):
    fake.on("GET", "/api/v4/system/ping", {"status": "OK"})
    r = cli.run("ping")
    assert r.out.strip().endswith(": OK")
