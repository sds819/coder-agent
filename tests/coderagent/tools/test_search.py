import pytest

from coderagent.testing.factory import build_context
from coderagent.tools.builtin.search import GlobTool, GrepTool, LsTool


def _link(target, name) -> None:
    """A link on this machine, when this machine allows one.

    Windows asks for a privilege that a user does not always have, so a test
    that needs a link is skipped there, not failed.
    """
    try:
        name.symlink_to(target)
    except OSError:
        pytest.skip("this machine does not allow a link")


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "pkg").mkdir()
    """The files are written with the line ending of Linux, so their size is the same everywhere."""
    (tmp_path / "pkg" / "core.py").write_text("def main():\n    return 42\n", encoding="utf-8", newline="\n")
    (tmp_path / "pkg" / "util.py").write_text("VALUE = 1\n", encoding="utf-8", newline="\n")
    (tmp_path / "README.md").write_text("# Title\nvalue here\n", encoding="utf-8", newline="\n")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "dep.py").write_text("ignored = True\n", encoding="utf-8", newline="\n")
    return tmp_path


@pytest.fixture
def ctx(tree):
    return build_context(tree)


def test_glob_matches_across_directories(ctx, tree):
    result = GlobTool().run({"pattern": "**/*.py"}, ctx)
    assert result.content.splitlines() == ["pkg/core.py", "pkg/util.py"]


def test_glob_does_not_cross_directories_with_a_single_star(ctx):
    assert "No files matched" in GlobTool().run({"pattern": "*.py"}, ctx).content


def test_glob_skips_ignored_directories(ctx):
    assert "node_modules" not in GlobTool().run({"pattern": "**/*.py"}, ctx).content


def test_glob_reports_when_nothing_matches(ctx):
    assert "No files matched" in GlobTool().run({"pattern": "**/*.rs"}, ctx).content


def test_glob_truncates_long_result_lists(ctx, tree):
    for index in range(250):
        (tree / f"file{index}.txt").write_text("x", encoding="utf-8")
    result = GlobTool().run({"pattern": "*.txt"}, ctx)
    assert "more matches not shown" in result.content
    assert len(result.content.splitlines()) == 201


def test_grep_returns_matching_lines(ctx):
    result = GrepTool().run({"pattern": "value"}, ctx)
    assert result.content == "README.md:2:value here"


def test_grep_can_list_the_matching_files(ctx):
    result = GrepTool().run({"pattern": "VALUE", "output_mode": "files_with_matches"}, ctx)
    assert result.content == "pkg/util.py"


def test_grep_can_count_the_matches_per_file(ctx):
    result = GrepTool().run({"pattern": "e", "output_mode": "count"}, ctx)
    assert result.content == "README.md:2\npkg/core.py:2"


def test_grep_is_case_insensitive_on_demand(ctx):
    assert "No matches" in GrepTool().run({"pattern": "title"}, ctx).content
    assert GrepTool().run({"pattern": "title", "-i": True}, ctx).content == "README.md:1:# Title"


def test_grep_can_limit_the_files_it_looks_at(ctx):
    result = GrepTool().run({"pattern": "value", "glob": "**/*.md"}, ctx)
    assert result.content == "README.md:2:value here"
    assert "No matches" in GrepTool().run({"pattern": "value", "glob": "**/*.py"}, ctx).content


def test_grep_rejects_bad_input(ctx):
    assert "invalid regular expression" in GrepTool().run({"pattern": "["}, ctx).content
    assert "output_mode" in GrepTool().run({"pattern": "x", "output_mode": "nope"}, ctx).content
    assert GrepTool().run({}, ctx).is_error


def test_grep_skips_binary_files(ctx, tree):
    (tree / "blob.bin").write_bytes(b"\x00value\x00")
    assert GrepTool().run({"pattern": "value"}, ctx).content == "README.md:2:value here"


def test_grep_does_not_read_a_file_that_is_too_big(ctx, tree):
    """A file that is too big is not read into the memory of the agent."""
    (tree / "big.txt").write_bytes(b"value here\n" + b"x" * (4 * 1024 * 1024))

    result = GrepTool().run({"pattern": "value"}, ctx)

    assert result.content.startswith("README.md:2:value here")
    assert "too big to search" in result.content
    assert "big.txt" in result.content


def test_ls_lists_directories_and_files(ctx, tree):
    result = LsTool().run({"path": "."}, ctx)
    """The order of the names is the one of the machine, so the names are compared as a set."""
    assert sorted(result.content.splitlines()) == ["README.md (19 B)", "pkg/"]


def test_ls_can_recurse(ctx, tree):
    result = LsTool().run({"path": ".", "depth": -1}, ctx)
    assert "pkg/core.py (26 B)" in result.content.splitlines()


def test_ls_rejects_missing_paths(ctx):
    assert LsTool().run({"path": "nope"}, ctx).is_error
    assert LsTool().run({"path": "README.md"}, ctx).is_error


def test_grep_does_not_read_through_a_symlink_out_of_the_tree(ctx, tree, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    (outside / "secret.txt").write_text("value here\n", encoding="utf-8")
    _link(outside / "secret.txt", tree / "link.txt")
    assert GrepTool().run({"pattern": "value"}, ctx).content == "README.md:2:value here"


def test_grep_reads_a_symlink_that_stays_in_the_tree(ctx, tree):
    _link(tree / "README.md", tree / "link.md")
    assert "link.md:2:value here" in GrepTool().run({"pattern": "value"}, ctx).content


def test_ls_shows_the_size_of_the_link_not_the_one_of_the_target(ctx, tree, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    secret = outside / "secret.txt"
    secret.write_text("x" * 500, encoding="utf-8")
    _link(secret, tree / "link.txt")
    assert "500 B" not in LsTool().run({"path": "."}, ctx).content


def test_a_search_stops_when_the_turn_is_interrupted(ctx, tree):
    """A search of a big tree takes a while: the turn may be stopped in the middle."""
    for index in range(200):
        (tree / f"file{index}.txt").write_text("x", encoding="utf-8")
    ctx.cancel = lambda: True

    assert "interrupted" in GlobTool().run({"pattern": "*.txt"}, ctx).content
    assert "interrupted" in GrepTool().run({"pattern": "x"}, ctx).content


def test_a_search_runs_when_the_turn_goes_on(ctx, tree):
    ctx.cancel = lambda: False
    assert GlobTool().run({"pattern": "**/*.py"}, ctx).metadata["count"] == 2
    assert GrepTool().run({"pattern": "value"}, ctx).content == "README.md:2:value here"
