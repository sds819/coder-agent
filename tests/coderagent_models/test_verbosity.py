"""How much the model says."""

from coderagent_models.verbosity import VERBOSITIES, note


def test_every_level_has_a_note():
    assert all(note(level) for level in VERBOSITIES)


def test_no_level_means_no_note():
    """The habit of the model is the habit of the model."""
    assert note("") == ""
