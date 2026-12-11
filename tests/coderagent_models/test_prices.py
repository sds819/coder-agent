"""The prices of the models: the table that comes with litellm."""

import subprocess
import sys

from coderagent_models import prices


def test_the_table_answers_for_the_model():
    """The name of a model may carry the provider in front of it."""
    assert prices.known("gpt-4o")
    assert prices.known("openai/gpt-4o")
    assert not prices.known("there-is-no-such-model")


def test_the_price_is_known_without_importing_litellm():
    """The import of litellm takes seconds: the money is not worth it."""
    script = (
        "from coderagent_models.backends import has_price;"
        "assert has_price('gpt-4o');"
        "assert not has_price('there-is-no-such-model');"
        "import sys;"
        "assert 'litellm' not in sys.modules"
    )
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
