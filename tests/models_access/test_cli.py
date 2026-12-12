"""The command of the model layer: what it prints, and what it returns."""

import json

from models_access import config
from models_access.cli import main
from models_access.state import set_state


def test_the_command_says_the_state_of_the_layer(capsys):
    main(["check", "--model", "gpt-4o"])

    printed = capsys.readouterr().out

    assert "package: model-access" in printed
    assert "model: openai/gpt-4o" in printed


def test_the_command_can_speak_json(capsys):
    main(["check", "--model", "gpt-4o", "--json"])

    assert json.loads(capsys.readouterr().out)["model"]["provider"] == "openai"


def test_a_model_without_a_key_is_not_usable(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    assert main(["check", "--model", "gpt-4o"]) == 1
    """The shell reads the code: the model cannot be called, so the check fails."""


def test_a_model_with_a_key_is_usable(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-value")

    assert main(["check", "--model", "gpt-4o"]) == 0


def test_a_file_of_aliases_that_is_not_there_fails_the_check(tmp_path):
    assert main(["check", "--aliases", str(tmp_path / "nope.yaml")]) == 1


def test_the_command_reads_the_settings_that_are_written_down(capsys):
    config.write({"model_name": "openai/gpt-4o"})

    main(["check"])

    assert "model: openai/gpt-4o" in capsys.readouterr().out


def test_the_model_of_the_command_wins_over_the_one_that_is_written_down(capsys):
    config.write({"model_name": "openai/gpt-4o"})

    main(["check", "--model", "claude-3-5-sonnet"])

    assert "model: anthropic/claude-3-5-sonnet" in capsys.readouterr().out
    """The name of the flag is the one of the user: the file keeps what it keeps."""


def test_the_models_of_the_layer_are_listed(capsys):
    config.write({"model_name": "openai/gpt-4o"})
    config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    main(["model"])

    printed = capsys.readouterr().out

    assert "cheap: deepseek/deepseek-chat" in printed
    assert "openai/gpt-4o" in printed


def test_the_list_of_the_models_says_the_state_of_each(capsys):
    """The state of a model is the answer of the last try-out of it."""
    config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    set_state("cheap", True)

    main(["model"])

    printed = capsys.readouterr().out

    assert "cheap: deepseek/deepseek-chat" in printed
    assert "ok" in printed.splitlines()[-1]


def test_a_model_of_the_registry_is_written_down(capsys):
    main(["model", "cheap", "--api-base", "https://api.deepseek.com", "--api-key", "sk-cheap"])

    assert config.models()["cheap"] == {"api_base": "https://api.deepseek.com", "api_key": "sk-cheap"}
    assert "the model cheap is written down" in capsys.readouterr().out


def test_a_model_of_the_registry_is_taken_away():
    config.write_model("cheap", {"api_key": "sk-cheap"})

    main(["model", "cheap", "--delete"])

    assert "cheap" not in config.models()


def test_a_model_of_the_registry_keeps_the_fields_that_are_not_given():
    config.write_model("cheap", {"api_base": "https://api.deepseek.com", "api_key": "sk-cheap"})

    main(["model", "cheap", "--api-key", "sk-new"])

    assert config.models()["cheap"] == {"api_base": "https://api.deepseek.com", "api_key": "sk-new"}


def test_the_check_of_a_model_of_the_registry_uses_its_own_address(capsys):
    config.write({"model_name": "openai/gpt-4o", "api_base": "https://relay.test/openai"})
    config.write_model(
        "cheap",
        {"model_name": "deepseek/deepseek-chat", "api_base": "https://api.deepseek.com", "api_key": "sk-cheap"},
    )

    main(["check", "--model", "cheap"])

    printed = capsys.readouterr().out

    assert "model: deepseek/deepseek-chat" in printed
    assert "api base: https://api.deepseek.com" in printed
    """The model of another vendor does not go to the relay of the session."""
