"""The settings of a model, as the access layer sees them.

The access layer works on a model that is described, not on one that is read
from a file of the agent. These tests say that a plain description is enough.
"""

import pytest

from models_access.settings import (
    api_base_of,
    effective_for,
    effective_of,
    hint,
    key_source,
    model_view_of,
    view_text,
)
from tests.models_access.models import Model


@pytest.fixture(autouse=True)
def _no_key_in_the_environment(monkeypatch):
    """The environment of the user must not decide what the test expects."""
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_BASE"):
        monkeypatch.delenv(name, raising=False)


def test_the_address_of_the_provider_loses_the_path_of_the_call():
    assert api_base_of("https://api.example.com/v1/chat/completions") == "https://api.example.com/v1"
    assert api_base_of("https://api.example.com/v1/") == "https://api.example.com/v1"
    assert api_base_of("https://api.example.com/v1") == "https://api.example.com/v1"


def test_the_provider_and_the_model_are_put_together():
    effective = effective_of(Model(model_name="MiniMax-M2.7"), {"provider": "openai"})

    assert effective["model_name"] == "openai/MiniMax-M2.7"
    assert effective["requested"] == "openai/MiniMax-M2.7"
    assert effective["provider"] == "openai"


def test_a_name_that_says_its_provider_is_left_alone():
    effective = effective_of(Model(model_name="deepseek/deepseek-flash"), {})

    assert effective["model_name"] == "deepseek/deepseek-flash"
    assert effective["provider"] == "deepseek"


