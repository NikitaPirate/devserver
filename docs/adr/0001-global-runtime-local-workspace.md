# ADR 0001: Global Runtime Home with Local-First Workspace Control

## Status

Accepted.

## Decision

`devserver` stores runtime state in a global machine-level home, `~/.devserver`, while service definitions stay local to each workspace in `devserver.toml`.

The CLI is local-first:

- workspace commands discover `devserver.toml` from the current directory or use `--workspace <path>`
- `ps` is the only global discovery command in the MVP
- destructive cross-workspace actions require an explicit workspace path

Agent safety in the MVP is handled by command design and the bundled skill, not by human-vs-agent ownership inside the CLI.

## Why

The previous implementation stored runtime state inside each worktree. That made discovery and orchestration weaker because the actual processes and ports are global to the machine.

The new model separates:

- local config: what a workspace can run
- global runtime: what is currently running on the machine

This improves cross-directory control and automated UI workflows while keeping the default behavior safe and local.

## Consequences

- runtime metadata and logs are available from anywhere on the machine
- agents can stay local-first and only opt into global discovery when needed
- stop/restart are based on the recorded managed PID and refuse to kill unrelated fallback listeners when the registry entry becomes stale
- frontend/backend dependency resolution is still out of scope for this MVP
