"""Where the coding agent keeps its configuration and session data.

The home of the user is here, because the model access layer needs it too:
the file of the aliases of litellm lives in it. The rule of the package is
that it does not import the coding agent, so the home is defined here and
re-exported by `coderagent.paths`.
"""

import os
from pathlib import Path


def config_home() -> Path:
    """Root of the coder agent's user-level data. Overridable via `MSWEA_CODER_HOME`."""
    home = os.getenv("MSWEA_CODER_HOME")
    return Path(home) if home else Path.home() / ".coderagent"
