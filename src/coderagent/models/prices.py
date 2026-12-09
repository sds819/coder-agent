"""The prices of the models, read from the table that comes with litellm.

Importing litellm takes seconds. The table of the prices is a json file that
comes with it, and reading that file is fast. It is the table litellm itself
uses: the agent asks litellm for the local one, so that no price map is
fetched from the internet.
"""

import importlib.util
import json
from functools import cache
from pathlib import Path

TABLE = "model_prices_and_context_window_backup.json"
"""The name of the file of the price table in the package of litellm."""


@cache
def table() -> dict | None:
    """The table of the prices: the models litellm knows, and what they cost.

    None when the file is not there: litellm then has to answer, and that
    costs the seconds that its import costs.
    """
    spec = importlib.util.find_spec("litellm")
    if spec is None or not spec.submodule_search_locations:
        return None
    for folder in spec.submodule_search_locations:
        file = Path(folder) / TABLE
        if file.is_file():
            try:
                return json.loads(file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
    return None


def known(model: str) -> bool:
    """Whether the table of the prices has the model.

    The name of a model may carry the provider in front of it: litellm looks
    for `openai/gpt-4o` and for `gpt-4o`, and finds the second one.
    """
    prices = table()
    if prices is None:
        return False
    if model in prices:
        return True
    return "/" in model and model.split("/", 1)[1] in prices
