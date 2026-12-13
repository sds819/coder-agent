"""The completion of a file path after an `@`."""

import asyncio
from pathlib import Path

from coderagent.ui.widgets.path_suggester import PathSuggester


def _suggest(tmp_path, value: str) -> str | None:
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# hi\n", encoding="utf-8")
    return asyncio.run(PathSuggester(tmp_path).get_suggestion(value))


def test_a_file_is_completed(tmp_path):
    assert _suggest(tmp_path, "@README") == "@README.md"


def test_the_text_before_the_at_is_kept(tmp_path):
    assert _suggest(tmp_path, "look at @READ") == "look at @README.md"


def test_a_directory_is_completed_to_the_file_in_it(tmp_path):
    assert _suggest(tmp_path, "@src/app") == "@src/app.py"


def test_nothing_without_an_at(tmp_path):
    assert _suggest(tmp_path, "README") is None


def test_an_at_inside_a_word_is_not_a_path(tmp_path):
    assert _suggest(tmp_path, "write to me@example") is None


def test_a_path_that_does_not_exist_is_not_suggested(tmp_path):
    assert _suggest(tmp_path, "@nothing") is None


def test_the_hidden_directories_are_left_out(tmp_path):
    (tmp_path / ".git").mkdir(exist_ok=True)
    (tmp_path / ".git" / "config.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    suggester = PathSuggester(tmp_path)
    assert "a.py" in suggester.paths()
    assert ".git/config.py" not in suggester.paths()


def test_the_walk_stops_at_the_depth(tmp_path):
    """A file deep in the tree is not mentioned by hand."""
    deep = tmp_path / "a" / "b" / "c" / "d" / "e"
    deep.mkdir(parents=True)
    (deep / "far.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "near.py").write_text("x = 1\n", encoding="utf-8")
    suggester = PathSuggester(tmp_path)
    assert "near.py" in suggester.paths()
    assert not any(path.endswith("far.py") for path in suggester.paths())


def test_the_walk_stops_at_the_number_of_files(tmp_path):
    """A tree with too many files does not take the interface with it."""
    for index in range(10):
        (tmp_path / f"file{index}.py").write_text("x = 1\n", encoding="utf-8")
    assert len(PathSuggester(tmp_path, max_files=4).paths()) == 4


def test_the_shallow_files_come_first(tmp_path):
    """The files of the working directory are offered before the ones in a directory."""
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "deep.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "zzz.py").write_text("x = 1\n", encoding="utf-8")

    paths = PathSuggester(tmp_path).paths()

    assert paths.index("zzz.py") < paths.index(Path("sub/deep.py").as_posix())


def test_the_list_of_the_files_does_not_hold_the_interface(tmp_path):
    """The walk happens in a thread: the screen keeps drawing while it runs."""
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    suggester = PathSuggester(tmp_path)
    order = []

    async def go():
        stop = asyncio.Event()

        async def ticker():
            while not stop.is_set():
                order.append("tick")
                await asyncio.sleep(0)

        async def work():
            await suggester.get_suggestion("@a")
            order.append("done")
            stop.set()

        work_task = asyncio.create_task(work())
        ticker_task = asyncio.create_task(ticker())
        await work_task
        await ticker_task

    asyncio.run(go())
    assert order[0] == "tick"
