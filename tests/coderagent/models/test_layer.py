"""The configurations of the model layer: the list of them, and the choice of one."""

import pytest
from models_access import config as layer_config
from models_access.paths import model_home

from coderagent.config.loader import load_config
from coderagent.models import layer


def _layer_file() -> dict:
    """The file of the settings of the layer, as it is on the disk."""
    import yaml

    path = model_home() / "settings.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


def _model(tmp_path):
    """The model of a directory, as the agent reads it."""
    return load_config([], cwd=tmp_path).model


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

    assert "sk-secret-value" not in str(configurations)
    assert configurations[1]["api_key_set"] is True


def test_the_configuration_that_is_in_effect_is_marked(tmp_path):
    layer_config.write({"model_name": "deepseek/deepseek-chat"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    assert layer.active_of(_model(tmp_path)) == "cheap"


def test_the_model_of_the_session_is_the_one_in_effect_when_no_configuration_is(tmp_path):
    """No configuration names the model: the model of the session is the one in effect."""
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    configurations = layer.configurations(_model(tmp_path))

    assert [entry["active"] for entry in configurations] == [True, False]


def test_a_configuration_is_in_effect_before_the_model_of_the_session(tmp_path):
    layer_config.write({"model_name": "deepseek/deepseek-chat"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    configurations = layer.configurations(_model(tmp_path))

    assert [entry["active"] for entry in configurations] == [False, True]


def test_no_configuration_is_in_effect_when_the_file_names_another_model(tmp_path):
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    assert layer.active_of(_model(tmp_path)) == ""


def test_a_configuration_becomes_the_one_in_effect(tmp_path):
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat", "api_key": "sk-cheap"})

    layer.activate("cheap")

    assert _layer_file()["model_name"] == "deepseek/deepseek-chat"
    assert _layer_file()["api_key"] == "sk-cheap"
    assert layer.active_of(_model(tmp_path)) == "cheap"


def test_the_registry_of_the_layer_is_kept(tmp_path):
    """The choice writes the top of the file: the registry stays as it is."""
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    layer.activate("cheap")

    assert _layer_file()["models"] == {"cheap": {"model_name": "deepseek/deepseek-chat"}}


def test_a_configuration_that_is_not_there_is_refused():
    with pytest.raises(ValueError, match="no configuration named 'nope'"):
        layer.activate("nope")


def test_the_model_of_the_session_can_be_made_the_one_in_effect(tmp_path, monkeypatch):
    """The model of the session is not a configuration: it may still be written down."""
    monkeypatch.delenv("MSWEA_MODEL_NAME", raising=False)
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    layer.activate("anthropic/claude-sonnet-4-5", _model(tmp_path))

    assert _layer_file()["model_name"] == "anthropic/claude-sonnet-4-5"


def test_a_model_that_is_not_the_model_of_the_session_is_refused(tmp_path):
    with pytest.raises(ValueError, match="no configuration named 'other/model'"):
        layer.activate("other/model", _model(tmp_path))


def test_the_key_of_another_vendor_is_not_kept(tmp_path):
    """A key belongs to its vendor: the key of one is never sent to another."""
    layer_config.write({"model_name": "deepseek/deepseek-flash", "api_key": "sk-deepseek"})
    layer_config.write_model("other", {"model_name": "anthropic/claude-sonnet-4-5"})

    layer.activate("other")

    assert "api_key" not in _layer_file()


def test_the_key_of_the_same_vendor_is_kept(tmp_path):
    layer_config.write({"model_name": "deepseek/deepseek-flash", "api_key": "sk-deepseek"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    layer.activate("cheap")

    assert _layer_file()["api_key"] == "sk-deepseek"


def test_the_key_of_a_relay_is_kept(tmp_path):
    """A relay has one key for every model it serves."""
    layer_config.write(
        {"model_name": "deepseek/deepseek-flash", "api_key": "sk-relay", "api_base": "https://relay.example.com/v1"}
    )
    layer_config.write_model("cheap", {"model_name": "openai/gpt-4o"})

    layer.activate("cheap")

    assert _layer_file()["api_key"] == "sk-relay"
    assert _layer_file()["api_base"] == "https://relay.example.com/v1"


def test_the_key_of_the_configuration_wins(tmp_path):
    layer_config.write({"model_name": "deepseek/deepseek-flash", "api_key": "sk-deepseek"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat", "api_key": "sk-cheap"})

    layer.activate("cheap")

    assert _layer_file()["api_key"] == "sk-cheap"


def test_the_parameters_of_the_user_are_kept(tmp_path):
    """The parameters of the call belong to the user: a configuration adds to them."""
    layer_config.write({"model_name": "deepseek/deepseek-flash", "model_kwargs": {"temperature": 0.2}})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat", "model_kwargs": {"temperature": 0.7}})

    layer.activate("cheap")

    assert _layer_file()["model_kwargs"] == {"temperature": 0.7}
