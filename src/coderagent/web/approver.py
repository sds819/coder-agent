"""Approval over HTTP: the tool waits in its thread until the browser answers."""

from coderagent.core.approver import EventApprover
from coderagent.core.events import EventBus

DEFAULT_TIMEOUT = 300
"""Seconds to wait for an answer before the tool is denied."""


class WebApprover(EventApprover):
    """Asks the browser whether a tool may run.

    The request goes into the event stream, the answer comes back over HTTP and
    wakes the tool up. Without an answer the tool is denied, never run.
    """

    def __init__(self, bus: EventBus, session_id: str = "", timeout: int = 0, auto_after: int = 3) -> None:
        super().__init__(bus, session_id, timeout or DEFAULT_TIMEOUT, auto_after)
        """The browser may go away: the wait is not endless."""
