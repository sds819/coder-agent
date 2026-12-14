# The coding agent

- The coding agent (`coder`) is an interactive AI software engineering agent: it reads the code,
  writes the code, runs the commands and tells the user what it changed.
- The idea of this project is to write the simplest, smallest, most readable agent.

The project is structured as

```bash
coderagent/core  # The agent loop, the session, the context engine, the sandbox
coderagent/tools  # The tools the agent has and the permission layer around them
coderagent/models  # The routing, the settings and the door to the check-up of a model
coderagent/environments  # The sandboxes the commands run in
coderagent/ui  # The terminal interface, the web interface
coderagent/extensions  # Hooks, plugins, skills, MCP servers
coderagent/run.py  # The entry point into the agent from another program
```

- The model layer (`model-access`, imported as `models_access`) is a package of its own: which
  vendor a model is, where its key is, how it is called. It lives in its own repository
  (`sds819/model-access`), and this repository depends on it (`model-access>=0.5`).
  The dependency goes one way only: `coderagent` → `models_access`.
  The layer does not import `coderagent`, it can be built as its own wheel, and any other
  system may take it. A test keeps that true (`tests/models_access/test_standalone.py`, in
  the repository of the layer).
  It has a version of its own and its own release (by hand, in its own repository).
  It brings a command of its own (`model-access check`, `model-access web`): the diagnosis of the
  layer, for the systems that took it alone. The diagnosis lives in the package
  (`models_access/diagnose.py`), so every surface tells the same story.
- `coderagent/models` and `coderagent/core` do not import each other. A test keeps that true
  (`tests/coderagent/test_no_cycle.py`).
- The settings of a model live in the file of the layer (`~/.model-access/settings.yaml`).
  The layer owns that file and its page (`model-access web`) writes it; the agent reads it as
  one more layer of its own configuration. The agent's web settings page does not configure a
  model any more. The layer has a home of its own (`MSWEA_MODEL_HOME`), and the home of the
  coder (`MSWEA_CODER_HOME`) never moves it: the layer reads nothing in the home of the coder.
- The agent never writes the file of the layer. It names the model in its own file
  (`model.model_name` in `~/.coderagent/config.yaml`), and that name may be the name of a
  configuration of the layer. When the model is called, the layer resolves the name into the
  model, the address and the key (`models_access.settings.effective_for`): the agent hands the
  name over, the layer does the rest. The name of the agent's own file wins over the one of
  the layer; the settings of the layer win over the ones of the agent.
- The keys of the models are in the environment, and the layer looks for them itself
  (`models_access.env`): the shell of the user first, then `~/.model-access/.env` and last
  cc-switch. The agent reads the file of the layer and its own one (`~/.coderagent/.env`) for
  itself, the file of the layer first. A layer that stands on its own has to find the
  keys without the coding agent.

- The project embraces polymorphism: Every individual class should be simple, but we offer alternatives
- Every use case should start with the run script, that picks one model and one environment to run

# Environment

- The versions of the dependencies are pinned in `uv.lock`. Install them with `uv sync --locked --extra full`
  and run everything in that environment: `uv run --locked --extra full pytest ...`, the same for `ruff`, `mkdocs`
  and `coder`.
- A change of `pyproject.toml` needs a new lock file: run `uv lock` and commit it. `--locked` fails when the two
  disagree, so a stale lock is a broken build, not a surprise.

# Style guide

1. Target python 3.10 or higher
2. Use python with type annotations. Use `list` instead of `List`.
3. Use `pathlib` instead of `os.path`. Use `Path.read_text()` over `with ...open()` constructs.
4. Use `typer` to add interfaces
5. Keep code comments to a minimum and only highlight particularly logically challenging things
6. Do not append to the README unless specifically requested
7. Use `jinja` for formatting templates
8. Use `dataclass` for keeping track config
9. Do not catch exceptions unless explicitly told to.
10. Write concise, short, minimal code.
11. In most cases, avoid initializing variables just to pass them to a function. Instead just pass the expression to the function directly.
12. Not every exception has to be caught. Exceptions are a good way to show problems to a user.
13. This repository rewards minimal code. Try to be as concise as possible.

Here's an example for rule 11:

```python
# bad
a = func()
Class(a)

# good
Class(func())
```

## Test style

1. Use `pytest`, not `unittest`.
2. <IMPORTANT>Do not mock/patch anything that you're not explicitly asked to do</IMPORTANT>
3. Avoid writing trivial tests. Every test should test for at least one, preferably multiple points of failure
4. Avoid splitting up code in multiple lines like this: `a=func()\n assert a=b`. Instead, just do `assert func() == b`
5. The first argument to `pytest.mark.parametrize` should be a tuple (not a string! not a list!), the second argument must be a list (not a tuple!).

Here's an example for rule 4:

```python
# bad
result = func()
assert result == b

# good
assert func() == b
```

# Commit messages

Use the following format for commit messages:

- `ci: description` for all testing related changes, and changes to github workflows etc.
- `dev: description` for development related changes, including updates to the cursor or claude rules
- `fix(component): description` for bug fixes
- `feat(component): description` for new features
- `enh(component): description` for enhancements
- `docs: description` for documentation
- `ref(component): description` for refactoring
- `chore: description` for maintenance tasks (pre-commit hooks, imports, etc.)

Generally, the description should focus on the intent of the changes, not the implementation details.

## Style notes

<IMPORTANT>Do **NOT** add "Co-authored-by: Cursor" lines to the commit message or to the trailer.</IMPORTANT>

## Reviewing

While preparing the commit message, flag critical issues that should be addressed before committing. Do not flag style issues or minor changes.

Flag the following:

- Anything that might raise an unhandled exception in an unintentional manner
- Anything that looks logically wrong or inconsistent
- Breaking changes to protocols/interfaces without corresponding updates to implementations

Flag the following style issue as minor:

- Imports not at top of file

## Components

Use these component names in parentheses for `fix`, `feat`, `enh`, and `ref` commits:

- `models` - Changes to model interfaces (litellm, streaming, routing)
- `agents` - Changes to the agent loop and the context engine
- `env` - Changes to environments (docker, local, singularity, bubblewrap, swerex)
- `config` - Changes to configuration files or config handling
- `run` - Changes to the run script
- `tools` - Changes to the tools and the permission layer
- `ui` - Changes to the terminal and the web interface
- `cli` - Changes to CLI argument handling
- `deps` - Dependency updates
