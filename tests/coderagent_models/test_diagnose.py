"""The diagnosis of the model layer: what it says, and what it does not say."""

import json

from coderagent_models.diagnose import Settings, status, text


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
