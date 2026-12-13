"""The approver that asks through the events of the session."""

import threading

from coderagent.core.approver import EventApprover
from coderagent.core.events import EventBus, EventType
from coderagent.tools.permissions import ApprovalDecision


def _asked(bus: EventBus) -> tuple[threading.Event, list[str]]:
    """The event that is set when a tool asks, and the ids of the questions."""
    asked = threading.Event()
    ids: list[str] = []

    def on_request(event) -> None:
        ids.append(event.payload["id"])
        asked.set()

    bus.subscribe(EventType.APPROVAL_REQUEST, on_request)
    return asked, ids


def test_the_answer_wakes_the_tool_up():
    bus = EventBus()
    approver = EventApprover(bus)
    asked, ids = _asked(bus)
    results = []

    def ask() -> None:
        results.append(approver.request("bash", {"command": "ls"}, "why"))

    thread = threading.Thread(target=ask)
    thread.start()
    assert asked.wait(5)
    assert approver.answer(ids[0], ApprovalDecision.ALLOW) is True
    thread.join(5)
    assert results == [ApprovalDecision.ALLOW]


def test_the_answer_to_a_question_nobody_asked_is_refused():
    assert EventApprover(EventBus()).answer("42", ApprovalDecision.ALLOW) is False


def test_a_tool_that_nobody_answers_does_not_run():
    """Without an answer the tool is denied, and the interface is told."""
    bus = EventBus()
    approver = EventApprover(bus, timeout=1)
    responses = []
    bus.subscribe(EventType.APPROVAL_RESPONSE, responses.append)

    assert approver.request("bash", {"command": "ls"}, "why") is ApprovalDecision.DENY
    assert responses[0].payload["timed_out"] is True
    assert responses[0].payload["decision"] == "deny"
