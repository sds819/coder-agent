"""A message of the agent, rendered as Markdown.

The text arrives piece by piece, so it is shown as it comes. When the answer
is complete it is rendered as Markdown: the code blocks, the tables and the lists
look the way they look in the README of a project.
"""

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.widgets import Static

from coderagent.ui.widgets.foldable import Foldable
from coderagent.ui.widgets.markup import head, literal


class MarkdownMessage(Foldable, Vertical):
    """The answer of the agent, with its Markdown rendered."""

    DEFAULT_CSS = """
    MarkdownMessage {
        height: auto;
        margin: 1 0 0 0;
        padding: 0 1;

        Markdown {
            padding: 0;
        }
    }
    """

    def __init__(self, content: str = "", reasoning: str = "", label: str = "Agent", **kwargs) -> None:
        super().__init__(**kwargs)
        self.content = content
        """The answer, as it was said."""
        self.reasoning = reasoning
        self.label = label

    def compose(self) -> ComposeResult:
        # The Markdown of textual brings markdown_it with it: it is loaded when the
        # first message is shown, not when the interface starts.
        from textual.widgets import Markdown

        if self.folded:
            """The step is over: one line of it is enough, until it is opened again."""
            yield Static(f"[bold]{self.label}[/bold]\n[dim]{literal(head(self.content))}[/dim]")
            return
        yield Static(f"[bold]{self.label}[/bold]")
        if self.reasoning:
            yield Static(f"[dim]{literal(self.reasoning)}[/dim]")
        yield Markdown(self.content)

    def _repaint(self) -> None:
        """The children are the text: they are made again when it is folded."""
        self.refresh(recompose=True)

    def on_click(self) -> None:
        """A click opens what is folded."""
        if self.folded:
            self.unfold()


__all__ = ["MarkdownMessage"]
