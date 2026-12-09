"""The stylesheet of the web interface.

The sidebar is a grid. Its column has to stay pinned to the width of the
sidebar: a long title in the list of the sessions must not widen the column,
or the button above it grows with it and its label leaves the column.
"""

from pathlib import Path

CSS = Path(__file__).parents[3] / "src" / "coderagent" / "web" / "static" / "app.css"


def test_the_column_of_the_sidebar_is_pinned():
    assert "grid-template-columns: minmax(0, 1fr)" in CSS.read_text(encoding="utf-8")


def test_the_lists_of_the_sidebar_can_shrink():
    text = CSS.read_text(encoding="utf-8")
    assert "#sessions { flex: 0 1 auto; min-height: 0; min-width: 0;" in text
    assert "#files { flex: 0 1 auto; min-height: 60px; max-height: 22vh; min-width: 0;" in text


def test_the_input_is_below_the_conversation(make_client):
    """The input is a region of its own: the markup puts it under the messages."""
    page = make_client().get("/").text

    assert 'class="stream"' in page
    assert page.index('id="messages"') < page.index('id="composer"')


def test_the_input_keeps_the_room_it_needs():
    """The input never shrinks: a short window takes the room from the messages."""
    text = CSS.read_text(encoding="utf-8")

    assert "flex: 0 0 auto;" in text
    assert ".messages { flex: 1 1 auto; min-height: 0; overflow: auto;" in text
