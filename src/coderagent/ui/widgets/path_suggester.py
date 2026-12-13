"""Complete the path of a file when the user writes `@`."""

import asyncio
import os
import time
from pathlib import Path

from textual.suggester import Suggester

IGNORED = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "venv",
}
"""The directories that hold no file the user wants to mention."""

LISTED_FOR = 5.0
"""The seconds a list of files is used before it is made again."""

MAX_DEPTH = 4
"""How deep the walk goes. A file deeper than that is not mentioned by hand."""

MAX_FILES = 2000
"""How many files a list holds. The walk stops there, so a big tree stays quick."""


class PathSuggester(Suggester):
    """Suggests the path of a file when the user writes `@`.

    The suggestion is the whole input with the path filled in, because that is
    what the widget of textual expects.
    """

    def __init__(self, cwd: Path, max_depth: int = MAX_DEPTH, max_files: int = MAX_FILES) -> None:
        super().__init__(case_sensitive=True, use_cache=False)
        """The matching ignores the case, but the path that comes out keeps it."""
        self.cwd = Path(cwd)
        self.max_depth = max_depth
        self.max_files = max_files
        self._paths: list[str] = []
        self._listed = 0.0

    def paths(self) -> list[str]:
        """The files under the working directory, relative to it, the shallow ones first.

        The walk is bounded: it goes a few directories deep and stops after a
        few thousand files. A tree that is bigger than that is not written by
        hand anyway, and the walk must not keep the interface waiting.
        """
        if self._paths and time.time() - self._listed < LISTED_FOR:
            return self._paths
        found: list[str] = []
        for root, directories, names in os.walk(self.cwd, followlinks=False):
            directories[:] = [name for name in directories if name not in IGNORED and not name.startswith(".")]
            if len(Path(root).relative_to(self.cwd).parts) >= self.max_depth:
                directories[:] = []
            for name in names:
                found.append(Path(root, name).relative_to(self.cwd).as_posix())
                if len(found) >= self.max_files:
                    break
            if len(found) >= self.max_files:
                break
        self._paths = sorted(found, key=lambda path: (len(Path(path).parts), path))
        self._listed = time.time()
        return self._paths

    async def get_suggestion(self, value: str) -> str | None:
        """The input with the path after the last `@` completed."""
        at = value.rfind("@")
        if at < 0 or (at > 0 and not value[at - 1].isspace()):
            return None
        fragment = value[at + 1 :]
        if " " in fragment:
            return None
        for path in await asyncio.to_thread(self.paths):
            if path.casefold().startswith(fragment.casefold()):
                return value[: at + 1] + path
        return None
