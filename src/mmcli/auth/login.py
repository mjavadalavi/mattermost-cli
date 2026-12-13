"""`mm login`: store an access token, or sign in through the browser (SSO) and store the session token.

Both end the same way: the credential is a bearer token the server accepts. It is read without echo
(or from stdin with --token-stdin), checked against the server, and only then saved.
"""

from __future__ import annotations

import argparse
import getpass
import sys
import webbrowser
from typing import Optional

from mmcli import config
from mmcli.auth import store
from mmcli.client import Client
from mmcli.config import Config
from mmcli.errors import USAGE, MMError

ACCESS_TOKEN_HELP = """\
Create an access token in Mattermost: Profile > Security > Personal Access Tokens > Create Token.
(If you do not see that page, your administrator has not enabled personal access tokens: use --sso.)
"""

SSO_HELP = """\
SSO sign-in:
  1. Sign in to {url} in your browser through your company SSO (the page is opening now).
  2. Open the browser developer tools > Application (Chrome) or Storage (Firefox) > Cookies > {url}.
  3. Copy the value of the cookie named MMAUTHTOKEN.
The session token works like a password and expires when your SSO session does; run this again to refresh it.
"""


def _read_token(from_stdin: bool, prompt: str) -> str:
    token = sys.stdin.readline().strip() if from_stdin else getpass.getpass(prompt).strip()
    if not token:
        raise MMError("no token entered", USAGE)
    return token


def run(args: argparse.Namespace) -> None:
    url: Optional[str] = args.url
    if not url:
        try:
            url = config.load(need_token=False).url
        except MMError:
            url = None
    if not url:
        raise MMError("give the server with --url, for example --url https://chat.example.com", USAGE)
    url = config.check_url(url)
    if args.sso:
        print(SSO_HELP.format(url=url), file=sys.stderr)
        if not args.no_browser:
            webbrowser.open(url + "/login")
        token = _read_token(args.token_stdin, "Paste the MMAUTHTOKEN value (hidden): ")
    else:
        print(ACCESS_TOKEN_HELP, file=sys.stderr)
        token = _read_token(args.token_stdin, "Paste the access token (hidden): ")
    team = args.login_team or args.team or None
    who = Client(Config(url=url, token=token, team=team)).req("GET", "/users/me")
    store.save_login(url, token, team)
    print(f"signed in to {url} as {who.get('username')}; credential saved (mode 600), not printed.")


def logout(_args: argparse.Namespace) -> None:
    print("token removed." if store.clear_token() else "no stored token.")
