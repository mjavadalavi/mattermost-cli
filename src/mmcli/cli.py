"""Command-line entry point: parse arguments, load configuration, dispatch to one command module."""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from mmcli import __version__
from mmcli import config as config_module
from mmcli.auth import login
from mmcli.client import Client
from mmcli.commands import api, files, read, send
from mmcli.errors import MMError

DESCRIPTION = """\
mm: a small, safe Mattermost command-line client (REST API v4, standard library only).

Sign in with `mm login` (access token) or `mm login --sso` (browser session). Anything that changes
Mattermost needs MATTERMOST_ALLOW_MUTATIONS=true and --yes; `--dry-run` previews a send.
"""

MODULES = (read, send, files, api)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mm", description=DESCRIPTION, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--team", help="team name (overrides MATTERMOST_TEAM)")
    parser.add_argument("--version", action="version", version=f"mm {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("login", help="sign in: access token, or --sso for a browser session")
    p.add_argument("--url", help="server address, for example https://chat.example.com")
    p.add_argument("--team", dest="login_team", help="default team to remember")
    p.add_argument("--sso", action="store_true", help="sign in through the browser (SSO) and store the session token")
    p.add_argument("--no-browser", action="store_true", help="do not open the browser")
    p.add_argument("--token-stdin", action="store_true", help="read the token from stdin instead of prompting")
    sub.add_parser("logout", help="remove the stored token")
    for module in MODULES:
        module.add_parsers(sub)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "login":
            login.run(args)
        elif args.cmd == "logout":
            login.logout(args)
        else:
            client = Client(config_module.load(team_override=args.team))
            handler = next(m.HANDLERS[args.cmd] for m in MODULES if args.cmd in m.HANDLERS)
            handler(client, args)
    except MMError as exc:
        print(f"mm: {exc.message}", file=sys.stderr)
        return exc.code
    except KeyboardInterrupt:
        return 130
    return 0
