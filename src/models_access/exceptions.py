"""The exceptions of the flow.

They live here because the model layer raises them: `FormatError` says that the
answer of the model is not in the shape the agent asked for.
"""


class InterruptAgentFlow(Exception):
    """Raised to interrupt the agent flow and add messages."""

    def __init__(self, *messages: dict):
        self.messages = messages
        super().__init__()


class FormatError(InterruptAgentFlow):
    """Raised when the LM's output is not in the expected format.

    The details are in `messages`, not in the text of the exception.
    """
