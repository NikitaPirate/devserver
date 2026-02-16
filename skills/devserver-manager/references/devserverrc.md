# .devserverrc

`devserver` uses an INI-style config.

## Structure

- One section per service: `[service-name]`
- Service names: letters, digits, `_`, `-`

## Keys

Required:
- `cmd`: full startup command
- `port`: numeric preferred base port

Optional:
- `cwd`: working directory (absolute or relative to `.devserverrc` dir)
- `host`: default `127.0.0.1`
- `health_path`: HTTP path to probe after port bind
- `ready_timeout_sec`: startup timeout in seconds (default `20`)

Port allocation behavior:
- `start` scans from `port` up to `port + DEVSERVER_PORT_SCAN_LIMIT` and picks the first free port.
- Default `DEVSERVER_PORT_SCAN_LIMIT` is `200`.
- CLI `--port` is strict and does not auto-scan fallback ports.

## Environment variables exposed to `cmd`

- `DEVSERVER_HOST`
- `DEVSERVER_PORT`

Use them in `cmd` when you want `--host` / `--port` CLI overrides to work.
