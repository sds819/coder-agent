"""The page of the models: the list of the layer, and the choice of one."""

import yaml
from models_access import config as layer_config

from coderagent.config import writer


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
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    writer.write_user_model("cheap")

    answer = make_client().get("/api/config/models").json()

    assert answer["active"] == "cheap"
    assert [entry["active"] for entry in answer["models"]] == [False, True]


def test_a_configuration_becomes_the_one_in_effect(make_client):
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat", "api_key": "sk-cheap"})
    client = make_client()

    answer = client.put("/api/config/model/active", json={"name": "cheap"}).json()

    assert answer["active"] == "cheap"
    assert yaml.safe_load(writer.user_config_path().read_text(encoding="utf-8"))["model"]["model_name"] == "cheap"
    assert layer_config.read()["model_name"] == "deepseek/deepseek-flash"
    """The file of the layer is not written: the agent names a configuration of it."""


def test_a_configuration_that_is_not_there_is_refused(make_client):
    client = make_client()

    response = client.put("/api/config/model/active", json={"name": "nope"})

    assert response.status_code == 400
    assert "nope" in response.json()["detail"]


def test_the_model_of_the_layer_is_written_into_the_file_of_the_agent(make_client):
    """The model of the layer is not a configuration: choosing it names it."""
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    client = make_client()

    answer = client.put("/api/config/model/active", json={"name": "deepseek/deepseek-flash"}).json()

    assert answer["active"] == "deepseek/deepseek-flash"
    assert (
        yaml.safe_load(writer.user_config_path().read_text(encoding="utf-8"))["model"]["model_name"]
        == "deepseek/deepseek-flash"
    )
    assert layer_config.read()["model_name"] == "deepseek/deepseek-flash"


def test_the_model_of_the_layer_is_the_one_in_effect_when_no_configuration_is(make_client):
    """No configuration names the model: the model of the layer is the one in effect."""
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    answer = make_client().get("/api/config/models").json()

    assert answer["active"] == "deepseek/deepseek-flash"
    assert [entry["active"] for entry in answer["models"]] == [True, False]


def test_the_model_of_the_layer_may_be_chosen_when_a_configuration_has_the_same_model(make_client):
    """The name of the model is not the name of a configuration: it may be chosen all the same."""
    layer_config.write({"model_name": "anthropic/MiniMax-M2.7"})
    layer_config.write_model("cheap", {"model_name": "anthropic/MiniMax-M2.7"})
    client = make_client()

    response = client.put("/api/config/model/active", json={"name": "anthropic/MiniMax-M2.7"})

    assert response.status_code == 200
    assert (
        yaml.safe_load(writer.user_config_path().read_text(encoding="utf-8"))["model"]["model_name"]
        == "anthropic/MiniMax-M2.7"
    )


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


# -- the routing of the purposes --------------------------------------------


def test_the_routing_offers_the_models_of_the_layer(make_client):
    """Only the configurations of the layer may be chosen: the layer knows them."""
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    answer = make_client().get("/api/config/routing").json()

    assert answer["models"] == ["deepseek/deepseek-flash", "cheap"]
    assert answer["purposes"] == ["main", "cheap", "strong", "summarize", "reflect", "review"]
    assert answer["routing"] == {}
    assert answer["review_model"] == ""


def test_a_model_of_the_layer_becomes_the_model_of_a_purpose(make_client):
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    client = make_client()

    answer = client.put("/api/config/routing", json={"routing": {"cheap": "cheap"}}).json()

    assert answer["routing"] == {"cheap": "cheap"}
    assert writer.user_config_path().exists()


def test_the_name_of_the_agent_is_not_a_configuration_of_the_layer(make_client):
    """The routing may only choose the configurations of the layer."""
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    writer.write_user_model("other/model")

    answer = make_client().get("/api/config/routing").json()

    assert answer["models"] == ["deepseek/deepseek-flash"]


