"""The configurations of the model layer: the list of them, and the one in effect."""

import yaml
from models_access import config as layer_config

from coderagent.config import writer
from coderagent.config.loader import load_config
from coderagent.models import layer
from coderagent.paths import config_home


def _model(tmp_path):
    """The model of a directory, as the agent reads it."""
    return load_config([], cwd=tmp_path).model


def _user_file() -> dict:
    """The configuration file of the user, as it is on the disk."""
    path = config_home() / "config.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


def _name_in_the_file_of_the_user(name: str) -> None:
    """The user names the model in the file of the user."""
    path = config_home() / "config.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"model:\n  model_name: {name}\n", encoding="utf-8")


def test_the_configurations_of_the_layer_are_listed(tmp_path):
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    configurations = layer.configurations(_model(tmp_path))

    assert [entry["name"] for entry in configurations] == ["deepseek/deepseek-flash", "cheap"]
    assert configurations[1]["model_name"] == "deepseek/deepseek-chat"


def test_the_list_never_holds_a_key(tmp_path):
    """The table says whether there is a key, never the key itself."""
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat", "api_key": "sk-secret-value"})

    configurations = layer.configurations(_model(tmp_path))
    cheap = next(entry for entry in configurations if entry["name"] == "cheap")
    """The table holds every configuration of the layer: the one of the layer may
    be there or not, so the one of the test is looked for by its name."""

    assert "sk-secret-value" not in str(configurations)
    assert cheap["api_key_set"] is True


def test_the_model_of_the_layer_is_the_one_in_effect_when_the_file_names_none(tmp_path):
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    configurations = layer.configurations(_model(tmp_path))

    assert [entry["active"] for entry in configurations] == [True, False]


def test_the_configuration_the_file_of_the_agent_names_is_the_one_in_effect(tmp_path):
    """The agent names a configuration of the layer: that one is in effect."""
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    _name_in_the_file_of_the_user("cheap")

    configurations = layer.configurations(_model(tmp_path))

    assert layer.active_of(_model(tmp_path)) == "cheap"
    assert [entry["active"] for entry in configurations] == [False, True]


def test_a_name_the_layer_does_not_know_is_shown_all_the_same(tmp_path):
    """The model the agent calls is not lost silently: it is in the table."""
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    _name_in_the_file_of_the_user("other/model")

    configurations = layer.configurations(_model(tmp_path))

    assert [entry["name"] for entry in configurations] == ["deepseek/deepseek-flash", "other/model"]
    assert [entry["active"] for entry in configurations] == [False, True]


def test_the_choice_is_written_to_the_file_of_the_agent(tmp_path):
    """The layer keeps its file: the choice is a name in the file of the agent."""
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat", "api_key": "sk-cheap"})

    writer.write_user_model("cheap")

    assert _user_file()["model"]["model_name"] == "cheap"
    assert layer_config.read()["model_name"] == "deepseek/deepseek-flash"
    assert layer_config.read().get("api_key", "") == ""


def test_the_choice_keeps_the_other_sections_of_the_file_of_the_user():
    writer.write_user_capability("deepseek/deepseek-chat", "image", True)

    writer.write_user_model("cheap")

    model = _user_file()["model"]
    assert model["model_name"] == "cheap"
    assert model["capabilities"] == {"deepseek/deepseek-chat": {"image": True}}


def test_the_model_of_the_layer_is_not_a_configuration_of_the_registry(tmp_path):
    """The model of the layer is the model itself: the registry has none of it."""
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    configurations = layer.configurations(_model(tmp_path))

    assert [entry["source"] for entry in configurations] == ["session", "registry"]
