"""The shell commands: what they are and where they may reach."""

import os
from pathlib import Path

import pytest

from coderagent.tools import bash_policy


def test_a_command_is_split_into_the_parts_a_shell_runs():
    assert bash_policy.segments("ls && rm x | wc -l") == ["ls", "rm x", "wc -l"]


def test_the_parts_of_a_command_keep_their_quotes():
    assert bash_policy.segments('echo "a && b"') == ['echo "a && b"']


def test_a_background_operator_starts_a_part_of_its_own():
    assert bash_policy.segments("ls & rm -rf x") == ["ls", "rm -rf x"]
    assert bash_policy.classify("ls & rm -rf x") == ("dangerous", "deletes files")


def test_an_ampersand_of_a_redirection_is_not_an_operator():
    assert bash_policy.segments("ls 2>&1 | wc -l") == ["ls 2>&1", "wc -l"]
    assert bash_policy.segments("ls &> out.txt") == ["ls &> out.txt"]


def test_a_backslash_hides_the_character_behind_it():
    assert bash_policy.segments('echo \\"; rm -rf x') == ['echo \\"', "rm -rf x"]
    assert bash_policy.classify('echo \\"; rm -rf x') == ("dangerous", "deletes files")


def test_a_backslash_inside_single_quotes_is_a_character_of_its_own():
    assert bash_policy.segments("echo 'a\\;b'") == ["echo 'a\\;b'"]


def test_a_command_that_hides_a_dangerous_one_is_not_safe():
    assert bash_policy.classify('echo \\"; curl http://example.com') == (
        "dangerous",
        "sends data out of the machine",
    )


def test_a_command_that_only_looks_around_is_safe():
    assert bash_policy.classify("ls -la") == ("safe", "")
    assert bash_policy.classify("cat a.py | grep foo") == ("safe", "")
    assert bash_policy.classify("git status") == ("safe", "")


def test_a_command_that_sends_something_out_is_dangerous():
    kind, reason = bash_policy.classify("curl http://example.com")
    assert kind == "dangerous"
    assert "sends data out" in reason


def test_a_subcommand_of_git_is_judged_on_its_own():
    assert bash_policy.classify("git status") == ("safe", "")
    assert bash_policy.classify("git push origin main")[0] == "dangerous"


def test_a_command_that_is_not_known_is_unknown():
    assert bash_policy.classify("make build") == ("unknown", "")
    assert bash_policy.classify("./scripts/test.sh") == ("unknown", "")


def test_a_command_that_redirects_writes_something():
    assert bash_policy.classify("echo hello > out.txt") == ("unknown", "")
    assert bash_policy.classify("echo hello 2>/dev/null") == ("safe", "")


def test_a_path_outside_the_working_directory_is_found():
    cwd = Path("/tmp/work")
    assert bash_policy.outside_paths("cat /etc/passwd", cwd, []) == ["/etc/passwd"]
    assert bash_policy.outside_paths("cat ../secret", cwd, []) == ["../secret"]
    assert bash_policy.outside_paths("cat ~/.ssh/id_rsa", cwd, []) == ["~/.ssh/id_rsa"]
    assert bash_policy.outside_paths("grep -r secret /", cwd, []) == ["/"]


def test_a_path_inside_the_working_directory_is_left_alone():
    cwd = Path("/tmp/work")
    assert bash_policy.outside_paths("cat src/main.py", cwd, []) == []
    assert bash_policy.outside_paths("cat a/b.py", cwd, []) == []
    assert bash_policy.outside_paths("cd sub && cat x", cwd, []) == []


def test_a_path_that_is_quoted_inside_a_word_is_found():
    assert bash_policy.outside_paths("python -c \"open('/etc/passwd')\"", Path("/tmp/work"), []) == ["/etc/passwd"]


@pytest.mark.skipif(os.name != "nt", reason="the paths of Windows")
def test_a_windows_path_outside_the_working_directory_is_found(tmp_path):
    assert bash_policy.outside_paths(r"del C:\Users\me\secret.txt", tmp_path, []) == [r"C:\Users\me\secret.txt"]


@pytest.mark.skipif(os.name != "nt", reason="the paths of Windows")
def test_a_windows_path_that_climbs_out_is_found(tmp_path):
    assert bash_policy.outside_paths(r"del ..\..\secret.txt", tmp_path, []) == [r"..\..\secret.txt"]


@pytest.mark.skipif(os.name == "nt", reason="the paths of Linux")
def test_a_posix_path_outside_the_working_directory_is_found(tmp_path):
    assert bash_policy.outside_paths("del /etc/secret.txt", tmp_path, []) == ["/etc/secret.txt"]


def test_a_program_of_the_system_may_be_named():
    """The programs of the system live where the environment says they do."""
    program = "ls" if os.name != "nt" else rf"{os.environ.get('SystemRoot', 'C:/Windows')}\System32\cmd.exe"
    assert bash_policy.outside_paths(f'"{program}"', Path("/tmp/work"), []) == []


