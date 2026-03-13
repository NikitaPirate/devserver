from __future__ import annotations

from pathlib import Path

from devserver.cli import app
from devserver.config import CONFIG_FILE_NAME, discover_config_path, load_workspace_config
from tests.conftest import write_http_workspace_config


def test_discover_config_walks_up_from_nested_directory(workspace: Path) -> None:
    config_path = write_http_workspace_config(workspace)
    nested = workspace / "frontend" / "src"
    nested.mkdir(parents=True)

    discovered = discover_config_path(nested)

    assert discovered == config_path


def test_load_workspace_config_from_explicit_workspace_path(workspace: Path) -> None:
    config_path = write_http_workspace_config(workspace)

    loaded = load_workspace_config(config_path)

    assert loaded.workspace_root == workspace
    assert loaded.config_path == config_path
    assert loaded.workspace_name == workspace.name
    assert sorted(loaded.services) == ["web"]


def test_init_creates_valid_devserver_toml(
    runner,
    tmp_path: Path,
    monkeypatch,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.chdir(project)

    result = runner.invoke(app, ["init", "web"], catch_exceptions=False)

    assert result.exit_code == 0
    config_path = project / CONFIG_FILE_NAME
    assert config_path.exists()
    loaded = load_workspace_config(config_path)
    assert sorted(loaded.services) == ["web"]
