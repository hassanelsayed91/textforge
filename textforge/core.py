"""TextForge core engine.

Batch text transformations with a safe pipeline:
  * 25+ text operations (case, replace, sort, wrap, trim, encode, ...)
  * ordered pipelines: "case:upper;replace:foo=bar;wrap:80"
  * encoding detection (utf-8 / utf-8-sig / cp1256 / cp1252 / latin-1)
  * batch mode writes into a separate output folder - it NEVER overwrites
    a file that already exists
  * every batch run writes an undo journal, so it can be rolled back
  * statistics and a unified diff for the before/after preview
  * everything is local - no network code at all
"""

from __future__ import annotations

import base64
import binascii
import codecs
import difflib
import html
import os
import re
import shutil
import textwrap
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Optional, Sequence
from urllib.parse import quote, unquote

APP_NAME = "TextForge"
VERSION = "1.0.0"
PROJECT_URL = "https://github.com/hassanelsayed91/textforge"

ENCODINGS = ["utf-8", "utf-8-sig", "cp1256", "cp1252", "latin-1"]
DEFAULT_BATCH_PATTERNS = ("*.txt", "*.md")
MAX_PREVIEW_DIFF = 4000


# --------------------------------------------------------------------------- #
# paths
# --------------------------------------------------------------------------- #
def data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_NAME


def journal_dir() -> Path:
    return data_dir() / "journals"


# --------------------------------------------------------------------------- #
# steps
# --------------------------------------------------------------------------- #
@dataclass
class Step:
    """One operation in a pipeline."""

    name: str
    params: dict = field(default_factory=dict)

    @property
    def label(self) -> str:
        if "mode" in self.params:
            return f"{self.name} -> {self.params['mode']}"
        if "pattern" in self.params:
            return f"{self.name} -> {self.params['pattern']} = {self.params['replacement']}"
        value = self.params.get("value", "")
        if value:
            return f"{self.name} -> {value}"
        return self.name

    def to_dict(self) -> dict:
        return {"name": self.name, "params": dict(self.params)}


@dataclass(frozen=True)
class Operation:
    name: str
    summary: str
    example: str
    argument: str = ""          # hint shown in the GUI


def _operations() -> tuple[Operation, ...]:
    return (
        Operation("case", "Change the letter case", "case:upper",
                  "upper / lower / title / sentence / camel / pascal / snake / kebab / constant / alternating"),
        Operation("replace", "Replace text (literal)", "replace:old=new", "old=new"),
        Operation("replace-i", "Replace text (literal, ignore case)", "replace-i:old=new", "old=new"),
        Operation("regex-replace", "Replace text (regular expression)", "regex-replace:\\d+=N", "pattern=replacement"),
        Operation("regex-replace-i", "Replace text (regex, ignore case)", "regex-replace-i:old=new", "pattern=replacement"),
        Operation("trim", "Remove spaces at the line edges", "trim:trailing", "trailing / leading / both"),
        Operation("squeeze", "Collapse repeated spaces", "squeeze", "optional: blank=true removes empty lines"),
        Operation("sort", "Sort the lines", "sort:asc", "asc / desc / natural"),
        Operation("unique", "Remove duplicate lines", "unique", "optional: case=insensitive"),
        Operation("reverse", "Reverse the order of the lines", "reverse", ""),
        Operation("number", "Number the lines", "number:1", "start number"),
        Operation("prefix", "Add a prefix to every line", "prefix:>> ", "text"),
        Operation("suffix", "Add a suffix to every line", "suffix: <<", "text"),
        Operation("remove-prefix", "Remove a prefix from every line", "remove-prefix:>> ", "text"),
        Operation("remove-suffix", "Remove a suffix from every line", "remove-suffix: <<", "text"),
        Operation("wrap", "Wrap the long lines", "wrap:80", "width"),
        Operation("truncate", "Cut the text to a maximum length", "truncate:200", "max characters"),
        Operation("join", "Join all lines into one line", "join:, ", "separator"),
        Operation("split", "Split the text into lines", "split:;", "separator"),
        Operation("dedupe-words", "Remove repeated words", "dedupe-words", "optional: scope=text"),
        Operation("escape", "Escape HTML characters", "escape", ""),
        Operation("unescape", "Unescape HTML characters", "unescape", ""),
        Operation("url-encode", "Percent-encode the text", "url-encode", ""),
        Operation("url-decode", "Decode percent-encoded text", "url-decode", ""),
        Operation("base64", "Encode the text as base64", "base64", ""),
        Operation("base64-decode", "Decode base64 text", "base64-decode", ""),
        Operation("strip-bom", "Remove the byte order mark", "strip-bom", ""),
        Operation("add-bom", "Add a byte order mark", "add-bom", ""),
    )


