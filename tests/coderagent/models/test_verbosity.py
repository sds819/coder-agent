"""How much the model says, in the prompt of the agent."""

import pytest

from coderagent.config.schema import Config
from coderagent.run import build_loop
from coderagent_models.verbosity import VERBOSITIES, note


def test_a_level_that_does_not_exist_is_refused():
    with pytest.raises(ValueError, match="unknown verbosity"):
        Config(model={"verbosity": "huge"})


def test_the_note_goes_into_the_system_prompt(tmp_path):
    config = Config(model={"verbosity": "low"})
    loop = build_loop(config, tmp_path)
    assert note("low") in loop.system_prompt


def test_without_a_level_the_prompt_stays_the_same(tmp_path):
    config = Config()
    loop = build_loop(config, tmp_path)
    assert not any(note(level) in loop.system_prompt for level in VERBOSITIES)