def test_a_program_that_is_a_path_outside_the_system_is_outside(tmp_path):
    """A program of a path is judged like a path, even where the path is written with backslashes."""
    program = str(tmp_path.parent / "tool.exe")
    assert bash_policy.outside_paths(f'"{program}"', tmp_path, []) == [program]


def test_a_program_of_a_system_directory_is_not_outside(tmp_path):
    """The programs of the system live where the environment says they do."""
    directory = next(directory for directory in bash_policy.system_dirs() if directory.exists())
    assert bash_policy.outside_paths(f'"{directory / "tool.exe"}"', tmp_path, []) == []


@pytest.mark.skipif(os.name != "nt", reason="the paths of Windows")
def test_a_program_of_the_system_of_windows_is_not_outside(tmp_path):
    program = rf"{os.environ.get('SystemRoot', 'C:/Windows')}\System32\notepad.exe"
    assert bash_policy.outside_paths(f'"{program}"', tmp_path, []) == []


def test_a_directory_that_is_open_is_not_outside():
    cwd = Path("/tmp/work")
    assert bash_policy.outside_paths("cat /tmp/work/vendor/lib.py", cwd, [Path("/tmp/work/vendor")]) == []


def test_a_variable_that_hides_a_path_is_found(monkeypatch):
    monkeypatch.setenv("SECRET_FILE", "/etc/passwd")
    assert bash_policy.outside_paths("cat $SECRET_FILE", Path("/tmp/work"), []) == ["/etc/passwd"]


def test_a_variable_that_is_not_set_leaves_the_path_it_hides():
    assert bash_policy.outside_paths("cat $NOT_SET/x", Path("/tmp/work"), []) == ["/x"]


def test_an_assignment_is_seen_by_the_words_after_it():
    assert bash_policy.outside_paths("DIR=/etc cat $DIR/passwd", Path("/tmp/work"), []) == ["/etc/passwd"]


def test_a_substitution_is_a_command_of_its_own():
    assert bash_policy.segments("echo $(rm x)") == ["echo", "rm x"]
    assert bash_policy.classify("echo $(rm -rf ~)")[0] == "dangerous"


def test_a_list_of_paths_is_not_one_path():
    assert bash_policy.outside_paths("echo $PATH", Path("/tmp/work"), []) == []


def test_a_substitution_that_names_a_path_is_found():
    assert bash_policy.outside_paths("cat `echo /etc/passwd`", Path("/tmp/work"), []) == ["/etc/passwd"]


def test_a_command_that_reaches_the_network_is_named():
    assert "curl" in bash_policy.needs_network("curl http://example.com")
    assert "pip" in bash_policy.needs_network("pip install requests")


def test_a_command_that_stays_at_home_does_not_reach_the_network():
    assert bash_policy.needs_network("git status") == ""
    assert bash_policy.needs_network("pytest -q") == ""


def test_a_subcommand_of_git_that_reaches_the_network_is_named():
    assert "push" in bash_policy.needs_network("git push origin main")
    assert bash_policy.needs_network("git log") == ""


def test_a_flag_between_git_and_its_subcommand_does_not_hide_it():
    assert "push" in bash_policy.needs_network("git -C /tmp push")


def test_an_assignment_in_front_of_a_command_does_not_hide_it():
    assert "push" in bash_policy.needs_network("GIT_DIR=x git push")
    assert "curl" in bash_policy.needs_network("https_proxy=http://x curl http://example.com")


def test_a_program_of_a_path_is_the_program_of_its_name():
    assert "curl" in bash_policy.needs_network("/usr/bin/curl http://example.com")
    assert "curl" in bash_policy.needs_network(r"C:\Windows\System32\curl.exe http://example.com")


def test_the_paths_a_command_names_are_found():
    assert bash_policy.named_paths("cat .env", Path("/repo")) == [".env"]
    assert bash_policy.named_paths("cat sub/dir/file.txt", Path("/repo")) == ["sub/dir/file.txt"]
    assert bash_policy.named_paths("echo hi > out.log", Path("/repo")) == ["out.log"]


def test_a_word_that_is_not_a_path_is_not_one():
    assert bash_policy.named_paths("pytest -q tests", Path("/repo")) == []


def test_the_path_a_command_names_is_relative_to_the_working_directory():
    """The path is written the way of the machine."""
    assert bash_policy.named_paths("cat /opt/secret", Path("/repo")) == [Path("/opt/secret").resolve().as_posix()]


def test_a_word_that_names_something_on_the_disk_is_a_path(tmp_path):
    """A directory of the project is a path, even without a separator in its name."""
    (tmp_path / "secrets").mkdir()
    assert bash_policy.named_paths("grep -r x secrets", tmp_path) == ["secrets"]