OPERATIONS = _operations()
OPERATION_NAMES = tuple(op.name for op in OPERATIONS)


def make_step(name: str, argument: str = "") -> Step:
    """Build a step from an operation name and its argument."""
    name = str(name).strip().lower()
    argument = "" if argument is None else str(argument)
    if name not in OPERATION_NAMES:
        raise ValueError(f"unknown operation: {name}")
    if name in ("replace", "replace-i", "regex-replace", "regex-replace-i"):
        pattern, sep, replacement = argument.partition("=")
        if not sep:
            raise ValueError(f"{name} needs 'pattern=replacement'")
        return Step(name, {"pattern": pattern, "replacement": replacement})
    if name == "case":
        if not argument.strip():
            raise ValueError("case needs a mode")
        return Step(name, {"mode": argument.strip().lower()})
    return Step(name, {"value": argument})


def parse_pipeline(spec: str) -> list[Step]:
    """'case:upper;replace:foo=bar' -> [Step(case), Step(replace)]."""
    steps: list[Step] = []
    for chunk in str(spec or "").split(";"):
        if not chunk.strip():
            continue
        name, _, argument = chunk.partition(":")
        steps.append(make_step(name, argument))
    return steps


def step_to_spec(step: Step) -> str:
    if "mode" in step.params:
        return f"{step.name}:{step.params['mode']}"
    if "pattern" in step.params:
        return f"{step.name}:{step.params['pattern']}={step.params['replacement']}"
    value = step.params.get("value", "")
    if value:
        return f"{step.name}:{value}"
    return step.name


def pipeline_to_spec(steps: Sequence[Step]) -> str:
    return ";".join(step_to_spec(step) for step in steps)


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _param(step: Step, *names: str, default=None):
    for name in names:
        if name in step.params:
            return step.params[name]
    return default


def _option(step: Step, name: str, default=None):
    """A named option.

    It is looked up in the params dict first, then inside the step value as
    'name=value' (so 'unique:case=insensitive' works from the command line).
    """
    if name in step.params:
        return step.params[name]
    value = step.params.get("value")
    if isinstance(value, str) and "=" in value:
        key, _, found = value.partition("=")
        if key.strip().lower() == name:
            return found
    return default


def _map_lines(text: str, func: Callable[[str], str]) -> str:
    return "\n".join(func(line) for line in text.split("\n"))


def _split_words(value: str) -> list[str]:
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    value = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", value)
    return [part for part in re.split(r"[\s_\-.]+", value) if part]


def _to_snake(value: str) -> str:
    return "_".join(word.lower() for word in _split_words(value))


def _to_kebab(value: str) -> str:
    return "-".join(word.lower() for word in _split_words(value))


def _to_camel(value: str) -> str:
    words = _split_words(value)
    if not words:
        return ""
    head = words[0].lower()
    tail = "".join(word[:1].upper() + word[1:].lower() for word in words[1:])
    return head + tail


def _to_pascal(value: str) -> str:
    return "".join(word[:1].upper() + word[1:].lower() for word in _split_words(value))


def _to_constant(value: str) -> str:
    return "_".join(word.upper() for word in _split_words(value))


def _to_sentence(text: str) -> str:
    out: list[str] = []
    start = True
    for char in text:
        if start and char.isalpha():
            out.append(char.upper())
            start = False
            continue
        out.append(char.lower())
        if char in ".!?":
            start = True
    return "".join(out)


def _to_alternating(text: str) -> str:
    return "".join(char.upper() if index % 2 else char.lower()
                   for index, char in enumerate(text))


