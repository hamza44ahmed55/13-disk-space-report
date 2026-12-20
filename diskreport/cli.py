"""The command line.

    scan   the tree, the biggest folders, and what could not be read
    why    what a single folder's size is made of

Exit codes, because a script needs to tell these apart:
  0  done, everything under the folder was read
  1  done, but something could not be read and is missing from the total
  2  the request itself was wrong (no such folder, a path outside the walk)
"""

from __future__ import annotations

import argparse
import json
import sys

from diskreport import report, tree
from diskreport.tree import SpaceError


class CliError(Exception):
    """A problem the person can fix, printed without a traceback."""


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise CliError(message)


def size_of(text: str) -> int:
    """A size a person types: 500, 20k, 3M, 1G."""
    units = {"k": 1024, "m": 1024 ** 2, "g": 1024 ** 3, "t": 1024 ** 4}
    cleaned = text.strip().lower().rstrip("b")
    try:
        if cleaned and cleaned[-1] in units:
            return int(float(cleaned[:-1]) * units[cleaned[-1]])
        return int(float(cleaned))
    except (ValueError, IndexError):
        raise CliError(f"{text} is not a size (try 500, 20k, 3M or 1G)") from None


def build_parser() -> Parser:
    top = Parser(prog="space.py", description="Which folder ate the disk.")
    sub = top.add_subparsers(dest="command", parser_class=Parser)

    scan = sub.add_parser("scan", help="walk a folder and say where the space went")
    scan.add_argument("--in", dest="root", required=True, help="the folder to walk")
    scan.add_argument("--depth", type=int, default=2, help="how many levels to print")
    scan.add_argument("--max-depth", type=int, default=64, help="how deep the walk may go")
    scan.add_argument("--top", type=int, default=10, help="how many big folders to list")
    scan.add_argument("--min-size", default="0", help="ignore folders smaller than this")
    scan.add_argument("--follow-links", action="store_true",
                      help="count files behind links (folders are still not re-entered)")
    scan.add_argument("--all-filesystems", action="store_true",
                      help="enter other mounted filesystems instead of stopping at them")
    scan.add_argument("--lang", default="en", choices=["ar", "en"])
    scan.add_argument("--json", action="store_true")

    why = sub.add_parser("why", help="what one folder's size is made of")
    why.add_argument("--in", dest="root", required=True)
    why.add_argument("--path", required=True, help="a folder inside --in")
    why.add_argument("--max-depth", type=int, default=64)
    why.add_argument("--lang", default="en", choices=["ar", "en"])
    why.add_argument("--json", action="store_true")
    return top


def nodes_payload(result: tree.Walk) -> list[dict]:
    """Every folder as a flat row: a nested tree here would put the recursion back that
    the walk itself was written to avoid, and a flat list is easier for a script."""
    rows = []
    stack = [(result.root, 0)]
    while stack:
        node, depth = stack.pop()
        rows.append({"path": node.path, "depth": depth, "bytes": node.total_bytes,
                     "own_bytes": node.own_bytes, "files": node.files,
                     "stopped": node.stopped or None})
        for child in node.children:
            stack.append((child, depth + 1))
    rows.sort(key=lambda row: row["path"])
    return rows


def cmd_scan(args) -> int:
    if args.depth < 0:
        raise CliError("--depth cannot be negative")
    if args.top < 0:
        raise CliError("--top cannot be negative")
    min_bytes = size_of(args.min_size)
    result = tree.walk(args.root, args.max_depth, args.follow_links, not args.all_filesystems)
    biggest = tree.top_folders(result, args.top, min_bytes)
    if args.json:
        print(json.dumps({"root": result.root.path, "bytes": result.total_bytes,
                          "dirs": result.dirs, "files": result.files, "deepest": result.deepest,
                          "links_skipped": result.links_skipped,
                          "hardlinks_saved": result.hardlinks_saved,
                          "biggest": [{"path": n.path, "bytes": n.total_bytes} for n in biggest],
                          "errors": [{"path": p, "reason": r} for p, r in result.errors],
                          "nodes": nodes_payload(result)}, ensure_ascii=False, indent=1))
    else:
        print(report.tree_text(result, args.depth, min_bytes, args.lang))
        print()
        print(report.top_text(result, biggest, args.lang))
        extra = report.errors_text(result, args.lang)
        if extra:
            print()
            print(extra)
    return 1 if result.errors else 0


def cmd_why(args) -> int:
    result = tree.walk(args.root, args.max_depth)
    node = tree.find(result, args.path)
    if args.json:
        print(json.dumps({"path": node.path, "bytes": node.total_bytes,
                          "own_bytes": node.own_bytes, "files": node.files,
                          "children": [{"path": child.path, "bytes": child.total_bytes}
                                       for child in node.children],
                          "errors": [{"path": p, "reason": r} for p, r in result.errors],
                          "repeats": [{"path": p, "reason": r} for p, r in result.repeats],
                          "mounts": [{"path": p, "reason": r} for p, r in result.mounts_skipped]},
                         ensure_ascii=False, indent=1))
    else:
        print(report.why_text(node, args.lang))
        extra = report.errors_text(result, args.lang)
        if extra:
            print()
            print(extra)
    # A number that is missing part of the tree is not a clean answer, exactly as in scan.
    return 1 if result.errors else 0


HANDLERS = {"scan": cmd_scan, "why": cmd_why}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv and argv[0] in ("-h", "--help", "help"):
            print("usage: space.py <command> [options]")
            print("  scan --in ~/Downloads [--depth 2] [--top 10] [--min-size 20M]")
            print("  why  --in ~/Downloads --path ~/Downloads/videos")
            print("exit: 0 everything was read, 1 something could not be, 2 the request was wrong")
            return 0
        if not argv:
            raise CliError("no command given (use scan or why)")
        if argv[0] not in HANDLERS:
            raise CliError(f"unknown command: {argv[0]} (use scan or why)")
        args = build_parser().parse_args(argv)
        return HANDLERS[args.command](args)
    except CliError as error:
        message = str(error)
    except SpaceError as error:
        message = str(error)
    except OSError as error:
        message = f"cannot read or write a file: {error.strerror or error}"
    except Exception as error:  # never show a traceback over somebody's disk
        message = f"unexpected error: {error}"
    print(f"error: {' '.join(message.split())}", file=sys.stderr)
    return 2
