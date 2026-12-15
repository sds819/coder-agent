"""Asking whether a tool may run.

The tool waits in its thread until the answer comes. The answer comes from
whoever watches the session: the browser or the terminal.
"""

import threading
import time

from coderagent.core.events import Event, EventBus, EventType
from coderagent.tools.permissions import ApprovalDecision


class EventApprover:
    """Asks whether a tool may run and waits for the answer.

    `timeout` is the number of seconds to wait for it. None means: as long as
    it takes. Without an answer the tool is denied, never run.
    """

    def __init__(self, bus: EventBus, session_id: str = "", timeout: int | None = None, auto_after: int = 3) -> None:
        self.bus = bus
        self.session_id = session_id
        self.timeout = timeout
        self.auto_after = auto_after
        """The number of questions in a turn after which the 'auto' answer appears.

        Zero never offers it.
        """
        self._events: dict[str, threading.Event] = {}
        self._decisions: dict[str, ApprovalDecision] = {}
        self._lock = threading.Lock()
        self._counter = 0
        self._asked = 0
        """The questions asked in this turn."""
        bus.subscribe(EventType.USER_MESSAGE, self._on_user_message)

    def _on_user_message(self, event: Event) -> None:
        """A turn of the user starts here: the questions of the turn before do not count.

        The message the agent wrote to itself does not make a turn: the count stays.
        """
        if not event.payload.get("injected"):
            with self._lock:
                self._asked = 0

    def request(self, tool: str, params: dict, reason: str) -> ApprovalDecision:
        """Wait until the user answers."""
        with self._lock:
            self._counter += 1
            self._asked += 1
            key = str(self._counter)
            event = threading.Event()
            self._events[key] = event
            auto = self.auto_after > 0 and self._asked >= self.auto_after
        self.bus.publish(
            Event(
                type=EventType.APPROVAL_REQUEST,
                session_id=self.session_id,
                timestamp=time.time(),
                payload={"id": key, "tool": tool, "params": params, "reason": reason, "auto": auto},
            )
        )
        if not event.wait(self.timeout):
            """No answer in time: the tool is denied, and the interface is told."""
            with self._lock:
                self._events.pop(key, None)
                self._decisions.pop(key, None)
            self._respond(key, "deny", timed_out=True)
            return ApprovalDecision.DENY
        with self._lock:
            self._events.pop(key, None)
            return self._decisions.pop(key, ApprovalDecision.DENY)

    def answer(self, key: str, decision: ApprovalDecision) -> bool:
        """Give the answer of the user to the waiting tool."""
        with self._lock:
            if key not in self._events:
                return False
            self._decisions[key] = decision
            self._events[key].set()
        self._respond(key, decision.value)
        return True

    def _respond(self, key: str, decision: str, timed_out: bool = False) -> None:
        """Tell the interface what the answer was."""
        self.bus.publish(
            Event(
                type=EventType.APPROVAL_RESPONSE,
                session_id=self.session_id,
                timestamp=time.time(),
                payload={"id": key, "decision": decision, "timed_out": timed_out},
            )
        )
