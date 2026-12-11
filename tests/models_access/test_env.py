"""The keys of the models: the files of the user, and cc-switch."""

import json
import os

import pytest

from models_access import switcher
from models_access.env import load_env
from models_access.paths import config_home, model_home


@pytest.fixture(autouse=True)
def _the_home_of_the_layer(tmp_path, monkeypatch):
    """The layer has a home of its own, apart from the one of the coder."""
    monkeypatch.setenv("MSWEA_MODEL_HOME", str(tmp_path / "model"))


@pytest.fixture(autouse=True)
def _no_key_in_the_shell(monkeypatch):
    """The shell of the user may have a key: the tests do not."""
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "MSWEA_MODEL_NAME"):
        monkeypatch.delenv(name, raising=False)


def test_the_key_of_the_file_of_the_layer_is_in_the_environment():
    model_home().mkdir(parents=True, exist_ok=True)
    (model_home() / ".env").write_text("ANTHROPIC_API_KEY=sk-the-key\n", encoding="utf-8")

    load_env()

    assert os.environ["ANTHROPIC_API_KEY"] == "sk-the-key"


def test_the_key_of_the_file_of_the_coder_is_in_the_environment():
    """The layer knows where the coding agent keeps its files."""
    config_home().mkdir(parents=True, exist_ok=True)
    (config_home() / ".env").write_text("ANTHROPIC_API_KEY=sk-the-key-of-the-coder\n", encoding="utf-8")

    load_env()

    assert os.environ["ANTHROPIC_API_KEY"] == "sk-the-key-of-the-coder"


def test_the_relay_of_cc_switch_is_in_the_environment(monkeypatch, tmp_path):
    """What cc-switch has selected fills the gaps of the environment."""
    settings = tmp_path / "settings.json"
    settings.write_text(
        json.dumps({"env": {"ANTHROPIC_AUTH_TOKEN": "sk-the-relay", "ANTHROPIC_BASE_URL": "https://relay.test"}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(switcher, "CLAUDE_SETTINGS", settings)

    load_env()

    assert os.environ["ANTHROPIC_API_KEY"] == "sk-the-relay"
    assert os.environ["ANTHROPIC_BASE_URL"] == "https://relay.test"


def test_the_shell_of_the_user_wins_over_the_files(monkeypatch):
    """The key that is already in the environment is the one of the user."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-the-shell")
    model_home().mkdir(parents=True, exist_ok=True)
    (model_home() / ".env").write_text("ANTHROPIC_API_KEY=sk-the-file\n", encoding="utf-8")

    load_env()

    assert os.environ["ANTHROPIC_API_KEY"] == "sk-the-shell"


def test_a_file_that_is_not_there_is_no_key():
    load_env()

    assert "ANTHROPIC_API_KEY" not in os.environ
