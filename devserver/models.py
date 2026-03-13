from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ServiceConfig:
    name: str
    command: str
    port: int
    cwd: Path
    host: str = "127.0.0.1"
    health_path: str | None = None
    ready_timeout_sec: int = 20


@dataclass(frozen=True)
class WorkspaceConfig:
    workspace_root: Path
    config_path: Path
    workspace_id: str
    workspace_name: str
    version: int
    services: dict[str, ServiceConfig]


@dataclass(frozen=True)
class RuntimeRecord:
    workspace_root: str
    workspace_id: str
    workspace_name: str
    config_path: str
    service: str
    status: str
    pid: int | None
    host: str | None
    port: int | None
    url: str | None
    started_at: str | None
    log_path: str
    last_exit_code: int | None
    pid_started_at: str | None = None

    def to_payload(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("pid_started_at", None)
        return payload

    def with_updates(self, **changes: Any) -> "RuntimeRecord":
        payload = asdict(self)
        payload.update(changes)
        return RuntimeRecord(**payload)


@dataclass(frozen=True)
class RuntimePaths:
    record_path: Path
    log_path: Path
    lock_path: Path


@dataclass(frozen=True)
class SkillInstallResult:
    runtime_root: Path
    skill_name: str
    skill_source: Path
    skills_dest: Path
    files_copied: int
    codex: bool
    agents_config_path: Path | None = None