def _natural_key(line: str):
    parts = re.split(r"(\d+)", line.strip().lower())
    key = []
    for part in parts:
        if not part:
            continue
        if part.isdigit():
            key.append((0, int(part), ""))
        else:
            key.append((1, 0, part))
    return key


def _arabic_letters(text: str) -> set[str]:
    """The distinct Arabic letters inside a decoded string."""
    return {char for char in text
            if "\u0620" <= char <= "\u064a" or "\u066e" <= char <= "\u06d3"}


def _looks_like_arabic(data: bytes) -> bool:
    """True when the bytes are more likely cp1256 Arabic than cp1252 Western.

    Two signals are used together:
      * real Arabic text uses many different Arabic letters
      * a short Arabic word is mostly non-ASCII bytes
    A Western text with a couple of accented characters has neither, so the
    cp1252 decoding wins and the file keeps its original meaning.
    """
    try:
        text = data.decode("cp1256")
    except UnicodeDecodeError:
        return False
    letters = _arabic_letters(text)
    if not letters:
        return False
    if len(letters) >= 3:
        return True
    non_ascii = sum(1 for byte in data if byte > 0x7F)
    return bool(non_ascii) and non_ascii * 2 >= len(data)


# --------------------------------------------------------------------------- #
# operations
# --------------------------------------------------------------------------- #
def _step_case(text: str, step: Step) -> str:
    mode = str(_param(step, "mode", "value", default="upper")).strip().lower()
    if mode in ("upper", "ucase"):
        return text.upper()
    if mode in ("lower", "lcase"):
        return text.lower()
    if mode in ("title", "titlecase"):
        return text.title()
    if mode in ("sentence", "sentencecase"):
        return _to_sentence(text)
    if mode == "camel":
        return _map_lines(text, _to_camel)
    if mode == "pascal":
        return _map_lines(text, _to_pascal)
    if mode == "snake":
        return _map_lines(text, _to_snake)
    if mode == "kebab":
        return _map_lines(text, _to_kebab)
    if mode == "constant":
        return _map_lines(text, _to_constant)
    if mode in ("alternating", "alt"):
        return _to_alternating(text)
    raise ValueError(f"unknown case mode: {mode}")


def _step_replace(text: str, step: Step, regex: bool = False,
                  ignore_case: bool = False) -> str:
    pattern = str(_param(step, "pattern", "value", default=""))
    replacement = str(_param(step, "replacement", default=""))
    if not pattern:
        raise ValueError("replace needs a pattern")
    if regex:
        flags = re.IGNORECASE if ignore_case else 0
        compiled = re.compile(pattern, flags)
        return compiled.sub(replacement, text)
    if ignore_case:
        return re.sub(re.escape(pattern), replacement.replace("\\", "\\\\"), text,
                      flags=re.IGNORECASE)
    return text.replace(pattern, replacement)


def _step_trim(text: str, step: Step) -> str:
    mode = str(_option(step, "mode", None) if _option(step, "mode", None) is not None
               else _param(step, "value", default="trailing")).strip().lower()
    if mode == "trailing":
        return _map_lines(text, lambda line: line.rstrip())
    if mode == "leading":
        return _map_lines(text, lambda line: line.lstrip())
    if mode == "both":
        return _map_lines(text, lambda line: line.strip())
    raise ValueError(f"unknown trim mode: {mode}")


def _step_squeeze(text: str, step: Step) -> str:
    drop_spaces = str(_option(step, "spaces", "true")).strip().lower()
    drop_spaces = drop_spaces not in ("false", "0", "no", "off")
    drop_blank = str(_option(step, "blank", "false")).strip().lower()
    drop_blank = drop_blank in ("true", "1", "yes", "on")
    result = re.sub(r"[ \t]+", " ", text) if drop_spaces else text
    if drop_blank:
        result = "\n".join(line for line in result.split("\n") if line.strip())
    return result


