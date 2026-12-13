import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from coderagent.environments.local import LocalEnvironment, LocalEnvironmentConfig


def test_local_environment_config_defaults():
    """Test that LocalEnvironmentConfig has correct default values."""
    config = LocalEnvironmentConfig()

    assert config.cwd == ""
    assert config.env == {}
    assert config.timeout == 30


def test_local_environment_basic_execution():
    """Test basic command execution in local environment."""
    env = LocalEnvironment()

    result = env.execute({"command": "echo 'hello world'"})
    assert result["returncode"] == 0
    assert "hello world" in result["output"]


def test_local_environment_set_env_variables():
    """Test setting environment variables in the local environment."""
    env = LocalEnvironment(env={"TEST_VAR": "test_value", "ANOTHER_VAR": "another_value"})

    # Test single environment variable
    result = env.execute({"command": f"echo {_var('TEST_VAR')}"})
    assert result["returncode"] == 0
    assert "test_value" in result["output"]

    # Test multiple environment variables
    result = env.execute({"command": f"echo {_var('TEST_VAR')} {_var('ANOTHER_VAR')}"})
    assert result["returncode"] == 0
    assert "test_value another_value" in result["output"]


def test_local_environment_existing_env_variables():
    """Test that existing environment variables are preserved and merged."""
    with patch.dict(os.environ, {"EXISTING_VAR": "existing_value"}):
        env = LocalEnvironment(env={"NEW_VAR": "new_value"})

        # Test that both existing and new variables are available
        result = env.execute({"command": f"echo {_var('EXISTING_VAR')} {_var('NEW_VAR')}"})
        assert result["returncode"] == 0
        assert "existing_value new_value" in result["output"]


def test_local_environment_env_variable_override():
    """Test that config env variables override existing ones."""
    with patch.dict(os.environ, {"CONFLICT_VAR": "original_value"}):
        env = LocalEnvironment(env={"CONFLICT_VAR": "override_value"})

        result = env.execute({"command": f"echo {_var('CONFLICT_VAR')}"})
        assert result["returncode"] == 0
        assert "override_value" in result["output"]


def test_local_environment_custom_cwd():
    """Test executing commands in a custom working directory."""
    with tempfile.TemporaryDirectory() as temp_dir:
        env = LocalEnvironment(cwd=temp_dir)

        result = env.execute({"command": _where()})
        assert result["returncode"] == 0
        assert temp_dir in result["output"]


def test_local_environment_cwd_parameter_override():
    """Test that the cwd parameter in execute() overrides the config cwd."""
    with tempfile.TemporaryDirectory() as temp_dir1, tempfile.TemporaryDirectory() as temp_dir2:
        env = LocalEnvironment(cwd=temp_dir1)

        # Execute with different cwd parameter
        result = env.execute({"command": _where()}, cwd=temp_dir2)
        assert result["returncode"] == 0
        assert temp_dir2 in result["output"]


def test_local_environment_default_cwd():
    """Test that commands use os.getcwd() when no cwd is specified."""
    env = LocalEnvironment()
    current_dir = os.getcwd()

    result = env.execute({"command": _where()})
    assert result["returncode"] == 0
    assert current_dir in result["output"]


def test_local_environment_command_failure():
    """Test that command failures are properly captured."""
    env = LocalEnvironment()

    result = env.execute({"command": "exit 1"})
    assert result["returncode"] == 1
    assert result["output"] == ""


def test_local_environment_nonexistent_command():
    """Test execution of non-existent command."""
    env = LocalEnvironment()

    result = env.execute({"command": "nonexistent_command_12345"})
    assert result["returncode"] != 0
    assert "nonexistent_command_12345" in result["output"] or "command not found" in result["output"]


def test_local_environment_stderr_capture():
    """Test that stderr is properly captured."""
    env = LocalEnvironment()

    result = env.execute({"command": "echo 'error message' >&2"})
    assert result["returncode"] == 0
    assert "error message" in result["output"]


def test_local_environment_timeout():
    """Test timeout functionality returns structured output instead of raising."""
    env = LocalEnvironment(timeout=1)

    result = env.execute({"command": "sleep 2"})
    assert result["returncode"] == -1
    assert "timed out" in result["exception_info"]
    assert result["extra"]["exception_type"] == "TimeoutExpired"


def test_local_environment_timeout_kills_child_process():
    """Test that timeout kills shell-spawned child processes."""
    with tempfile.TemporaryDirectory() as temp_dir:
        pid_file = Path(temp_dir) / "child.pid"
        script = Path(temp_dir) / "child.py"
        script.write_text(
            "\n".join(
                [
                    "import os",
                    "import sys",
                    "import time",
                    "from pathlib import Path",
                    "Path(sys.argv[1]).write_text(str(os.getpid()))",
                    "while True:",
                    "    time.sleep(1)",
                ]
            )
        )

        env = LocalEnvironment(timeout=1)
        result = env.execute({"command": f"{_quote(sys.executable)} {_quote(str(script))} {_quote(str(pid_file))}"})

        assert result["returncode"] == -1
        child_pid = _read_pid(pid_file)
        try:
            assert _process_exited(child_pid)
        finally:
            _kill_process_if_running(child_pid)


