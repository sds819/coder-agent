"""The sandboxes of the agent do not outlive the process that made them."""

import logging
import os
import sys
from pathlib import Path

import pytest

from coderagent.environments.bubblewrap import BubblewrapEnvironment
from coderagent.environments.docker import DockerEnvironment, DockerEnvironmentConfig
from coderagent.environments.singularity import SingularityEnvironment


def _fake_executable(tmp_path: Path) -> Path:
    """A program that writes down how it was called, one argument per line."""
    record = tmp_path / "calls.txt"
    program = tmp_path / "fake.py"
    program.write_text(
        "\n".join(
            [
                "import sys",
                "from pathlib import Path",
                f"with Path({str(record)!r}).open('a', encoding='utf-8') as handle:",
                "    handle.write('\\n'.join(sys.argv[1:]) + '\\n')",
            ]
        )
    )
    if os.name == "nt":
        script = tmp_path / "fake-docker.cmd"
        script.write_text(f'@echo off\n"{sys.executable}" "{program}" %*\n')
        return script
    script = tmp_path / "fake-docker"
    script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{program}" "$@"\n')
    script.chmod(0o755)
    return script


def _docker_without_a_container(tmp_path: Path, container_id: str) -> DockerEnvironment:
    """A docker environment that has a container of its own, but no docker."""
    environment = DockerEnvironment.__new__(DockerEnvironment)
    environment.config = DockerEnvironmentConfig(image="python:3.11", executable=str(_fake_executable(tmp_path)))
    environment.container_id = container_id
    return environment


def test_a_container_does_not_outlive_the_process(tmp_path):
    """The container of the agent goes away with the agent."""
    from coderagent.environments import docker

    environment = _docker_without_a_container(tmp_path, "abc")
    docker._CONTAINERS.append(environment)

    docker._stop_containers()

    assert environment.container_id is None
    assert environment not in docker._CONTAINERS


def test_the_cleanup_of_a_container_does_not_go_through_a_shell(tmp_path):
    """A container id is an argument of the program, never a command of a shell."""
    from coderagent.environments import docker

    environment = _docker_without_a_container(tmp_path, "abc; echo owned")
    docker._CONTAINERS.append(environment)

    docker._stop_containers()

    calls = (tmp_path / "calls.txt").read_text(encoding="utf-8")
    assert "stop\nabc; echo owned" in calls
    assert "rm\n-f\nabc; echo owned" in calls


def test_the_cleanup_of_a_container_happens_only_once(tmp_path):
    """A container that is gone is not stopped again."""
    from coderagent.environments import docker

    environment = _docker_without_a_container(tmp_path, "abc")
    docker._CONTAINERS.append(environment)

    docker._stop_containers()
    calls = (tmp_path / "calls.txt").read_text(encoding="utf-8")
    docker._stop_containers()

    assert (tmp_path / "calls.txt").read_text(encoding="utf-8") == calls


def test_the_working_directory_of_the_sandbox_does_not_outlive_the_process():
    """The sandbox of the agent goes away with the agent."""
    from coderagent.environments import bubblewrap

    environment = BubblewrapEnvironment()
    assert environment in bubblewrap._SANDBOXES

    bubblewrap._remove_sandboxes()

    assert environment not in bubblewrap._SANDBOXES
    assert not environment.working_dir.exists()


def test_the_sandbox_of_singularity_does_not_outlive_the_process(tmp_path):
    """The sandbox of the agent goes away with the agent."""
    from coderagent.environments import singularity

    environment = SingularityEnvironment.__new__(SingularityEnvironment)
    environment.config = singularity.SingularityEnvironmentConfig(image="python:3.11")
    environment.sandbox_dir = tmp_path / "sandbox"
    environment.sandbox_dir.mkdir()
    singularity._SANDBOXES.append(environment)

    singularity._remove_sandboxes()

    assert environment not in singularity._SANDBOXES
    assert not environment.sandbox_dir.exists()


def test_a_sandbox_that_cannot_be_built_is_not_built_again_and_again(tmp_path):
    """Without a try the sandbox of a failed build is never built."""
    from coderagent.environments import singularity

    environment = SingularityEnvironment.__new__(SingularityEnvironment)
    environment.config = singularity.SingularityEnvironmentConfig(image="python:3.11", sandbox_build_retries=0)
    environment.logger = logging.getLogger("test")

    with pytest.raises(RuntimeError):
        environment._build_sandbox()
