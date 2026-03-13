# devserver

`devserver` is a Python CLI for launching and controlling local dev servers on one machine with a global runtime home and local-first workspace behavior.

The product goals for this MVP are:

- convenient for both humans and agents
- global runtime state in `~/.devserver`
- local workspace config through `devserver.toml`
- stable machine-readable output with `--json`
- bundled `devserver-manager` skill installation as a first-class command

Dependency resolution between services such as frontend/backend wiring is intentionally out of scope for this MVP. The runtime and config model are designed so that work can be added later.

## Installation

Install from the current checkout during development:

```bash
uv tool install .
devserver --help
```

Install from a git repository:

```bash
uv tool install <git repo>
devserver --help
```

Install the bundled skill into a runtime root:

```bash
devserver install skill ~/.codex --codex
devserver install skill ~/.claude
```

Use `--codex` only for Codex runtimes. It also writes the extra agents metadata file into `<runtime-root>/agents/devserver-manager.yaml`.

## Workspace Config

`devserver` discovers `devserver.toml` by walking upward from the current working directory. You can also target a workspace explicitly with `--workspace <path>`.

Minimal config:

```toml
version = 1
workspace_name = "my-project"

[services.web]
command = 'npm run dev -- --host "$DEVSERVER_HOST" --port "$DEVSERVER_PORT"'
cwd = "."
host = "127.0.0.1"
port = 5173
health_path = "/"
ready_timeout_sec = 30
```

Supported service keys:

- `command` required
- `port` required
- `cwd` optional and relative to the config directory
- `host` optional, default `127.0.0.1`
- `health_path` optional
- `ready_timeout_sec` optional, default `20`

`devserver init web` and `devserver init vite` create a starter `devserver.toml` in the git root when possible, otherwise in the current working directory.

## Runtime Home

By default runtime state lives in `~/.devserver`:

```text
~/.devserver/
|-- registry/<workspace_id>/<service>.json
|-- logs/<workspace_id>/<service>.log
`-- locks/<workspace_id>/<service>.lock
```

Set `DEVSERVER_HOME` to override this location for isolated runs and tests.

Set `DEVSERVER_PORT_SCAN_LIMIT` to change how far `start` scans upward from the configured base port.

## CLI

Workspace-scoped commands:

```bash
devserver init web
devserver list
devserver status
devserver status web --json
devserver start web
devserver stop web
devserver restart web
devserver url web --json
devserver logs web
```

Global discovery:

```bash
devserver ps
devserver ps --json
```

Important behavior:

- `ps` is the only global discovery command in this MVP
- destructive control outside the current workspace requires `--workspace <path>`
- `start` scans for a free port starting from the configured base port
- `start --port` is strict and fails if that exact port is busy
- `stop` and `restart` refuse to kill unrelated processes when the stored managed PID is stale

## Agent Workflow

The bundled `devserver-manager` skill is part of the product contract.

Agent expectations for this MVP:

- treat the current workspace as the default scope
- use `ps --json` only when global discovery is actually needed
- never stop or restart services outside the current workspace unless the user explicitly provides the workspace path
- always read runtime URLs from `devserver url --json` or `devserver status --json`
- use `--json` for chained or automated steps
