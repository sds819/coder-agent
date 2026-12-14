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
