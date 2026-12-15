"""The address of the web interface: the link the terminal points at."""

from coderagent.web import address


def test_the_address_of_the_server_is_remembered():
    address.remember("127.0.0.1", 8765, "secret")

    assert address.models_page() == "http://127.0.0.1:8765/models?token=secret"


def test_no_server_leaves_no_link():
    assert address.models_page() == ""


def test_the_link_is_gone_when_the_server_stops():
    address.remember("127.0.0.1", 8765, "secret")

    address.forget()

    assert address.models_page() == ""


def test_a_file_that_is_not_an_address_leaves_no_link():
    path = address.address_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("not an address", encoding="utf-8")

    assert address.models_page() == ""


def test_an_address_without_a_token_leaves_no_link():
    address.remember("127.0.0.1", 8765, "")

    assert address.models_page() == ""


def test_the_word_of_the_server_is_the_same_from_run_to_run(tmp_path, monkeypatch):
    """The page in the browser keeps working when the server is started again.

    A new word every run would leave the page of the browser with a word that
    is of no use: it may read the session but may not write anything.
    """
    monkeypatch.setenv("MSWEA_CODER_HOME", str(tmp_path))

    assert address.the_token() == address.the_token()


def test_the_word_stays_when_the_server_stops(tmp_path, monkeypatch):
    """The server goes, the word stays: the address in the browser is still good."""
    monkeypatch.setenv("MSWEA_CODER_HOME", str(tmp_path))
    word = address.the_token()
    address.remember("127.0.0.1", 8765, word)

    address.forget()

    assert address.the_token() == word
    assert address.models_page() == ""


def test_a_file_without_a_word_gets_a_new_one(tmp_path, monkeypatch):
    monkeypatch.setenv("MSWEA_CODER_HOME", str(tmp_path))
    path = address.address_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("not an address", encoding="utf-8")

    assert address.the_token()
