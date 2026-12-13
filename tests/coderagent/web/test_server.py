"""The entry point of the server: the address has to be free before it starts."""

import socket

import pytest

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
