"""The model configuration page: the layers, the secrets and the write back."""

import pytest
import yaml

pytest.importorskip("fastapi")

from coderagent.config import writer  # noqa: E402
from coderagent.models import check, settings  # noqa: E402
from coderagent.paths import config_home  # noqa: E402
from coderagent.web.config_api import ENV_KEYS  # noqa: E402


@pytest.fixture(autouse=True)
def _no_model_in_the_environment(monkeypatch):
    """The environment of the user must not decide what the test expects."""
    monkeypatch.delenv("MSWEA_MODEL_NAME", raising=False)
    for name in ENV_KEYS.values():
        monkeypatch.delenv(name, raising=False)


def test_the_settings_are_written_to_the_user_file(make_client, tmp_path):
    client = make_client()
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("agent:\n  max_turns: 7\n", encoding="utf-8")

    response = client.put(
        "/api/config/model",
        json={
            "model_name": "deepseek/deepseek-flash",
            "api_base": "https://api.deepseek.com",
            "api_key": "sk-secret-value",
            "max_retries": 5,
        },
    )

    assert response.status_code == 200
    assert response.json()["path"] == str(user_file)
    written = user_file.read_text(encoding="utf-8")
    assert "deepseek/deepseek-flash" in written
    assert "sk-secret-value" in written
    assert "max_turns: 7" in written
    """The sections the page does not know about stay as they are."""


def test_the_project_file_is_never_written(make_client, tmp_path):
    client = make_client()

    client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash"})

    assert "model_name" not in (tmp_path / ".coderagent" / "config.yaml").read_text(encoding="utf-8")


def test_the_key_never_leaves_the_server(make_client):
    client = make_client()
    client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash", "api_key": "sk-secret-value"})

    view = client.get("/api/config").json()["model"]

    assert view["api_key_set"] is True
    assert view["api_key_hint"] == "********" + "sk-secret-value"[-4:]
    """The hint is the tail of the key. Written as a slice, so that no hook mistakes it for a typo."""
    assert "sk-secret-value" not in client.get("/api/config").text


def test_the_response_has_no_layers_of_the_configuration(make_client):
    """The page shows the settings, not where every one of them comes from."""
    client = make_client()
    client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash"})

    answer = client.get("/api/config").json()

    assert "sources" not in answer
    assert "layers" not in answer


