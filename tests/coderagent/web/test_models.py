"""The page of the models: the list of the layer, and the choice of one."""

from models_access import config as layer_config


def test_the_configurations_of_the_layer_are_listed(make_client):
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    answer = make_client().get("/api/config/models").json()

    assert [entry["name"] for entry in answer["models"]] == ["deepseek/deepseek-flash", "cheap"]
    assert answer["path"].endswith("settings.yaml")


def test_the_list_never_holds_a_key(make_client):
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat", "api_key": "sk-secret-value"})

    answer = make_client().get("/api/config/models")

    assert "sk-secret-value" not in answer.text


def test_the_configuration_that_is_in_effect_is_marked(make_client):
    layer_config.write({"model_name": "deepseek/deepseek-chat"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    answer = make_client().get("/api/config/models").json()

    assert answer["active"] == "cheap"
    assert [entry["active"] for entry in answer["models"]] == [False, True]


def test_a_configuration_becomes_the_one_in_effect(make_client):
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat", "api_key": "sk-cheap"})
    client = make_client()

    answer = client.put("/api/config/model/active", json={"name": "cheap"}).json()

    assert answer["active"] == "cheap"
    assert layer_config.read()["model_name"] == "deepseek/deepseek-chat"
    assert layer_config.read()["api_key"] == "sk-cheap"


def test_a_configuration_that_is_not_there_is_refused(make_client):
    client = make_client()

    response = client.put("/api/config/model/active", json={"name": "nope"})

    assert response.status_code == 400
    assert "nope" in response.json()["detail"]


def test_the_choice_needs_the_client_of_the_server(make_client):
    """A page somewhere else must not drive the agent."""
    client = make_client()
    client.headers.pop("X-Coder-Client", None)

    response = client.put("/api/config/model/active", json={"name": "cheap"})

    assert response.status_code == 403


def test_the_page_shows_the_list(make_client):
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    client = make_client()

    page = client.get("/models").text

    assert "models-list" in page
    assert "/api/config/models" in client.get("/static/app.js").text
