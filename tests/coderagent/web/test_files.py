"""The files of the working directory, seen from the browser."""

from pathlib import Path

import pytest

import coderagent

pytest.importorskip("fastapi")


@pytest.fixture
def project(make_client, tmp_path):
    """A web interface with a small project in the working directory."""
    (tmp_path / "hello.txt").write_text("hi there\n", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "nested.txt").write_text("nested\n", encoding="utf-8")
    return make_client()


def test_the_directory_is_listed(project):
    response = project.get("/api/files", params={"path": "", "depth": 1})

    assert response.status_code == 200
    names = [entry["name"] for entry in response.json()["entries"]]
    assert "hello.txt" in names
    assert "sub" in names
    assert [entry for entry in response.json()["entries"] if entry["name"] == "hello.txt"][0]["size"] == 9


def test_the_tree_is_listed_to_the_depth_that_is_asked_for(project):
    entries = project.get("/api/files", params={"path": "", "depth": -1}).json()["entries"]

    assert any(entry["path"].endswith("sub/nested.txt") for entry in entries)


def test_the_default_directory_is_listed(project):
    """The path of the panel is absolute, so the way back to the default directory is needed."""
    listing = project.get("/api/files", params={"path": ".", "depth": 1}).json()

    assert "hello.txt" in [entry["name"] for entry in listing["entries"]]


def test_the_page_has_a_button_to_go_back_to_the_default_directory(project):
    """The button brings the panel of the files back to the directory of the agent."""
    page = project.get("/").text

    assert 'id="files-home"' in page
    assert 'id="list-files"' in page
    assert 'id="file-path"' in page


def test_the_button_is_wired():
    """The button of the page calls the list of the files with the default directory."""
    script = Path(coderagent.__file__).parent / "web" / "static" / "app.js"

    assert 'getElementById("files-home")' in script.read_text(encoding="utf-8")


def test_a_file_is_read(project):
    response = project.get("/api/file", params={"path": "hello.txt"})

    assert response.status_code == 200
    assert "hi there" in response.json()["content"]
    assert response.json()["is_error"] is False


def test_a_file_that_is_outside_the_working_directory_is_refused(project):
    assert project.get("/api/file", params={"path": "../../etc/passwd"}).status_code == 403
    assert project.get("/api/file", params={"path": "/etc/passwd"}).status_code == 403
    assert project.get("/api/files", params={"path": ".."}).status_code == 403
    assert project.get("/api/diff", params={"path": "/etc/passwd"}).status_code == 403


def test_a_path_that_is_not_a_directory_is_refused(project):
    assert project.get("/api/files", params={"path": "hello.txt"}).status_code == 400


def test_the_diff_of_the_working_tree_is_answered(project):
    response = project.get("/api/diff", params={"path": "hello.txt"})

    assert response.status_code == 200
    assert "diff" in response.json()
    """Outside of a repository the answer is the error of git, not a crash."""


def test_a_denied_path_is_refused(make_client, tmp_path):
    """The paths the configuration denies are off limits for the browser too."""
    (tmp_path / "secret.env").write_text("token\n", encoding="utf-8")
    project = make_client(project_config="permissions:\n  deny_paths: ['*.env']\n")

    assert project.get("/api/file", params={"path": "secret.env"}).status_code == 403


def test_only_the_directories_of_the_agent_are_listed(make_client, tmp_path, monkeypatch):
    """The panel shows the directories the user opened to the agent, and nothing else."""
    home = tmp_path / "home"
    home.mkdir()
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "note.txt").write_text("hello\n", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("no\n", encoding="utf-8")
    monkeypatch.setenv("MSWEA_CODER_HOME", str(home))
    (home / "config.yaml").write_text(f"permissions:\n  include_dirs: ['{workspace}']\n", encoding="utf-8")

    project = make_client()
    listing = project.get("/api/files", params={"path": ""}).json()

    assert [entry["name"] for entry in listing["entries"]] == ["note.txt"]
    assert listing["path"] == str(workspace)
    assert project.get("/api/files", params={"path": str(tmp_path)}).status_code == 403
