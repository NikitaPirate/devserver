from __future__ import annotations

import json

import typer

from devserver.config import (
    ConfigError,
    ConfigNotFoundError,
    init_template,
    resolve_workspace_config,
)
from devserver.models import RuntimeRecord, SkillInstallResult, WorkspaceConfig
from devserver.runtime import (
    RuntimeErrorBase,
    RuntimeNotRunningError,
    RuntimeStaleError,
    describe_record,
    describe_workspace_service,
    list_records,
    list_workspace_records,
    load_record,
    read_logs,
    restart_service,
    start_service,
    stop_service,
)
from devserver.skill_install import SkillInstallError, install_skill

app = typer.Typer(no_args_is_help=True, add_completion=False)
install_app = typer.Typer(no_args_is_help=True, add_completion=False)
app.add_typer(install_app, name="install")


def main() -> None:
    app()


def _workspace_or_exit(workspace: str | None) -> WorkspaceConfig:
    try:
        return resolve_workspace_config(workspace)
    except (ConfigError, ConfigNotFoundError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error


def _json_print(payload: object) -> None:
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


def _record_payload(record: RuntimeRecord) -> dict[str, object]:
    return record.to_payload()


def _records_payload(records: list[RuntimeRecord]) -> dict[str, object]:
    return {"services": [_record_payload(record) for record in records]}


def _record_or_exit(record: RuntimeRecord | None, service: str) -> RuntimeRecord:
    if record is None:
        typer.echo(f"service '{service}' is not running", err=True)
        raise typer.Exit(code=1)
    return describe_record(record)


def _service_or_exit(workspace: WorkspaceConfig, service: str):
    item = workspace.services.get(service)
    if item is None:
        typer.echo(f"unknown service '{service}'", err=True)
        raise typer.Exit(code=1)
    return item


def _print_human_status(records: list[RuntimeRecord]) -> None:
    for record in records:
        parts = [record.service, f"status={record.status}"]
        if record.pid is not None:
            parts.append(f"pid={record.pid}")
        if record.url:
            parts.append(f"url={record.url}")
        parts.append(f"log={record.log_path}")
        typer.echo(" ".join(parts))


def _print_skill_install(result: SkillInstallResult, json_output: bool) -> None:
    if json_output:
        payload: dict[str, object] = {
            "runtime_root": str(result.runtime_root),
            "skill_name": result.skill_name,
            "skill_source": str(result.skill_source),
            "skills_dest": str(result.skills_dest),
            "files_copied": result.files_copied,
            "codex": result.codex,
        }
        if result.agents_config_path is not None:
            payload["agents_config_path"] = str(result.agents_config_path)
        _json_print(payload)
        return

    typer.echo(f"Installed skill '{result.skill_name}' to {result.skills_dest}")
    if result.agents_config_path is not None:
        typer.echo(f"Installed Codex agents config to {result.agents_config_path}")


@app.command("init")
def init_command(template: str = typer.Argument(...)) -> None:
    try:
        workspace_root, config_path, created = init_template(template)
    except ConfigError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error

    typer.echo(f"workspace_root={workspace_root}")
    typer.echo(f"config_path={config_path}")
    typer.echo(f"created={'yes' if created else 'no'}")
    typer.echo("service=web")


@app.command("list")
def list_command(
    workspace: str | None = typer.Option(None, "--workspace"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    loaded = _workspace_or_exit(workspace)
    records = list_workspace_records(loaded)
    if json_output:
        _json_print(_records_payload(records))
        return
    for service in sorted(loaded.services):
        typer.echo(service)


@app.command("status")
def status_command(
    service: str | None = typer.Argument(None),
    workspace: str | None = typer.Option(None, "--workspace"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    loaded = _workspace_or_exit(workspace)
    if service is None:
        records = list_workspace_records(loaded)
        if json_output:
            _json_print(_records_payload(records))
            return
        _print_human_status(records)
        return

    _service_or_exit(loaded, service)
    record = describe_workspace_service(loaded, service)
    if json_output:
        _json_print(_record_payload(record))
        return
    _print_human_status([record])


@app.command("start")
def start_command(
    service: str = typer.Argument(...),
    workspace: str | None = typer.Option(None, "--workspace"),
    host: str | None = typer.Option(None, "--host"),
    port: int | None = typer.Option(None, "--port"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    loaded = _workspace_or_exit(workspace)
    target = _service_or_exit(loaded, service)
    try:
        record = start_service(loaded, target, host_override=host, port_override=port)
    except RuntimeErrorBase as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    if json_output:
        _json_print(_record_payload(record))
        return
    typer.echo(f"{record.service} running at {record.url}")


@app.command("stop")
def stop_command(
    service: str = typer.Argument(...),
    workspace: str | None = typer.Option(None, "--workspace"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    loaded = _workspace_or_exit(workspace)
    _service_or_exit(loaded, service)
    try:
        record = stop_service(loaded, service)
    except (RuntimeNotRunningError, RuntimeStaleError, RuntimeErrorBase) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    if json_output:
        _json_print(_record_payload(record))
        return
    typer.echo(f"stopped {service}")


@app.command("restart")
def restart_command(
    service: str = typer.Argument(...),
    workspace: str | None = typer.Option(None, "--workspace"),
    host: str | None = typer.Option(None, "--host"),
    port: int | None = typer.Option(None, "--port"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    loaded = _workspace_or_exit(workspace)
    target = _service_or_exit(loaded, service)
    try:
        record = restart_service(loaded, target, host_override=host, port_override=port)
    except RuntimeErrorBase as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    if json_output:
        _json_print(_record_payload(record))
        return
    typer.echo(f"{record.service} running at {record.url}")


@app.command("url")
def url_command(
    service: str = typer.Argument(...),
    workspace: str | None = typer.Option(None, "--workspace"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    loaded = _workspace_or_exit(workspace)
    _service_or_exit(loaded, service)
    record = describe_workspace_service(loaded, service)
    if record.status != "running" or not record.url:
        typer.echo(f"service '{service}' is not running", err=True)
        raise typer.Exit(code=1)
    if json_output:
        _json_print(_record_payload(record))
        return
    typer.echo(record.url)


@app.command("logs")
def logs_command(
    service: str = typer.Argument(...),
    workspace: str | None = typer.Option(None, "--workspace"),
    follow: bool = typer.Option(False, "--follow"),
) -> None:
    loaded = _workspace_or_exit(workspace)
    _service_or_exit(loaded, service)
    record = load_record(loaded.workspace_id, service)
    if record is None:
        record = describe_workspace_service(loaded, service)
    try:
        for chunk in read_logs(_record_or_exit(record, service), follow=follow):
            typer.echo(chunk, nl=not chunk.endswith("\n"))
    except RuntimeErrorBase as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error


@app.command("ps")
def ps_command(json_output: bool = typer.Option(False, "--json")) -> None:
    records = [describe_record(record) for record in list_records()]
    records.sort(key=lambda item: (item.workspace_root, item.service))
    if json_output:
        _json_print(_records_payload(records))
        return
    _print_human_status(records)


@install_app.command("skill")
def install_skill_command(
    runtime_root: str = typer.Argument(...),
    codex: bool = typer.Option(False, "--codex"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    try:
        result = install_skill(runtime_root, codex=codex)
    except SkillInstallError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    _print_skill_install(result, json_output)
