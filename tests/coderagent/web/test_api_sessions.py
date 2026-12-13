"""The sessions of the web interface: create, list, replay, fork and resume."""

import pytest

pytest.importorskip("fastapi")

from coderagent.core.checkpoint import CheckpointStore  # noqa: E402
from coderagent.core.telemetry import collect  # noqa: E402
from coderagent.testing.scripted_model import ScriptedModel  # noqa: E402
from coderagent.version import __version__  # noqa: E402
from coderagent.web.i18n import STRINGS  # noqa: E402


def test_a_new_session_is_created_and_listed(make_client):
    client = make_client()
    created = client.post("/api/sessions")

    assert created.status_code == 201
    session_id = created.json()["id"]
    assert [session["id"] for session in client.get("/api/sessions").json()["sessions"]] == [session_id]
    assert client.get(f"/api/sessions/{session_id}").json()["id"] == session_id
    assert client.get(f"/api/sessions/{session_id}").json()["state"] == "idle"


def test_a_session_that_does_not_exist_is_not_found(make_client):
    client = make_client()

    assert client.get("/api/sessions/nope").status_code == 404


def test_the_status_of_a_session_shows_where_it_is(make_client, tmp_path):
    client = make_client()
    session_id = client.post("/api/sessions").json()["id"]

    status = client.get(f"/api/sessions/{session_id}/status").json()

    assert status["session_id"] == session_id
    assert status["cwd"] == str(tmp_path)
    assert status["busy"] is False
    assert status["mode"] == "default"
    assert status["version"] == __version__


def test_every_field_of_the_status_has_a_name_in_every_language(make_client):
    """The panel of the state shows a label for every field: the key itself must never show."""
    client = make_client()
    session_id = client.post("/api/sessions").json()["id"]

    status = client.get(f"/api/sessions/{session_id}/status").json()

    for language, strings in STRINGS.items():
        for key in status:
            assert f"field_{key}" in strings, f"the {language} pages have no name for the field {key}"


def test_the_status_says_that_a_model_without_a_price_has_no_money(make_client, send, wait_for):
    """A model that litellm cannot price spends no money: the cost is unknown."""

    class UnpricedModel(ScriptedModel):
        priced = False

    client = make_client(model=UnpricedModel([{"role": "assistant", "content": "hi", "extra": {"cost": 0.0}}]))
    session_id = client.post("/api/sessions").json()["id"]
    send(client, session_id, "hello")
    wait_for(client, session_id, "turn_end")

    status = client.get(f"/api/sessions/{session_id}/status").json()
    sessions = client.get("/api/sessions").json()["sessions"]

    assert status["priced"] is False
    assert status["cost"] == pytest.approx(0.0)
    assert sessions[0]["priced"] is False


def test_the_events_of_a_session_are_replayed(make_client, send, wait_for):
    client = make_client(responses=[{"role": "assistant", "content": "hi", "extra": {"cost": 0.1}}])
    session_id = client.post("/api/sessions").json()["id"]
    send(client, session_id, "hello")
    wait_for(client, session_id, "turn_end")

    items = client.get(f"/api/sessions/{session_id}/events").json()["items"]
    kinds = [item["kind"] for item in items]

    assert "user_message" in kinds
    assert "assistant_message" in kinds
    assert kinds.count("tool_result") == 0
    assert [item["content"] for item in items if item["kind"] == "user_message"] == ["hello"]


def test_the_list_shows_the_first_question_of_a_session(make_client, send, wait_for):
    client = make_client(responses=[{"role": "assistant", "content": "hi", "extra": {"cost": 0.1}}])
    session_id = client.post("/api/sessions").json()["id"]
    send(client, session_id, "fix the failing test")
    wait_for(client, session_id, "turn_end")

    sessions = client.get("/api/sessions").json()["sessions"]

    assert sessions[0]["title"] == "fix the failing test"
    assert sessions[0]["id"] == session_id


def test_a_session_without_a_question_still_has_a_title(make_client):
    client = make_client()
    client.post("/api/sessions")

    assert client.get("/api/sessions").json()["sessions"][0]["title"].startswith("20")