def test_a_model_that_is_not_a_configuration_of_the_layer_is_written(make_client):
    """A name is a configuration of the layer, or the name of a model: the layer resolves it."""
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    client = make_client()

    answer = client.put("/api/config/routing", json={"routing": {"cheap": "other/model"}}).json()

    assert answer["routing"] == {"cheap": "other/model"}
    assert answer["unknown"] == ["other/model"]
    """The page says the name is not one of the configurations of the layer."""


def test_a_model_that_is_not_a_configuration_of_the_layer_is_written_for_the_review(make_client):
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    client = make_client()

    answer = client.put("/api/config/routing", json={"review_model": "other/model"}).json()

    assert answer["review_model"] == "other/model"
    assert answer["unknown"] == ["other/model"]


def test_a_purpose_that_the_agent_does_not_know_is_refused(make_client):
    client = make_client()

    response = client.put("/api/config/routing", json={"routing": {"nope": "cheap"}})

    assert response.status_code == 400
    assert "nope" in response.json()["detail"]


def test_the_routing_is_written_to_the_file_of_the_user(make_client):
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    client = make_client()

    client.put("/api/config/routing", json={"routing": {"cheap": "cheap"}, "review_model": "cheap"})

    data = yaml.safe_load(writer.user_config_path().read_text(encoding="utf-8"))
    assert data["model"]["routing"] == {"cheap": "cheap"}
    assert data["model"]["review_model"] == "cheap"


def test_the_routing_keeps_the_other_sections_of_the_file(make_client):
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    writer.write_user_capability("deepseek/deepseek-chat", "image", True)
    client = make_client()

    client.put("/api/config/routing", json={"routing": {"cheap": "cheap"}})

    data = yaml.safe_load(writer.user_config_path().read_text(encoding="utf-8"))
    assert data["model"]["capabilities"] == {"deepseek/deepseek-chat": {"image": True}}


def test_the_routing_needs_the_client_of_the_server(make_client):
    client = make_client()
    client.headers.pop("X-Coder-Client", None)

    response = client.put("/api/config/routing", json={"routing": {}})

    assert response.status_code == 403


def test_the_routing_is_read_from_the_file_of_the_user(make_client):
    """The routing the user wrote by hand is what the page shows."""
    path = writer.user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("model:\n  routing:\n    cheap: other/model\n", encoding="utf-8")
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    answer = make_client().get("/api/config/routing").json()

    assert answer["routing"] == {"cheap": "other/model"}
    assert answer["unknown"] == ["other/model"]


def test_the_routing_carries_the_model_in_effect(make_client):
    """The main model of the routing is the model in effect: it is not routed."""
    layer_config.write({"model_name": "deepseek/deepseek-flash"})
    layer_config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    writer.write_user_model("cheap")

    answer = make_client().get("/api/config/routing").json()

    assert answer["active"] == "cheap"


def test_an_old_main_in_the_file_is_not_used(make_client):
    """An old file may name a model for main: it is not a purpose to route any more."""
    path = writer.user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("model:\n  routing:\n    main: other/model\n", encoding="utf-8")

    answer = make_client().get("/api/config/routing").json()

    assert answer["routing"] == {}
    assert answer["ignored_main"] == "other/model"
    """The page says that the name of the file is not used."""


def test_the_main_of_the_routing_cannot_be_written(make_client):
    """The main model is the model in effect: it is not chosen by hand."""
    client = make_client()

    response = client.put("/api/config/routing", json={"routing": {"main": "cheap"}})

    assert response.status_code == 400
    assert "main" in response.json()["detail"]


def test_saving_the_routing_takes_the_old_main_away(make_client):
    """The old writing of a main is not used: saving the routing removes it."""
    path = writer.user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("model:\n  routing:\n    main: other/model\n", encoding="utf-8")
    client = make_client()

    client.put("/api/config/routing", json={"routing": {"cheap": "cheap"}})

    assert yaml.safe_load(path.read_text(encoding="utf-8"))["model"]["routing"] == {"cheap": "cheap"}
