"""The processes of the commands: how their output is read and how they are stopped."""

import os
import signal
import subprocess

MAX_OUTPUT = 8 * 1024 * 1024
"""The bytes of the output of a command that are kept. More than this goes away."""

CHUNK = 65536
"""How much of the output is read at a time."""


class BoundedOutput:
    """The output of a command, with a ceiling.

    A command may print more than the memory of the machine holds: the head
    and the tail of the output are kept, and the middle is dropped.
    """

    def __init__(self, limit: int = MAX_OUTPUT) -> None:
        self.limit = limit
        self.head: list[bytes] = []
        self.tail: list[bytes] = []

    def add(self, chunk: bytes) -> None:
        """Add what the command printed."""
        half = self.limit // 2
        if self._size(self.head) < half:
            self.head.append(chunk)
            return
        self.tail.append(chunk)
        while self._size(self.tail) > half and len(self.tail) > 1:
            self.tail.pop(0)

    def text(self) -> str:
        """The output as it is shown: the head and the tail, and a note between them."""
        head = b"".join(self.head).decode("utf-8", "replace")
        tail = b"".join(self.tail).decode("utf-8", "replace")
        if not tail:
            return head
        return f"{head}\n... [the middle of the output is not shown] ...\n{tail}"

    @staticmethod
    def _size(parts: list[bytes]) -> int:
        return sum(len(part) for part in parts)


def drain(process: subprocess.Popen, output: BoundedOutput) -> None:
    """Read what the command prints, until it ends.

    The pipe is read while the command runs, so the command never waits for a
    pipe that nobody reads, and the memory of the agent stays bounded.
    """
    read = getattr(process.stdout, "read1", process.stdout.read)
    while True:
        chunk = read(CHUNK)
        if not chunk:
            return
        output.add(chunk)


def kill_tree(process: subprocess.Popen, force: bool = True) -> None:
    """Stop a command and the children it started.

    On Windows the children of a command do not die with it, so `taskkill`
    walks the tree of the processes. Windows has no polite way to do that:
    the tree is killed at once, and `force` says nothing there.
    """
    if os.name == "posix":
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL if force else signal.SIGTERM)
        except ProcessLookupError:
            """The command ended by itself between the check and the kill."""
            return
        return
    subprocess.run(
        ["taskkill", "/T", "/F", "/PID", str(process.pid)],
        capture_output=True,
        check=False,
    )
    """The taskkill of a process that is gone is not a problem."""