def test_the_metrics_of_a_session_are_the_cost_of_the_log(make_client, send, wait_for):
    client = make_client(responses=[{"role": "assistant", "content": "hi", "extra": {"cost": 0.25}}])
    session_id = client.post("/api/sessions").json()["id"]
    send(client, session_id, "hello")
    wait_for(client, session_id, "turn_end")

    metrics = client.get(f"/api/sessions/{session_id}/metrics").json()

    assert metrics["total_cost"] == pytest.approx(0.25)
    assert metrics["model_calls"] == 1
    assert metrics["total_cost"] == collect(client.app.state.registry.store.events(session_id)).total_cost


def test_a_fork_copies_the_session_and_leaves_the_original(make_client, send, wait_for):
    client = make_client(responses=[{"role": "assistant", "content": "hi", "extra": {"cost": 0.1}}])
    session_id = client.post("/api/sessions").json()["id"]
    send(client, session_id, "hello")
    wait_for(client, session_id, "turn_end")
    before = client.get(f"/api/sessions/{session_id}/events").json()["items"]

    forked = client.post(f"/api/sessions/{session_id}/fork").json()

    assert forked["forked_from"] == session_id
    assert forked["id"] != session_id
    assert client.get(f"/api/sessions/{forked['id']}/events").json()["items"][: len(before)] == before
    assert client.get(f"/api/sessions/{session_id}/events").json()["items"] == before


def test_a_resumed_session_keeps_its_history(make_client, send, wait_for):
    client = make_client(responses=[{"role": "assistant", "content": "hi", "extra": {"cost": 0.1}}])
    session_id = client.post("/api/sessions").json()["id"]
    send(client, session_id, "hello")
    wait_for(client, session_id, "turn_end")

    resumed = client.post(f"/api/sessions/{session_id}/resume").json()

    assert resumed["id"] == session_id
    assert client.get(f"/api/sessions/{session_id}").json()["turns"] == 1


def test_a_write_without_the_client_header_is_refused(make_client):
    """A page somewhere else cannot drive the agent: every write asks for the header."""
    client = make_client()
    session_id = client.post("/api/sessions").json()["id"]
    refused = {"X-Coder-Client": ""}

    assert client.post("/api/sessions", headers=refused).status_code == 403
    assert client.post(f"/api/sessions/{session_id}/resume", headers=refused).status_code == 403
    assert client.post(f"/api/sessions/{session_id}/fork", headers=refused).status_code == 403


def test_the_sessions_of_another_directory_are_not_listed(make_client, tmp_path):
    """The sessions of another project say what it does and what it costs."""
    client = make_client()

    response = client.get("/api/sessions", params={"cwd": str(tmp_path.parent)})

    assert response.status_code == 403


def test_a_change_outside_the_working_directory_is_refused(make_client):
    """A checkpoint may not name a file outside the working directory."""
    client = make_client()
    session_id = client.post("/api/sessions").json()["id"]
    CheckpointStore().create(session_id, 1, "file_diff", {"../secret.txt": "old", "inside.txt": "old"})

    response = client.get(f"/api/sessions/{session_id}/changes")

    assert response.status_code == 403


def test_a_change_of_the_working_directory_is_shown(make_client):
    client = make_client()
    session_id = client.post("/api/sessions").json()["id"]
    CheckpointStore().create(session_id, 1, "file_diff", {"inside.txt": "old"})

    changes = client.get(f"/api/sessions/{session_id}/changes").json()["changes"]

    assert [change["path"] for change in changes] == ["inside.txt"]


def test_a_session_that_is_running_refuses_a_second_message(make_client):
    client = make_client(responses=[{"role": "assistant", "content": "hi", "extra": {"cost": 0.1}}])
    session_id = client.post("/api/sessions").json()["id"]

    first = client.post(f"/api/sessions/{session_id}/messages", json={"text": "hello"})
    second = client.post(f"/api/sessions/{session_id}/messages", json={"text": "hello again"})

    assert first.status_code == 202
    assert second.status_code == 409
