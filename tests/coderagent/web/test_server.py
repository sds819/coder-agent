"""The entry point of the server: the address has to be free before it starts."""

import socket

import pytest

from coderagent.web.api import TOKEN_COOKIE, TOKEN_HEADER
from coderagent.web.server import allowed_hosts, check_address


def test_the_browser_does_not_keep_an_old_script(make_client):
    """The page has to run the code of the server, not the code of yesterday.

    Without a `Cache-Control` of its own the browser guesses how long a script
    is good for: the button is on the page and nothing happens when it is
    clicked.
    """
    response = make_client().get("/static/app.js")

    assert response.headers["cache-control"] == "no-cache"


def test_a_host_that_is_not_the_machine_is_refused(make_client):
    """A page that points the browser at the agent through another name must not reach it."""
    client = make_client()

    response = client.get("/api/sessions", headers={"Host": "evil.example"})

    assert response.status_code == 400


def test_the_loopback_is_the_host_of_the_server(make_client):
    assert make_client().get("/api/sessions").status_code == 200


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("127.0.0.1", ["127.0.0.1", "localhost", "[::1]"]),
        ("192.168.1.5", ["127.0.0.1", "localhost", "[::1]", "192.168.1.5"]),
        ("0.0.0.0", ["*"]),
    ],
)
def test_the_hosts_the_server_answers_to(host, expected):
    """Only the machine itself answers to the loopback."""
    assert allowed_hosts(host) == expected


def test_a_write_without_the_token_is_refused(make_client):
    """Only the browser that opened the address of the server may write."""
    client = make_client()

    response = client.post("/api/sessions", headers={TOKEN_HEADER: "wrong"})

    assert response.status_code == 403


def test_the_address_of_the_server_hands_the_token_to_the_browser(make_client):
    """The token of the URL becomes a cookie, and the cookie is enough to write."""
    client = make_client()
    token = client.app.state.token

    page = client.get(f"/?token={token}")

    assert page.status_code == 200
    assert client.cookies.get(TOKEN_COOKIE) == token
    assert client.post("/api/sessions", headers={TOKEN_HEADER: ""}).status_code == 201


def test_the_token_of_another_server_is_refused(make_client):
    client = make_client()

    assert client.post("/api/sessions", headers={TOKEN_HEADER: "another"}).status_code == 403


def test_an_old_cookie_does_not_refuse_a_write_with_the_word(make_client):
    """The word of the server does not change between runs.

    The cookie of an earlier run is of no use any more, but the word that
    comes with the request is the one of the server: the write goes through.
    """
    client = make_client()
    client.cookies.set(TOKEN_COOKIE, "the-word-of-an-earlier-run")

    response = client.post("/api/sessions", headers={TOKEN_HEADER: client.app.state.token})

    assert response.status_code == 201


def test_a_free_address_is_accepted():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    check_address("127.0.0.1", port)


def test_a_port_that_is_taken_is_reported(capsys):
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        port = taken.getsockname()[1]

        with pytest.raises(SystemExit):
            check_address("127.0.0.1", port)

    assert "cannot listen on 127.0.0.1:" in capsys.readouterr().err


def test_the_page_says_how_a_turn_is_shown(make_client):
    """The browser folds the steps of a turn into one line each."""
    page = make_client().get("/")

    assert "window.SETTINGS = { dense: true };" in page.text
    assert "dense-toggle" in page.text


def test_the_steps_of_a_turn_may_stay_whole(make_client):
    """The configuration of the agent says it."""
    page = make_client(project_config="ui:\n  dense: false\n").get("/")

    assert "window.SETTINGS = { dense: false };" in page.text
