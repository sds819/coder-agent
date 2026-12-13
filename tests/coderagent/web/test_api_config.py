"""The settings page of the coder: the permissions, the layer, and no model form."""

import pytest
import yaml

pytest.importorskip("fastapi")

from models_access import config as layer_config  # noqa: E402
from models_access.state import set_state  # noqa: E402

from coderagent.config import writer  # noqa: E402
from coderagent.paths import config_home  # noqa: E402
from coderagent.web.config_api import ENV_KEYS  # noqa: E402


@pytest.fixture(autouse=True)
def _no_model_in_the_environment(monkeypatch):
    """The environment of the user must not decide what the test expects."""
    monkeypatch.delenv("MSWEA_MODEL_NAME", raising=False)
    for name in ENV_KEYS.values():
        monkeypatch.delenv(name, raising=False)


def _user_file() -> dict:
    """The configuration file of the user, as it is on the disk."""
    path = config_home() / "config.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


def _layer_file() -> dict:
    """The settings of the model layer, as they are on the disk."""
    path = layer_config.settings_path()
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


# -- the permissions --------------------------------------------------------


def test_the_permission_defaults_are_not_written_to_the_user_file(make_client):
    client = make_client()

    client.put(
        "/api/config/permissions",
        json={"mode": "default", "network": "allow", "deny_paths": [], "include_dirs": []},
    )

    assert "permissions" not in _user_file()


def test_a_permission_that_differs_from_the_default_is_written(make_client):
    client = make_client()

    client.put("/api/config/permissions", json={"mode": "plan", "deny_paths": ["/etc"]})

    assert _user_file()["permissions"]["mode"] == "plan"
    assert _user_file()["permissions"]["deny_paths"] == ["/etc"]


def test_a_configuration_that_is_not_understood_is_reported(make_client):
    """A broken file of the user is the fault of the user, not of the server."""
    client = make_client()
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("permissions:\n  mode: dffault\n", encoding="utf-8")

    response = client.get("/api/config")

    assert response.status_code == 400
    assert "unknown permission mode 'dffault'" in response.json()["detail"]


def test_a_profile_that_does_not_exist_is_reported(make_client):
    """A profile that is not there is said in words, and the server keeps running."""
    client = make_client()
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("profile: nosuch\n", encoding="utf-8")

    response = client.get("/api/skills")

    assert response.status_code == 400
    assert "unknown profile" in response.json()["detail"]


def test_a_broken_file_is_reported_by_every_page(make_client):
    """Every page reads the configuration: a broken file is a mistake of the user everywhere."""
    client = make_client()
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("permissions:\n  mode: dffault\n", encoding="utf-8")

    response = client.get("/api/skills")

    assert response.status_code == 400
    assert "unknown permission mode 'dffault'" in response.json()["detail"]


# -- the model form is gone -------------------------------------------------


def test_the_page_has_no_form_for_the_model(make_client):
    """The settings of a model are written by the page of the layer, not by this one."""
    page = make_client().get("/settings").text

    for gone in ("model-form", "model-provider", "model-name", "api-base", "api-key", "max-retries", "model-test"):
        assert f'id="{gone}"' not in page


def test_the_page_points_at_the_page_of_the_layer(make_client):
    """The user has to know where the settings of the model live now."""
    page = make_client().get("/settings").text

    assert "model-access web" in page
    assert "~/.model-access/settings.yaml" in page


def test_the_endpoints_of_the_model_are_gone(make_client):
    """The agent does not write the settings of a model any more."""
    client = make_client()

    assert client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash"}).status_code == 404
    assert client.get("/api/config/model/key").status_code == 404
    assert client.post("/api/config/model/test", json={"model_name": "deepseek/deepseek-flash"}).status_code == 404


def test_the_page_offers_no_cache_control_mode(make_client):
    """The page has no cache control any more, so it can not offer one mini rejects."""
    from coderagent.compat import set_cache_control

    page = make_client().get("/settings").text
    assert "set-cache-control" not in page
    assert set_cache_control([], mode="default_end") == []


def test_the_page_offers_no_levels_of_the_model(make_client):
    """The thinking budget and the verbosity are written in the file, not on the page."""
    page = make_client().get("/settings").text

    assert "reasoning-effort" not in page
    assert "verbosity" not in page


