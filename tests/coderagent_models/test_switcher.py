"""cc-switch: the relay it has selected, and who wins."""

import json
import os

import pytest

from coderagent.config.loader import load_config
from coderagent.config.schema import ModelConfig
from coderagent.models import settings
from coderagent_models import switcher
from coderagent_models.provider import env_base


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home with the files of cc-switch in it."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    return tmp_path


def _claude(home, env: dict) -> None:
    path = home / ".claude"
    path.mkdir(parents=True, exist_ok=True)
    (path / "settings.json").write_text(json.dumps({"env": env}), encoding="utf-8")


def _codex(home, body: str) -> None:
    path = home / ".codex"
    path.mkdir(parents=True, exist_ok=True)
    (path / "config.toml").write_text(body, encoding="utf-8")


def _codex_auth(home, body: dict) -> None:
    path = home / ".codex"
    path.mkdir(parents=True, exist_ok=True)
    (path / "auth.json").write_text(json.dumps(body), encoding="utf-8")


def test_the_files_of_claude_code_are_read(home):
    _claude(home, {"ANTHROPIC_BASE_URL": "https://relay.test/anthropic", "ANTHROPIC_AUTH_TOKEN": "sk-the-key"})

    assert switcher.claude() == {
        "ANTHROPIC_BASE_URL": "https://relay.test/anthropic",
        "ANTHROPIC_API_KEY": "sk-the-key",
    }


def test_the_file_of_codex_is_read(home):
    _codex(
        home,
        'model_provider = "custom"\n\n[model_providers.custom]\n'
        'base_url = "https://relay.test/v1"\nexperimental_bearer_token = "sk-the-key"\n',
    )

    assert switcher.codex() == {
        "OPENAI_API_BASE": "https://relay.test/v1",
        "OPENAI_API_KEY": "sk-the-key",
    }


def test_the_key_of_codex_is_read_from_its_own_file(home):
    _codex(home, 'model_provider = "custom"\n\n[model_providers.custom]\nbase_url = "https://relay.test/v1"\n')
    _codex_auth(home, {"OPENAI_API_KEY": "sk-the-key"})

    assert switcher.codex() == {
        "OPENAI_API_BASE": "https://relay.test/v1",
        "OPENAI_API_KEY": "sk-the-key",
    }


def test_the_model_of_the_entry_of_claude_is_read(home):
    _claude(
        home,
        {"ANTHROPIC_BASE_URL": "https://relay.test/anthropic", "ANTHROPIC_MODEL": "MiniMax-M2.7"},
    )

    assert switcher.model_name() == "anthropic/MiniMax-M2.7"


def test_the_model_of_the_entry_of_codex_is_read(home):
    _codex(
        home,
        'model = "gpt-5"\nmodel_provider = "custom"\n\n[model_providers.custom]\nbase_url = "https://relay.test/v1"\n',
    )

    assert switcher.model_name() == "openai/gpt-5"


def test_the_entry_of_claude_is_followed_first(home):
    _claude(home, {"ANTHROPIC_BASE_URL": "https://relay.test/anthropic", "ANTHROPIC_MODEL": "MiniMax-M2.7"})
    _codex(
        home,
        'model = "gpt-5"\nmodel_provider = "custom"\n\n[model_providers.custom]\nbase_url = "https://relay.test/v1"\n',
    )

    assert switcher.model_name() == "anthropic/MiniMax-M2.7"


def test_an_entry_without_a_model_is_not_followed(home):
    _claude(home, {"ANTHROPIC_BASE_URL": "https://relay.test/anthropic"})
    _codex(
        home,
        'model = "gpt-5"\nmodel_provider = "custom"\n\n[model_providers.custom]\nbase_url = "https://relay.test/v1"\n',
    )

    assert switcher.model_name() == "openai/gpt-5"


def test_the_model_of_the_switcher_fills_the_gap_of_the_environment(home, monkeypatch):
    _claude(home, {"ANTHROPIC_BASE_URL": "https://relay.test/anthropic", "ANTHROPIC_MODEL": "MiniMax-M2.7"})
    monkeypatch.delenv("MSWEA_MODEL_NAME", raising=False)

    switcher.apply()

    assert os.environ["MSWEA_MODEL_NAME"] == "anthropic/MiniMax-M2.7"


