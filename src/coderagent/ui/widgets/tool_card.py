"""The card of a tool call: what was called, how long it took and what it returned."""

import time
from typing import Any

from textual.widgets import Static

from coderagent.ui.spinner import INTERVAL, dots
from coderagent.ui.summary import summarize
from coderagent.ui.widgets.diff_view import colorize_diff
from coderagent.ui.widgets.foldable import Foldable
from coderagent.ui.widgets.markup import literal


class ToolCard(Foldable, Static):
    """One tool call, from the moment it starts until it is done."""

    DEFAULT_CSS = """
    ToolCard {
        height: auto;
        margin: 1 0 0 0;
        padding: 0 1;
    }
    """

    def __init__(self, tool: str, args: dict[str, Any], call_id: str = "", *, folded: bool = False, **kwargs) -> None:
        super().__init__(**kwargs)
        self.tool = tool
        self.args = args
        self.call_id = call_id
        self.started = time.time()
        self.duration = 0.0
        self.text = ""
        """What the tool returned. It is not markup."""
        self.is_error = False
        self.diff = ""
        self.step = 0
        """The frame of the animation that says the tool is running."""
        self.folded = folded
        """The output of the tool is folded away until it is asked for."""
        self._timer = None

    @property
    def content(self) -> str:
        """What the tool returned. It is not markup."""
        return self.text

    @content.setter
    def content(self, text: str) -> None:
        """Set what the tool returned. The output of the tool is not markup."""
        self.text = text
        self.clear_cached_dimensions()
        self.refresh(layout=True)

    def on_mount(self) -> None:
        """The tool is running: the dots grow and shrink until it is done."""
        self._timer = self.set_interval(INTERVAL, self._tick)

    def _tick(self) -> None:
        """The next frame of the animation."""
        self.step += 1
        self.refresh()

    def render(self) -> str:
        summary = summarize(self.args)
        title = f"[bold]Tool: {literal(self.tool)}[/bold]" + (f" ({literal(summary)})" if summary else "")
        if not self.text:
            return f"{title}  [dim]{dots(self.step)}[/dim]"
        mark = "[red]✗[/red]" if self.is_error else "[green]✓[/green]"
        lines = [f"{title}  {mark} {self.duration * 1000:.0f}ms"]
        if self.diff:
            """The diff of a change is always shown: it is what the tool was for."""
            lines.append(colorize_diff(self.diff))
        elif self.folded:
            """The output is folded away: one line of it is enough, until it is opened again."""
            lines.append(f"[dim]{literal(self._folded_output())}[/dim]")
        else:
            lines.append(f"[dim]{literal(self.text)}[/dim]")
        return "\n".join(lines)

    def _folded_output(self) -> str:
        """One line of the output: the whole of it is counted, not shown."""
        rows = self.text.splitlines()
        return rows[0] if len(rows) == 1 else f"▸ {len(rows)} lines"

    def on_click(self) -> None:
        """A click opens what is folded."""
        if self.folded:
            self.unfold()

    def start(self) -> None:
        """The tool is running."""
        self.started = time.time()
        self.refresh()

    def finish(self, content: str, is_error: bool = False, diff: str = "") -> None:
        """The tool is done."""
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
            """The dots have nothing left to say."""
        self.duration = time.time() - self.started
        self.content = content
        self.is_error = is_error
        self.diff = diff
        self.refresh()
