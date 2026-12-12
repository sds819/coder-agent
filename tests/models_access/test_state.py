"""The state of a model: the answer of the last try-out of it."""

from models_access import state


def test_a_model_that_was_never_tried_out_has_no_state():
    assert state.states() == {}
    assert state.state_of("cheap") == ""


def test_the_state_of_a_model_is_written_down():
    state.set_state("cheap", True)

    assert state.states() == {"cheap": True}
    assert state.state_of("cheap") == "ok"


def test_a_model_that_did_not_answer_is_marked_as_failed():
    state.set_state("cheap", False)

    assert state.state_of("cheap") == "fail"


def test_a_model_without_a_name_has_no_state():
    state.set_state("", True)

    assert state.states() == {}


def test_the_state_of_one_model_does_not_take_the_state_of_another():
    state.set_state("cheap", True)
    state.set_state("strong", False)

    assert state.states() == {"cheap": True, "strong": False}
