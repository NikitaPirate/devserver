from __future__ import annotations

import contextlib
import socketserver
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest
from typer.testing import CliRunner


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def devserver_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / ".devserver-home"
    monkeypatch.setenv("DEVSERVER_HOME", str(home))
    return home


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "index.html").write_text("ok", encoding="utf-8")
    return root


def write_http_workspace_config(workspace: Path, *, base_port: int = 8800) -> Path:
    config_path = workspace / "devserver.toml"
    command = (
        f'"{sys.executable}" -m http.server "$DEVSERVER_PORT" --bind "$DEVSERVER_HOST"'
    )
    config_path.write_text(
        "\n".join(
            [
                "version = 1",
                f'workspace_name = "{workspace.name}"',
                "",
                "[services.web]",
                f"command = '{command}'",
                'cwd = "."',
                'host = "127.0.0.1"',
                f"port = {base_port}",
                'health_path = "/"',
                "ready_timeout_sec = 10",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return config_path


class QuietTCPHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        try:
            self.request.recv(1024)
            self.request.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
        except OSError:
            return


@contextlib.contextmanager
def occupied_port() -> Iterator[tuple[str, int]]:
    class ReusableTCPServer(socketserver.TCPServer):
        allow_reuse_address = True

    server = ReusableTCPServer(("127.0.0.1", 0), QuietTCPHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = cast(tuple[str, int], server.server_address)
        yield host, port
    finally:
        server.shutdown()
        server.server_close()
