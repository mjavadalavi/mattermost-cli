# Changelog

## 0.1.0

First public layout of the tool.

- Restructured the single-file script into a layered `src/mmcli` package with tests.
- `mm login` with an access token, `mm login --sso` for a browser session, and `mm logout`.
- `--file` attachments for `post` and `send-dm` (up to 5 files, 50 MB each).
- No built-in server or team: the server comes from `mm login` or `MATTERMOST_URL`; a single team is picked automatically.
- `MM_TIMEZONE` for printed times (default: the machine's zone).
- `MATTERMOST_TOKEN_COMMAND` to fetch a token from any command.
- Unchanged: every command and flag, the `--yes` + `MATTERMOST_ALLOW_MUTATIONS` gate, `--dry-run`, mass-mention
  refusal, allow-lists, rate limit, audit log and redirect refusal.