# -- the state of the layer -------------------------------------------------


def test_the_state_of_the_model_layer_is_reported(make_client):
    """The layer says what it is: the versions, the keys, the files."""
    client = make_client()

    answer = client.get("/api/config/model/status").json()

    assert answer["package"]["name"] == "model-access"
    assert answer["package"]["version"]
    assert answer["python"]
    assert answer["model"]["api_key_set"] is False


def test_the_key_of_the_model_never_leaves_the_server_in_the_state(make_client):
    layer_config.write({"model_name": "deepseek/deepseek-flash", "api_key": "sk-secret-value"})
    client = make_client()

    answer = client.get("/api/config/model/status")

    assert answer.status_code == 200
    assert "sk-secret-value" not in answer.text
    assert answer.json()["model"]["api_key_set"] is True


def test_the_page_shows_the_state_of_the_model_layer(make_client):
    """The page tells the user whether the layer under it works."""
    page = make_client().get("/settings").text

    for field in ("layer-package", "layer-litellm", "layer-python", "layer-aliases", "layer-keys"):
        assert f'id="{field}"' in page


def test_the_page_shows_the_models_of_the_layer(make_client):
    page = make_client().get("/settings").text

    assert 'id="layer-models"' in page


def test_the_state_of_the_layer_names_every_model(make_client):
    """The layer knows more than one model: the report says which ones."""
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    client = make_client()

    answer = client.get("/api/config/model/status").json()

    assert [model["name"] for model in answer["models"]] == ["deepseek/deepseek-flash", "cheap"]
    assert answer["models"][1]["model_name"] == "deepseek/deepseek-chat"


def test_the_state_of_a_model_reaches_the_browser(make_client):
    """The page says whether the model answered the last time it was tried out."""
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    set_state("cheap", True)
    client = make_client()

    answer = client.get("/api/config/model/status").json()

    assert answer["models"][1]["state"] == "ok"


def test_a_model_that_was_never_tried_out_has_no_state(make_client):
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    client = make_client()

    answer = client.get("/api/config/model/status").json()

    assert answer["models"][1]["state"] == ""


def test_the_model_of_the_response_comes_from_the_file_of_the_layer(make_client):
    """The agent reads the settings of the model from the file of the layer."""
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    client = make_client()

    view = client.get("/api/config").json()["model"]

    assert view["model_name"] == "deepseek/deepseek-flash"
    assert view["provider"] == "deepseek"


def test_the_key_never_leaves_the_server(make_client):
    layer_config.write({"model_name": "deepseek/deepseek-flash", "api_key": "sk-secret-value"})
    client = make_client()

    view = client.get("/api/config").json()["model"]

    assert view["api_key_set"] is True
    assert view["api_key_hint"] == "********" + "sk-secret-value"[-4:]
    """The hint is the tail of the key. Written as a slice, so that no hook mistakes it for a typo."""
    assert "sk-secret-value" not in client.get("/api/config").text


def test_the_response_has_no_layers_of_the_configuration(make_client):
    """The page shows the settings, not where every one of them comes from."""
    client = make_client()

    answer = client.get("/api/config").json()

    assert "sources" not in answer
    assert "layers" not in answer


# -- the writing of the settings --------------------------------------------


def test_the_settings_of_the_model_are_written_to_the_file_of_the_layer(make_client):
    """The command line and the terminal interface write to the file of the layer."""
    writer.write_user_model({"model_name": "deepseek/deepseek-flash", "api_key": "sk-secret-value"})

    assert _layer_file()["model_name"] == "deepseek/deepseek-flash"
    assert _layer_file()["api_key"] == "sk-secret-value"
    assert "model" not in _user_file()


def test_the_settings_of_the_agent_are_written_to_the_file_of_the_user(make_client):
    """The routing is the business of the agent: it stays in the file of the user."""
    writer.write_user_model({"review_model": "anthropic/claude-sonnet-4-5"})

    assert _user_file()["model"]["review_model"] == "anthropic/claude-sonnet-4-5"
    assert "model_name" not in _layer_file()
