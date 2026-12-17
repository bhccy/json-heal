"""Command line interface for ``json-heal``."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Optional, Sequence

from . import __version__
from .api import extract_all, heal
from .errors import JSONHealError

EXIT_OK = 0
EXIT_NEEDS_REPAIR = 1
EXIT_ERROR = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="json-heal",
        description="Repair malformed JSON produced by LLMs: trailing commas, "
        "single quotes, comments, unquoted keys, truncation and more.",
        epilog="Exit codes: 0 success, 1 --check found a repair is needed, "
        "2 invalid input or usage error.",
    )
    parser.add_argument(
        "file",
        nargs="?",
        default="-",
        help="path to a JSON file, or '-' to read standard input (default)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="do not print JSON; exit 1 if the input needs repair, 0 if it is "
        "already valid, 2 if it cannot be recovered",
    )
    parser.add_argument(
        "--report",
        action="store_true",
        help="print the repairs that were applied to standard error",
    )
    parser.add_argument(
        "--extract-all",
        action="store_true",
        dest="extract_all",
        help="find and repair every JSON value in the input; print a JSON array",
    )
    parser.add_argument(
        "--indent",
        type=int,
        default=2,
        metavar="N",
        help="indentation used for output (default: 2, use 0 for compact)",
    )
    parser.add_argument(
        "-o",
        "--output",
        metavar="PATH",
        help="write the result to PATH instead of standard output",
    )
    parser.add_argument(
        "--version", action="version", version="%(prog)s " + __version__
    )
    return parser


def _read_input(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def _format(value, indent: int) -> str:
    if indent <= 0:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return json.dumps(value, ensure_ascii=False, indent=indent)


def _check(text: str, args: argparse.Namespace) -> int:
    try:
        result = heal(text)
    except JSONHealError as exc:
        print("json-heal: invalid JSON that could not be repaired: %s" % exc,
              file=sys.stderr)
        return EXIT_ERROR
    if not result.was_repaired:
        print("json-heal: ok", file=sys.stderr)
        return EXIT_OK
    if args.report:
        print("json-heal: would repair: " + ", ".join(result.repairs),
              file=sys.stderr)
        if result.duplicate_keys:
            print("json-heal: duplicate keys: " + ", ".join(result.duplicate_keys),
                  file=sys.stderr)
    else:
        print("json-heal: needs repair", file=sys.stderr)
    return EXIT_NEEDS_REPAIR


def _emit(payload: str, args: argparse.Namespace) -> int:
    """Print the result, or write it to ``--output`` when given."""
    if not args.output:
        try:
            print(payload)
        except BrokenPipeError:  # pragma: no cover - shell pipe closed early
            return EXIT_OK
        return EXIT_OK
    try:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(payload + "\n")
    except OSError as exc:
        print("json-heal: cannot write %s: %s" % (args.output, exc), file=sys.stderr)
        return EXIT_ERROR
    return EXIT_OK


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        text = _read_input(args.file)
    except OSError as exc:
        print("json-heal: cannot read %s: %s" % (args.file, exc), file=sys.stderr)
        return EXIT_ERROR

    if not text.strip():
        print("json-heal: the input is empty", file=sys.stderr)
        return EXIT_ERROR

    if args.check:
        if args.output:
            print("json-heal: --check does not write output", file=sys.stderr)
            return EXIT_ERROR
        return _check(text, args)

    if args.extract_all:
        try:
            values = extract_all(text)
        except JSONHealError as exc:
            print("json-heal: %s" % exc, file=sys.stderr)
            return EXIT_ERROR
        if not values:
            print("json-heal: no JSON value found", file=sys.stderr)
            return EXIT_ERROR
        if args.report:
            print(
                "json-heal: extracted %d JSON value(s)" % len(values),
                file=sys.stderr,
            )
        return _emit(_format(values, args.indent), args)

    try:
        result = heal(text)
    except JSONHealError as exc:
        print("json-heal: %s" % exc, file=sys.stderr)
        return EXIT_ERROR

    if args.report:
        if result.was_repaired:
            print(
                "json-heal: repaired %d issue(s): %s"
                % (len(result.repairs), ", ".join(result.repairs)),
                file=sys.stderr,
            )
            if result.duplicate_keys:
                print(
                    "json-heal: duplicate keys (last value kept): "
                    + ", ".join(result.duplicate_keys),
                    file=sys.stderr,
                )
        else:
            print("json-heal: valid JSON, no repairs needed", file=sys.stderr)

    return _emit(_format(result.data, args.indent), args)


def run(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point used by the ``json-heal`` console script."""
    return main(argv)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
