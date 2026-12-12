"""The command of the model layer: `model-access`.

Two things a user of the package alone needs: a word about whether the layer
works, and a place to look at it. The layer knows more than one model: the
registry says which models exist, and each of them has its own address and key.
"""

import argparse
import json

from models_access import config
from models_access.check import report_text, test_connection
from models_access.diagnose import Settings, effective, models_text, status, text, view
from models_access.env import load_env
from models_access.settings import effective_for
from models_access.state import state_of
from models_access.version import __version__


def _code(report: dict) -> int:
    """The code the shell reads: not zero when the layer cannot do what was asked."""
    test = report.get("test") or {}
    if test and not test.get("ok"):
        return 1
    if not (report.get("aliases") or {}).get("ok", True):
        return 1
    model = report.get("model") or {}
    return 0 if not model.get("model_name") or model.get("api_key_set") else 1


def _of(current: Settings, name: str) -> Settings:
    """The settings of a model: its own entry of the registry, over the ones of the session."""
    entry = (current.models or {}).get(name)
    if entry is None:
        """A name that is not in the registry is just a name."""
        current.model_name = name
        return current
    resolved = effective_for(name, current, entry)
    return Settings(
        model_name=str(resolved.get("model_name") or name),
        model_kwargs=dict(resolved.get("model_kwargs") or {}),
        litellm_config=str(resolved.get("litellm_config") or ""),
        reasoning_effort=str(resolved.get("reasoning_effort") or ""),
        max_retries=int(resolved.get("max_retries") or 0),
        models=current.models,
    )


def _entry_of(args: argparse.Namespace) -> dict:
    """The fields of a model of the registry, as the command was given them."""
    fields = {
        "model_name": args.model_name,
        "api_base": args.api_base,
        "api_key": args.api_key,
        "litellm_config": args.litellm_config,
        "reasoning_effort": args.reasoning_effort,
    }
    given = {key: value for key, value in fields.items() if value is not None}
    if args.max_retries is not None:
        given["max_retries"] = args.max_retries
    return given


def _model_command(args: argparse.Namespace, current: Settings) -> int:
    """The models of the layer: the list, and the change of one of them."""
    if not args.name:
        print("models:")
        print(models_text(status(current)["models"]))
        return 0
    if args.delete:
        path = config.delete_model(args.name)
        print(f"the model {args.name} is taken away: {path}")
        return 0
    given = _entry_of(args)
    if not given:
        print(models_text([_one(current, args.name)]))
        return 0
    path = config.write_model(args.name, given)
    print(f"the model {args.name} is written down: {path}")
    return 0


def _one(current: Settings, name: str) -> dict:
    """The line of one model of the registry."""
    entry = (current.models or {}).get(name) or {}
    found = view(name, effective_for(name, current, entry), "registry")
    found["state"] = state_of(name)
    return found


def main(argv: list[str] | None = None) -> int:
    """The command: the diagnosis of the layer, or the page that shows it."""
    parser = argparse.ArgumentParser(prog="model-access", description="The model layer of the coding agent")
    parser.add_argument("--version", action="version", version=f"model-access {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="say whether the layer works")
    check.add_argument("--model", default="", help="the model to look at")
    check.add_argument("--aliases", default="", help="the file of the aliases")
    check.add_argument("--test", action="store_true", help="call the model once")
    check.add_argument("--json", action="store_true", help="print the diagnosis as JSON")
    models = commands.add_parser("model", help="the models of the layer")
    models.add_argument("name", nargs="?", default="", help="the model to change")
    models.add_argument("--model-name", default=None, help="the model the entry stands for")
    models.add_argument("--api-base", default=None, help="the address of the model")
    models.add_argument("--api-key", default=None, help="the key of the model")
    models.add_argument("--litellm-config", default=None, help="the file of the aliases of the model")
    models.add_argument("--reasoning-effort", default=None, help="how much the model thinks")
    models.add_argument("--max-retries", type=int, default=None, help="how many times a call is tried")
    models.add_argument("--delete", action="store_true", help="take the model away")
    page = commands.add_parser("web", help="the diagnosis in a browser")
    page.add_argument("--host", default="127.0.0.1", help="the address to listen on")
    page.add_argument("--port", type=int, default=8766, help="the port to listen on")
    args = parser.parse_args(argv)

    load_env()
    """The keys of the models are in the environment of the user: the layer finds them."""

    if args.command == "web":
        from models_access.web import serve

        serve(args.host, args.port)
        return 0

    current = config.settings()
    """The settings of the file of the layer. The flags say something else."""
    if args.command == "model":
        return _model_command(args, current)
    if args.model:
        current = _of(current, args.model)
    if args.aliases:
        current.litellm_config = args.aliases
    report = status(current)
    if args.test:
        report["test"] = test_connection(effective(current))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(text(report))
        if "test" in report:
            print(report_text(report["test"]))
    return _code(report)
