from __future__ import annotations

import contextlib
import fcntl
import json
import os
import signal
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from devserver.models import RuntimePaths, RuntimeRecord, ServiceConfig, WorkspaceConfig

DEFAULT_PORT_SCAN_LIMIT = 200
LOCK_TIMEOUT_SEC = 10.0
STOP_GRACE_SEC = 10.0


class RuntimeErrorBase(ValueError):
    pass


class RuntimeNotRunningError(RuntimeErrorBase):
    pass


class RuntimeStaleError(RuntimeErrorBase):
    pass


class RuntimeStartError(RuntimeErrorBase):
    pass


class RuntimePortBusyError(RuntimeErrorBase):
    pass


def devserver_home() -> Path:
    value = os.environ.get("DEVSERVER_HOME")
    base = Path(value).expanduser() if value else Path.home() / ".devserver"
    return base.resolve()


def runtime_paths(workspace_id: str, service: str) -> RuntimePaths:
    base = devserver_home()
    return RuntimePaths(
        record_path=base / "registry" / workspace_id / f"{service}.json",
        log_path=base / "logs" / workspace_id / f"{service}.log",
        lock_path=base / "locks" / workspace_id / f"{service}.lock",
    )


def load_record(workspace_id: str, service: str) -> RuntimeRecord | None:
    record_path = runtime_paths(workspace_id, service).record_path
    if not record_path.is_file():
        return None
    payload = json.loads(record_path.read_text(encoding="utf-8"))
    return RuntimeRecord(**payload)


def save_record(record: RuntimeRecord) -> RuntimeRecord:
    paths = runtime_paths(record.workspace_id, record.service)
    paths.record_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        **record.to_payload(),
        "pid_started_at": record.pid_started_at,
    }
    _write_json_atomic(paths.record_path, payload)
    return record


