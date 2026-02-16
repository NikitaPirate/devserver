# devserver

`devserver` is a small CLI for managing multiple local dev services per worktree.

It is designed for both humans and agents:
- one command surface for `start|stop|status|url|logs`
- deterministic service definitions via `.devserverrc`
- runtime state isolated per worktree in `.devserver/`

The CLI works in any shell environment, but this repository and skill are developed, tested, and tuned for Codex-driven workflows.

## Repository Layout

- `bin/devserver` - CLI script
- `examples/.devserverrc.example` - config template
- `skills/devserver-manager` - Codex skill for agent workflows

## Requirements

- macOS/Linux shell environment
- `bash` (compatible with macOS bash 3.2)
- `lsof`
- optional: `curl` (for `health_path` checks)

## Install CLI

```bash
install -m 755 ./bin/devserver ~/.local/bin/devserver
```

Ensure `~/.local/bin` is in `PATH`:

```bash
command -v devserver
```

## Quick Start (Web)

From any folder inside your repository:

```bash
devserver init web
```

`devserver init web`:
- creates `.devserverrc` in repository root if missing
- adds `[web]` section if missing
- ensures `.devserver/` and `.devserverrc` entries exist in `.gitignore`

## Configure Project Manually (`.devserverrc`)

Use this if you need custom/multi-service setup (`api`, `web`, etc.).

Create `.devserverrc` in project root (or a parent dir of where you run the command).

```ini
[api]
cmd=uv run uvicorn app.main:app --reload --host "$DEVSERVER_HOST" --port "$DEVSERVER_PORT"
cwd=backend
host=127.0.0.1
port=8000
health_path=/health
ready_timeout_sec=30

[web]
cmd=npm run dev -- --host "$DEVSERVER_HOST" --port "$DEVSERVER_PORT"
cwd=frontend
host=127.0.0.1
port=5173
health_path=/
ready_timeout_sec=30
```

Notes:
- `cmd` and `port` are required.
- `cwd`, `host`, `health_path`, `ready_timeout_sec` are optional.
- Use `DEVSERVER_HOST` and `DEVSERVER_PORT` in command for overrides.
- `port` is a preferred base port, not a hard lock: by default `start` scans from `port` to `port + 200` and picks the first free one.
- Set `DEVSERVER_PORT_SCAN_LIMIT` to change scan window size.
- CLI `--port` is strict: if that exact port is busy, `start` fails with code `8`.
- runtime port must be read from `devserver url` or `devserver status --json`, never from `.devserverrc`.
- background launch is non-interactive (`stdin` redirected to `/dev/null`) to avoid TTY-read errors.
- optional: set `DEVSERVER_LAUNCH_SHELL` to force a specific shell for running `cmd`.

## Usage

```bash
devserver init web
devserver list
devserver start api
devserver start --all
devserver status --all --json
devserver url web
devserver logs api --follow
devserver stop web
devserver stop --all
```

## Codex Sandbox Note

When `devserver` is used by an agent in a sandboxed Codex environment:
- `start`, `stop`, and `restart` usually require escalation/approval.
- `list`, `status`, `url`, and `logs` are read-only and should work without escalation.
- The agent should request escalation immediately before running `start|stop|restart` instead of attempting them unprivileged first.

## Runtime State

Per service state is stored in:

```text
.devserver/<service>/
```

Files:
- `pid`
- `url`
- `host`
- `port`
- `started_at`
- `cmd`
- `log`
- `exit_code`

Read-only commands (`list`, `status`, `url`, `logs`) do not rewrite or delete runtime state files.
Runtime cleanup happens only in mutating flows (`start`, `stop`, `restart`).

Recommended `.gitignore` entry:

```gitignore
.devserver/
.devserverrc
```

## Exit Codes

- `2` invalid CLI usage
- `3` `.devserverrc` not found
- `4` config parse error
- `5` unknown service
- `6` service not running
- `7` startup timeout / startup failure
- `8` port already occupied
- `9` lock timeout

## Install Skill

Install skill folder into your Codex skills directory:

```bash
mkdir -p "$CODEX_HOME/skills"
cp -R ./skills/devserver-manager "$CODEX_HOME/skills/devserver-manager"
```

Then reference it in prompts as `$devserver-manager`.
