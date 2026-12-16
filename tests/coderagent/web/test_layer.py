"""The page of the model layer: it opens in a tab of its own, and it is gone
with the tab."""

import time

import pytest

pytest.importorskip("fastapi")

from coderagent.web.layer import LayerService  # noqa: E402


@pytest.fixture(autouse=True)
def home_of_the_layer(tmp_path, monkeypatch):
    """The layer keeps its files in a home of its own: the test writes there."""
    monkeypatch.setenv("MSWEA_MODEL_HOME", str(tmp_path / "layer"))


def test_the_page_of_the_layer_is_served(make_client):
    """The page of the layer is the page of the layer: the agent passes it on.

    The page says that it is still there: a ping that does not come says that
    the tab is closed.
    """
    client = make_client()

    answer = client.get("/layer/")

    assert answer.status_code == 200
    assert "model-access" in answer.text
    assert "/api/layer/ping" in answer.text


def test_the_page_of_the_layer_is_opened_in_a_tab_of_its_own(make_client):
    """The button of the page opens the page of the layer, and the word of the
    server goes with it: the page writes the settings of the model."""
    client = make_client()

    answer = client.post("/api/layer/open")

    assert answer.status_code == 200
    assert answer.json()["url"].startswith("/layer/?token=")


def test_a_write_of_the_page_needs_the_word_of_the_server(make_client):
    """The page of the layer writes the settings of the model: only the browser
    that knows the word of the server may do that."""
    client = make_client()

    answer = client.post("/layer/", content=b"api_key=secret", headers={"X-Coder-Token": "wrong"})

    assert answer.status_code == 403


def test_the_write_of_the_page_reaches_the_file_of_the_layer(make_client, tmp_path):
    """The form of the page writes the settings of the layer, in the file of the
    layer: the agent does not write them."""
    client = make_client()

    answer = client.post("/layer/", content=b"api_key=secret")

    assert answer.status_code == 200
    assert "secret" in (tmp_path / "layer" / "settings.yaml").read_text(encoding="utf-8")


def test_the_service_of_the_layer_stops_when_the_page_is_gone():
    """The page says that it is still there: a page that does not say so is a
    page that is gone, and the service stops."""
    service = LayerService(idle=1, interval=0.2)
    service.start()

    deadline = time.time() + 10
    while service.server is not None and time.time() < deadline:
        time.sleep(0.1)

    assert service.server is None


def test_a_page_that_says_that_it_is_there_keeps_the_service():
    """The page of the layer is open: the service of the layer stays."""
    service = LayerService(idle=1, interval=0.2)
    service.start()

    for _ in range(10):
        service.ping()
        time.sleep(0.2)

    assert service.server is not None
    service.stop()
