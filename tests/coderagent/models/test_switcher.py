"""The relay of cc-switch and the run of the agent: the same model."""

import json

import pytest

from coderagent.config.loader import load_config
from coderagent_models import switcher


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home with the files of cc-switch in it."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    return tmp_path


def test_the_model_of_the_switcher_is_the_model_of_the_run(home, monkeypatch):
    path = home / ".claude"
    path.mkdir(parents=True, exist_ok=True)
    (path / "settings.json").write_text(
        json.dumps({"env": {"ANTHROPIC_BASE_URL": "https://relay.test/anthropic", "ANTHROPIC_MODEL": "MiniMax-M2.7"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("MSWEA_CODER_HOME", str(home / "coder"))
    monkeypatch.delenv("MSWEA_MODEL_NAME", raising=False)

    switcher.apply()

    assert load_config([], cwd=home).model.model_name == "anthropic/MiniMax-M2.7"
