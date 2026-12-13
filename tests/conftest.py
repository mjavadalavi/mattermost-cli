"""Shared test harness: a loopback fake Mattermost server and a runner for the `mm` command.

The runner executes the CLI in a subprocess with a throw-away HOME, so tests never touch the
real config, audit log or token. Set MM_ENTRY to run the same tests against another entry point
(for example the legacy single-file script) and prove behaviour did not change.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

import pytest

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Recorded:
    method: str
    path: str
    query: str
    headers: dict[str, str]
    body: bytes

    def json(self) -> Any:
        return json.loads(self.body.decode())


@dataclass
class Fake:
    """A programmable fake server: register routes, then inspect what the CLI sent."""

    routes: dict[tuple[str, str], Any] = field(default_factory=dict)
    seen: list[Recorded] = field(default_factory=list)
    port: int = 0

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def on(self, method: str, path: str, reply: Any) -> None:
        """reply is a JSON-able body, a (status, body[, headers]) tuple, or a callable(Recorded)."""
        self.routes[(method, path)] = reply

    def calls(self, method: str, path: str) -> list[Recorded]:
        return [r for r in self.seen if r.method == method and r.path == path]


def _handler(fake: Fake) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def _serve(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            path, _, query = self.path.partition("?")
            rec = Recorded(self.command, path, query, {k.lower(): v for k, v in self.headers.items()}, body)
            fake.seen.append(rec)
            reply = fake.routes.get((self.command, path))
            if reply is None:
                status, payload, extra = 404, {"message": f"no route {self.command} {path}"}, {}
            else:
                if callable(reply):
                    reply = reply(rec)
                if isinstance(reply, tuple):
                    status, payload, *rest = reply
                    extra = rest[0] if rest else {}
                else:
                    status, payload, extra = 200, reply, {}
            raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            for k, v in extra.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        do_GET = do_POST = do_PUT = do_DELETE = _serve

        def log_message(self, *args: Any) -> None:
            pass

    return Handler


@pytest.fixture()
def fake() -> Any:
    f = Fake()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(f))
    f.port = server.server_port
    threading.Thread(target=server.serve_forever, daemon=True).start()
    f.on(
        "GET",
        "/api/v4/users/me",
        {"id": "u" * 26, "username": "me", "first_name": "M", "last_name": "E", "roles": "system_user", "locale": "en"},
    )
    yield f
    server.shutdown()


@dataclass
class Result:
    code: int
    out: str
    err: str


@dataclass
class Cli:
    home: Path
    url: str

    @property
    def env_file(self) -> Path:
        return self.home / ".config" / "mattermost" / "env"

    @property
    def audit_file(self) -> Path:
        return self.home / ".local" / "state" / "mm" / "sent.jsonl"

    def write_env(self, token: str | None = "tok-secret", url: str | None = None, mode: int = 0o600, extra: str = "") -> None:
        self.env_file.parent.mkdir(parents=True, exist_ok=True)
        lines = [f"MATTERMOST_URL={url or self.url}", "MATTERMOST_TEAM=acme"]
        if token:
            lines.append(f"MATTERMOST_TOKEN={token}")
        self.env_file.write_text("\n".join(lines) + "\n" + extra)
        self.env_file.chmod(mode)

    def run(self, *args: str, env: dict[str, str] | None = None, mutate: bool = False, stdin: str | None = None) -> Result:
        entry = shlex.split(os.environ["MM_ENTRY"]) if os.environ.get("MM_ENTRY") else [sys.executable, "-m", "mmcli"]
        full_env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(self.home),
            "PYTHONPATH": str(ROOT / "src"),
            "TZ": "UTC",
        }
        if mutate:
            full_env["MATTERMOST_ALLOW_MUTATIONS"] = "true"
        full_env.update(env or {})
        p = subprocess.run(
            [*entry, *args], env=full_env, capture_output=True, text=True, timeout=60, cwd=str(self.home), input=stdin
        )
        return Result(p.returncode, p.stdout, p.stderr)


@pytest.fixture()
def cli(tmp_path: Path, fake: Fake) -> Cli:
    c = Cli(tmp_path, fake.url)
    c.write_env()
    return c


Responder = Callable[[Recorded], Any]
