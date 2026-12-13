"""The HTTP client: bearer token, no redirects, retried reads, never-retried sends."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from mmcli.config import Config
from mmcli.errors import HTTP, NETWORK, REFUSED, USAGE, MMError

API = "/api/v4"
_HINTS = {
    401: " (token invalid or expired; run `mm login`)",
    403: " (no permission for this resource)",
    404: " (not found; check team/channel name)",
}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def quote(value: Any) -> str:
    return urllib.parse.quote(str(value), safe="")


def is_id(ref: str) -> bool:
    return len(ref) == 26 and ref.isalnum()


class Client:
    """Talks to one Mattermost server. Methods that change state refuse unless the env switch is on."""

    def __init__(self, config: Config) -> None:
        self.base = config.url
        self.team = config.team
        self._token = config.token
        self.allow_mutations = os.environ.get("MATTERMOST_ALLOW_MUTATIONS", "").lower() in ("1", "true", "yes")
        self._users: Dict[str, str] = {}
        self._team_obj: Optional[Dict[str, Any]] = None
        self._me: Optional[Dict[str, Any]] = None

    # ---- transport
    def req(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        data: Any = None,
        mutation: bool = False,
        raw: bool = False,
        multipart: Optional[Tuple[bytes, str]] = None,
    ) -> Any:
        if mutation and not self.allow_mutations:
            raise MMError(
                f"{method} {path} changes Mattermost state; set MATTERMOST_ALLOW_MUTATIONS=true and pass --yes.", REFUSED
            )
        url = self.base + API + path
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        body: Optional[bytes] = None
        headers = {"Authorization": "Bearer " + self._token, "Accept": "application/json"}
        if data is not None:
            body = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
        if multipart is not None:
            body, headers["Content-Type"] = multipart
        for attempt in range(3):
            try:
                request = urllib.request.Request(url, data=body, headers=headers, method=method)
                with _OPENER.open(request, timeout=60) as response:
                    payload = response.read()
                    if raw:
                        return payload
                    return json.loads(payload.decode()) if payload else None
            except urllib.error.HTTPError as exc:
                text = exc.read().decode(errors="replace")
                if exc.code == 429 and not mutation and attempt < 2:
                    time.sleep(min(int(exc.headers.get("Retry-After", "2") or 2), 30))
                    continue
                try:
                    message = json.loads(text).get("message", text)
                except Exception:
                    message = text[:300]
                hint = _HINTS.get(exc.code, "")
                if 300 <= exc.code < 400:
                    message, hint = "redirect refused", " (the token is never sent to a redirect target)"
                raise MMError(f"HTTP {exc.code} on {method} {path}: {message}{hint}", HTTP) from None
            except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
                # A send is never retried: it may already have gone through.
                if not mutation and attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                note = " (a send may or may not have gone through; check before resending)" if mutation else ""
                raise MMError(f"network error reaching {self.base}: {getattr(exc, 'reason', exc)}{note}", NETWORK) from None
        raise MMError("request failed", NETWORK)  # pragma: no cover

    def upload(self, channel_id: str, path: str) -> str:
        """Upload one local file to a channel; returns its file id (unattached until a post uses it)."""
        with open(path, "rb") as handle:
            content = handle.read()
        name = os.path.basename(path)
        safe = name.replace('"', "_").replace("\r", "_").replace("\n", "_")
        boundary = "mmboundary" + hashlib.sha256(os.urandom(16)).hexdigest()[:24]
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        parts = [
            f'--{boundary}\r\nContent-Disposition: form-data; name="channel_id"\r\n\r\n{channel_id}\r\n'.encode(),
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{safe}"\r\n'
                f"Content-Type: {ctype}\r\n\r\n"
            ).encode(),
            content,
            f"\r\n--{boundary}--\r\n".encode(),
        ]
        reply = self.req(
            "POST", "/files", mutation=True, multipart=(b"".join(parts), f"multipart/form-data; boundary={boundary}")
        )
        infos = (reply or {}).get("file_infos") or []
        if len(infos) != 1:
            raise MMError(f"upload of {name} returned no file id", HTTP)
        return str(infos[0]["id"])

    # ---- lookups
    def team_object(self) -> Dict[str, Any]:
        if self._team_obj is None:
            name = self.team
            if not name:
                teams = self.req("GET", "/users/me/teams") or []
                if len(teams) != 1:
                    raise MMError("several teams found; set MATTERMOST_TEAM or pass --team", USAGE)
                self._team_obj = teams[0]
            else:
                self._team_obj = self.req("GET", f"/teams/name/{quote(name)}")
        assert self._team_obj is not None
        return self._team_obj

    def me(self) -> Dict[str, Any]:
        if self._me is None:
            self._me = self.req("GET", "/users/me")
        return self._me

    def channel(self, ref: str) -> Dict[str, Any]:
        if is_id(ref):
            try:
                return self.req("GET", f"/channels/{quote(ref)}")
            except MMError:
                pass
        team = self.team or self.team_object()["name"]
        return self.req("GET", f"/teams/name/{quote(team)}/channels/name/{quote(ref)}")

    def user(self, ref: str) -> Dict[str, Any]:
        if is_id(ref):
            try:
                return self.req("GET", f"/users/{quote(ref)}")
            except MMError:
                pass
        return self.req("GET", f"/users/username/{quote(ref.lstrip('@'))}")

    def usernames(self, ids: List[str]) -> Dict[str, str]:
        missing = [i for i in set(ids) if i and i not in self._users]
        for start in range(0, len(missing), 100):
            for user in self.req("POST", "/users/ids", data=missing[start : start + 100]) or []:
                self._users[user["id"]] = user.get("username", user["id"])
        return {i: self._users.get(i, i) for i in ids}

    def pretty_name(self, channel: Dict[str, Any]) -> str:
        """For direct channels return ``dm:<other username>``; otherwise the URL name."""
        if channel.get("type") == "D" and "__" in channel.get("name", ""):
            mine = self.me()["id"]
            other = [part for part in channel["name"].split("__") if part != mine] or [mine]
            return "dm:" + self.usernames(other)[other[0]]
        return str(channel.get("name", ""))