def test_the_output_of_a_command_that_prints_too_much_is_bounded():
    """A command that prints more than the memory of the machine must not take the agent down."""
    with tempfile.TemporaryDirectory() as temp_dir:
        script = Path(temp_dir) / "loud.py"
        script.write_text("print('x' * 12000000)")

        env = LocalEnvironment(timeout=120)
        result = env.execute({"command": f"{_quote(sys.executable)} {_quote(str(script))}"})

    assert result["returncode"] == 0
    assert len(result["output"]) < 12000000
    assert "the middle of the output is not shown" in result["output"]


def _quote(path: str) -> str:
    """A path that the shell of this machine understands."""
    return shlex.quote(path) if os.name == "posix" else f'"{path}"'


def _var(name: str) -> str:
    """The name of a variable, the way the shell of this machine writes it."""
    return f"%{name}%" if os.name == "nt" else f"${name}"


def _where() -> str:
    """The command that prints the working directory, the way of this machine."""
    return "cd" if os.name == "nt" else "pwd"


def _lines(*lines: str) -> str:
    """The command that prints several lines, the way of this machine."""
    return _python("; ".join(f"print({line!r})" for line in lines))


def _write_file(text: str, name: str) -> str:
    """The command that writes a text into a file, the way of this machine."""
    return f"echo {text}>{name}" if os.name == "nt" else f"echo {text} > {name}"


def _read_file(name: str) -> str:
    """The command that prints the content of a file, the way of this machine."""
    return f"type {name}" if os.name == "nt" else f"cat {name}"


def _python(code: str) -> str:
    """The command that runs a piece of python, the way of this machine."""
    return f"{_quote(sys.executable)} -c {_quote(code)}"


def _read_pid(pid_file: Path) -> int:
    for _ in range(50):
        if pid_file.is_file() and (content := pid_file.read_text().strip()):
            return int(content)
        time.sleep(0.1)
    raise AssertionError(f"child never wrote its pid to {pid_file}")


def _process_exited(pid: int) -> bool:
    """Whether a process is gone.

    On Windows `os.kill` ends the process instead of asking about it, so the
    list of the tasks is the way to ask.
    """
    if os.name == "nt":
        for _ in range(20):
            listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True, check=False)
            if str(pid) not in listed.stdout:
                return True
            time.sleep(0.1)
        return False
    for _ in range(20):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.1)
    return False


def _kill_process_if_running(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, check=False)
        return
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def test_local_environment_custom_timeout():
    """Test custom timeout configuration."""
    config = LocalEnvironmentConfig(timeout=5)
    env = LocalEnvironment(**config.__dict__)

    assert env.config.timeout == 5


@pytest.mark.parametrize(
    ("command", "expected_returncode"),
    [
        ("echo 'test'", 0),
        ("exit 1", 1),
        ("exit 42", 42),
    ],
)
def test_local_environment_return_codes(command, expected_returncode):
    """Test that various return codes are properly captured."""
    env = LocalEnvironment()

    result = env.execute({"command": command})
    assert result["returncode"] == expected_returncode


def test_local_environment_multiline_output():
    """Test handling of multiline command output."""
    env = LocalEnvironment()

    result = env.execute({"command": _lines("line1", "line2", "line3")})
    assert result["returncode"] == 0
    output_lines = result["output"].strip().split("\n")
    assert len(output_lines) == 3
    assert "line1" in output_lines[0]
    assert "line2" in output_lines[1]
    assert "line3" in output_lines[2]


def test_local_environment_file_operations():
    """Test file operations in the local environment."""
    with tempfile.TemporaryDirectory() as temp_dir:
        env = LocalEnvironment(cwd=temp_dir)

        # Create a file
        result = env.execute({"command": _write_file("test content", "test.txt")})
        assert result["returncode"] == 0

        # Read the file
        result = env.execute({"command": _read_file("test.txt")})
        assert result["returncode"] == 0
        assert "test content" in result["output"]

        # Verify file exists
        test_file = Path(temp_dir) / "test.txt"
        assert test_file.exists()
        assert test_file.read_text().strip() == "test content"


def test_local_environment_shell_features():
    """Test that shell features like pipes and redirects work."""
    env = LocalEnvironment()

    # Test pipe
    result = env.execute({"command": "echo 'hello world' | grep 'world'"})
    assert result["returncode"] == 0
    assert "hello world" in result["output"]

    # Test command substitution
    result = env.execute({"command": "echo $(echo 'nested')"})
    assert result["returncode"] == 0
    assert "nested" in result["output"]


def test_the_template_vars_do_not_hold_the_keys_of_the_user(monkeypatch):
    """The keys of the user never reach the prompt of the model."""
    monkeypatch.setenv("THE_KEY_OF_THE_USER", "the secret")
    env = LocalEnvironment()
    assert "THE_KEY_OF_THE_USER" not in env.get_template_vars()
    assert env.get_template_vars()["cwd"] == ""
    """The configuration of the environment is still there."""
