"""A failed ``rg --version`` probe must not disable modified-order search for the process lifetime.

The capability verdict is cached per executable. When the probe itself fails (timed out under a
loaded host, interrupted), there is no version to judge, yet the "requires ripgrep 14" error used to
be cached anyway, so every later ``order="modified"`` search on that long-lived instance failed until
a restart, although the installed rg was new enough. Live: rg 15.x installed, the error appeared
only during gateway overload windows and persisted afterwards.
"""

from tools.file_operations import ShellFileOperations


class FlakyVersionEnvironment:
    is_local = False
    cwd = "/repo"

    def __init__(self):
        self.commands = []
        self.version_probes = 0

    def execute(self, command, **kwargs):
        self.commands.append(command)
        if command.startswith("test -e "):
            return {"output": "exists\n", "returncode": 0}
        if command.startswith("command -v rg"):
            return {"output": "/usr/bin/rg\n", "returncode": 0}
        if "--version" in command:
            self.version_probes += 1
            if self.version_probes == 1:
                return {"output": "\n[Command timed out after 10s]", "returncode": 124}
            return {"output": "ripgrep 15.1.0\n", "returncode": 0}
        if "--files" in command:
            return {"output": "/repo/one.py\n", "returncode": 0}
        return {"output": "", "returncode": 1}


def test_timed_out_version_probe_is_retried_on_the_next_search():
    env = FlakyVersionEnvironment()
    ops = ShellFileOperations(env)

    first = ops.search("*.py", path="/repo", target="files", order="modified")
    second = ops.search("*.py", path="/repo", target="files", order="modified")

    assert first.error  # no verdict could be reached on the first attempt
    assert second.error is None
    assert second.files == ["/repo/one.py"]
