"""The look of the pages: the glass of Apple, the plain day and the plain night.

The visitor picks one of the three in the top bar and it is kept in a cookie,
so the page comes up in that look right away, without a flash of the other one.
"""

from typing import Any

THEMES = ("glass", "light", "dark")
"""The looks of the pages: the glass of Apple, the plain day, the plain night."""

DEFAULT_THEME = "glass"
"""The look of the pages when nothing else says which one."""

COOKIE = "coder_theme"
"""The cookie that holds the look the visitor chose."""


def theme_of(request: Any) -> str:
    """The look the visitor chose.

    A look that is not one of the three is ignored: the glass is the default.
    """
    choice = request.cookies.get(COOKIE, "").strip().lower()
    return choice if choice in THEMES else DEFAULT_THEME