def _step_sort(text: str, step: Step) -> str:
    order = str(_option(step, "order", None) if _option(step, "order", None) is not None
                else _param(step, "value", default="asc")).strip().lower()
    lines = text.split("\n")
    if order in ("asc", "natural", "ascending"):
        return "\n".join(sorted(lines, key=_natural_key))
    if order in ("desc", "descending"):
        return "\n".join(sorted(lines, key=_natural_key, reverse=True))
    raise ValueError(f"unknown sort order: {order}")


def _step_unique(text: str, step: Step) -> str:
    case = str(_option(step, "case", "sensitive")).strip().lower()
    insensitive = case in ("insensitive", "ignore", "false")
    seen: set[str] = set()
    result: list[str] = []
    for line in text.split("\n"):
        key = line.strip().lower() if insensitive else line
        if key in seen:
            continue
        seen.add(key)
        result.append(line)
    return "\n".join(result)


def _step_reverse(text: str, step: Step) -> str:
    return "\n".join(reversed(text.split("\n")))


def _step_number(text: str, step: Step) -> str:
    start_raw = _option(step, "start", None)
    if start_raw is None:
        start_raw = _param(step, "value", default="1")
    start = int(str(start_raw))
    separator = str(_option(step, "sep", ". "))
    pad = int(str(_option(step, "pad", "0")))
    result = []
    for index, line in enumerate(text.split("\n"), start=start):
        number = str(index).rjust(pad) if pad else str(index)
        result.append(f"{number}{separator}{line}")
    return "\n".join(result)


def _step_prefix(text: str, step: Step) -> str:
    value = str(_param(step, "value", "text", default=""))
    each = str(_option(step, "each", "true")).strip().lower()
    each = each not in ("false", "0", "no", "off")
    if each:
        return _map_lines(text, lambda line: value + line)
    return value + text


def _step_suffix(text: str, step: Step) -> str:
    value = str(_param(step, "value", "text", default=""))
    each = str(_option(step, "each", "true")).strip().lower()
    each = each not in ("false", "0", "no", "off")
    if each:
        return _map_lines(text, lambda line: line + value)
    return text + value


def _step_remove_prefix(text: str, step: Step) -> str:
    value = str(_param(step, "value", "text", default=""))
    if not value:
        return text
    return _map_lines(text, lambda line: line[len(value):] if line.startswith(value) else line)


def _step_remove_suffix(text: str, step: Step) -> str:
    value = str(_param(step, "value", "text", default=""))
    if not value:
        return text
    return _map_lines(text, lambda line: line[:-len(value)] if value and line.endswith(value) else line)


def _step_wrap(text: str, step: Step) -> str:
    width_raw = _option(step, "width", None)
    if width_raw is None:
        width_raw = _param(step, "value", default="80")
    width = int(str(width_raw))
    if width < 1:
        raise ValueError("the wrap width must be positive")
    result: list[str] = []
    for line in text.split("\n"):
        if len(line) <= width or not line.strip():
            result.append(line)
            continue
        result.extend(textwrap.wrap(line, width=width, break_long_words=True,
                                    break_on_hyphens=False))
    return "\n".join(result)


def _step_truncate(text: str, step: Step) -> str:
    limit_raw = _option(step, "limit", None)
    if limit_raw is None:
        limit_raw = _param(step, "value", default="100")
    limit = int(str(limit_raw))
    if limit < 0:
        raise ValueError("the truncate limit cannot be negative")
    suffix = str(_option(step, "suffix", "…"))
    if len(text) <= limit:
        return text
    keep = max(0, limit - len(suffix))
    return text[:keep] + suffix


def _step_join(text: str, step: Step) -> str:
    separator = _option(step, "sep", None)
    if separator is None:
        separator = _param(step, "value", default=" ")
    return str(separator).join(text.split("\n"))


def _step_split(text: str, step: Step) -> str:
    separator = _option(step, "sep", None)
    if separator is None:
        separator = _param(step, "value", default=",")
    separator = str(separator)
    if not separator:
        raise ValueError("the split separator cannot be empty")
    return "\n".join(part.strip() for part in text.split(separator))


def _step_dedupe_words(text: str, step: Step) -> str:
    scope = str(_option(step, "scope", "line")).strip().lower()

    def fix(line: str) -> str:
        seen: set[str] = set()
        kept: list[str] = []
        for word in line.split():
            key = word.lower()
            if key in seen:
                continue
            seen.add(key)
            kept.append(word)
        return " ".join(kept)

    if scope in ("text", "all", "whole"):
        return fix(text)
    return _map_lines(text, fix)


