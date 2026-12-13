"""The escape hatch: call any REST endpoint. Anything other than GET is a mutation."""

from __future__ import annotations

import argparse
import json
from typing import Any, Callable, Dict

from mmcli.client import Client
from mmcli.errors import REFUSED, USAGE, MMError


def add_parsers(sub: Any) -> None:
    p = sub.add_parser("api", help="escape hatch: METHOD PATH (relative to /api/v4); non-GET is a mutation")
    p.add_argument("method")
    p.add_argument("path")
    p.add_argument("--data", help="JSON body")
    p.add_argument("--yes", action="store_true")


def call(c: Client, a: argparse.Namespace) -> None:
    method = a.method.upper()
    mutation = method != "GET"
    if mutation and not a.yes:
        raise MMError("non-GET api call needs --yes (and MATTERMOST_ALLOW_MUTATIONS=true).", REFUSED)
    path = a.path if a.path.startswith("/") else "/" + a.path
    if ".." in path:
        raise MMError("bad path", USAGE)
    reply = c.req(method, path, data=json.loads(a.data) if a.data else None, mutation=mutation)
    print(json.dumps(reply, ensure_ascii=False, indent=1))


HANDLERS: Dict[str, Callable[[Client, argparse.Namespace], None]] = {"api": call}
