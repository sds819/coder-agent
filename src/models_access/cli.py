"""The command of the model layer: `model-access`.

Two things a user of the package alone needs: a word about whether the layer
works, and a place to look at it.
"""

import argparse
import json

from models_access import config
from models_access.check import report_text, test_connection
from models_access.diagnose import effective, status, text
from models_access.env import load_env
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
    if args.model:
        current.model_name = args.model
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
