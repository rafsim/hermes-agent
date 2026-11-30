"""The kanban zombie reaper must reap only the workers the dispatcher spawned.

Embedded in the gateway, the dispatcher shares its process with terminal-tool shells,
MCP stdio servers and other children. A ``waitpid(-1)`` reaper stole their exit
statuses: ``subprocess`` then reports an exit it never saw as returncode 0, so a failing
command could read as success (live: gateway reaped a non-worker pid with no kanban
worker spawned since start).
"""

from __future__ import annotations

import signal
import subprocess
import sys
from pathlib import Path

import pytest

from hermes_cli import kanban_db as kb
from hermes_cli import kanban_db_dispatch as kbd
from tests.waiting import wait_until


def _is_zombie(pid: int) -> bool:
    try:
        status = Path(f"/proc/{pid}/status").read_text()
    except FileNotFoundError:
        return False
    return any(line.split()[1:2] == ["Z"] for line in status.splitlines() if line.startswith("State:"))


def _spawn_until_zombie(code_or_signal: str) -> subprocess.Popen:
    proc = subprocess.Popen([sys.executable, "-c", code_or_signal])
    wait_until(lambda: _is_zombie(proc.pid), what="child exited, not yet reaped")
    return proc


@pytest.mark.platforms("linux")
def test_reaper_leaves_foreign_children_and_their_exit_codes_alone():
    foreign = _spawn_until_zombie("raise SystemExit(3)")
    assert foreign.pid not in kbd.reap_worker_zombies()
    assert foreign.wait(timeout=5) == 3


@pytest.mark.platforms("linux")
def test_reaper_records_spawned_worker_exit_codes():
    worker = _spawn_until_zombie(f"raise SystemExit({kb.KANBAN_RATE_LIMIT_EXIT_CODE})")
    kbd._live_worker_procs[worker.pid] = worker
    assert kbd.reap_worker_zombies() == [worker.pid]
    assert kbd._classify_worker_exit(worker.pid) == ("rate_limited", kb.KANBAN_RATE_LIMIT_EXIT_CODE)
    assert kbd.reap_worker_zombies() == []


@pytest.mark.platforms("linux")
def test_reaper_classifies_signalled_worker():
    worker = _spawn_until_zombie("import os, signal; os.kill(os.getpid(), signal.SIGKILL)")
    kbd._live_worker_procs[worker.pid] = worker
    assert kbd.reap_worker_zombies() == [worker.pid]
    assert kbd._classify_worker_exit(worker.pid) == ("signaled", signal.SIGKILL)
