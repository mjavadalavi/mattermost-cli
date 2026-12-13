# Architecture

`mm` is a small layered package with one module per concern. It uses only the Python standard library.

```
src/mmcli/
  cli.py          argument parsing and dispatch (argparse only)
  config.py       env file + environment variables, URL rules, token command
  client.py       HTTP: bearer token, redirect guard, retried reads, never-retried sends, uploads, lookups
  safety.py       message/attachment checks, allow-lists, rate limit, audit log
  render.py       time formatting, --since parsing, post rendering
  errors.py       one error type and the exit codes
  paths.py        where files live (resolved per call, so tests can move HOME)
  commands/       one module per command group (each: add_parsers + HANDLERS)
    read.py       me, ping, teams, channels, channel, posts, dm, thread, search, users, user, members
    send.py       post, send-dm, react   (everything here goes through safety.py)
    files.py      download
    api.py        raw REST escape hatch
  auth/           login flows and credential storage
    login.py      `mm login` (access token or SSO) and `mm logout`
    store.py      atomic, mode-600 writes of the env file
tests/            run the real CLI in a subprocess against a loopback fake server
contrib/          optional helpers that are not needed to use mm
```

## Rules

- Dependencies point one way: `commands` and `auth` use `client`, `config`, `safety`, `render`; those never import `commands`.
- A command that changes Mattermost must call `safety` checks first and `Client.req(..., mutation=True)`.
  `Client` refuses a mutation unless `MATTERMOST_ALLOW_MUTATIONS` is set, so a missed check still cannot send.
- Failures are raised as `MMError(message, code)` and printed once, in `cli.main`.
- No company or server defaults in code: the server comes from configuration.

## Adding a command

1. Put it in the module that matches its concern (or add a new module under `commands/`).
2. Register its parser in that module's `add_parsers` and its function in `HANDLERS`.
3. If it is a new module, add it to `MODULES` in `cli.py`.
4. Add a test that runs it through the CLI against the fake server (see `tests/conftest.py`).

## Why this structure

At this size a layered package is enough: it keeps HTTP, safety rules and output apart without the ceremony of
ports and adapters. If `mm` grows several unrelated features, group `commands/` by feature (folders with their own
parsers, handlers and helpers) instead of adding more layers.
