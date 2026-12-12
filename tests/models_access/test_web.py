"""The page of the layer: the settings of the model, and what they say."""

import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from models_access import config
from models_access.paths import model_home
from models_access.state import set_state, states
from models_access.web import Handler


@pytest.fixture
def page():
    """The page, on a port of its own."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def _get(url: str) -> str:
    with urllib.request.urlopen(url, timeout=10) as answer:
        return answer.read().decode("utf-8")


def _post(url: str, fields: dict[str, str], origin: str = "") -> tuple[int, str]:
    data = "&".join(f"{key}={value}" for key, value in fields.items()).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST")
    if origin:
        request.add_header("Origin", origin)
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            return answer.status, answer.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8")


def test_the_page_offers_the_settings_of_the_model(page):
    body = _get(page)

    for field in ("provider", "model_name", "api_base", "api_key", "litellm_config", "max_retries"):
        assert f'name="{field}"' in body


def test_the_page_is_filled_in_with_the_settings_that_are_written_down(page):
    config.write({"provider": "openai", "model_name": "gpt-4o", "api_base": "https://api.openai.com/v1"})

    body = _get(page)

    assert 'value="gpt-4o"' in body
    assert 'value="https://api.openai.com/v1"' in body
    assert '<option value="openai" selected>' in body


def test_the_key_never_leaves_the_server(page):
    config.write({"model_name": "openai/gpt-4o", "api_key": "sk-secret-value"})

    body = _get(page)

    assert "sk-secret-value" not in body
    assert "from the settings" in body


def test_the_page_looks_like_the_settings_page_of_the_coder(page):
    """The page of the layer is the same page as the one it took the place of."""
    body = _get(page)

    assert '<main class="page">' in body
    assert 'id="model-form"' in body
    assert 'class="primary"' in body
    assert "light-dark(" in body


def test_the_page_holds_the_form_and_nothing_more(page):
    """The layer has a command of its own for the check-up: the page is the settings."""
    body = _get(page)

    assert "The model layer" not in body
    assert "The check-up" not in body


def test_the_test_button_does_not_hold_the_page(page):
    """The try-out takes seconds: the button asks for it on its own."""
    body = _get(page)

    assert 'id="model-test"' in body
    assert 'fetch("test"' in body


def test_saving_writes_the_settings_down(page):
    status, body = _post(page, {"action": "save", "provider": "openai", "model_name": "gpt-4o", "max_retries": "5"})

    assert status == 200
    assert "saved" in body
    assert config.read()["model_name"] == "openai/gpt-4o"
    assert config.read()["max_retries"] == 5


def test_an_empty_key_keeps_the_key_that_is_set(page):
    config.write({"model_name": "openai/gpt-4o", "api_key": "sk-secret-value"})

    _post(page, {"action": "save", "model_name": "gpt-4o", "api_key": ""})

    assert config.read()["api_key"] == "sk-secret-value"


def test_trying_out_writes_nothing(page):
    status, _ = _post(page, {"action": "test", "model_name": "not-a-real-provider/nope"})

    assert status == 200
    assert config.read() == {}


def test_the_try_out_answers_on_its_own(page):
    """The call takes seconds: the page asks for it without waiting for a whole page."""
    status, body = _post(f"{page}/test", {"model_name": "not-a-real-provider/nope"})

    assert status == 200
    assert "model: not-a-real-provider/nope" in body
    assert config.read() == {}


def test_the_try_out_says_what_went_wrong(page):
    """A model that cannot be called is no reason for the page to fall over."""
    status, body = _post(f"{page}/test", {"model_name": "not-a-real-provider/nope"})

    assert status == 200
    assert "error" in body.lower()


def test_the_page_finds_the_key_of_the_user(page, monkeypatch):
    """The page runs in a process of its own: it has to find the key itself."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    model_home().mkdir(parents=True, exist_ok=True)
    (model_home() / ".env").write_text("ANTHROPIC_API_KEY=sk-the-key\n", encoding="utf-8")
    config.write({"model_name": "anthropic/claude-sonnet-4"})

    body = _get(page)

    assert "sk-the-key" not in body
    assert "ANTHROPIC_API_KEY" in body


def test_a_request_from_another_site_is_refused(page):
    status, _ = _post(page, {"action": "save", "model_name": "gpt-4o"}, origin="http://another.test")

    assert status == 403
    assert config.read() == {}


