---
name: devserver-manager
description: Manage local multi-service development servers in the current worktree using a required `.devserverrc` config and `devserver` CLI. Use when you need to start, stop, restart, inspect status, fetch URL, stream logs, or prepare stable local URLs for UI checks and agent workflows.
---

# Devserver Manager

Use this skill to operate local dev services in one worktree through `devserver`.

## Workflow

1. Confirm `devserver` is available.
- Run `command -v devserver`.
- If missing, instruct to install from this repository's `bin/devserver`.

2. Confirm config exists.
- Run `devserver list` from project directory.
- If `.devserverrc` is not found for web service setup, run `devserver init web`.
- If non-web services are needed, add sections manually to `.devserverrc`.

3. Inspect current state before changes.
- Run `devserver status --all --json`.
- Use this as source of truth for agent decisions.
- NEVER use the `port` value from `.devserverrc` as runtime port.

4. Handle sandbox permissions before mutating commands.
- In Codex sandbox, `start`, `stop`, and `restart` are frequently blocked by sandbox policy.
- If policy blocks a command, request escalation immediately and rerun.
- Do not loop unprivileged retries after a sandbox denial.

5. Start only required services.
- Use `devserver start <service>` for targeted work.
- Use `devserver start --all` only when required.

6. Get canonical URL for checks.
- Run `devserver url <service>` after start.
- Use returned URL for UI tests and browser automation.

7. Use logs to diagnose readiness issues.
- Run `devserver logs <service>`.
- Use `--follow` only for active debugging sessions.

8. Stop services only when asked.
- Do not stop by default after checks.
- Use `devserver stop <service>` or `devserver stop --all` on explicit request.

## Operating Rules

- Treat `.devserverrc` as required and explicit; do not infer start commands.
- Treat `.devserver/<service>/` files as runtime state, not source-of-truth config.
- Prefer `status --json` for automation and machine-readable decisions.
- ALWAYS read runtime URL/port from `devserver url` or `devserver status --json`.
- NEVER read runtime port from `.devserverrc` (`port` is only a base port for allocation).
- Handle non-zero exit codes according to the CLI contract.
- In Codex sandbox, if mutating commands are denied, escalate immediately and retry once.

## References

- Config schema and key semantics: `references/devserverrc.md`
- Command patterns and failure handling: `references/operations.md`