def _step_escape(text: str, step: Step) -> str:
    return html.escape(text, quote=True)


def _step_unescape(text: str, step: Step) -> str:
    return html.unescape(text)


def _step_url_encode(text: str, step: Step) -> str:
    return quote(text, safe="")


def _step_url_decode(text: str, step: Step) -> str:
    return unquote(text)


def _step_base64(text: str, step: Step) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _step_base64_decode(text: str, step: Step) -> str:
    try:
        return base64.b64decode(text.encode("ascii"), validate=False).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"invalid base64 text: {exc}") from exc


def _step_strip_bom(text: str, step: Step) -> str:
    return text.lstrip("\ufeff")


def _step_add_bom(text: str, step: Step) -> str:
    return "\ufeff" + text


STEP_FUNCS: dict[str, Callable[[str, Step], str]] = {
    "case": _step_case,
    "replace": lambda text, step: _step_replace(text, step),
    "replace-i": lambda text, step: _step_replace(text, step, ignore_case=True),
    "regex-replace": lambda text, step: _step_replace(text, step, regex=True),
    "regex-replace-i": lambda text, step: _step_replace(text, step, regex=True,
                                                         ignore_case=True),
    "trim": _step_trim,
    "squeeze": _step_squeeze,
    "sort": _step_sort,
    "unique": _step_unique,
    "reverse": _step_reverse,
    "number": _step_number,
    "prefix": _step_prefix,
    "suffix": _step_suffix,
    "remove-prefix": _step_remove_prefix,
    "remove-suffix": _step_remove_suffix,
    "wrap": _step_wrap,
    "truncate": _step_truncate,
    "join": _step_join,
    "split": _step_split,
    "dedupe-words": _step_dedupe_words,
    "escape": _step_escape,
    "unescape": _step_unescape,
    "url-encode": _step_url_encode,
    "url-decode": _step_url_decode,
    "base64": _step_base64,
    "base64-decode": _step_base64_decode,
    "strip-bom": _step_strip_bom,
    "add-bom": _step_add_bom,
}


def apply_step(text: str, step: Step) -> str:
    """Run a single operation. Raises ValueError on bad input."""
    func = STEP_FUNCS.get(step.name)
    if func is None:
        raise ValueError(f"unknown operation: {step.name}")
    return func(text, step)


def apply_pipeline(text: str, steps: Sequence[Step]) -> str:
    """Run every operation in order."""
    result = text
    for step in steps:
        result = apply_step(result, step)
    return result


def preview(text: str, steps: Sequence[Step]) -> tuple[str, str]:
    """Never raises - returns (result, error message)."""
    try:
        return apply_pipeline(text, steps), ""
    except (ValueError, TypeError, re.error) as exc:
        return text, str(exc)


# --------------------------------------------------------------------------- #
# statistics
# --------------------------------------------------------------------------- #
def text_stats(text: str) -> dict:
    lines = text.splitlines()
    words = text.split()
    paragraphs = [part for part in re.split(r"\n\s*\n", text) if part.strip()]
    return {
        "characters": len(text),
        "characters_no_spaces": len(re.sub(r"\s", "", text)),
        "words": len(words),
        "unique_words": len({word.lower() for word in words}),
        "lines": len(lines),
        "non_empty_lines": sum(1 for line in lines if line.strip()),
        "paragraphs": len(paragraphs),
        "bytes_utf8": len(text.encode("utf-8")),
    }


def unified_diff(before: str, after: str, name: str = "text",
                 max_lines: int = MAX_PREVIEW_DIFF) -> str:
    """A unified diff between the original and the transformed text."""
    diff = difflib.unified_diff(
        before.splitlines(), after.splitlines(),
        fromfile=f"{name} (before)", tofile=f"{name} (after)", lineterm="",
    )
    lines = list(diff)
    if len(lines) > max_lines:
        lines = lines[:max_lines] + [f"... (diff truncated, {len(lines) - max_lines} more lines)"]
    return "\n".join(lines)


