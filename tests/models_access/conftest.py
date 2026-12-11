"""The tests of the model access layer never touch the data of the user."""

import pytest


@pytest.fixture(autouse=True)
def _coder_home(tmp_path, monkeypatch):
    """The user level data goes to a temporary directory, not to the one of the user."""
    monkeypatch.setenv("MSWEA_CODER_HOME", str(tmp_path / "home"))


@pytest.fixture(autouse=True)
def _no_relay_of_the_user(tmp_path, monkeypatch):
    """The relay of cc-switch is a file of the user: the tests do not read it."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
