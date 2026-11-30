"""A gateway's own bootstrap command line is parsed once, not on every liveness probe.

The cron profile gate probes gateway liveness for every served profile on every tick, and each
probe maps the gateway's multi-KB inline bootstrap argv back to its entry point. Parsing it is
quadratic regex work that holds the GIL (measured live: 0.14-0.4 s per parse, ~6 s per tick on a
15-profile host), stalling the event loop. A process's command line never changes.
"""

from __future__ import annotations

import shlex

import gateway.status_inline_source as sis
from gateway.status_inline_source import inline_bootstrap_argv

PY = "/opt/venv/bin/python3"


def _space_split_gateway_cmdline() -> list[str]:
    from scripts.build.launchers import posix_launcher

    script = posix_launcher("hermes", "hermes_cli.main:main", python="tools/python/bin/python3",
                            repo="hermes-agent", site="venv/lib/python3.14/site-packages", target="linux-x64")
    exec_line = next(line for line in script.splitlines() if line.startswith("exec "))
    _, _python, *launch, _args = shlex.split(exec_line)
    return " ".join([PY, *launch, "gateway", "run"]).split(" ")


def test_repeated_probes_of_one_command_line_parse_it_once(monkeypatch):
    sis._inline_bootstrap_argv.cache_clear()
    calls = []
    real = sis._bootstrap_entry
    monkeypatch.setattr(sis, "_bootstrap_entry", lambda *a: calls.append(1) or real(*a))
    tokens = _space_split_gateway_cmdline()

    first = inline_bootstrap_argv(tokens)
    parses = len(calls)
    for _ in range(5):
        assert inline_bootstrap_argv(list(tokens)) == first

    assert first == [PY, "-m", "hermes_cli.main", "gateway", "run"]
    assert parses > 0 and len(calls) == parses


def test_callers_cannot_corrupt_the_memoised_result():
    sis._inline_bootstrap_argv.cache_clear()
    tokens = _space_split_gateway_cmdline()
    inline_bootstrap_argv(tokens).append("--mutated")
    assert inline_bootstrap_argv(tokens) == [PY, "-m", "hermes_cli.main", "gateway", "run"]
