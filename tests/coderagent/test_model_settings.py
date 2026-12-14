"""The settings of the model: the file of the layer, the view and the try-out."""

import pytest
import yaml
from models_access import config as layer_config
from models_access.paths import model_home
from models_access.provider import PROVIDERS
from models_access.settings import view_text

from coderagent.config import writer
from coderagent.config.loader import load_config
from coderagent.models import check, settings
from coderagent.paths import config_home
from coderagent.run import build_model


@pytest.fixture(autouse=True)
def _no_model_in_the_environment(monkeypatch):
    """The environment of the user must not decide what the test expects."""
    monkeypatch.delenv("MSWEA_MODEL_NAME", raising=False)
    for name in PROVIDERS.values():
        monkeypatch.delenv(name, raising=False)


def _user_file() -> dict:
    """The configuration file of the user, as it is on the disk."""
    path = config_home() / "config.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


def _layer_file() -> dict:
    """The file of the settings of the layer, as it is on the disk."""
    path = model_home() / "settings.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


def test_the_agent_writes_no_settings_of_a_model():
    """The settings of a model belong to the layer: the agent writes none of them."""
    layer_config.write({"model_name": "other/model"})

    writer.write_user_capability("deepseek/deepseek-flash", "image", True)

    assert _layer_file()["model_name"] == "other/model"
    assert "model_name" not in _user_file().get("model", {})


def test_the_file_of_the_user_keeps_the_sections_that_are_not_about_the_model():
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("agent:\n  max_turns: 7\n", encoding="utf-8")

    writer.write_user_capability("deepseek/deepseek-flash", "image", True)

    assert _user_file()["agent"]["max_turns"] == 7


def test_the_name_of_the_model_comes_from_the_file_of_the_user(tmp_path):
    """The agent names the model: the settings of it stay with the layer."""
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("model:\n  model_name: other/model\n", encoding="utf-8")

    layer_config.write({"model_name": "deepseek/deepseek-flash", "api_key": "sk-layer"})

    view = settings.model_view(tmp_path)
    assert view["model_name"] == "other/model"
    assert view["api_key_set"] is True


def test_the_model_of_the_layer_is_the_one_in_effect_when_the_file_names_none(tmp_path):
    layer_config.write({"model_name": "deepseek/deepseek-flash"})

    assert load_config([], cwd=tmp_path).model.model_name == "deepseek/deepseek-flash"


