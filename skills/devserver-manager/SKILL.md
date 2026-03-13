---
name: devserver-manager
description: Operate the global Python `devserver` CLI with a strict local-first workflow. Use when Codex needs to start, inspect, stop, or read URLs/logs for dev services configured in `devserver.toml`.
---

# Devserver Manager

Use the CLI as the source of truth for runtime state. The tool is global in runtime storage but local-first in behavior.

## Quick Start

Run these commands from the target workspace unless the user explicitly gives another path:

- `devserver list --json`
- `devserver status --json`
- `devserver start <service> --json`
- `devserver url <service> --json`
- `devserver logs <service>`

Global discovery exists, but use it only when the current task actually needs it:

- `devserver ps --json`

Install or refresh the bundled skill into Codex:

- `devserver install skill ~/.codex --codex --json`

## Workflow

1. Default to the current workspace.
If the user does not ask for cross-workspace control, stay in the current workspace and do not use `--workspace`.

2. Inspect before mutating.
Use `devserver status --json` or `devserver list --json` before `start`, `stop`, or `restart`.

3. Read runtime URLs from the CLI.
Never derive the runtime port from `devserver.toml`. Use `devserver url --json` or `devserver status --json`.

4. Use global discovery only when needed.
Use `devserver ps --json` only when the task requires awareness of other workspaces or there is no local config context.

5. Treat destructive actions as local by default.
Never stop or restart services outside the current workspace unless the user explicitly provides the target workspace path.

## Guardrails

- Do not infer service commands outside `devserver.toml`.
- Do not stop or restart by service name globally.
- Do not kill processes based on ports or guesses.
- Prefer `--json` for agent-to-agent workflows and human-readable output for user verification.
- Keep the skill aligned with the actual CLI commands and JSON payloads.
