# mm

A small, safe command-line client for [Mattermost](https://mattermost.com). One command, no dependencies
(Python standard library only), and every action that changes something is gated.

- Read channels, threads, direct messages, users and search results.
- Send messages, replies, reactions and file attachments, with `--dry-run` to preview.
- Sign in with an **access token** (a "key") or through your company **SSO**.
- Built for people and for scripts or AI agents: machine-readable `--json`, clear exit codes, an audit log.

## Install

Requires Python 3.10 or newer.

```sh
uv tool install git+https://github.com/mjavadalavi/mattermost-cli      # or: pipx install git+https://github.com/mjavadalavi/mattermost-cli
mm --version
```

## Sign in

Pick the method your Mattermost server allows.

### Access token (key)

1. In Mattermost open **Profile → Security → Personal Access Tokens → Create Token**.
   If that page is missing, your administrator has not enabled personal access tokens: use SSO below.
2. Run:

```sh
mm login --url https://chat.example.com --team my-team
# paste the token when asked (it is hidden)
```

For automation, pass the token on stdin: `echo "$TOKEN" | mm login --url https://chat.example.com --token-stdin`.

### SSO

```sh
mm login --sso --url https://chat.example.com
```

`mm` opens your server's login page. Sign in through your company SSO, then copy the value of the
`MMAUTHTOKEN` cookie (browser developer tools → Application/Storage → Cookies) and paste it when asked.
The session token works like a password and expires with your SSO session; run the command again to refresh it.

To skip the manual copy, set `MATTERMOST_TOKEN_COMMAND` to any command that prints a fresh token. An example
that reads the cookie from a signed-in browser through a local automation bridge is in
[`contrib/webbridge-refresh-token`](contrib/webbridge-refresh-token).

`mm login` checks the credential against the server and saves it only if the server accepts it.
`mm logout` removes the saved token.

## Use

```sh
mm me                                  # who am I
mm teams
mm channels                            # my channels, most recent first
mm posts town-square --limit 20        # newest last; --since 7d, --ids
mm thread <post-id>
mm search "release notes"
mm users --search alice
mm dm alice --limit 5                  # read a direct-message conversation
mm download <file-id> ./guide.pdf

# anything that changes Mattermost needs BOTH the environment switch and --yes
export MATTERMOST_ALLOW_MUTATIONS=true
mm send-dm alice --message "hello" --dry-run          # preview, sends nothing
mm send-dm alice --message "hello" --yes
mm send-dm alice --message "the guide" --file guide.pdf --yes
mm post town-square --message "re" --reply-to <post-id> --yes
mm react <post-id> :+1: --yes

mm api GET /system/ping                # raw REST call; anything but GET also needs --yes
mm --json posts town-square | jq .
```

## Configuration

Settings come from `~/.config/mattermost/env` (it must be mode `600`) and are overridden by environment variables.
`MM_TIMEZONE` and `MM_MAX_SENDS_PER_HOUR` may also be set in that file.

| Variable | Meaning |
| --- | --- |
| `MATTERMOST_URL` | Server address, `https://host` only (plain `http` only for localhost). Required. |
| `MATTERMOST_TOKEN` | Access token or session token. |
| `MATTERMOST_TOKEN_COMMAND` | Command that prints a token, used when `MATTERMOST_TOKEN` is empty. |
| `MATTERMOST_TEAM` | Default team. If unset and you belong to exactly one team, that team is used. `--team` overrides. |
| `MATTERMOST_ALLOW_MUTATIONS` | Must be `true` for any send, reaction or non-GET `mm api` call. |
| `MM_MAX_SENDS_PER_HOUR` | Send rate limit, default `10`. |
| `MM_TIMEZONE` | IANA zone for printed times, for example `Europe/Berlin`. Default: your machine's zone. |
| `MATTERMOST_ENV_FILE` | Use another env file. |

## Safety

- A send needs `MATTERMOST_ALLOW_MUTATIONS=true` **and** `--yes`. Without them nothing is sent.
- `--dry-run` prints exactly what would be sent (target, text, attachments) and does nothing else.
- Messages containing `@channel`, `@all` or `@here` are refused.
- Attachments: up to 5 files, 50 MB each, regular files only (no links, no empty files); they are uploaded only after every check passes.
- Optional `~/.config/mattermost/rules.json` restricts where `mm` may send:
  `{"allowed_recipients": ["alice"], "allowed_channels": ["ops"]}`.
- Every send is appended to `~/.local/state/mm/sent.jsonl` (mode `600`).
- HTTP redirects are refused, so the token is never forwarded to another host. See [SECURITY.md](SECURITY.md).

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 2 | Bad usage or configuration |
| 3 | A safety rule refused the action |
| 4 | The server answered with an error |
| 5 | Network failure |

## Development

```sh
uv run --group dev pytest        # tests run the CLI in a subprocess against a fake local server
uv run --group dev ruff check .
```

The layout and where to add a command are described in [docs/architecture.md](docs/architecture.md).
Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## License

[GPL-3.0](LICENSE).