def test_the_model_of_the_user_wins_over_the_switcher(home, monkeypatch):
    _claude(home, {"ANTHROPIC_BASE_URL": "https://relay.test/anthropic", "ANTHROPIC_MODEL": "MiniMax-M2.7"})
    monkeypatch.setenv("MSWEA_MODEL_NAME", "anthropic/claude-sonnet-4-5")

    switcher.apply()

    assert os.environ["MSWEA_MODEL_NAME"] == "anthropic/claude-sonnet-4-5"


def test_the_model_of_the_switcher_is_the_model_of_the_run(home, monkeypatch):
    _claude(home, {"ANTHROPIC_BASE_URL": "https://relay.test/anthropic", "ANTHROPIC_MODEL": "MiniMax-M2.7"})
    monkeypatch.setenv("MSWEA_CODER_HOME", str(home / "coder"))
    monkeypatch.delenv("MSWEA_MODEL_NAME", raising=False)

    switcher.apply()

    assert load_config([], cwd=home).model.model_name == "anthropic/MiniMax-M2.7"


def test_a_home_without_the_files_has_no_entry(home):
    assert switcher.entries() == {}


def test_a_broken_file_is_not_an_error(home):
    _claude(home, {})
    (home / ".claude" / "settings.json").write_text("{not json", encoding="utf-8")

    assert switcher.claude() == {"ANTHROPIC_BASE_URL": "", "ANTHROPIC_API_KEY": ""}


def test_what_is_in_the_environment_wins(home, monkeypatch):
    _claude(home, {"ANTHROPIC_BASE_URL": "https://relay.test/anthropic", "ANTHROPIC_AUTH_TOKEN": "sk-the-key"})
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-the-key-of-the-shell")

    switcher.apply()

    assert os.environ["ANTHROPIC_API_KEY"] == "sk-the-key-of-the-shell"


def test_the_values_of_the_switcher_fill_the_gaps(home, monkeypatch):
    _claude(home, {"ANTHROPIC_BASE_URL": "https://relay.test/anthropic", "ANTHROPIC_AUTH_TOKEN": "sk-the-key"})
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    switcher.apply()

    assert os.environ["ANTHROPIC_API_KEY"] == "sk-the-key"
    assert env_base("anthropic/claude-sonnet-4-5") == "https://relay.test/anthropic"


def test_the_two_protocols_have_their_own_endpoint(home, monkeypatch):
    _codex(home, 'model_provider = "custom"\n\n[model_providers.custom]\nbase_url = "https://relay.test/v1"\n')
    monkeypatch.delenv("OPENAI_API_BASE", raising=False)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)

    switcher.apply()

    assert env_base("openai/MiniMax-M3") == "https://relay.test/v1"
    assert env_base("anthropic/claude-sonnet-4-5") == ""


def test_the_configuration_wins_over_the_switcher(monkeypatch):
    monkeypatch.setenv("OPENAI_API_BASE", "https://relay.test/v1")

    effective = settings.effective_of(ModelConfig(model_name="openai/MiniMax-M3", api_base="https://mine.test/v1"), {})

    assert effective["model_kwargs"]["api_base"] == "https://mine.test/v1"


def test_the_switcher_fills_the_gap_of_the_configuration(monkeypatch):
    monkeypatch.setenv("OPENAI_API_BASE", "https://relay.test/v1")

    effective = settings.effective_of(ModelConfig(model_name="openai/MiniMax-M3"), {})

    assert effective["model_kwargs"]["api_base"] == "https://relay.test/v1"


def test_a_bare_name_takes_the_endpoint_of_the_switcher(home, monkeypatch):
    _codex(
        home,
        'model_provider = "custom"\n\n[model_providers.custom]\n'
        'base_url = "https://relay.test/v1"\nexperimental_bearer_token = "sk-the-key"\n',
    )
    monkeypatch.delenv("OPENAI_API_BASE", raising=False)
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)

    switcher.apply()

    effective = settings.effective_of(ModelConfig(model_name="MiniMax-M2.7"), {})

    assert effective["model_name"] == "openai/MiniMax-M2.7"
    assert effective["model_kwargs"]["api_base"] == "https://relay.test/v1"