def test_a_configuration_of_the_layer_is_resolved_into_its_own_settings(tmp_path):
    """The name in the file of the agent is a configuration: the layer says what it is."""
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("model:\n  model_name: cheap\n", encoding="utf-8")

    layer_config.write({"model_name": "deepseek/deepseek-flash", "api_key": "sk-layer"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat", "api_key": "sk-cheap"})

    view = settings.model_view(tmp_path)
    assert view["model_name"] == "deepseek/deepseek-chat"
    assert view["api_key_hint"] == "********heap"


def test_the_model_the_agent_calls_is_the_configuration_the_file_names(tmp_path):
    """The name in the file of the agent is resolved when the model is called."""
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("model:\n  model_name: cheap\n", encoding="utf-8")

    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    assert build_model(load_config([], cwd=tmp_path)).model_name == "deepseek/deepseek-chat"


def test_a_project_does_not_name_the_model(tmp_path):
    """A project does not say what the model of the user takes."""
    project = tmp_path / ".coderagent" / "config.yaml"
    project.parent.mkdir(parents=True, exist_ok=True)
    project.write_text("model:\n  model_name: other/model\n", encoding="utf-8")

    layer_config.write({"model_name": "deepseek/deepseek-flash"})

    assert load_config([], cwd=tmp_path).model.model_name == "deepseek/deepseek-flash"


def test_the_command_line_names_the_model(tmp_path):
    layer_config.write({"model_name": "deepseek/deepseek-flash"})

    assert load_config(["model.model_name=other/model"], cwd=tmp_path).model.model_name == "other/model"


def test_the_routing_stays_in_the_file_of_the_user(tmp_path):
    """The routing of the purposes belongs to the agent, not to the layer."""
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("model:\n  routing:\n    cheap: other/model\n", encoding="utf-8")

    assert load_config([], cwd=tmp_path).model.routing == {"cheap": "other/model"}
    assert "routing" not in _layer_file()


def test_the_path_that_is_given_is_the_file_of_the_user():
    """A setting of the agent alone is written to the file of the user."""
    path = writer.write_user_capability("deepseek/deepseek-flash", "image", True)

    assert path == config_home() / "config.yaml"
    assert _user_file()["model"]["capabilities"] == {"deepseek/deepseek-flash": {"image": True}}


def test_what_a_model_takes_is_written_to_the_user_file():
    writer.write_user_capability("openai/MiniMax-M3", "image", True)

    assert _user_file()["model"]["capabilities"] == {"openai/MiniMax-M3": {"image": True}}


def test_what_a_model_takes_is_added_to_the_settings_that_are_there():
    layer_config.write({"model_name": "openai/MiniMax-M3"})
    writer.write_user_capability("openai/MiniMax-M3", "image", False)

    model = _user_file()["model"]
    assert model["capabilities"] == {"openai/MiniMax-M3": {"image": False}}
    assert _layer_file()["model_name"] == "openai/MiniMax-M3"


def test_the_routing_is_written_to_the_file_of_the_user():
    """The routing is the business of the agent: it stays in the file of the user."""
    writer.write_user_routing({"cheap": "deepseek/deepseek-chat"}, "deepseek/deepseek-chat", ["deepseek/deepseek-chat"])

    assert _user_file()["model"]["routing"] == {"cheap": "deepseek/deepseek-chat"}
    assert _user_file()["model"]["review_model"] == "deepseek/deepseek-chat"


def test_a_model_that_the_layer_does_not_know_is_refused():
    """The routing is a choice among the configurations of the layer."""
    with pytest.raises(ValueError, match="not a configuration of the model layer"):
        writer.write_user_routing({"cheap": "other/model"}, "", ["deepseek/deepseek-chat"])


def test_a_purpose_that_the_agent_does_not_know_is_refused():
    with pytest.raises(ValueError, match="unknown purpose 'nope'"):
        writer.write_user_routing({"nope": "deepseek/deepseek-chat"}, "", ["deepseek/deepseek-chat"])


def test_an_empty_routing_is_not_written():
    writer.write_user_routing({}, "", [])

    assert "model" not in _user_file()


def test_the_routing_keeps_the_capabilities_of_the_models():
    writer.write_user_capability("openai/MiniMax-M3", "image", True)

    writer.write_user_routing({"cheap": "deepseek/deepseek-chat"}, "", ["deepseek/deepseek-chat"])

    model = _user_file()["model"]
    assert model["capabilities"] == {"openai/MiniMax-M3": {"image": True}}
    assert model["routing"] == {"cheap": "deepseek/deepseek-chat"}


def test_the_view_shows_the_settings_of_the_page(tmp_path):
    view = settings.model_view(tmp_path)

    assert sorted(view) == [
        "api_base",
        "api_key_hint",
        "api_key_set",
        "key_env",
        "key_source",
        "max_retries",
        "model_name",
        "model_part",
        "name_provider",
        "provider",
        "providers",
    ]


def test_the_view_says_the_provider_that_is_written_in_the_name(tmp_path):
    layer_config.write({"model_name": "openai/MiniMax-M2.7"})

    view = settings.model_view(tmp_path)

    assert view["name_provider"] == "openai"
    assert view["model_part"] == "MiniMax-M2.7"
    assert view["provider"] == "openai"
    assert "openai" in view["providers"]


def test_the_view_says_that_no_provider_is_written_in_the_name(tmp_path):
    layer_config.write({"model_name": "MiniMax-M2.7"})

    view = settings.model_view(tmp_path)

    assert view["name_provider"] == ""
    assert view["model_part"] == "MiniMax-M2.7"


def test_the_try_out_uses_the_provider_that_is_chosen(tmp_path):
    effective = settings.effective_model(tmp_path, {"provider": "openai", "model_name": "MiniMax-M2.7"})

    assert effective["model_name"] == "openai/MiniMax-M2.7"


def test_the_view_says_the_provider_and_where_the_key_comes_from(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-env-value")
    layer_config.write({"model_name": "deepseek/deepseek-flash"})

    view = settings.model_view(tmp_path)

    assert view["provider"] == "deepseek"
    assert view["key_source"] == "env"
    assert view["key_env"] == "DEEPSEEK_API_KEY"
    assert view["api_key_set"] is True
    assert view["api_key_hint"] == "********" + "sk-env-value"[-4:]


def test_the_try_out_never_writes():
    """The try-out says whether the settings work; the writing is a step of its own."""
    report = check.test_connection({"model_name": "not-a-real-provider/nope", "model_kwargs": {}})

    assert report["ok"] is False
    assert not (model_home() / "settings.yaml").exists()


def test_the_cache_control_of_the_layer_is_read_as_the_layer_writes_it(tmp_path):
    """The layer writes a yes: the agent asks for a mode."""
    layer_config.write({"model_name": "deepseek/deepseek-flash", "set_cache_control": True})

    assert load_config([], cwd=tmp_path).model.set_cache_control == "default_end"


def test_the_backend_of_a_model_takes_the_cache_control_of_the_registry(tmp_path):
    """The registry of the layer holds the mode of the marks: the backend wants it."""
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat", "set_cache_control": "default_end"})

    backend = settings.backend_of(load_config([], cwd=tmp_path).model, "cheap")

    assert backend.set_cache_control == "default_end"


def test_the_registry_of_the_layer_reaches_the_settings_of_the_agent(tmp_path):
    layer_config.write_model("cheap", {"api_key": "sk-cheap"})

    assert load_config([], cwd=tmp_path).model.models == {"cheap": {"api_key": "sk-cheap"}}


def test_the_registry_of_the_layer_wins_over_the_file_of_the_user(tmp_path):
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("model:\n  models:\n    cheap:\n      api_key: sk-user\n", encoding="utf-8")
    layer_config.write_model("cheap", {"api_key": "sk-layer"})

    assert load_config([], cwd=tmp_path).model.models == {"cheap": {"api_key": "sk-layer"}}


def test_the_view_text_says_the_key_and_the_file():
    text = view_text(
        {
            "model_name": "openai/MiniMax-M2.7",
            "provider": "openai",
            "api_base": "https://api.nengpa.com/v1",
            "api_key_set": True,
            "api_key_hint": "********abcd",
            "key_source": "env",
            "key_env": "OPENAI_API_KEY",
            "max_retries": 3,
        },
        "/home/x/.model-access/settings.yaml",
    )

    assert "model: openai/MiniMax-M2.7" in text
    assert "provider: openai" in text
    assert "api base: https://api.nengpa.com/v1" in text
    assert "the environment (OPENAI_API_KEY)" in text
    assert "file: /home/x/.model-access/settings.yaml" in text
