"""The approvals: the browser decides whether a tool may run."""

import time

import pytest

pytest.importorskip("fastapi")

from tests.coderagent.web.conftest import assistant, bash_call  # noqa: E402


def test_an_allowed_tool_runs(make_client, send, wait_for):
    client = make_client(responses=[assistant(tool_calls=[bash_call("sh -c 'echo approved'")]), assistant("done")])
    session_id = client.post("/api/sessions").json()["id"]
    send(client, session_id, "run it")

    items = wait_for(client, session_id, "approval_request")
    request = [item for item in items if item["kind"] == "approval_request"][0]

    assert request["tool"] == "bash"
    assert request["params"] == {"command": "sh -c 'echo approved'"}
    assert client.post(f"/api/approvals/{request['id']}", json={"decision": "allow"}).status_code == 200

    items = wait_for(client, session_id, "turn_end")
    results = [item for item in items if item["kind"] == "tool_result"]
    assert "approved" in results[0]["content"]
    assert [item["decision"] for item in items if item["kind"] == "approval_response"] == ["allow"]


def test_a_denied_tool_does_not_run(make_client, send, wait_for):
    client = make_client(responses=[assistant(tool_calls=[bash_call("sh -c 'echo approved'")]), assistant("done")])
    session_id = client.post("/api/sessions").json()["id"]
    send(client, session_id, "run it")

    items = wait_for(client, session_id, "approval_request")
    request = [item for item in items if item["kind"] == "approval_request"][0]
    client.post(f"/api/approvals/{request['id']}", json={"decision": "deny"})

    items = wait_for(client, session_id, "turn_end")
    results = [item for item in items if item["kind"] == "tool_result"]
    assert "denied" in results[0]["content"]
    assert [item["decision"] for item in items if item["kind"] == "approval_response"] == ["deny"]


def test_an_approval_that_nobody_answers_is_denied(make_client, send, wait_for):
    client = make_client(
        responses=[assistant(tool_calls=[bash_call("sh -c 'echo approved'")]), assistant("done")],
        project_config="ui:\n  approval_timeout: 1\n",
    )
    session_id = client.post("/api/sessions").json()["id"]
    send(client, session_id, "run it")

    items = wait_for(client, session_id, "approval_response", timeout=20)
    response = [item for item in items if item["kind"] == "approval_response"][0]

    assert response["timed_out"] is True
    assert response["decision"] == "deny"


def test_an_approval_that_nobody_waited_for_is_not_found(make_client):
    client = make_client()

    assert client.post("/api/approvals/42", json={"decision": "allow"}).status_code == 404


def test_a_decision_that_does_not_exist_is_refused(make_client):
    client = make_client()

    assert client.post("/api/approvals/1", json={"decision": "maybe"}).status_code == 400


def test_a_write_without_the_client_header_is_refused(make_client):
    client = make_client()

    assert (
        client.post("/api/approvals/1", json={"decision": "allow"}, headers={"X-Coder-Client": ""}).status_code == 403
    )
    session_id = client.post("/api/sessions").json()["id"]
    assert (
        client.post(
            f"/api/sessions/{session_id}/messages", json={"text": "hello"}, headers={"X-Coder-Client": ""}
        ).status_code
        == 403
    )


def _requests(client, session_id, count, timeout=15):
    """The approval requests of the session, once there are that many."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        items = client.get(f"/api/sessions/{session_id}/items").json()["items"]
        requests = [item for item in items if item["kind"] == "approval_request"]
        if len(requests) >= count:
            return requests
        time.sleep(0.05)
    raise AssertionError(f"there are no {count} approval requests")


def test_the_auto_answer_appears_after_the_third_question_of_the_turn(make_client, send):
    client = make_client(
        responses=[
            assistant(tool_calls=[bash_call("sh -c 'echo one'", "call_1")]),
            assistant(tool_calls=[bash_call("sh -c 'echo two'", "call_2")]),
            assistant(tool_calls=[bash_call("sh -c 'echo three'", "call_3")]),
            assistant("done"),
        ]
    )
    session_id = client.post("/api/sessions").json()["id"]
    send(client, session_id, "run it")

    for index in range(3):
        request = _requests(client, session_id, index + 1)[index]
        assert request["auto"] is (index == 2)
        client.post(f"/api/approvals/{request['id']}", json={"decision": "allow"})


def test_the_auto_answer_makes_the_next_tool_run_without_a_question(make_client, send, wait_for):
    client = make_client(
        responses=[
            assistant(tool_calls=[bash_call("sh -c 'echo one'", "call_1")]),
            assistant(tool_calls=[bash_call("sh -c 'echo two'", "call_2")]),
            assistant("done"),
        ]
    )
    session_id = client.post("/api/sessions").json()["id"]
    send(client, session_id, "run it")

    request = _requests(client, session_id, 1)[0]
    assert client.post(f"/api/approvals/{request['id']}", json={"decision": "auto"}).status_code == 200

    items = wait_for(client, session_id, "turn_end")
    assert len([item for item in items if item["kind"] == "approval_request"]) == 1
    assert client.get(f"/api/sessions/{session_id}/status").json()["auto"] is True
