"""The local A2A agent supervisor: card readiness, spawn, failure and shutdown."""

import socket
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from dojo.adapters.agents import LocalAgentHost
from dojo.domain.catalog import Agent, Curriculum, Display

SERVER_SCRIPT = r"""
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'{"name": "fake", "skills": []}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
"""


class CardHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = b'{"name": "fake", "skills": []}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        pass


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _curriculum(root: Path, agent: Agent) -> Curriculum:
    return Curriculum(
        id="example",
        title="Example",
        version="0.1.0",
        source="local",
        license="CC0-1.0",
        root=root,
        manifest_hash="0" * 64,
        topics=(),
        items=(),
        evaluators=(),
        display=Display(topic="Module", item="Exercise", outline="Path"),
        server=None,
        capabilities={},
        contracts=(),
        agents={"reviewer": agent},
    )


def _card_ready(port: int) -> bool:
    url = f"http://127.0.0.1:{port}/.well-known/agent-card.json"
    try:
        with urllib.request.urlopen(url, timeout=0.5) as response:
            return response.status == 200
    except OSError:
        return False


def test_a_declared_command_is_started_and_serves_its_card(tmp_path: Path) -> None:
    port = _free_port()
    agent = Agent(
        id="reviewer",
        url=f"http://127.0.0.1:{port}/",
        command=(sys.executable, "-c", SERVER_SCRIPT, str(port)),
    )
    host = LocalAgentHost({}, startup_timeout=10)

    assert host.ensure(_curriculum(tmp_path, agent)) is None
    assert _card_ready(port)

    host.stop()
    deadline = time.monotonic() + 5
    while _card_ready(port) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _card_ready(port)


def test_an_agent_that_exits_before_its_card_is_a_message(tmp_path: Path) -> None:
    port = _free_port()
    agent = Agent(
        id="reviewer",
        url=f"http://127.0.0.1:{port}/",
        command=(sys.executable, "-c", "print('boom'); raise SystemExit(3)"),
    )
    host = LocalAgentHost({}, startup_timeout=5)

    problem = host.ensure(_curriculum(tmp_path, agent))

    assert problem is not None
    assert "exited (3)" in problem
    assert "boom" in problem


def test_a_missing_command_never_spawns_anything(tmp_path: Path) -> None:
    agent = Agent(id="reviewer", url=f"http://127.0.0.1:{_free_port()}/")
    host = LocalAgentHost({})

    assert host.ensure(_curriculum(tmp_path, agent)) is None


def test_an_already_running_agent_is_left_alone(tmp_path: Path) -> None:
    port = _free_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), CardHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    agent = Agent(
        id="reviewer",
        url=f"http://127.0.0.1:{port}/",
        command=(sys.executable, "-c", "raise SystemExit(1)"),
    )
    host = LocalAgentHost({})
    try:
        assert host.ensure(_curriculum(tmp_path, agent)) is None
    finally:
        host.stop()
        server.shutdown()
        server.server_close()


def test_the_command_runs_in_the_curriculum_root(tmp_path: Path) -> None:
    port = _free_port()
    script = (
        "import pathlib, sys\n"
        "from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer\n"
        "class H(BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        body = b'{}'\n"
        "        self.send_response(200)\n"
        "        self.send_header('Content-Length', str(len(body)))\n"
        "        self.end_headers()\n"
        "        self.wfile.write(body)\n"
        "    def log_message(self, *args): pass\n"
        "assert pathlib.Path.cwd() == pathlib.Path(sys.argv[1])\n"
        "ThreadingHTTPServer(('127.0.0.1', int(sys.argv[2])), H).serve_forever()\n"
    )
    agent = Agent(
        id="reviewer",
        url=f"http://127.0.0.1:{port}/",
        command=(sys.executable, "-c", script, str(tmp_path), str(port)),
    )
    host = LocalAgentHost({}, startup_timeout=10)

    try:
        assert host.ensure(_curriculum(tmp_path, agent)) is None
    finally:
        host.stop()
