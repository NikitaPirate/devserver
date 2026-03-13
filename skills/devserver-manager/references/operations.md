# Operations

Use these commands for the current workspace:

```bash
devserver list --json
devserver status --json
devserver start <service> --json
devserver url <service> --json
devserver logs <service>
devserver stop <service>
```

Use global discovery only when needed:

```bash
devserver ps --json
```

Rules:

- runtime state lives under `~/.devserver`
- read runtime URLs from the CLI, not from `devserver.toml`
- destructive control outside the current workspace requires `--workspace <path>`
- stale services must not trigger fallback killing of unrelated listeners
