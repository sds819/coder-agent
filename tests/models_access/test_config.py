"""The settings of the layer: the file that keeps them."""

from pathlib import Path

import yaml

from models_access import config
from models_access.paths import model_home


def _file() -> dict:
    """The file of the settings, as it is on the disk."""
    path = model_home() / "settings.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


def test_the_settings_are_written_to_the_file_of_the_layer():
    path = config.write({"model_name": "openai/gpt-4o", "api_base": "https://api.openai.com/v1"})

    assert path == model_home() / "settings.yaml"
    assert _file() == {"model_name": "openai/gpt-4o", "api_base": "https://api.openai.com/v1"}


def test_a_file_that_is_not_there_is_empty():
    assert config.read() == {}


def test_only_the_settings_of_the_layer_are_read():
    """The routing of the purposes belongs to the system that takes the layer."""
    path = model_home() / "settings.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("model_name: openai/gpt-4o\nrouting:\n  main: other/model\n", encoding="utf-8")

    assert config.read() == {"model_name": "openai/gpt-4o"}


def test_a_number_that_is_not_a_number_is_not_a_setting():
    path = model_home() / "settings.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("max_retries: many\n", encoding="utf-8")

    assert config.read() == {}


def test_the_provider_and_the_model_are_put_together():
    config.write({"provider": "openai", "model_name": "gpt-4o"})

    assert _file()["model_name"] == "openai/gpt-4o"


def test_a_name_without_a_provider_keeps_its_own():
    config.write({"provider": "", "model_name": "gpt-4o"})

    assert _file()["model_name"] == "gpt-4o"


def test_an_alias_keeps_its_own_name(tmp_path):
    """The file of the aliases knows the model by that name: the provider does not change it."""
    aliases = tmp_path / "litellm_config.yaml"
    aliases.write_text(
        "model_list:\n  - model_name: my-alias\n    litellm_params:\n      model: openai/gpt-4o\n",
        encoding="utf-8",
    )
    config.write({"provider": "anthropic", "model_name": "my-alias", "litellm_config": str(aliases)})

    assert _file()["model_name"] == "my-alias"


def test_the_address_is_cut_at_the_v1():
    config.write({"api_base": "https://api.nengpa.com/v1/chat/completions"})

    assert _file()["api_base"] == "https://api.nengpa.com/v1"


def test_an_empty_key_takes_the_key_away():
    config.write({"api_key": "sk-secret-value"})

    config.write({"api_key": ""})

    assert "api_key" not in _file()


def test_a_key_that_is_not_given_keeps_the_one_that_is_set():
    config.write({"api_key": "sk-secret-value"})

    config.write({"model_name": "openai/gpt-4o"})

    assert _file()["api_key"] == "sk-secret-value"


def test_a_setting_that_is_the_default_is_not_written():
    """The default may change: the user who never touched it must get the new one."""
    config.write({"max_retries": 3})

    assert "max_retries" not in _file()


def test_a_setting_that_is_not_the_default_is_written():
    config.write({"max_retries": 0})

    assert _file()["max_retries"] == 0


def test_the_settings_of_the_file_are_the_settings_of_the_layer():
    config.write({"model_name": "openai/gpt-4o", "api_key": "sk-secret-value", "max_retries": 5})

    settings = config.settings()

    assert settings.model_name == "openai/gpt-4o"
    assert settings.api_key == "sk-secret-value"
    assert settings.max_retries == 5


def test_a_file_that_is_not_there_gives_the_default_of_the_layer():
    assert config.settings().max_retries == 3


def test_the_settings_live_in_the_home_of_the_layer(monkeypatch):
    """The layer stands on its own: its files live in a home of their own."""
    monkeypatch.delenv("MSWEA_CODER_HOME", raising=False)
    monkeypatch.delenv("MSWEA_MODEL_HOME", raising=False)

    assert config.settings_path() == Path.home() / ".model-access" / "settings.yaml"


def test_the_home_of_the_layer_may_be_named(monkeypatch, tmp_path):
    monkeypatch.setenv("MSWEA_MODEL_HOME", str(tmp_path / "layer"))

    assert config.settings_path() == tmp_path / "layer" / "settings.yaml"


def test_the_home_of_the_coder_wins_when_it_is_named(monkeypatch, tmp_path):
    """One switch moves everything of the user to one place."""
    monkeypatch.setenv("MSWEA_CODER_HOME", str(tmp_path / "coder"))

    assert config.settings_path() == tmp_path / "coder" / "settings.yaml"


def test_a_model_of_the_registry_is_written_down():
    config.write_model("cheap", {"api_key": "sk-cheap", "api_base": "https://api.deepseek.com"})

    assert config.models() == {"cheap": {"api_key": "sk-cheap", "api_base": "https://api.deepseek.com"}}


def test_a_model_that_is_not_given_keeps_what_it_has():
    config.write_model("cheap", {"api_key": "sk-cheap"})

    config.write_model("cheap", {"max_retries": 5})

    assert config.models()["cheap"] == {"api_key": "sk-cheap", "max_retries": 5}


def test_an_empty_field_takes_the_field_away():
    """The model has no address of its own: it does not take the one of the session."""
    config.write_model("cheap", {"api_key": "sk-cheap", "api_base": "https://api.deepseek.com"})

    config.write_model("cheap", {"api_base": ""})

    assert config.models()["cheap"] == {"api_key": "sk-cheap", "api_base": ""}


def test_a_model_is_taken_away():
    config.write_model("cheap", {"api_key": "sk-cheap"})

    config.delete_model("cheap")

    assert config.models() == {}
    assert "models" not in _file()


def test_writing_the_model_of_the_session_keeps_the_registry():
    """The file of the layer is its own: the registry is not lost when the model changes."""
    config.write_model("cheap", {"api_key": "sk-cheap"})

    config.write({"model_name": "openai/gpt-4o"})

    assert config.models() == {"cheap": {"api_key": "sk-cheap"}}
    assert _file()["model_name"] == "openai/gpt-4o"


def test_a_field_that_is_not_one_of_the_model_is_not_read():
    path = model_home() / "settings.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("models:\n  cheap:\n    api_key: sk-cheap\n    routing: main\n", encoding="utf-8")

    assert config.models() == {"cheap": {"api_key": "sk-cheap"}}


def test_a_model_that_is_not_a_mapping_is_not_a_model():
    path = model_home() / "settings.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("models:\n  cheap: sk-cheap\n", encoding="utf-8")

    assert config.models() == {}


def test_the_address_of_a_model_is_cut_at_the_v1():
    config.write_model("cheap", {"api_base": "https://api.deepseek.com/v1/chat/completions"})

    assert config.models()["cheap"]["api_base"] == "https://api.deepseek.com/v1"


def test_a_number_that_is_not_a_number_is_not_a_setting():
    config.write_model("cheap", {"max_retries": "many"})

    assert config.models() == {}
