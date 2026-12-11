"""The exceptions of the agent flow.

`FormatError` and `InterruptAgentFlow` live in the model layer now, where they
are raised. The names stay here, so that the code that uses them does not have
to change.
"""

from coderagent_models.exceptions import FormatError, InterruptAgentFlow

__all__ = ["FormatError", "InterruptAgentFlow", "Submitted"]


class Submitted(InterruptAgentFlow):
    """Raised when the agent has completed its task."""
