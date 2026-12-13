"""Where the coding agent keeps its configuration and session data."""

import os
from pathlib import Path

from models_access.paths import config_home, model_home


def global_env_file() -> Path:
    """The file with the keys of the models. The same one mini-swe-agent uses."""
    from platformdirs import user_config_dir

    return Path(os.getenv("MSWEA_GLOBAL_CONFIG_DIR") or user_config_dir("mini-swe-agent")) / ".env"


def load_global_env() -> None:
    """Load the keys of the models into the environment.

    The keys of the models are in the environment, and they come from the files
    of the user: the file of the model layer, the file of the coding agent and
    the one of mini-swe-agent. The ones that are already in the environment
    win, and the file of the model layer wins over the file of the coding
    agent. Last comes cc-switch, the program that switches the relay of a
    client: what it has selected fills the gaps, and overwrites nothing.
    """
    from dotenv import load_dotenv

    for path in (model_home() / ".env", config_home() / ".env", global_env_file()):
        if path.is_file():
            load_dotenv(dotenv_path=path, override=False)

    from models_access.env import load_env

    load_env()
    """The file of the model layer and the relay of cc-switch."""


__all__ = ["config_home", "global_env_file", "load_global_env"]
