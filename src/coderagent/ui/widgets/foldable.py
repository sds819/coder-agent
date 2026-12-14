"""A widget whose text can be folded into one line and opened again."""


class Foldable:
    """The text of a step of a turn can be folded away, and opened again.

    A step of a turn is over: the answer of the turn is what matters. The user
    may want to see the step anyway, so a click opens it.
    """

    folded: bool = False

    def fold(self) -> None:
        """Show one line of it."""
        self.folded = True
        self._repaint()

    def unfold(self) -> None:
        """Show all of it."""
        self.folded = False
        self._repaint()

    def _repaint(self) -> None:
        """Draw the widget again."""
        self.refresh()
