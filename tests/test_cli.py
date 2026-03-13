from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, cast

from devserver.cli import app
from devserver.config import resolve_workspace_config
from devserver.runtime import runtime_paths
from tests.conftest import occupied_port, write_http_workspace_config


def extract_json(stdout: str) -> dict[str, Any]:
    start = stdout.find("{")
    if start == -1:
        raise AssertionError(f"no JSON payload found: {stdout!r}")
    return cast(dict[str, Any], json.loads(stdout[start:]))


def error_output(result: Any) -> str:
    return (result.stderr or "") + (result.stdout or "")


def test_ps_works_without_local_config(runner, devserver_home: Path, workspace: Path) -> None:
    write_http_workspace_config(workspace)
    loaded = resolve_workspace_config(workspace)
    paths = runtime_paths(loaded.workspace_id, "web")
    paths.record_path.parent.mkdir(parents=True, exist_ok=True)
    paths.log_path.parent.mkdir(parents=True, exist_ok=True)
    paths.log_path.write_text("", encoding="utf-8")
    paths.record_path.write_text(
        json.dumps(
            {
                "workspace_root": str(workspace),
                "workspace_id": loaded.workspace_id,
                "workspace_name": workspace.name,
                "config_path": str(workspace / "devserver.toml"),
                "service": "web",
                "status": "stopped",
                "pid": None,
                "host": None,
                "port": None,
                "url": None,
                "started_at": None,
                "log_path": str(paths.log_path),
                "last_exit_code": 0,
                "pid_started_at": None,
            }
        ),
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        ["ps", "--json"],
        env={"DEVSERVER_HOME": str(devserver_home)},
        catch_exceptions=False,
    )

    assert result.exit_code == 0
    assert extract_json(result.stdout)["services"][0]["workspace_root"] == str(workspace)


def test_local_commands_fail_cleanly_without_workspace_config(runner, tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        ["list", "--workspace", str(tmp_path), "--json"],
        catch_exceptions=False,
    )

    assert result.exit_code == 1
    assert "devserver.toml" in error_output(result)


def test_start_selects_first_free_port_and_returns_json(
    runner,
    devserver_home: Path,
    workspace: Path,
) -> None:
    write_http_workspace_config(workspace, base_port=8810)
    with occupied_port() as (_, port):
        config_path = workspace / "devserver.toml"
        config_text = config_path.read_text(encoding="utf-8").replace(
            "port = 8810",
            f"port = {port}",
        )
        config_path.write_text(config_text, encoding="utf-8")

        result = runner.invoke(
            app,
            ["start", "web", "--workspace", str(workspace), "--json"],
            env={"DEVSERVER_HOME": str(devserver_home)},
            catch_exceptions=False,
        )

    assert result.exit_code == 0
    payload = extract_json(result.stdout)
    assert payload["status"] == "running"
    assert payload["port"] == port + 1
    assert payload["url"] == f"http://127.0.0.1:{port + 1}"

    stop_result = runner.invoke(
        app,
        ["stop", "web", "--workspace", str(workspace)],
        env={"DEVSERVER_HOME": str(devserver_home)},
        catch_exceptions=False,
    )
    assert stop_result.exit_code == 0


def test_strict_port_override_fails_when_busy(
    runner,
    devserver_home: Path,
    workspace: Path,
) -> None:
    write_http_workspace_config(workspace, base_port=8820)
    with occupied_port() as (_, port):
        result = runner.invoke(
            app,
            ["start", "web", "--workspace", str(workspace), "--port", str(port)],
            env={"DEVSERVER_HOME": str(devserver_home)},
            catch_exceptions=False,
        )

    assert result.exit_code == 1
    assert "already occupied" in error_output(result)


