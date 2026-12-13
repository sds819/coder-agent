"""The registry of the sessions and the queues of the browsers."""

import asyncio
import sys
import threading

import pytest

pytest.importorskip("fastapi")

from coderagent.config.loader import load_config  # noqa: E402
from coderagent.core.session import SessionStore  # noqa: E402
from coderagent.testing.scripted_model import ScriptedModel  # noqa: E402
from coderagent.web.sessions import SUBSCRIBER_SIZE, SessionRegistry  # noqa: E402


def _registry(tmp_path) -> SessionRegistry:
    return SessionRegistry(
        load_config([], cwd=tmp_path),
        tmp_path,
        store=SessionStore(tmp_path / "sessions"),
        model=ScriptedModel([]),
    )


def test_the_registry_survives_a_session_that_changes_its_name(tmp_path):
    """A worker renames a session while a request reads the registry."""
    registry = _registry(tmp_path)
    runtime = registry.create()
    errors: list[Exception] = []

    def rename() -> None:
        current = runtime.session.id
        for index in range(500):
            new = f"new{index}"
            registry.rekey(runtime, current, new)
            current = new

    def read() -> None:
        for _ in range(500):
            try:
                registry.runtimes()
            except RuntimeError as error:
                errors.append(error)

    switch = sys.getswitchinterval()
    sys.setswitchinterval(0.000001)
    """The threads must take turns while the registry is read."""
    try:
        threads = [threading.Thread(target=rename), threading.Thread(target=read)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    finally:
        sys.setswitchinterval(switch)

    assert errors == []
    assert len(registry.runtimes()) == 1
    """The session is under its new name, and the old names are gone."""


def test_the_queue_of_a_browser_is_bounded(tmp_path):
    """A browser that is throttled must not make the server grow."""
    registry = _registry(tmp_path)
    runtime = registry.create()
    loop = asyncio.new_event_loop()
    queue = runtime.attach(loop)

    for index in range(SUBSCRIBER_SIZE + 10):
        runtime.emit({"kind": "note", "text": str(index)})
    loop.run_until_complete(asyncio.sleep(0))

    assert queue.qsize() == SUBSCRIBER_SIZE
    loop.close()
