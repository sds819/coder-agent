"""The approver that asks through the events of the session."""

import threading

from coderagent.core.approver import EventApprover
from coderagent.core.events import Event, EventBus, EventType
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


def _questions(bus: EventBus) -> tuple[threading.Event, list[dict]]:
    """The event that is set when a tool asks, and the payloads of the questions."""
    asked = threading.Event()
    payloads: list[dict] = []

    def on_request(event) -> None:
        payloads.append(event.payload)
        asked.set()

    bus.subscribe(EventType.APPROVAL_REQUEST, on_request)
    return asked, payloads


def _ask(approver: EventApprover, bus: EventBus) -> None:
    """Ask a question and answer it at once."""
    asked, payloads = _questions(bus)
    thread = threading.Thread(target=lambda: approver.request("bash", {"command": "ls"}, "why"))
    thread.start()
    assert asked.wait(5)
    approver.answer(payloads[-1]["id"], ApprovalDecision.ALLOW)
    thread.join(5)


def test_the_auto_answer_appears_after_the_third_question_of_a_turn():
    """The agent asks three times: the third question carries the way out."""
    bus = EventBus()
    approver = EventApprover(bus)
    asked, payloads = _questions(bus)
    for _ in range(3):
        thread = threading.Thread(target=lambda: approver.request("bash", {"command": "ls"}, "why"))
        thread.start()
        assert asked.wait(5)
        approver.answer(payloads[-1]["id"], ApprovalDecision.ALLOW)
        thread.join(5)
    assert [payload["auto"] for payload in payloads] == [False, False, True]


def test_a_new_turn_counts_the_questions_again():
    bus = EventBus()
    approver = EventApprover(bus)
    asked, payloads = _questions(bus)
    for _ in range(2):
        _ask(approver, bus)
    bus.publish(Event(type=EventType.USER_MESSAGE, session_id="", timestamp=0.0, payload={"content": "again"}))
    _ask(approver, bus)
    assert payloads[-1]["auto"] is False


def test_a_message_the_agent_wrote_to_itself_does_not_count_as_a_turn():
    bus = EventBus()
    approver = EventApprover(bus)
    asked, payloads = _questions(bus)
    for _ in range(2):
        _ask(approver, bus)
    bus.publish(
        Event(
            type=EventType.USER_MESSAGE,
            session_id="",
            timestamp=0.0,
            payload={"content": "try again", "injected": True},
        )
    )
    _ask(approver, bus)
    assert payloads[-1]["auto"] is True


def test_the_auto_answer_is_never_offered_when_the_turn_is_short():
    bus = EventBus()
    approver = EventApprover(bus, auto_after=0)
    asked, payloads = _questions(bus)
    for _ in range(3):
        _ask(approver, bus)
    assert [payload["auto"] for payload in payloads] == [False, False, False]
