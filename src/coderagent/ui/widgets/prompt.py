"""The question of the user: many lines, and the path that completes itself."""

from pathlib import Path

from textual import events
from textual.message import Message
from textual.suggester import SuggestionReady
from textual.widgets import TextArea

from coderagent.ui.widgets.path_suggester import PathSuggester

BREAKS = ("ctrl+enter", "alt+enter", "shift+enter", "ctrl+j")
"""The keys that break the line instead of sending the question.

The ctrl+j is the one that every terminal sends: on a terminal that does not
speak the kitty protocol the ctrl+enter is the enter itself.
"""


class Prompt(TextArea):
    """The input of the conversation.

    The enter sends the question, the ctrl+enter breaks the line.
    """

    class Submitted(Message):
        """The user sent the question."""

        def __init__(self, prompt: "Prompt", value: str) -> None:
            self.prompt = prompt
            """The prompt that was sent."""
            self.value = value
            """The question of the user."""
            super().__init__()

    class History(Message):
        """The user wants to walk through the questions they sent before."""

        def __init__(self, prompt: "Prompt", key: str) -> None:
            self.prompt = prompt
            """The prompt that is asking."""
            self.key = key
            """The key that was pressed: up or down."""
            super().__init__()

    def __init__(self, cwd: Path, **kwargs) -> None:
        super().__init__(**kwargs)
        self.suggester = PathSuggester(cwd)

    def update_suggestion(self) -> None:
        """Ask the suggester for the path that follows the `@`."""
        if self.suggester and self.text and self.cursor_at_end_of_text:
            self.run_worker(self.suggester._get_suggestion(self, self.text))

    async def _on_suggestion_ready(self, event: SuggestionReady) -> None:
        """The path is known: it is shown after the cursor, dimmed."""
        self.suggestion = event.suggestion[len(self.text) :] if event.suggestion.startswith(self.text) else ""

    async def _on_key(self, event: events.Key) -> None:
        key = event.key
        if key in BREAKS:
            event.stop()
            event.prevent_default()
            self.insert("\n")
            return
        if key == "enter":
            event.stop()
            event.prevent_default()
            self.post_message(self.Submitted(self, self.text))
            return
        if key in ("up", "down") and "\n" not in self.text:
            """A question of one line: the up and the down walk through the
            questions that were sent before, the way a shell does."""
            event.stop()
            event.prevent_default()
            self.post_message(self.History(self, key))
            return
        await super()._on_key(event)


__all__ = ["BREAKS", "Prompt"]
