"""The litellm module, imported on demand."""

import importlib.metadata
import os
import sys
import threading
from functools import cache

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "true")
"""litellm fetches the price table from GitHub while it is imported: seconds of waiting,
and a failure behind a firewall. The copy it ships with is good enough.

The guard belongs here, where litellm is imported: a system that takes this
package alone must not pay for the fetch either."""


@cache
def litellm_module():
    """litellm, imported on demand.

    Importing litellm takes about two seconds, and most commands never call a model.
    """
    import litellm

    litellm.suppress_debug_info = True
    """litellm prints banners to stdout, which would break the machine-readable output."""
    return litellm


def litellm_loaded() -> bool:
    """Whether litellm is imported already.

    The questions that litellm answers are cheap once it is there: they are
    expensive before, because the import takes seconds.
    """
    return "litellm" in sys.modules


def litellm_version() -> dict:
    """The version of litellm, read from the metadata of the wheel.

    The metadata says which version is installed without importing it: the
    import is the expensive part, and the version is a cheap question.
    """
    try:
        return {"installed": True, "version": importlib.metadata.version("litellm")}
    except importlib.metadata.PackageNotFoundError:
        """A litellm that was vendored in has no metadata: it is there, but nobody knows how old it is."""
        return {"installed": False, "version": ""}


def warm_up_litellm() -> None:
    """Import litellm in the background.

    A program that waits for the user has time to spare: the import happens while
    the user reads and types, and the first call does not wait for it.
    """

    def load() -> None:
        try:
            litellm_module()
        except Exception:
            """The call that needs litellm reports the failure; here it would only be noise."""

    threading.Thread(target=load, daemon=True).start()