def list_records() -> list[RuntimeRecord]:
    registry_root = devserver_home() / "registry"
    if not registry_root.is_dir():
        return []
    items: list[RuntimeRecord] = []
    for path in sorted(registry_root.glob("*/*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        items.append(RuntimeRecord(**payload))
    return items


def list_workspace_records(workspace: WorkspaceConfig) -> list[RuntimeRecord]:
    records: list[RuntimeRecord] = []
    for service in sorted(workspace.services):
        records.append(describe_workspace_service(workspace, service))
    return records


def describe_workspace_service(workspace: WorkspaceConfig, service_name: str) -> RuntimeRecord:
    service = workspace.services[service_name]
    record = load_record(workspace.workspace_id, service_name)
    if record is None:
        return RuntimeRecord(
            workspace_root=str(workspace.workspace_root),
            workspace_id=workspace.workspace_id,
            workspace_name=workspace.workspace_name,
            config_path=str(workspace.config_path),
            service=service_name,
            status="stopped",
            pid=None,
            host=service.host,
            port=None,
            url=None,
            started_at=None,
            log_path=str(runtime_paths(workspace.workspace_id, service_name).log_path),
            last_exit_code=None,
        )
    return describe_record(record)


def describe_record(record: RuntimeRecord) -> RuntimeRecord:
    status = effective_status(record)
    if status == "running":
        return record.with_updates(status=status)
    if status == "stale":
        return record.with_updates(status=status)
    return record.with_updates(
        status=status,
        pid=None,
        host=record.host,
        port=record.port,
        url=None,
        started_at=None,
    )


def effective_status(record: RuntimeRecord) -> str:
    if record.pid is None or record.pid_started_at is None:
        return record.status if record.status in {"stopped", "failed", "stale"} else "stopped"
    if not process_marker_matches(record.pid, record.pid_started_at):
        return "stale" if record.status == "running" else record.status
    if record.status in {"stopped", "failed"}:
        return "running"
    if record.port is not None and not port_accepts_connections(
        record.host or "127.0.0.1",
        record.port,
    ):
        return "stale"
    return "running"


def start_service(
    workspace: WorkspaceConfig,
    service: ServiceConfig,
    *,
    host_override: str | None = None,
    port_override: int | None = None,
) -> RuntimeRecord:
    paths = runtime_paths(workspace.workspace_id, service.name)
    with service_lock(paths.lock_path):
        existing = load_record(workspace.workspace_id, service.name)
        if existing is not None and effective_status(existing) == "running":
            return describe_record(existing)

        paths.log_path.parent.mkdir(parents=True, exist_ok=True)
        host = host_override or service.host
        port = port_override or choose_port(host, service.port)
        if port_override is not None and not port_is_free(host, port_override):
            raise RuntimePortBusyError(f"port {port_override} is already occupied")

        shell = os.environ.get("DEVSERVER_LAUNCH_SHELL") or os.environ.get("SHELL") or "/bin/sh"
        env = os.environ.copy()
        env["DEVSERVER_HOST"] = host
        env["DEVSERVER_PORT"] = str(port)
        env["DEVSERVER_WORKSPACE_ROOT"] = str(workspace.workspace_root)
        env["DEVSERVER_SERVICE_NAME"] = service.name

        with paths.log_path.open("ab") as log_file:
            process = subprocess.Popen(
                [shell, "-lc", f"exec {service.command}"],
                cwd=service.cwd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )

        record = RuntimeRecord(
            workspace_root=str(workspace.workspace_root),
            workspace_id=workspace.workspace_id,
            workspace_name=workspace.workspace_name,
            config_path=str(workspace.config_path),
            service=service.name,
            status="running",
            pid=process.pid,
            host=host,
            port=port,
            url=f"http://{host}:{port}",
            started_at=utc_now(),
            log_path=str(paths.log_path),
            last_exit_code=None,
            pid_started_at=process_marker(process.pid),
        )

        try:
            wait_until_ready(
                process,
                host=host,
                port=port,
                health_path=service.health_path,
                timeout_sec=service.ready_timeout_sec,
            )
        except RuntimeStartError as error:
            _terminate_process_group(process.pid)
            failed = record.with_updates(
                status="failed",
                pid=None,
                url=None,
                started_at=None,
                last_exit_code=1,
            )
            save_record(failed)
            raise error

        save_record(record)
        return describe_record(record)


def stop_service(workspace: WorkspaceConfig, service_name: str) -> RuntimeRecord:
    paths = runtime_paths(workspace.workspace_id, service_name)
    with service_lock(paths.lock_path):
        record = load_record(workspace.workspace_id, service_name)
        if record is None or record.pid is None or record.pid_started_at is None:
            raise RuntimeNotRunningError(f"service '{service_name}' is not running")

        if not process_marker_matches(record.pid, record.pid_started_at):
            stale = record.with_updates(status="stale")
            save_record(stale)
            raise RuntimeStaleError(
                f"service '{service_name}' is stale; refusing to stop unrelated process"
            )

        _terminate_process_group(record.pid)
        stopped = record.with_updates(
            status="stopped",
            pid=None,
            host=None,
            port=None,
            url=None,
            started_at=None,
            last_exit_code=0,
            pid_started_at=None,
        )
        save_record(stopped)
        return describe_record(stopped)


def restart_service(
    workspace: WorkspaceConfig,
    service: ServiceConfig,
    *,
    host_override: str | None = None,
    port_override: int | None = None,
) -> RuntimeRecord:
    existing = load_record(workspace.workspace_id, service.name)
    if existing is not None and effective_status(existing) == "running":
        stop_service(workspace, service.name)
    return start_service(
        workspace,
        service,
        host_override=host_override,
        port_override=port_override,
    )


def choose_port(host: str, base_port: int) -> int:
    scan_limit = _port_scan_limit()
    for port in range(base_port, base_port + scan_limit + 1):
        if port_is_free(host, port):
            return port
    raise RuntimePortBusyError(
        f"no free port found in range {base_port}-{base_port + scan_limit}"
    )


def wait_until_ready(
    process: subprocess.Popen[bytes],
    *,
    host: str,
    port: int,
    health_path: str | None,
    timeout_sec: int,
) -> None:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeStartError("process exited before becoming ready")
        if port_accepts_connections(host, port):
            if health_path is None or health_check_passes(host, port, health_path):
                return
        time.sleep(0.2)
    raise RuntimeStartError(f"timed out waiting for service on http://{host}:{port}")


def health_check_passes(host: str, port: int, health_path: str) -> bool:
    request = urllib.request.Request(f"http://{host}:{port}{health_path}")
    try:
        with urllib.request.urlopen(request, timeout=1) as response:
            return 200 <= response.status < 400
    except (OSError, urllib.error.URLError):
        return False


def port_accepts_connections(host: str, port: int) -> bool:
    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def port_is_free(host: str, port: int) -> bool:
    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def process_marker(pid: int) -> str | None:
    try:
        completed = subprocess.run(
            ["ps", "-p", str(pid), "-o", "lstart="],
            check=True,
            capture_output=True,
            text=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None
    marker = completed.stdout.strip()
    return marker or None


def process_marker_matches(pid: int, expected: str) -> bool:
    marker = process_marker(pid)
    return marker is not None and marker == expected


def read_logs(record: RuntimeRecord, *, follow: bool = False) -> Iterator[str]:
    log_path = Path(record.log_path)
    if not log_path.is_file():
        raise RuntimeNotRunningError(f"log file does not exist: {log_path}")

    with log_path.open("r", encoding="utf-8", errors="replace") as handle:
        if not follow:
            yield handle.read()
            return

        while True:
            chunk = handle.readline()
            if chunk:
                yield chunk
                continue
            time.sleep(0.2)


@contextlib.contextmanager
def service_lock(lock_path: Path) -> Iterator[None]:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as handle:
        deadline = time.monotonic() + LOCK_TIMEOUT_SEC
        while True:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise RuntimeErrorBase(f"timed out waiting for lock: {lock_path}")
                time.sleep(0.1)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def utc_now() -> str:
    return datetime.now(tz=UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _write_json_atomic(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        delete=False,
        dir=path.parent,
    ) as handle:
        json.dump(payload, handle, sort_keys=True)
        handle.write("\n")
        temp_name = handle.name
    Path(temp_name).replace(path)


def _port_scan_limit() -> int:
    raw = os.environ.get("DEVSERVER_PORT_SCAN_LIMIT")
    if raw is None:
        return DEFAULT_PORT_SCAN_LIMIT
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_PORT_SCAN_LIMIT
    return value if value >= 0 else DEFAULT_PORT_SCAN_LIMIT


def _terminate_process_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        _terminate_pid(pid)
        return
    deadline = time.monotonic() + STOP_GRACE_SEC
    while time.monotonic() < deadline:
        if not _pid_exists(pid):
            return
        time.sleep(0.2)
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        _terminate_pid(pid, force=True)


def _terminate_pid(pid: int, *, force: bool = False) -> None:
    signal_type = signal.SIGKILL if force else signal.SIGTERM
    try:
        os.kill(pid, signal_type)
    except ProcessLookupError:
        return
    if force:
        return

    deadline = time.monotonic() + STOP_GRACE_SEC
    while time.monotonic() < deadline:
        if not _pid_exists(pid):
            return
        time.sleep(0.2)
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        return


def _pid_exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
