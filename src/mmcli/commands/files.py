"""Download a file attachment."""

from __future__ import annotations

import argparse
from typing import Any, Callable, Dict

from mmcli.client import Client, quote


def add_parsers(sub: Any) -> None:
    p = sub.add_parser("download", help="download a file attachment by id")
    p.add_argument("file_id")
    p.add_argument("out")


def download(c: Client, a: argparse.Namespace) -> None:
    data = c.req("GET", f"/files/{quote(a.file_id)}", raw=True)
    with open(a.out, "wb") as handle:
        handle.write(data)
    print(f"wrote {a.out} ({len(data)} bytes)")


HANDLERS: Dict[str, Callable[[Client, argparse.Namespace], None]] = {"download": download}
