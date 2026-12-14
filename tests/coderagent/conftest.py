"""The tests of the coding agent never touch the data of the user."""

import pytest

from tests.coderagent.gitd import GitDaemon


@pytest.fixture(autouse=True)
def _coder_home(tmp_path, tmp_path_factory, monkeypatch):
    """The user level data goes to a temporary directory, not to the one of the user.

    The home of the coder and the home of the model layer are named apart: the
    layer keeps its files in its own home, and the coder never moves it. The
    files of mini-swe-agent are named too: the keys of the models live in those
    files, and a test has to read none of them.

    The home of the user is a directory of its own, outside the working
    directory of the test: the relay of cc-switch is written there, and a path
    like `~/.ssh/id_rsa` has to stay outside the bounds of the working
    directory.
    """
    monkeypatch.setenv("MSWEA_CODER_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("MSWEA_MODEL_HOME", str(tmp_path / "layer"))
    monkeypatch.setenv("MSWEA_GLOBAL_CONFIG_DIR", str(tmp_path / "mini"))
    home = tmp_path_factory.mktemp("userhome")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))


@pytest.fixture
def daemon(tmp_path):
    """A repository of skills that is served over the git protocol."""
    server = GitDaemon(tmp_path)
    yield server
    server.close()
