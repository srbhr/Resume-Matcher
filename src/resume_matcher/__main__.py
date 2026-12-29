"""Parse documents, compare a pair or rank a folder locally."""

import argparse
from importlib import import_module

COMMANDS = {
    "parse": "parse",
    "compare": "compare",
    "search": "search",
    "download-model": "download",
}


def main() -> None:
    parser = argparse.ArgumentParser(prog="resume-matcher", description=__doc__)
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("options", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        command = import_module(
            f".cli.{COMMANDS[args.command]}", package="resume_matcher"
        )
    except ModuleNotFoundError as exc:
        extra = "search" if args.command == "search" else "classic"
        parser.error(
            f"Install the {extra} extra to use {args.command} (missing {exc.name})."
        )
    command.main(args.options)


if __name__ == "__main__":
    main()