def test_the_page_offers_the_name_of_a_model_of_the_registry(page):
    body = _get(page)

    assert 'name="name"' in body


def test_the_table_shows_every_model_of_the_layer(page):
    config.write({"model_name": "openai/gpt-4o"})
    config.write_model("cheap", {"model_name": "deepseek/deepseek-chat", "api_base": "https://api.deepseek.com"})

    body = _get(page)

    assert '<table class="models">' in body
    assert "openai/gpt-4o" in body
    assert "cheap" in body
    assert "https://api.deepseek.com" in body


def test_a_model_of_the_registry_is_written_down(page):
    status, body = _post(
        page,
        {
            "action": "save",
            "name": "cheap",
            "provider": "deepseek",
            "model_name": "deepseek-chat",
            "api_base": "https://api.deepseek.com",
        },
    )

    assert status == 200
    assert "saved" in body
    assert config.models()["cheap"] == {
        "model_name": "deepseek/deepseek-chat",
        "api_base": "https://api.deepseek.com",
    }


def test_a_model_of_the_registry_keeps_the_key_that_is_set(page):
    config.write_model("cheap", {"api_key": "sk-cheap-secret"})

    _post(page, {"action": "save", "name": "cheap", "model_name": "deepseek-chat"})

    assert config.models()["cheap"]["api_key"] == "sk-cheap-secret"


def test_a_model_of_the_registry_is_taken_away(page):
    config.write_model("cheap", {"api_key": "sk-cheap-secret"})

    status, _ = _post(page, {"action": "delete", "name": "cheap"})

    assert status == 200
    assert config.models() == {}


def test_the_key_of_a_model_of_the_registry_never_leaves_the_server(page):
    config.write_model("cheap", {"api_key": "sk-cheap-secret"})

    body = _get(page)

    assert "sk-cheap-secret" not in body


def test_the_try_out_of_a_row_uses_the_model_that_is_written_down(page):
    config.write_model("cheap", {"model_name": "not-a-real-provider/nope"})

    status, body = _post(f"{page}/test-row", {"name": "cheap"})

    assert status == 200
    assert "model: not-a-real-provider/nope" in body


def test_the_try_out_of_a_row_writes_nothing(page):
    config.write_model("cheap", {"model_name": "not-a-real-provider/nope"})

    _post(f"{page}/test-row", {"name": "cheap"})

    assert config.models()["cheap"] == {"model_name": "not-a-real-provider/nope"}


def test_the_list_offers_the_adding_and_the_deleting_of_a_model(page):
    """A model of the registry is added and taken away from the list of them."""
    config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    body = _get(page)

    assert 'id="model-add"' in body
    assert "removeModel(this.closest('tr'))" in body


def test_the_page_is_wide_enough_for_the_list(page):
    """The table of the models wraps at a narrow page: the page takes the width of the window."""
    body = _get(page)

    assert "width: 80%" in body


def test_the_answer_of_the_test_has_a_window_of_its_own(page):
    """The answer of a try-out must not make the table grow under the reader."""
    body = _get(page)

    assert 'id="model-dialog"' in body
    assert "showResult" in body
    assert 'class="result"' not in body


def test_the_state_of_a_model_is_shown_in_the_table(page):
    """A model that answered is green, one that did not is red, one nobody tried is gray."""
    config.write({"model_name": "openai/gpt-4o"})
    config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    set_state("cheap", True)
    set_state("openai/gpt-4o", False)

    body = _get(page)

    assert '<td class="state ok">✔</td>' in body
    assert '<td class="state bad">×</td>' in body


def test_a_model_that_was_never_tried_out_has_no_state(page):
    config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})

    body = _get(page)

    assert '<td class="state none">-</td>' in body
    assert '<td class="state ok">✔</td>' not in body


def test_the_try_out_writes_the_state_of_the_model_down(page):
    """The model did not answer: the table says so, and it says so tomorrow too."""
    config.write_model("cheap", {"model_name": "not-a-real-provider/nope"})

    _post(f"{page}/test-row", {"name": "cheap"})

    assert states() == {"cheap": False}


def test_the_states_of_the_models_are_given_to_the_browser(page):
    config.write_model("cheap", {"model_name": "deepseek/deepseek-chat"})
    set_state("cheap", True)

    body = _get(f"{page}/states")

    assert body == '{"cheap": true}'