def test_the_model_of_the_response_is_the_one_the_page_shows(make_client):
    client = make_client()
    client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash"})

    model = client.get("/api/config").json()["model"]

    assert sorted(model) == [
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


def test_the_provider_and_the_model_are_put_together_by_the_backend(make_client):
    client = make_client()

    client.put("/api/config/model", json={"provider": "openai", "model_name": "MiniMax-M2.7"})

    model = client.get("/api/config").json()["model"]
    assert model["model_name"] == "openai/MiniMax-M2.7"
    assert model["name_provider"] == "openai"
    assert model["model_part"] == "MiniMax-M2.7"


def test_the_page_offers_the_providers_to_choose_from(make_client):
    client = make_client()

    client.put("/api/config/model", json={"provider": "openai", "model_name": "MiniMax-M2.7"})

    providers = client.get("/api/config").json()["model"]["providers"]
    assert "openai" in providers
    assert "anthropic" in providers


def test_the_test_uses_the_provider_that_is_chosen(make_client):
    client = make_client()

    answer = client.post(
        "/api/config/model/test", json={"provider": "not-a-real-provider", "model_name": "nope"}
    ).json()

    assert answer["resolved"]["model_name"] == "not-a-real-provider/nope"


def test_a_model_that_does_not_work_is_reported_not_raised(make_client):
    client = make_client()

    response = client.post("/api/config/model/test", json={"model_name": "not-a-real-provider/nope"})

    assert response.status_code == 200
    assert response.json()["ok"] is False
    assert response.json()["error"]


def test_the_aliases_file_is_written_to_the_user_file(make_client):
    client = make_client()

    client.put("/api/config/model", json={"litellm_config": "~/.coderagent/litellm_config.yaml"})

    assert _user_file()["model"]["litellm_config"] == "~/.coderagent/litellm_config.yaml"


def _aliases_file(tmp_path, alias: str = "my-alias", model: str = "not-a-real-provider/nope") -> str:
    path = tmp_path / "litellm_config.yaml"
    path.write_text(
        f"model_list:\n  - model_name: {alias}\n    litellm_params:\n      model: {model}\n      api_base: https://x/v1\n",
        encoding="utf-8",
    )
    return str(path)


def test_the_test_says_which_model_the_alias_stands_for(make_client, tmp_path):
    client = make_client()
    path = _aliases_file(tmp_path)

    answer = client.post("/api/config/model/test", json={"model_name": "my-alias", "litellm_config": path}).json()

    assert answer["resolved"]["model_name"] == "not-a-real-provider/nope"
    assert answer["resolved"]["alias"] == "my-alias"
    assert answer["resolved"]["api_base"] == "https://x/v1"
    assert answer["file"]["ok"] is True
    assert answer["file"]["aliases"] == ["my-alias"]


def test_a_file_that_is_not_there_is_reported(make_client, tmp_path):
    client = make_client()

    answer = client.post(
        "/api/config/model/test", json={"model_name": "my-alias", "litellm_config": str(tmp_path / "nope.yaml")}
    ).json()

    assert answer["file"]["ok"] is False
    assert "does not exist" in answer["file"]["error"]


def test_a_name_that_is_not_an_alias_is_reported(make_client, tmp_path):
    client = make_client()
    path = _aliases_file(tmp_path)

    answer = client.post("/api/config/model/test", json={"model_name": "other", "litellm_config": path}).json()

    assert answer["file"]["ok"] is False
    assert "not one of the aliases" in answer["file"]["error"]


def test_the_endpoint_is_cut_at_the_v1():
    from coderagent_models.settings import api_base_of

    assert api_base_of("https://api.nengpa.com/v1/chat/completions") == "https://api.nengpa.com/v1"
    assert api_base_of("https://api.nengpa.com/v1/completions") == "https://api.nengpa.com/v1"
    assert api_base_of("https://api.nengpa.com/v1/") == "https://api.nengpa.com/v1"
    assert api_base_of("https://api.nengpa.com/v1") == "https://api.nengpa.com/v1"


def test_the_full_endpoint_is_written_cut(make_client):
    client = make_client()

    client.put("/api/config/model", json={"api_base": "https://api.nengpa.com/v1/chat/completions"})

    assert client.get("/api/config").json()["model"]["api_base"] == "https://api.nengpa.com/v1"


def test_the_test_panel_uses_the_key_of_the_settings_when_there_is_none(make_client, tmp_path):
    client = make_client()
    client.put("/api/config/model", json={"api_key": "sk-secret-value"})

    effective = settings.effective_model(tmp_path, {"model_name": "x/y"})

    assert effective["model_kwargs"]["api_key"] == "sk-secret-value"


def test_the_key_can_be_shown_in_the_page(make_client):
    client = make_client()
    client.put("/api/config/model", json={"api_key": "sk-secret-value"})

    answer = client.get("/api/config/model/key")

    assert answer.status_code == 200
    assert answer.json()["api_key"] == "sk-secret-value"


def test_the_key_needs_the_header_of_the_client(make_client):
    client = make_client()
    client.put("/api/config/model", json={"api_key": "sk-secret-value"})

    response = client.get("/api/config/model/key", headers={"X-Coder-Client": ""})

    assert response.status_code == 403


def test_the_aliases_file_is_the_source_of_the_address(make_client, tmp_path):
    """The address of the aliases file is not copied into the settings of the user."""
    client = make_client()
    path = _aliases_file(tmp_path)

    client.put("/api/config/model", json={"model_name": "my-alias", "litellm_config": path})

    assert "api_base" not in _user_file()["model"]


def test_the_address_of_the_user_wins_over_the_alias(make_client, tmp_path):
    client = make_client()
    path = _aliases_file(tmp_path)

    client.put(
        "/api/config/model", json={"model_name": "my-alias", "litellm_config": path, "api_base": "https://mine/v1"}
    )

    assert _user_file()["model"]["api_base"] == "https://mine/v1"


def test_the_key_of_the_alias_file_is_the_key_of_the_agent(make_client, tmp_path):
    path = tmp_path / "litellm_config.yaml"
    path.write_text(
        "model_list:\n  - model_name: my-alias\n    litellm_params:\n      model: x/y\n      api_key: sk-alias-value\n",
        encoding="utf-8",
    )
    client = make_client()
    client.put("/api/config/model", json={"model_name": "my-alias", "litellm_config": str(path)})

    assert client.get("/api/config/model/key").json()["api_key"] == "sk-alias-value"


def test_a_payload_without_a_key_keeps_the_one_that_is_set(make_client):
    client = make_client()
    client.put("/api/config/model", json={"api_key": "sk-secret-value"})

    client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash"})

    assert client.get("/api/config/model/key").json()["api_key"] == "sk-secret-value"


def test_the_key_of_the_environment_is_the_key_of_the_agent(make_client, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-env-value")
    client = make_client()
    client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash"})

    assert client.get("/api/config/model/key").json()["api_key"] == "sk-env-value"


def test_the_key_of_the_settings_wins_over_the_environment(make_client, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-env-value")
    client = make_client()
    client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash", "api_key": "sk-file-value"})

    assert client.get("/api/config/model/key").json()["api_key"] == "sk-file-value"


def test_the_page_says_the_key_is_set_when_it_comes_from_the_environment(make_client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env-value")
    client = make_client()
    client.put("/api/config/model", json={"model_name": "openai/MiniMax-M2.7"})

    view = client.get("/api/config").json()["model"]

    assert view["api_key_set"] is True
    assert view["api_key_hint"] == "********" + "sk-env-value"[-4:]


def test_the_test_panel_counts_the_key_of_the_environment(monkeypatch):
    """The panel of the test says which key is used: the one of the environment counts too."""
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-env-value")
    effective = {
        "model_name": "deepseek/deepseek-flash",
        "model_kwargs": {"api_base": "http://127.0.0.1:1/v1"},
    }

    report = check.test_connection(effective)

    assert report["resolved"]["api_key_set"] is True
    assert report["resolved"]["api_key_hint"] == "********" + "sk-env-value"[-4:]
    assert report["ok"] is False
    """Nothing listens on that port, so the call fails. The key is still the one of the environment."""


def test_the_alias_is_resolved_before_the_environment_is_asked(make_client, monkeypatch, tmp_path):
    """The alias points at a model of another provider, and that provider has the key."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env-value")
    path = _aliases_file(tmp_path, alias="my-alias", model="openai/MiniMax-M2.7")
    client = make_client()
    client.put("/api/config/model", json={"model_name": "my-alias", "litellm_config": path})

    assert client.get("/api/config/model/key").json()["api_key"] == "sk-env-value"


def test_a_provider_without_a_key_in_the_environment_has_no_key(make_client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env-value")
    client = make_client()
    client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash"})

    assert client.get("/api/config/model/key").json()["api_key"] == ""


def test_the_model_has_to_call_the_tools():
    from coderagent.models.check import check_tools
    from coderagent.testing.scripted_model import ScriptedModel

    call = {"id": "c1", "type": "function", "function": {"name": "ping", "arguments": "{}"}}
    assert check_tools(ScriptedModel([{"role": "assistant", "content": "", "tool_calls": [call]}]))["ok"] is True
    assert check_tools(ScriptedModel([{"role": "assistant", "content": "no tool"}]))["error"] == (
        "the model did not call the tool"
    )


def test_the_settings_page_offers_no_cache_control_mode(make_client):
    """The page has no cache control any more, so it can not offer one mini rejects."""
    from coderagent.compat import set_cache_control

    page = make_client().get("/settings").text
    assert "set-cache-control" not in page
    assert set_cache_control([], mode="default_end") == []


def test_the_thinking_budget_is_written_and_read_back(make_client):
    client = make_client()

    client.put("/api/config/model", json={"reasoning_effort": "high"})

    assert _user_file()["model"]["reasoning_effort"] == "high"


def test_a_thinking_budget_that_does_not_exist_is_refused(make_client):
    response = make_client().put("/api/config/model", json={"reasoning_effort": "huge"})

    assert response.status_code == 400
    assert "unknown reasoning effort" in response.json()["detail"]


def test_the_page_offers_no_levels_of_the_model(make_client):
    """The thinking budget and the verbosity are written in the file, not on the page."""
    page = make_client().get("/settings").text

    assert "reasoning-effort" not in page
    assert "verbosity" not in page


def test_the_page_offers_the_model_the_address_and_the_key(make_client):
    """The page keeps the five settings that decide which model is called."""
    page = make_client().get("/settings").text

    for field in ("model-provider", "model-name", "api-base", "api-key", "max-retries"):
        assert f'id="{field}"' in page
    for gone in ("litellm-config", "routing", "routing-rules", "model-kwargs", "review-model"):
        assert f'id="{gone}"' not in page


def test_the_page_picks_the_provider_and_the_model_apart(make_client):
    """The provider is one choice, the name is written: the backend puts them together."""
    page = make_client().get("/settings").text

    assert '<select id="model-provider">' in page
    assert '<input id="model-name"' in page


def test_the_page_has_no_second_panel_to_test_a_model(make_client):
    """The button of the model form tested the settings of the form, so a second panel was one too many."""
    page = make_client().get("/settings").text

    assert 'id="test-form"' not in page
    assert 'id="test-endpoint"' not in page
    assert 'id="layers"' not in page


def test_the_page_has_a_button_to_test_the_model(make_client):
    """The button tries the settings of the form out. It writes nothing."""
    page = make_client().get("/settings").text

    assert 'id="model-test"' in page
    assert 'id="model-test-result"' in page
    assert 'id="test-connection"' not in page


def test_the_settings_are_written_by_the_core(make_client, tmp_path):
    """The page does not write the file itself any more: the core does."""
    client = make_client()

    client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash"})

    assert writer.user_config_path() == config_home() / "config.yaml"
    assert settings.model_view(tmp_path)["model_name"] == "deepseek/deepseek-flash"


def test_the_verbosity_is_written_and_read_back(make_client):
    client = make_client()

    client.put("/api/config/model", json={"verbosity": "low"})

    assert _user_file()["model"]["verbosity"] == "low"


def test_a_verbosity_that_does_not_exist_is_refused(make_client):
    response = make_client().put("/api/config/model", json={"verbosity": "huge"})

    assert response.status_code == 400
    assert "unknown verbosity" in response.json()["detail"]


def test_a_purpose_that_does_not_exist_is_refused(make_client):
    """A purpose that names no model would answer with the model of the session."""
    response = make_client().put("/api/config/model", json={"routing": {"chep": "cheap/model"}})

    assert response.status_code == 400
    assert "unknown purpose 'chep'" in response.json()["detail"]


def test_a_rule_that_cannot_be_read_is_refused(make_client):
    response = make_client().put("/api/config/model", json={"routing_rules": [{"when": "calls >", "purpose": "cheap"}]})

    assert response.status_code == 400
    assert "not a condition" in response.json()["detail"]


def test_a_configuration_that_is_not_understood_is_reported(make_client):
    """A broken file of the user is the fault of the user, not of the server."""
    client = make_client()
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("permissions:\n  mode: dffault\n", encoding="utf-8")

    response = client.get("/api/config")

    assert response.status_code == 400
    assert "unknown permission mode 'dffault'" in response.json()["detail"]


def test_the_model_of_the_review_is_written_and_read_back(make_client):
    client = make_client()

    client.put("/api/config/model", json={"review_model": "anthropic/claude-sonnet-4-5"})

    assert _user_file()["model"]["review_model"] == "anthropic/claude-sonnet-4-5"


def test_an_empty_model_of_the_review_removes_it(make_client):
    client = make_client()
    client.put("/api/config/model", json={"review_model": "anthropic/claude-sonnet-4-5"})

    client.put("/api/config/model", json={"review_model": ""})

    assert "review_model" not in (_user_file().get("model") or {})


def _user_file() -> dict:
    """The configuration file of the user, as it is on the disk."""
    path = config_home() / "config.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


def test_the_defaults_are_not_written_to_the_user_file(make_client):
    """A setting that is the default must not be pinned: the default may change."""
    client = make_client()

    client.put(
        "/api/config/model",
        json={
            "model_name": "deepseek/deepseek-flash",
            "max_retries": 3,
            "set_cache_control": None,
            "routing": {},
            "routing_rules": [],
            "model_kwargs": {},
        },
    )

    assert _user_file()["model"] == {"model_name": "deepseek/deepseek-flash"}


def test_a_setting_that_differs_from_the_default_is_written(make_client):
    client = make_client()

    client.put("/api/config/model", json={"max_retries": 5, "set_cache_control": "default_end"})

    assert _user_file()["model"]["max_retries"] == 5
    assert _user_file()["model"]["set_cache_control"] == "default_end"


def test_a_pinned_default_is_dropped_when_the_setting_goes_back(make_client):
    """A file of an older version has the defaults written in it: they go away."""
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("model:\n  max_retries: 9\n", encoding="utf-8")
    client = make_client()

    client.put("/api/config/model", json={"max_retries": 3})

    assert "max_retries" not in (_user_file().get("model") or {})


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


def test_the_page_refuses_a_parameter_of_the_call(make_client):
    """The page may not write a file that the agent refuses to start with."""
    client = make_client()

    response = client.put(
        "/api/config/model", json={"model_name": "deepseek/deepseek-flash", "model_kwargs": {"model": "other/model"}}
    )

    assert response.status_code == 400
    assert "must not have 'model'" in response.json()["detail"]
    assert "model" not in _user_file()


def test_the_test_of_the_connection_reports_a_parameter_of_the_call(make_client):
    """The panel tries the form out without saving it: it must not crash either."""
    client = make_client()

    answer = client.post(
        "/api/config/model/test",
        json={"model_name": "deepseek/deepseek-flash", "model_kwargs": {"model": "other/model"}},
    ).json()

    assert answer["ok"] is False
    assert "must not have 'model'" in answer["error"]


def test_the_key_and_the_address_are_written_to_their_own_fields(make_client):
    client = make_client()

    client.put(
        "/api/config/model",
        json={"api_key": "sk-secret-value", "api_base": "https://api.nengpa.com/v1"},
    )

    written = yaml.safe_load((config_home() / "config.yaml").read_text(encoding="utf-8"))
    assert written["model"]["api_key"] == "sk-secret-value"
    assert written["model"]["api_base"] == "https://api.nengpa.com/v1"
    assert "model_kwargs" not in written["model"]


def test_the_old_place_of_the_key_is_moved_to_its_own_field(make_client):
    """The key used to live in `model_kwargs`: the file of the user is not left in the old shape."""
    client = make_client()
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("model:\n  model_kwargs:\n    api_key: sk-old\n", encoding="utf-8")

    client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash"})

    written = yaml.safe_load(user_file.read_text(encoding="utf-8"))
    assert written["model"]["api_key"] == "sk-old"
    assert "api_key" not in (written["model"].get("model_kwargs") or {})
    assert client.get("/api/config/model/key").json()["api_key"] == "sk-old"


def test_the_key_of_the_settings_wins_over_the_old_place(make_client):
    client = make_client()
    user_file = config_home() / "config.yaml"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text("model:\n  api_key: sk-new\n  model_kwargs:\n    api_key: sk-old\n", encoding="utf-8")

    assert client.get("/api/config/model/key").json()["api_key"] == "sk-new"


def test_the_settings_page_says_the_provider_of_the_model(make_client):
    client = make_client()
    client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash"})

    view = client.get("/api/config").json()["model"]

    assert view["provider"] == "deepseek"
    assert view["model_name"] == "deepseek/deepseek-flash"


def test_the_settings_page_says_where_the_key_comes_from(make_client, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-env-value")
    client = make_client()
    client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash"})

    view = client.get("/api/config").json()["model"]

    assert view["key_source"] == "env"
    assert view["key_env"] == "DEEPSEEK_API_KEY"


def test_the_test_panel_says_the_provider_of_the_model(make_client):
    client = make_client()

    answer = client.post(
        "/api/config/model/test", json={"model_name": "MiniMax-M2.7", "api_base": "https://api.nengpa.com/v1"}
    ).json()

    assert answer["resolved"]["provider"] == "openai"
    assert answer["resolved"]["model_name"] == "openai/MiniMax-M2.7"


def test_the_test_panel_says_where_the_key_comes_from(make_client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env-value")
    client = make_client()

    answer = client.post(
        "/api/config/model/test", json={"model_name": "MiniMax-M2.7", "api_base": "https://api.nengpa.com/v1"}
    ).json()

    assert answer["resolved"]["key_source"] == "env"
    assert answer["resolved"]["key_env"] == "OPENAI_API_KEY"


def test_the_state_of_the_model_layer_is_reported(make_client):
    """The layer says what it is: the versions, the keys, the files."""
    client = make_client()

    answer = client.get("/api/config/model/status").json()

    assert answer["package"]["name"] == "model-access"
    assert answer["package"]["version"]
    assert answer["python"]
    assert answer["model"]["api_key_set"] is False


def test_the_key_of_the_model_never_leaves_the_server_in_the_state(make_client):
    client = make_client()
    client.put("/api/config/model", json={"model_name": "deepseek/deepseek-flash", "api_key": "sk-secret-value"})

    answer = client.get("/api/config/model/status")

    assert answer.status_code == 200
    assert "sk-secret-value" not in answer.text
    assert answer.json()["model"]["api_key_set"] is True


def test_the_page_shows_the_state_of_the_model_layer(make_client):
    """The page tells the user whether the layer under it works."""
    page = make_client().get("/settings").text

    for field in ("layer-package", "layer-litellm", "layer-python", "layer-aliases", "layer-keys"):
        assert f'id="{field}"' in page
