# Security

## Credentials

- The token lives in `~/.config/mattermost/env`. `mm` refuses to read the file unless its mode is `600`, and writes it
  atomically with mode `600`. Prefer a personal access token over a session token: you can revoke it independently.
- A session token (from SSO) works like your password until the session expires. Treat it the same way.
- `mm` never prints the token. Do not paste it into chats, issues or logs.
- The token is sent only to the configured `MATTERMOST_URL`. Redirects are refused, so it cannot be forwarded elsewhere.

## Sending

- Anything that changes Mattermost needs `MATTERMOST_ALLOW_MUTATIONS=true` and `--yes`.
- Use `rules.json` to limit recipients and channels, and the rate limit to cap damage from a runaway script.
- The audit log `~/.local/state/mm/sent.jsonl` records every send **including the message text**. It is mode `600`;
  delete it if the messages are sensitive.

## Reporting a vulnerability

Please report it privately through GitHub: open the repository's **Security** tab and choose **Report a vulnerability**.
Do not open a public issue. Include the version (`mm --version`) and steps to reproduce.
