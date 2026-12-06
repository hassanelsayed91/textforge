"""Command line interface for TextForge."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import core
from .core import Step, parse_pipeline

BANNER = "TextForge {v} - batch text transformations".format(v=core.VERSION)


def _utf8_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass


# --------------------------------------------------------------------------- #
# steps built from the command line switches
# --------------------------------------------------------------------------- #
def build_steps(args: argparse.Namespace) -> list[Step]:
    """Pipeline first, then the single switches in a fixed order."""
    steps: list[Step] = []
    if getattr(args, "pipeline", ""):
        steps.extend(parse_pipeline(args.pipeline))

    if getattr(args, "case", None):
        steps.append(core.make_step("case", args.case))
    for pair in getattr(args, "replace", None) or []:
        steps.append(core.make_step("replace", pair))
    for pair in getattr(args, "replace_i", None) or []:
        steps.append(core.make_step("replace-i", pair))
    for pair in getattr(args, "regex_replace", None) or []:
        steps.append(core.make_step("regex-replace", pair))
    if getattr(args, "trim", None):
        steps.append(core.make_step("trim", args.trim))
    if getattr(args, "squeeze", False):
        steps.append(core.make_step("squeeze"))
    if getattr(args, "sort", None):
        steps.append(core.make_step("sort", args.sort))
    if getattr(args, "unique", False):
        steps.append(core.make_step("unique"))
    if getattr(args, "reverse", False):
        steps.append(core.make_step("reverse"))
    if getattr(args, "number", None):
        steps.append(core.make_step("number", args.number))
    if getattr(args, "prefix", None):
        steps.append(core.make_step("prefix", args.prefix))
    if getattr(args, "suffix", None):
        steps.append(core.make_step("suffix", args.suffix))
    if getattr(args, "wrap", None):
        steps.append(core.make_step("wrap", args.wrap))
    if getattr(args, "truncate", None):
        steps.append(core.make_step("truncate", args.truncate))
    if getattr(args, "join", None):
        steps.append(core.make_step("join", args.join))
    if getattr(args, "split", None):
        steps.append(core.make_step("split", args.split))
    if getattr(args, "dedupe_words", False):
        steps.append(core.make_step("dedupe-words"))
    if getattr(args, "escape", False):
        steps.append(core.make_step("escape"))
    if getattr(args, "unescape", False):
        steps.append(core.make_step("unescape"))
    if getattr(args, "url_encode", False):
        steps.append(core.make_step("url-encode"))
    if getattr(args, "url_decode", False):
        steps.append(core.make_step("url-decode"))
    if getattr(args, "base64", False):
        steps.append(core.make_step("base64"))
    if getattr(args, "base64_decode", False):
        steps.append(core.make_step("base64-decode"))
    if getattr(args, "strip_bom", False):
        steps.append(core.make_step("strip-bom"))
    if getattr(args, "add_bom", False):
        steps.append(core.make_step("add-bom"))
    return steps


def _print_steps(steps: list[Step]) -> None:
    if not steps:
        print("  no operation selected - the text stays unchanged")
        return
    for index, step in enumerate(steps, start=1):
        print(f"   {index}. {step.label}")


def _show_plan(results: list[core.BatchResult]) -> None:
    for result in results:
        mark = {"planned": ">>", "written": "OK", "skipped": "--",
                "error": "!!"}.get(result.status, "  ")
        line = f"  {mark} {result.source}"
        if result.status in ("planned", "written"):
            line += f"  ->  {result.target}"
        if result.message:
            line += f"   ({result.message})"
        print(line)


# --------------------------------------------------------------------------- #
# commands
# --------------------------------------------------------------------------- #
def cmd_transform(args: argparse.Namespace) -> int:
    steps = build_steps(args)
    try:
        text, encoding = core.read_file(args.file, args.encoding)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    result, error = core.preview(text, steps)
    if error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(f"\n{BANNER}\n")
    print(f"  file:     {args.file}  ({encoding})")
    _print_steps(steps)

    if args.diff:
        diff = core.unified_diff(text, result, Path(args.file).name)
        print()
        print(diff if diff else "  (no changes)")
        print()
        return 0

    if args.output:
        try:
            out = core.write_file(args.output, result,
                                  encoding=args.out_encoding or encoding,
                                  overwrite=args.overwrite)
        except (OSError, FileExistsError, UnicodeEncodeError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(f"\n  written:  {out}\n")
        return 0

    print()
    print(result)
    print()
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    try:
        text, encoding = core.read_file(args.file, args.encoding)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    stats = core.text_stats(text)
    print(f"\n{BANNER}\n")
    print(f"  file:              {args.file}  ({encoding})")
    print(f"  characters:        {stats['characters']}")
    print(f"  characters (tight):{stats['characters_no_spaces']:>10}")
    print(f"  words:             {stats['words']}")
    print(f"  unique words:      {stats['unique_words']}")
    print(f"  lines:             {stats['lines']}")
    print(f"  non-empty lines:   {stats['non_empty_lines']}")
    print(f"  paragraphs:        {stats['paragraphs']}")
    print(f"  size (utf-8):      {core.human_size(stats['bytes_utf8'])}\n")
    return 0


def cmd_batch_plan(args: argparse.Namespace) -> int:
    steps = build_steps(args)
    try:
        results = core.plan_batch(args.paths, steps, args.out,
                                  encoding=args.encoding, overwrite=args.overwrite,
                                  suffix=args.name_suffix, only_changed=args.only_changed,
                                  patterns=args.pattern or core.DEFAULT_BATCH_PATTERNS,
                                  recursive=not args.no_recursive)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"\n{BANNER}\n")
    print(f"  output folder: {args.out}")
    _print_steps(steps)
    print()
    _show_plan(results)
    planned = sum(1 for r in results if r.status == "planned")
    print(f"\n  {planned} file(s) ready, {len(results)} file(s) found")
    print("  run the same command with 'batch run' to write them\n")
    return 0


def cmd_batch_run(args: argparse.Namespace) -> int:
    steps = build_steps(args)
    try:
        results, journal = core.run_batch(args.paths, steps, args.out,
                                          encoding=args.encoding,
                                          out_encoding=args.out_encoding,
                                          overwrite=args.overwrite, suffix=args.name_suffix,
                                          only_changed=args.only_changed,
                                          patterns=args.pattern or core.DEFAULT_BATCH_PATTERNS,
                                          recursive=not args.no_recursive)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"\n{BANNER}\n")
    print(f"  output folder: {args.out}")
    _print_steps(steps)
    print()
    _show_plan(results)
    written = sum(1 for r in results if r.status == "written")
    skipped = sum(1 for r in results if r.status == "skipped")
    errors = sum(1 for r in results if r.status == "error")
    print(f"\n  {written} written, {skipped} skipped, {errors} error(s)")
    if journal:
        print(f"  undo journal: {journal}")
        print(f"  undo with:    textforge undo {journal}")
    print()
    return 1 if errors else 0


def cmd_journals(args: argparse.Namespace) -> int:
    print(f"\n{BANNER}\n")
    folders = core.list_journals()
    if not folders:
        print("  no undo journal yet\n")
        return 0
    for path in folders:
        print(f"  {path}")
    print()
    return 0


def cmd_undo(args: argparse.Namespace) -> int:
    try:
        messages = core.undo_journal(args.journal)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"\n{BANNER}\n")
    for message in messages:
        print(f"  {message}")
    print()
    return 0


def cmd_ops(args: argparse.Namespace) -> int:
    print(f"\n{BANNER}\n")
    for operation in core.OPERATIONS:
        print(f"  {operation.name:<18} {operation.summary}")
        print(f"  {'':<18} example: {operation.example}")
    print()
    return 0


def cmd_encodings(args: argparse.Namespace) -> int:
    print(f"\n{BANNER}\n")
    for encoding in core.ENCODINGS:
        print(f"  {encoding}")
    print("\n  detection order: utf-8-sig, utf-8, cp1256 (Arabic), cp1252, latin-1\n")
    return 0


def cmd_gui(args: argparse.Namespace) -> int:
    try:
        from .gui import main as gui_main
    except ImportError as exc:
        print(f"Tkinter is not available: {exc}", file=sys.stderr)
        return 1
    gui_main()
    return 0


# --------------------------------------------------------------------------- #
# parser
# --------------------------------------------------------------------------- #
def add_transform_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--pipeline", default="",
                        help="ordered pipeline, e.g. 'case:upper;replace:foo=bar'")
    parser.add_argument("--case", help="upper / lower / title / sentence / camel / "
                                       "pascal / snake / kebab / constant / alternating")
    parser.add_argument("--replace", action="append", metavar="OLD=NEW",
                        help="literal replacement (repeatable)")
    parser.add_argument("--replace-i", action="append", metavar="OLD=NEW",
                        help="literal replacement, ignore case (repeatable)")
    parser.add_argument("--regex-replace", action="append", metavar="PAT=NEW",
                        help="regular expression replacement (repeatable)")
    parser.add_argument("--trim", nargs="?", const="trailing",
                        help="trim the line edges: trailing / leading / both")
    parser.add_argument("--squeeze", action="store_true", help="collapse repeated spaces")
    parser.add_argument("--sort", nargs="?", const="asc", help="asc / desc / natural")
    parser.add_argument("--unique", action="store_true", help="remove duplicate lines")
    parser.add_argument("--reverse", action="store_true", help="reverse the line order")
    parser.add_argument("--number", nargs="?", const="1", help="number the lines")
    parser.add_argument("--prefix", help="add a prefix to every line")
    parser.add_argument("--suffix", help="add a suffix to every line")
    parser.add_argument("--wrap", help="wrap the long lines at this width")
    parser.add_argument("--truncate", help="cut the text to this many characters")
    parser.add_argument("--join", help="join the lines with this separator")
    parser.add_argument("--split", help="split the text on this separator")
    parser.add_argument("--dedupe-words", action="store_true", help="remove repeated words")
    parser.add_argument("--escape", action="store_true", help="escape HTML characters")
    parser.add_argument("--unescape", action="store_true", help="unescape HTML characters")
    parser.add_argument("--url-encode", action="store_true", help="percent-encode")
    parser.add_argument("--url-decode", action="store_true", help="decode percent-encoding")
    parser.add_argument("--base64", action="store_true", help="encode as base64")
    parser.add_argument("--base64-decode", action="store_true", help="decode base64")
    parser.add_argument("--strip-bom", action="store_true", help="remove the byte order mark")
    parser.add_argument("--add-bom", action="store_true", help="add a byte order mark")


def add_batch_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("paths", nargs="+", help="files or folders to process")
    parser.add_argument("--out", required=True, help="output folder (never the source folder)")
    parser.add_argument("--encoding", help="read the source with this encoding")
    parser.add_argument("--out-encoding", help="write the result with this encoding")
    parser.add_argument("--overwrite", action="store_true",
                        help="allow replacing files that already exist")
    parser.add_argument("--name-suffix", dest="name_suffix", default="",
                        help="add this suffix to the output names")
    parser.add_argument("--only-changed", action="store_true",
                        help="skip the files where nothing changes")
    parser.add_argument("--pattern", action="append",
                        help="file pattern to collect (default: *.txt and *.md)")
    parser.add_argument("--no-recursive", action="store_true",
                        help="do not look inside sub folders")
    add_transform_options(parser)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="textforge",
        description="Batch text transformations with a safe pipeline.",
    )
    parser.add_argument("--version", action="version", version=f"TextForge {core.VERSION}")

    sub = parser.add_subparsers(dest="command", required=True)

    transform = sub.add_parser("transform", help="transform one file")
    transform.add_argument("file", help="the file to read")
    transform.add_argument("-o", "--output", help="write the result here (never overwrites)")
    transform.add_argument("--encoding", help="read the file with this encoding")
    transform.add_argument("--out-encoding", help="write the result with this encoding")
    transform.add_argument("--overwrite", action="store_true",
                           help="allow replacing the output file")
    transform.add_argument("--diff", action="store_true",
                           help="show a unified diff instead of the result")
    add_transform_options(transform)
    transform.set_defaults(func=cmd_transform)

    stats = sub.add_parser("stats", help="show statistics about a file")
    stats.add_argument("file")
    stats.add_argument("--encoding", help="read the file with this encoding")
    stats.set_defaults(func=cmd_stats)

    batch = sub.add_parser("batch", help="transform many files")
    batch_sub = batch.add_subparsers(dest="batch_command", required=True)
    batch_plan = batch_sub.add_parser("plan", help="preview a batch run")
    add_batch_options(batch_plan)
    batch_plan.set_defaults(func=cmd_batch_plan)
    batch_run = batch_sub.add_parser("run", help="run a batch")
    add_batch_options(batch_run)
    batch_run.set_defaults(func=cmd_batch_run)

    journals = sub.add_parser("journals", help="list the undo journals")
    journals.set_defaults(func=cmd_journals)

    undo = sub.add_parser("undo", help="undo a batch run")
    undo.add_argument("journal", help="the journal file to undo")
    undo.set_defaults(func=cmd_undo)

    ops = sub.add_parser("ops", help="list every operation")
    ops.set_defaults(func=cmd_ops)

    encodings = sub.add_parser("encodings", help="list the supported encodings")
    encodings.set_defaults(func=cmd_encodings)

    gui = sub.add_parser("gui", help="open the desktop app")
    gui.set_defaults(func=cmd_gui)

    return parser


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, FileExistsError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