def test_status_url_list_and_ps_json_have_required_fields(
    runner,
    devserver_home: Path,
    workspace: Path,
) -> None:
    write_http_workspace_config(workspace, base_port=8830)
    start_result = runner.invoke(
        app,
        ["start", "web", "--workspace", str(workspace), "--json"],
        env={"DEVSERVER_HOME": str(devserver_home)},
        catch_exceptions=False,
    )
    assert start_result.exit_code == 0

    status_result = runner.invoke(
        app,
        ["status", "web", "--workspace", str(workspace), "--json"],
        env={"DEVSERVER_HOME": str(devserver_home)},
        catch_exceptions=False,
    )
    url_result = runner.invoke(
        app,
        ["url", "web", "--workspace", str(workspace), "--json"],
        env={"DEVSERVER_HOME": str(devserver_home)},
        catch_exceptions=False,
    )
    list_result = runner.invoke(
        app,
        ["list", "--workspace", str(workspace), "--json"],
        env={"DEVSERVER_HOME": str(devserver_home)},
        catch_exceptions=False,
    )
    ps_result = runner.invoke(
        app,
        ["ps", "--json"],
        env={"DEVSERVER_HOME": str(devserver_home)},
        catch_exceptions=False,
    )

    required = {
        "workspace_root",
        "workspace_id",
        "workspace_name",
        "config_path",
        "service",
        "status",
        "pid",
        "host",
        "port",
        "url",
        "started_at",
        "log_path",
        "last_exit_code",
    }
    assert required <= set(extract_json(status_result.stdout))
    assert required <= set(extract_json(url_result.stdout))
    assert required <= set(extract_json(list_result.stdout)["services"][0])
    assert required <= set(extract_json(ps_result.stdout)["services"][0])

    runner.invoke(
        app,
        ["stop", "web", "--workspace", str(workspace)],
        env={"DEVSERVER_HOME": str(devserver_home)},
        catch_exceptions=False,
    )


def test_read_only_commands_do_not_modify_registry_file(
    runner,
    devserver_home: Path,
    workspace: Path,
) -> None:
    write_http_workspace_config(workspace, base_port=8840)
    start_result = runner.invoke(
        app,
        ["start", "web", "--workspace", str(workspace)],
        env={"DEVSERVER_HOME": str(devserver_home)},
        catch_exceptions=False,
    )
    assert start_result.exit_code == 0

    loaded = resolve_workspace_config(workspace)
    record_path = runtime_paths(loaded.workspace_id, "web").record_path
    before = record_path.stat().st_mtime_ns
    time.sleep(0.05)

    for command in (
        ["status", "web", "--workspace", str(workspace), "--json"],
        ["url", "web", "--workspace", str(workspace), "--json"],
        ["ps", "--json"],
        ["list", "--workspace", str(workspace), "--json"],
    ):
        result = runner.invoke(
            app,
            command,
            env={"DEVSERVER_HOME": str(devserver_home)},
            catch_exceptions=False,
        )
        assert result.exit_code == 0

    after = record_path.stat().st_mtime_ns
    assert before == after

    runner.invoke(
        app,
        ["stop", "web", "--workspace", str(workspace)],
        env={"DEVSERVER_HOME": str(devserver_home)},
        catch_exceptions=False,
    )


def test_stop_marks_stale_and_does_not_kill_unrelated_listener(
    runner,
    devserver_home: Path,
    workspace: Path,
) -> None:
    write_http_workspace_config(workspace, base_port=8850)
    loaded = resolve_workspace_config(workspace)
    paths = runtime_paths(loaded.workspace_id, "web")
    paths.record_path.parent.mkdir(parents=True, exist_ok=True)
    paths.log_path.parent.mkdir(parents=True, exist_ok=True)
    paths.log_path.write_text("", encoding="utf-8")

    with occupied_port() as (_, port):
        payload = {
            "workspace_root": str(workspace),
            "workspace_id": loaded.workspace_id,
            "workspace_name": loaded.workspace_name,
            "config_path": str(loaded.config_path),
            "service": "web",
            "status": "running",
            "pid": os.getpid(),
            "host": "127.0.0.1",
            "port": port,
            "url": f"http://127.0.0.1:{port}",
            "started_at": "2026-03-13T00:00:00Z",
            "log_path": str(paths.log_path),
            "last_exit_code": None,
            "pid_started_at": "fake marker",
        }
        paths.record_path.write_text(json.dumps(payload), encoding="utf-8")

        result = runner.invoke(
            app,
            ["stop", "web", "--workspace", str(workspace)],
            env={"DEVSERVER_HOME": str(devserver_home)},
            catch_exceptions=False,
        )

        assert result.exit_code == 1
        assert "stale" in error_output(result)
        assert paths.record_path.exists()


def test_logs_are_stored_under_global_runtime_home(
    runner,
    devserver_home: Path,
    workspace: Path,
) -> None:
    write_http_workspace_config(workspace, base_port=8860)
    start_result = runner.invoke(
        app,
        ["start", "web", "--workspace", str(workspace), "--json"],
        env={"DEVSERVER_HOME": str(devserver_home)},
        catch_exceptions=False,
    )
    payload = extract_json(start_result.stdout)

    assert start_result.exit_code == 0
    assert payload["log_path"].startswith(str(devserver_home / "logs"))

    runner.invoke(
        app,
        ["stop", "web", "--workspace", str(workspace)],
        env={"DEVSERVER_HOME": str(devserver_home)},
        catch_exceptions=False,
    )