def human_size(num_bytes: float) -> str:
    for unit in ("B", "KB", "MB"):
        if abs(num_bytes) < 1024 or unit == "MB":
            return f"{num_bytes:.0f} {unit}" if unit == "B" else f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024
    return f"{num_bytes:.1f} MB"


# --------------------------------------------------------------------------- #
# encoding + files
# --------------------------------------------------------------------------- #
def detect_encoding(data: bytes) -> str:
    """Guess the encoding of a byte blob (Arabic friendly).

    Order: utf-8-sig, utf-8, cp1256 (when the non-ASCII bytes look Arabic),
    cp1252, latin-1. The latin-1 fallback never fails, so no byte is lost.
    """
    if data.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    try:
        data.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        pass

    non_ascii = [byte for byte in data if byte > 0x7F]
    if non_ascii and _looks_like_arabic(data):
        try:
            data.decode("cp1256")
            return "cp1256"
        except UnicodeDecodeError:
            pass
    try:
        data.decode("cp1252")
        return "cp1252"
    except UnicodeDecodeError:
        pass
    try:
        data.decode("cp1256")
        return "cp1256"
    except UnicodeDecodeError:
        pass
    return "latin-1"


def read_file(path: str | os.PathLike, encoding: str | None = None) -> tuple[str, str]:
    """Read a text file - returns (text, encoding used)."""
    data = Path(path).read_bytes()
    used = encoding or detect_encoding(data)
    try:
        return data.decode(used), used
    except UnicodeDecodeError as exc:
        raise ValueError(f"cannot decode {path} as {used}: {exc}") from exc


def write_file(path: str | os.PathLike, text: str, encoding: str = "utf-8",
               overwrite: bool = False) -> Path:
    """Write a text file. Refuses to overwrite unless explicitly allowed."""
    target = Path(path)
    if target.exists() and not overwrite:
        raise FileExistsError(f"file already exists: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.encode(encoding))
    return target


def collect_files(paths: Iterable[str | os.PathLike],
                  patterns: Sequence[str] = DEFAULT_BATCH_PATTERNS,
                  recursive: bool = True) -> list[Path]:
    """Expand folders into the matching text files (unique, sorted)."""
    found: list[Path] = []
    for raw in paths:
        item = Path(raw)
        if item.is_dir():
            for pattern in patterns:
                iterator = item.rglob(pattern) if recursive else item.glob(pattern)
                for candidate in iterator:
                    if candidate.is_file():
                        found.append(candidate)
        elif item.is_file():
            found.append(item)
    unique: list[Path] = []
    seen: set[str] = set()
    for item in sorted(found):
        key = os.path.normcase(str(item.resolve()))
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


# --------------------------------------------------------------------------- #
# batch
# --------------------------------------------------------------------------- #
@dataclass
class BatchResult:
    source: str
    target: str
    status: str                       # planned / written / skipped / error
    message: str = ""
    encoding: str = ""
    changed: bool = False

    def to_dict(self) -> dict:
        return {
            "source": self.source, "target": self.target, "status": self.status,
            "message": self.message, "encoding": self.encoding, "changed": self.changed,
        }


@dataclass
class Journal:
    id: str
    created_at: str
    steps: list[dict] = field(default_factory=list)
    files: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "created_at": self.created_at,
            "steps": self.steps, "files": self.files,
        }


def _target_for(source: Path, out_dir: Path, suffix: str = "") -> Path:
    name = f"{source.stem}{suffix}{source.suffix}" if suffix else source.name
    return out_dir / name


