# devserver.toml

`devserver` discovers `devserver.toml` by walking upward from the current working directory, or uses `--workspace <path>` when provided.

Required top-level keys:

- `version = 1`

Optional top-level keys:

- `workspace_name`

Services live under `[services.<name>]`.

Supported service keys:

- `command`
- `port`
- `cwd`
- `host`
- `health_path`
- `ready_timeout_sec`

`port` is a preferred base port. `devserver start` scans upward from that port until it finds a free one, unless `--port` is used.
