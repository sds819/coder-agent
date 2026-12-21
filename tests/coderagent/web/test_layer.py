"""The page of the model layer: it opens in a tab of its own, and it is gone
with the tab."""

import time

import pytest
import requests
from models_access.web import TOKEN

pytest.importorskip("fastapi")

from coderagent.web.layer import LayerService, reminder  # noqa: E402


@pytest.fixture(autouse=True)
def home_of_the_layer(tmp_path, monkeypatch):
    """The layer keeps its files in a home of its own: the test writes there.

    The home of the coder is empty too: the model of the user is not the one
    of the test.
    """
    monkeypatch.setenv("MSWEA_MODEL_HOME", str(tmp_path / "layer"))
    monkeypatch.setenv("MSWEA_CODER_HOME", str(tmp_path / "coder"))


def write_layer(tmp_path, text):
    """The file of the layer: it keeps the settings of the model."""
    home = tmp_path / "layer"
    home.mkdir(parents=True, exist_ok=True)
    (home / "settings.yaml").write_text(text, encoding="utf-8")


def test_the_page_of_the_layer_is_served(make_client):
    """The page of the layer is the page of the layer: the agent passes it on.

    The page says that it is still there: a ping that does not come says that
    the tab is closed.
    """
    client = make_client()

    answer = client.get("/layer/")

    assert answer.status_code == 200
    assert "model-access" in answer.text
    assert 'fetch("ping"' in answer.text


def test_the_page_of_the_layer_speaks_the_language_of_the_browser(make_client):
    """The page of the layer has languages of its own: the language of the
    browser goes with the request, or the page speaks English to a reader who
    reads Chinese."""
    client = make_client()

    answer = client.get("/layer/", headers={"Accept-Language": "zh-CN,zh;q=0.9"})

    assert '<html lang="zh"' in answer.text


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
    layer: the agent does not write them.

    The page of the layer carries a word of its own in the form: the page of
    the user is the one that knows it.
    """
    client = make_client()

    answer = client.post("/layer/", content=f"name=cheap&api_key=secret&token={TOKEN}".encode())

    assert answer.status_code == 200
    assert "secret" in (tmp_path / "layer" / "settings.yaml").read_text(encoding="utf-8")


def test_the_service_of_the_layer_stops_when_the_page_is_gone():
    """The page says that it is still there: a page that does not say so is a
    page that is gone, and the service stops."""
    service = LayerService(idle=1, interval=0.2)
    service.start()
    service.ping()

    deadline = time.time() + 10
    while service.server is not None and time.time() < deadline:
        time.sleep(0.1)

    assert service.server is None


def test_a_service_that_no_page_opened_waits():
    """The address of the page is printed before the user opens it: the service
    waits for the page."""
    service = LayerService(idle=1, interval=0.2)
    service.start()

    time.sleep(2)

    assert service.server is not None
    service.stop()


def test_a_page_that_says_that_it_is_there_keeps_the_service():
    """The page of the layer is open: the service of the layer stays."""
    service = LayerService(idle=1, interval=0.2)
    service.start()

    for _ in range(10):
        service.ping()
        time.sleep(0.2)

    assert service.server is not None
    service.stop()


def test_the_ping_of_the_page_reaches_the_service():
    """The page pings the service that serves it: the service knows that the
    page is there."""
    service = LayerService(idle=60, interval=1)
    service.start()

    answer = requests.get(f"{service.address()}/ping")

    assert answer.status_code == 200
    assert service.opened
    service.stop()


def test_the_reminder_points_at_the_page_of_the_layer(tmp_path):
    """The model is configured: the page of the layer is where it was written."""
    write_layer(tmp_path, "model_name: openai/gpt-4o\napi_base: http://127.0.0.1:1234/v1\n")

    assert reminder(tmp_path, "http://127.0.0.1:8765/layer/?token=word") == [
        "the page of the model layer: http://127.0.0.1:8765/layer/?token=word"
    ]


def test_the_reminder_says_that_the_model_is_not_configured(tmp_path):
    """The model is not configured: the first step of the user is the page of
    the model layer, and the models page after it."""
    write_layer(tmp_path, "model_name: ollama/llama3\n")

    lines = reminder(tmp_path, "http://127.0.0.1:8765/layer/?token=word")

    assert lines[0] == (
        "the model is not configured yet: open the page of the model layer at http://127.0.0.1:8765/layer/?token=word"
    )
    assert "the registry of the layer" in lines[1]
    assert "choose the model of the conversation" in lines[1]
