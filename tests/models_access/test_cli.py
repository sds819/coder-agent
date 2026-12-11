"""The command of the model layer: what it prints, and what it returns."""

import json

from models_access import config
from models_access.cli import main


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