def plan_batch(sources: Iterable[str | os.PathLike], steps: Sequence[Step],
               out_dir: str | os.PathLike, encoding: str | None = None,
               overwrite: bool = False, suffix: str = "",
               only_changed: bool = False,
               patterns: Sequence[str] = DEFAULT_BATCH_PATTERNS,
               recursive: bool = True) -> list[BatchResult]:
    """Preview a batch run. Nothing is written."""
    files = collect_files(sources, patterns=patterns, recursive=recursive)
    target_dir = Path(out_dir)
    results: list[BatchResult] = []
    for source in files:
        target = _target_for(source, target_dir, suffix)
        try:
            text, used = read_file(source, encoding)
            transformed = apply_pipeline(text, steps)
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            results.append(BatchResult(str(source), str(target), "error", str(exc)))
            continue
        changed = transformed != text
        if source.resolve() == target.resolve():
            results.append(BatchResult(str(source), str(target), "skipped",
                                       "the source and the target are the same file",
                                       used, changed))
            continue
        if target.exists() and not overwrite:
            results.append(BatchResult(str(source), str(target), "skipped",
                                       "the target already exists", used, changed))
            continue
        if only_changed and not changed:
            results.append(BatchResult(str(source), str(target), "skipped",
                                       "nothing changed", used, False))
            continue
        results.append(BatchResult(str(source), str(target), "planned", "", used, changed))
    return results


def _journal_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def run_batch(sources: Iterable[str | os.PathLike], steps: Sequence[Step],
              out_dir: str | os.PathLike, encoding: str | None = None,
              out_encoding: str | None = None, overwrite: bool = False,
              suffix: str = "", only_changed: bool = False,
              patterns: Sequence[str] = DEFAULT_BATCH_PATTERNS,
              recursive: bool = True, journal_dir_path: str | os.PathLike | None = None
              ) -> tuple[list[BatchResult], Optional[Path]]:
    """Run a batch. Writes a journal so the whole run can be undone."""
    results = plan_batch(sources, steps, out_dir, encoding=encoding, overwrite=overwrite,
                         suffix=suffix, only_changed=only_changed, patterns=patterns,
                         recursive=recursive)
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    strip_bom = any(step.name == "strip-bom" for step in steps)
    journal = Journal(id=_journal_id(),
                      created_at=datetime.now().isoformat(timespec="seconds"),
                      steps=[step.to_dict() for step in steps])
    wrote_any = False

    for result in results:
        if result.status != "planned":
            continue
        source = Path(result.source)
        target = Path(result.target)
        try:
            text, used = read_file(source, encoding)
            transformed = apply_pipeline(text, steps)
            target_encoding = out_encoding or used
            if target_encoding == "utf-8-sig" and strip_bom:
                target_encoding = "utf-8"
            backup = ""
            if target.exists():
                backup = str(target.with_name(target.name + ".forgebak"))
                shutil.copy2(target, backup)
            write_file(target, transformed, encoding=target_encoding, overwrite=True)
            result.status = "written"
            result.message = f"written as {target_encoding}"
            journal.files.append({"source": str(source), "target": str(target),
                                  "backup": backup, "encoding": target_encoding})
            wrote_any = True
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            result.status = "error"
            result.message = str(exc)

    if not wrote_any:
        return results, None

    folder = Path(journal_dir_path) if journal_dir_path else journal_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{journal.id}.json"
    import json
    path.write_text(json.dumps(journal.to_dict(), indent=2, ensure_ascii=False),
                    encoding="utf-8")
    return results, path


def list_journals(folder: str | os.PathLike | None = None) -> list[Path]:
    base = Path(folder) if folder else journal_dir()
    if not base.exists():
        return []
    return sorted(base.glob("*.json"), reverse=True)


def undo_journal(path: str | os.PathLike, folder: str | os.PathLike | None = None
                 ) -> list[str]:
    """Undo a batch run: remove the files it created, restore the ones it replaced."""
    import json

    journal_path = Path(path)
    data = json.loads(journal_path.read_text(encoding="utf-8"))
    messages: list[str] = []
    for entry in data.get("files", []):
        target = Path(entry.get("target", ""))
        backup = entry.get("backup") or ""
        try:
            if backup and Path(backup).exists():
                shutil.copy2(backup, target)
                Path(backup).unlink()
                messages.append(f"restored {target}")
            elif target.exists():
                target.unlink()
                messages.append(f"removed {target}")
            else:
                messages.append(f"already gone {target}")
        except OSError as exc:
            messages.append(f"failed {target}: {exc}")
    try:
        journal_path.unlink()
        messages.append(f"journal removed {journal_path}")
    except OSError:
        pass
    return messages
