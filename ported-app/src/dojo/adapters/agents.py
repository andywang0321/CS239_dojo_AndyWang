"""Start and supervise the local A2A agents a curriculum declares.

An agent with a ``command`` is launched in the curriculum root and becomes ready when its
card is served. A reachable agent is left alone; only processes this host started are
stopped when dojo exits. A failure is a message, never a crash: enrollment keeps the
installed files and a session continues without the advisory review.
"""

import contextlib
import os
import signal
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import IO

from policy_port.adapter import observed, agent_subprocess as subprocess

from dojo.domain.catalog import Agent, Curriculum

CARD_PATH = ".well-known/agent-card.json"
PROBE_TIMEOUT_SECONDS = 0.5
DEFAULT_STARTUP_TIMEOUT_SECONDS = 60.0
STOP_TIMEOUT_SECONDS = 5.0
_MAX_OUTPUT = 2_000


class LocalAgentHost:
    """The `AgentHost` port over local child processes and HTTP card probes."""

    def __init__(
        self,
        env: Mapping[str, str] | None = None,
        *,
        startup_timeout: float = DEFAULT_STARTUP_TIMEOUT_SECONDS,
    ) -> None:
        self._env = {**os.environ, **dict(env or {})}
        self._startup_timeout = startup_timeout
        self._processes: list[tuple[subprocess.Popen[str], IO[str]]] = []

    def ensure(self, curriculum: Curriculum) -> str | None:
        for agent in curriculum.agents.values():
            if agent.command is None or _card_ready(agent.url):
                continue
            problem = self._start(agent, curriculum.root)
            if problem is not None:
                return problem
        return None

    def stop(self) -> None:
        processes, self._processes = self._processes, []
        for process, log in processes:
            _terminate(process)
            log.close()

    @observed
    def _start(self, agent: Agent, root: Path) -> str | None:
        command = list(agent.command or ())
        if not command:
            return f"A2A agent {agent.id!r} declares an empty command"
        log = tempfile.TemporaryFile(mode="w+", encoding="utf-8")  # noqa: SIM115
        try:
            process = subprocess.Popen(
                command,
                cwd=root,
                env=self._env,
                stdout=log,
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
            )
        except OSError as exc:
            log.close()
            return f"cannot start A2A agent {agent.id!r}: {exc}"
        self._processes.append((process, log))
        deadline = time.monotonic() + self._startup_timeout
        while time.monotonic() < deadline:
            if process.poll() is not None:
                return (
                    f"A2A agent {agent.id!r} exited ({process.returncode}) before serving "
                    f"its card: {_output(log)}"
                )
            if _card_ready(agent.url):
                return None
            time.sleep(0.1)
        _terminate(process)
        self._processes.remove((process, log))
        log.close()
        return (
            f"A2A agent {agent.id!r} did not serve its card at {agent.url} within "
            f"{self._startup_timeout:g}s"
        )


def _card_ready(url: str) -> bool:
    card = urllib.parse.urljoin(url.rstrip("/") + "/", CARD_PATH)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(card, timeout=PROBE_TIMEOUT_SECONDS) as response:
            return response.status == 200
    except OSError, ValueError, urllib.error.URLError:
        return False


def _terminate(process: subprocess.Popen[str]) -> None:
    """Signal the process group, so a `uv run` child cannot outlive its supervisor."""
    _signal(process, signal.SIGTERM)
    try:
        process.wait(timeout=STOP_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        _signal(process, signal.SIGKILL)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=STOP_TIMEOUT_SECONDS)


def _signal(process: subprocess.Popen[str], number: int) -> None:
    if hasattr(os, "killpg"):
        try:
            os.killpg(process.pid, number)
            return
        except ProcessLookupError:
            return
    with contextlib.suppress(ProcessLookupError):
        process.send_signal(number)


def _output(log: IO[str]) -> str:
    log.flush()
    log.seek(0)
    lines = [line for line in log.read().splitlines() if line.strip()]
    tail = "\n".join(lines[-20:])
    return tail[-_MAX_OUTPUT:] if tail else "(no output)"
