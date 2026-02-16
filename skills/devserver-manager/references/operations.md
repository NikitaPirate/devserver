# Operations

## Core commands

```bash
devserver init web
devserver list
devserver status --all --json
devserver start <service>
devserver url <service>
devserver logs <service>
devserver stop <service>
```

`devserver init web` ensures:
- `.devserverrc` exists in repo root
- `[web]` section exists
- `.gitignore` has `.devserver/` and `.devserverrc`

## Multi-service commands

```bash
devserver start --all
devserver stop --all
devserver restart --all
```

## Recommended agent sequence for UI work

1. `devserver status --all --json`
2. In Codex sandbox: if mutating command is denied, request escalation
3. `devserver start <needed-service>`
4. `devserver url <needed-service>`
5. Execute UI checks
6. `devserver status --all --json`

Port behavior:
- `devserver start <service>` auto-selects a free port starting from configured `port`.
- NEVER read runtime port from `.devserverrc`.
- ALWAYS read runtime port from `devserver status --json` or `devserver url`.
- `--port` forces an exact port and disables fallback scan.

## Error handling

- `3`: `.devserverrc` missing
- `4`: config malformed
- `5`: service name invalid/unknown
- `6`: requested service is not running
- `7`: service failed to become ready
- `8`: port conflict
- `9`: lock wait timeout

## Codex sandbox policy

- `devserver start`, `devserver stop`, and `devserver restart` are often blocked by sandbox policy.
- If one is denied, request escalation immediately and rerun.
- Do not repeatedly retry denied mutating commands without escalation.
- `list`, `status`, `url`, and `logs` are read-only and normally non-privileged.
