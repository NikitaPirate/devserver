from __future__ import annotations

import hashlib
import subprocess
import tomllib
from pathlib import Path

from devserver.models import ServiceConfig, WorkspaceConfig

CONFIG_FILE_NAME = "devserver.toml"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_TIMEOUT_SEC = 20


class ConfigError(ValueError):
    pass


class ConfigNotFoundError(ConfigError):
    pass


def resolve_workspace_config(workspace: str | Path | None = None) -> WorkspaceConfig:
    config_path = discover_config_path(workspace)
    return load_workspace_config(config_path)


def discover_config_path(workspace: str | Path | None = None) -> Path:
    start = Path(workspace).expanduser() if workspace is not None else Path.cwd()
    start = start.resolve()
    if start.is_file():
        if start.name != CONFIG_FILE_NAME:
            raise ConfigNotFoundError(f"expected '{CONFIG_FILE_NAME}', got '{start}'")
        return start

    current = start
    while True:
        candidate = current / CONFIG_FILE_NAME
        if candidate.is_file():
            return candidate.resolve()
        if current.parent == current:
            break
        current = current.parent

    raise ConfigNotFoundError(
        f"'{CONFIG_FILE_NAME}' not found from '{start}' up to filesystem root"
    )


def load_workspace_config(config_path: str | Path) -> WorkspaceConfig:
    config_file = Path(config_path).expanduser().resolve()
    if not config_file.is_file():
        raise ConfigNotFoundError(f"config file not found: {config_file}")

    with config_file.open("rb") as handle:
        raw = tomllib.load(handle)

    version = raw.get("version")
    if version != 1:
        raise ConfigError(f"'{config_file}' must set version = 1")

    workspace_root = config_file.parent.resolve()
    workspace_name = raw.get("workspace_name") or workspace_root.name
    if not isinstance(workspace_name, str) or not workspace_name.strip():
        raise ConfigError(f"'{config_file}' has invalid workspace_name")

    raw_services = raw.get("services")
    if not isinstance(raw_services, dict) or not raw_services:
        raise ConfigError(f"'{config_file}' must define at least one [services.<name>] section")

    services: dict[str, ServiceConfig] = {}
    for name, item in raw_services.items():
        if not isinstance(item, dict):
            raise ConfigError(f"service '{name}' must be a table")
        services[name] = _parse_service(config_file, workspace_root, name, item)

    return WorkspaceConfig(
        workspace_root=workspace_root,
        config_path=config_file,
        workspace_id=workspace_id_for_root(workspace_root),
        workspace_name=workspace_name.strip(),
        version=version,
        services=services,
    )


def _parse_service(
    config_file: Path,
    workspace_root: Path,
    name: str,
    item: dict[str, object],
) -> ServiceConfig:
    command = item.get("command")
    port = item.get("port")
    host = item.get("host", DEFAULT_HOST)
    cwd = item.get("cwd", ".")
    health_path = item.get("health_path")
    ready_timeout_sec = item.get("ready_timeout_sec", DEFAULT_TIMEOUT_SEC)

    if not isinstance(command, str) or not command.strip():
        raise ConfigError(f"service '{name}' in '{config_file}' requires non-empty command")
    if not isinstance(port, int) or port <= 0:
        raise ConfigError(f"service '{name}' in '{config_file}' requires numeric port")
    if not isinstance(host, str) or not host.strip():
        raise ConfigError(f"service '{name}' in '{config_file}' has invalid host")
    if not isinstance(cwd, str) or not cwd.strip():
        raise ConfigError(f"service '{name}' in '{config_file}' has invalid cwd")
    if health_path is not None and (
        not isinstance(health_path, str) or not health_path.startswith("/")
    ):
        raise ConfigError(f"service '{name}' in '{config_file}' has invalid health_path")
    if not isinstance(ready_timeout_sec, int) or ready_timeout_sec <= 0:
        raise ConfigError(f"service '{name}' in '{config_file}' has invalid ready_timeout_sec")

    if Path(cwd).is_absolute():
        run_dir = Path(cwd).resolve()
    else:
        run_dir = (workspace_root / cwd).resolve()
    if not run_dir.is_dir():
        raise ConfigError(f"service '{name}' working directory does not exist: {run_dir}")

    return ServiceConfig(
        name=name,
        command=command.strip(),
        port=port,
        cwd=run_dir,
        host=host.strip(),
        health_path=health_path,
        ready_timeout_sec=ready_timeout_sec,
    )


def project_root_for_init() -> Path:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return Path.cwd().resolve()
    return Path(completed.stdout.strip()).resolve()


def init_template(template: str) -> tuple[Path, Path, bool]:
    if template not in {"web", "vite"}:
        raise ConfigError(f"unknown init template '{template}'")

    workspace_root = project_root_for_init()
    config_path = workspace_root / CONFIG_FILE_NAME
    created = not config_path.exists()

    if config_path.exists():
        with config_path.open("rb") as handle:
            raw = tomllib.load(handle)
    else:
        raw = {"version": 1, "workspace_name": workspace_root.name, "services": {}}

    if raw.get("version") != 1:
        raise ConfigError(f"'{config_path}' must set version = 1 before running init")

    services = raw.setdefault("services", {})
    if not isinstance(services, dict):
        raise ConfigError(f"'{config_path}' must use [services.<name>] tables")

    if "web" not in services:
        services["web"] = {
            "command": 'npm run dev -- --host "$DEVSERVER_HOST" --port "$DEVSERVER_PORT"',
            "cwd": ".",
            "host": DEFAULT_HOST,
            "port": 5173,
            "health_path": "/",
            "ready_timeout_sec": 30,
        }

    config_path.write_text(render_config(raw), encoding="utf-8")
    return workspace_root, config_path, created


def render_config(raw: dict[str, object]) -> str:
    workspace_name = raw.get("workspace_name") or Path.cwd().name
    services = raw.get("services", {})
    if not isinstance(services, dict):
        raise ConfigError("services must be a table")
    lines = ["version = 1", f'workspace_name = "{_escape(str(workspace_name))}"', ""]
    for name in sorted(services):
        item = services[name]
        if not isinstance(item, dict):
            continue
        lines.append(f"[services.{name}]")
        command = str(item["command"])
        lines.append(f"command = '{command}'")
        if "cwd" in item:
            lines.append(f'cwd = "{_escape(str(item["cwd"]))}"')
        if "host" in item:
            lines.append(f'host = "{_escape(str(item["host"]))}"')
        lines.append(f"port = {int(item['port'])}")
        if item.get("health_path") is not None:
            lines.append(f'health_path = "{_escape(str(item["health_path"]))}"')
        if "ready_timeout_sec" in item:
            lines.append(f"ready_timeout_sec = {int(item['ready_timeout_sec'])}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def workspace_id_for_root(workspace_root: Path) -> str:
    normalized = str(workspace_root.expanduser().resolve())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')