def test_the_key_of_the_settings_wins_over_the_one_of_the_environment(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-from-the-environment")

    effective = effective_of(Model(model_name="openai/MiniMax-M3", api_key="sk-from-the-settings"), {})

    assert effective["model_kwargs"]["api_key"] == "sk-from-the-settings"


def test_the_key_of_the_settings_wins_over_the_old_place_of_the_kwargs():
    effective = effective_of(Model(model_name="openai/MiniMax-M3", model_kwargs={"api_key": "sk-old"}), {})

    assert effective["model_kwargs"]["api_key"] == "sk-old"
    """The field of its own is only used when it says something."""


def test_an_empty_override_removes_the_key():
    effective = effective_of(Model(model_name="openai/MiniMax-M3", api_key="sk-the-key"), {"api_key": ""})

    assert "api_key" not in effective["model_kwargs"]


def test_the_address_of_the_environment_is_used_when_the_settings_are_silent(monkeypatch):
    monkeypatch.setenv("OPENAI_API_BASE", "https://relay.test/v1")

    effective = effective_of(Model(model_name="openai/MiniMax-M3"), {})

    assert effective["model_kwargs"]["api_base"] == "https://relay.test/v1"


def test_the_settings_of_the_model_win_over_the_address_of_the_environment(monkeypatch):
    monkeypatch.setenv("OPENAI_API_BASE", "https://relay.test/v1")

    effective = effective_of(Model(model_name="openai/MiniMax-M3", api_base="https://mine.test/v1"), {})

    assert effective["model_kwargs"]["api_base"] == "https://mine.test/v1"


def test_the_view_says_the_provider_and_where_the_key_comes_from(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-env-value")

    view = model_view_of(Model(model_name="deepseek/deepseek-flash"))

    assert view["provider"] == "deepseek"
    assert view["key_source"] == "env"
    assert view["key_env"] == "DEEPSEEK_API_KEY"
    assert view["api_key_set"] is True
    assert view["api_key_hint"] == "********" + "sk-env-value"[-4:]


def test_the_view_says_where_the_key_of_the_settings_comes_from():
    view = model_view_of(Model(model_name="openai/MiniMax-M3", api_key="sk-the-key"))

    assert view["key_source"] == "settings"
    assert view["api_key_set"] is True


def test_the_view_says_that_no_key_is_set():
    view = model_view_of(Model(model_name="openai/MiniMax-M3"))

    assert view["api_key_set"] is False
    assert view["key_source"] == ""


def test_a_hint_of_a_secret_shows_only_its_tail():
    assert hint("sk-secret-value") == "********alue"
    assert hint("abc") == "********"
    assert hint("") == ""


def test_the_source_of_a_key_is_the_settings_or_the_environment():
    assert key_source("sk-the-key", "openai") == "settings"
    assert key_source("", "openai") == ""
    """The environment has no key of this provider in this test."""


def test_the_text_of_the_view_says_the_model_and_the_file():
    text = view_text(
        {
            "model_name": "openai/MiniMax-M2.7",
            "provider": "openai",
            "api_base": "https://api.example.com/v1",
            "api_key_set": True,
            "api_key_hint": "********abcd",
            "key_source": "env",
            "key_env": "OPENAI_API_KEY",
            "max_retries": 3,
        },
        "/home/x/.coderagent/config.yaml",
    )

    assert "model: openai/MiniMax-M2.7" in text
    assert "provider: openai" in text
    assert "api base: https://api.example.com/v1" in text
    assert "the environment (OPENAI_API_KEY)" in text
    assert "file: /home/x/.coderagent/config.yaml" in text


def test_the_text_of_the_view_says_that_no_key_is_set():
    text = view_text({"model_name": "openai/MiniMax-M2.7", "provider": "openai"})

    assert "api key: not set" in text


def test_a_model_of_the_registry_keeps_the_settings_of_the_session():
    """What the entry does not say, the session says."""
    effective = effective_for(
        "cheap",
        Model(model_name="openai/MiniMax-M3", api_base="https://relay.test/v1", api_key="sk-session"),
        {"api_key": "sk-cheap"},
    )

    assert effective["model_kwargs"]["api_key"] == "sk-cheap"
    assert effective["model_kwargs"]["api_base"] == "https://relay.test/v1"


def test_a_model_of_the_registry_has_the_address_and_the_key_of_its_own():
    """The model of another vendor must not be sent to the relay of the session."""
    effective = effective_for(
        "deepseek/deepseek-chat",
        Model(model_name="anthropic/MiniMax-M2.7", api_base="https://relay.test/anthropic", api_key="sk-session"),
        {"api_base": "https://api.deepseek.com", "api_key": "sk-deepseek"},
    )

    assert effective["model_name"] == "deepseek/deepseek-chat"
    assert effective["model_kwargs"]["api_base"] == "https://api.deepseek.com"
    assert effective["model_kwargs"]["api_key"] == "sk-deepseek"


def test_a_model_that_is_not_in_the_registry_keeps_the_settings_of_the_session():
    effective = effective_for(
        "openai/MiniMax-M3",
        Model(model_name="anthropic/MiniMax-M2.7", api_base="https://relay.test/anthropic", api_key="sk-session"),
    )

    assert effective["model_kwargs"]["api_base"] == "https://relay.test/anthropic"
    assert effective["model_kwargs"]["api_key"] == "sk-session"


def test_an_entry_may_name_the_model_it_stands_for():
    effective = effective_for(
        "cheap", Model(model_name="openai/MiniMax-M3"), {"model_name": "deepseek/deepseek-chat"}
    )

    assert effective["model_name"] == "deepseek/deepseek-chat"
    assert effective["requested"] == "deepseek/deepseek-chat"


def test_the_effort_and_the_retries_of_an_entry_are_the_own_of_the_model():
    effective = effective_for(
        "cheap",
        Model(model_name="openai/MiniMax-M3", reasoning_effort="low", max_retries=3),
        {"reasoning_effort": "high", "max_retries": 7},
    )

    assert effective["reasoning_effort"] == "high"
    assert effective["max_retries"] == 7


def test_the_parameters_of_an_entry_are_the_own_of_the_model():
    effective = effective_for(
        "cheap",
        Model(model_name="openai/MiniMax-M3", model_kwargs={"temperature": 0.1, "max_tokens": 100}),
        {"model_kwargs": {"temperature": 0.9}},
    )

    assert effective["model_kwargs"]["temperature"] == 0.9
    assert effective["model_kwargs"]["max_tokens"] == 100


def test_an_entry_may_name_its_own_aliases(tmp_path):
    aliases = tmp_path / "aliases.yaml"
    aliases.write_text(
        "model_list:\n  - model_name: cheap\n    litellm_params:\n"
        "      model: deepseek/deepseek-chat\n      api_base: https://api.deepseek.com\n",
        encoding="utf-8",
    )

    effective = effective_for("cheap", Model(model_name="openai/MiniMax-M3"), {"litellm_config": str(aliases)})

    assert effective["model_name"] == "deepseek/deepseek-chat"
    assert effective["model_kwargs"]["api_base"] == "https://api.deepseek.com"


def test_an_empty_address_in_an_entry_takes_the_address_of_the_session_away():
    effective = effective_for(
        "cheap", Model(model_name="openai/MiniMax-M3", api_base="https://relay.test/v1"), {"api_base": ""}
    )

    assert "api_base" not in effective["model_kwargs"]
