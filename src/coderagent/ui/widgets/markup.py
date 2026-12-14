"""Text that comes from the model, as markup the interface can show."""


def literal(text: str) -> str:
    """Escape a text, so that Textual does not read it as markup.

    `textual.markup.escape` only escapes the tags of Rich; Textual reads every
    `[` as the start of a tag, so the brackets are escaped by hand.
    """
    return text.replace("[", "\\[")


def head(text: str) -> str:
    """The first line of a text, and the sign that there is more of it.

    This is what is left of a text when the rest of it is folded away.
    """
    lines = text.strip().splitlines()
    if not lines:
        return ""
    return f"{lines[0]} ▸" if len(lines) > 1 else lines[0]
