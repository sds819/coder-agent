"""The diagnosis of the model layer: what it says, and what it does not say."""

import json

from models_access.diagnose import Settings, status, text


def test_the_state_of_the_layer_is_reported():
    report = status(Settings(model_name="gpt-4o"))

    assert report["package"]["name"] == "model-access"
    assert report["package"]["version"]
    assert report["python"]
    assert report["litellm"]["installed"] is True
    assert report["model"]["provider"] == "openai"
    assert report["model"]["model_name"] == "openai/gpt-4o"


def test_a_key_is_never_in_the_report(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-value")

    report = status(Settings(model_name="gpt-4o"))

    assert report["model"]["api_key_set"] is True
    assert report["model"]["key_source"] == "env"
    assert report["model"]["key_env"] == "OPENAI_API_KEY"
    assert "sk-secret-value" not in json.dumps(report)
    """The report says that there is a key and where it comes from, never what it is."""


def test_the_keys_of_the_environment_are_named(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-value")

    report = status()

    assert "openai" in [key["provider"] for key in report["keys"]]
    assert [key["env"] for key in report["keys"] if key["provider"] == "openai"] == ["OPENAI_API_KEY"]


def test_the_file_of_the_aliases_is_reported(tmp_path):
    file = tmp_path / "aliases.yaml"
    file.write_text("model_list:\n  - model_name: fast\n", encoding="utf-8")

    report = status(Settings(model_name="fast", litellm_config=str(file)))

    assert report["aliases"]["ok"] is True
    assert report["aliases"]["aliases"] == ["fast"]


def test_a_file_of_aliases_that_is_not_there_is_reported(tmp_path):
    report = status(Settings(litellm_config=str(tmp_path / "nope.yaml")))

    assert report["aliases"]["ok"] is False
    assert "does not exist" in report["aliases"]["error"]


def test_the_text_of_the_report_says_the_versions():
    lines = text(status(Settings(model_name="gpt-4o"))).splitlines()

    assert lines[0].startswith("package: model-access ")
    assert lines[1].startswith("python: ")
    assert lines[2].startswith("litellm: ")
    assert "model: openai/gpt-4o" in lines


def test_the_models_of_the_registry_are_reported():
    report = status(Settings(model_name="gpt-4o", models={"cheap": {"model_name": "deepseek/deepseek-chat"}}))

    models = report["models"]

    assert models[0]["name"] == "gpt-4o"
    assert models[0]["source"] == "session"
    assert models[1]["name"] == "cheap"
    assert models[1]["model_name"] == "deepseek/deepseek-chat"
    assert models[1]["source"] == "registry"


def test_the_address_of_a_model_of_the_registry_is_the_one_it_has():
    report = status(
        Settings(
            model_name="gpt-4o",
            api_base="https://relay.test/openai",
            api_key="sk-session",
            models={"cheap": {"api_base": "https://api.deepseek.com", "api_key": "sk-cheap"}},
        )
    )

    cheap = report["models"][1]

    assert cheap["api_base"] == "https://api.deepseek.com"
    assert cheap["api_key_set"] is True
    assert cheap["key_source"] == "settings"


def test_a_key_of_a_model_is_never_in_the_report():
    report = status(Settings(model_name="gpt-4o", models={"cheap": {"api_key": "sk-cheap-secret"}}))

    assert report["models"][1]["api_key_set"] is True
    assert "sk-cheap-secret" not in json.dumps(report)


def test_the_text_of_the_report_says_every_model():
    lines = text(status(Settings(model_name="gpt-4o", models={"cheap": {"model_name": "deepseek/chat"}}))).splitlines()

    assert "models:" in lines
    assert any(line.startswith("  cheap: deepseek/chat") for line in lines)
