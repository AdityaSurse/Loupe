"""Spoken reference resolution using recent editing context and short disambiguation."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

_ORDINALS: dict[str, int] = {
    "first": 1,
    "1st": 1,
    "second": 2,
    "2nd": 2,
    "third": 3,
    "3rd": 3,
    "fourth": 4,
    "4th": 4,
    "fifth": 5,
    "5th": 5,
    "sixth": 6,
    "6th": 6,
    "seventh": 7,
    "7th": 7,
    "eighth": 8,
    "8th": 8,
    "ninth": 9,
    "9th": 9,
    "tenth": 10,
    "10th": 10,
}

_LINE_RE = re.compile(r"\bline\s+(\d+)\b", re.IGNORECASE)
_SLIDE_NUM_RE = re.compile(r"\bslide\s+(\d+)\b", re.IGNORECASE)
_SLIDE_ORD_RE = re.compile(
    r"\b(?:the\s+)?(" + "|".join(_ORDINALS.keys()) + r"|last)\s+slide\b",
    re.IGNORECASE,
)
_COLUMN_ORD_RE = re.compile(
    r"\b(?:the\s+)?(" + "|".join(_ORDINALS.keys()) + r"|last)\s+column\b",
    re.IGNORECASE,
)
_COLUMN_LETTER_RE = re.compile(r"\bcolumn\s+([A-Za-z]{1,2})\b", re.IGNORECASE)
_CREATED_FILE_RE = re.compile(
    r"\b(?:the\s+file\s+(?:we|i)\s+just\s+(?:made|created)|that\s+file|the\s+open\s+file)\b",
    re.IGNORECASE,
)
_FUNCTION_RE = re.compile(r"\b(?:that\s+function|the\s+function|this\s+function)\b", re.IGNORECASE)
_NAMED_SYMBOL_RE = re.compile(r"\b(?:rename|edit|update|fix|open|change)\s+(\w+)\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class SymbolRef:
    """A function or symbol seen recently along with its defining file."""

    name: str
    file: str
    line: int | None = None


@dataclass(frozen=True, slots=True)
class ResolvedReference:
    """Result of resolving a spoken deictic reference against recent context."""

    kind: str  # "file" | "function" | "line" | "slide" | "column"
    value: str | int | None = None
    file: str | None = None
    candidates: tuple[str, ...] = ()
    question: str | None = None

    @property
    def ambiguous(self) -> bool:
        """True when multiple targets matched and the user must clarify."""
        return bool(self.question)


@dataclass
class RecentContext:
    """Tracks recent files, symbols, slides, and sheet columns for voice reference resolution."""

    active_file: Path | None = None
    last_created_file: Path | None = None
    recent_files: list[Path] = field(default_factory=list)
    symbols: list[SymbolRef] = field(default_factory=list)
    active_deck: Path | None = None
    slide_count: int = 0
    active_sheet: Path | None = None
    sheet_columns: list[str] = field(default_factory=list)

    def record_file(self, path: str | Path, *, created: bool = False) -> None:
        resolved = Path(path)
        self.active_file = resolved
        if created:
            self.last_created_file = resolved
        if resolved in self.recent_files:
            self.recent_files.remove(resolved)
        self.recent_files.append(resolved)

    def record_symbol(self, name: str, file: str | Path, *, line: int | None = None) -> None:
        file_name = Path(file).name
        entry = SymbolRef(name=name, file=file_name, line=line)
        self.symbols = [s for s in self.symbols if not (s.name == name and s.file == file_name)]
        self.symbols.append(entry)

    def record_deck(self, path: str | Path, slide_count: int) -> None:
        self.active_deck = Path(path)
        self.slide_count = slide_count
        self.record_file(path)

    def record_sheet(self, path: str | Path, columns: list[str]) -> None:
        self.active_sheet = Path(path)
        self.sheet_columns = list(columns)
        self.record_file(path)


def _format_disambiguation(options: list[str]) -> str:
    if len(options) == 2:
        return f"The one in {options[0]} or {options[1]}?"
    joined = ", ".join(options[:-1])
    return f"The one in {joined}, or {options[-1]}?"


def _column_letter(index_1_based: int) -> str:
    result = ""
    n = index_1_based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


def resolve_reference(text: str, context: RecentContext) -> ResolvedReference | None:
    """Resolve spoken references like ``"line 40"``, ``"the second slide"``, or ``"that function"``.

    Returns a ``ResolvedReference`` with ``question`` set when two or more targets
    match, so Loupe asks one short clarifying question instead of guessing.
    """
    # 1. Explicit line reference ("line 40").
    line_match = _LINE_RE.search(text)
    if line_match:
        line_no = int(line_match.group(1))
        file_str = str(context.active_file) if context.active_file is not None else None
        return ResolvedReference(kind="line", value=line_no, file=file_str)

    # 2. Slide reference ("slide 3", "the second slide", "the last slide").
    slide_num = _SLIDE_NUM_RE.search(text)
    if slide_num:
        return ResolvedReference(
            kind="slide",
            value=int(slide_num.group(1)),
            file=str(context.active_deck) if context.active_deck else None,
        )
    slide_ord = _SLIDE_ORD_RE.search(text)
    if slide_ord:
        word = slide_ord.group(1).lower()
        number = context.slide_count if word == "last" else _ORDINALS[word]
        return ResolvedReference(
            kind="slide",
            value=number or None,
            file=str(context.active_deck) if context.active_deck else None,
        )

    # 3. Column reference ("the last column", "the first column", "column B").
    col_ord = _COLUMN_ORD_RE.search(text)
    if col_ord and context.sheet_columns:
        word = col_ord.group(1).lower()
        idx = len(context.sheet_columns) if word == "last" else _ORDINALS[word]
        if 1 <= idx <= len(context.sheet_columns):
            header = context.sheet_columns[idx - 1]
            letter = _column_letter(idx)
            return ResolvedReference(
                kind="column",
                value=f"{letter}:{header}",
                file=str(context.active_sheet) if context.active_sheet else None,
            )
    col_letter = _COLUMN_LETTER_RE.search(text)
    if col_letter:
        letter = col_letter.group(1).upper()
        return ResolvedReference(
            kind="column",
            value=letter,
            file=str(context.active_sheet) if context.active_sheet else None,
        )

    # 4. File reference ("the file we just made", "that file").
    if _CREATED_FILE_RE.search(text):
        chosen = context.last_created_file or context.active_file
        if chosen is not None:
            return ResolvedReference(kind="file", value=str(chosen), file=str(chosen))

    # 5. Function/symbol reference ("that function", or ambiguous named symbol across 2+ files).
    if _FUNCTION_RE.search(text) and context.symbols:
        latest = context.symbols[-1]
        same_name = [s for s in context.symbols if s.name == latest.name]
        if len(same_name) > 1:
            files = [s.file for s in same_name]
            return ResolvedReference(
                kind="function",
                value=latest.name,
                candidates=tuple(files),
                question=_format_disambiguation(files),
            )
        return ResolvedReference(kind="function", value=latest.name, file=latest.file)

    named_match = _NAMED_SYMBOL_RE.search(text)
    if named_match and context.symbols:
        symbol_name = named_match.group(1)
        matches = [s for s in context.symbols if s.name.lower() == symbol_name.lower()]
        if len(matches) > 1:
            files = [s.file for s in matches]
            return ResolvedReference(
                kind="function",
                value=matches[0].name,
                candidates=tuple(files),
                question=_format_disambiguation(files),
            )
        if len(matches) == 1:
            return ResolvedReference(kind="function", value=matches[0].name, file=matches[0].file)

    return None


def format_edit_summary(
    action: str,
    *,
    count: int | None = None,
    target: str | None = None,
    old: str | None = None,
    new: str | None = None,
) -> str:
    """Format a short spoken read-back describing an edit.

    Example: ``format_edit_summary("rename", old="run", new="execute", count=4)``
    returns ``"Renamed run to execute in 4 places."``.
    """
    verb = action.strip().lower()
    if verb == "rename" and old and new:
        if count is not None:
            noun = "place" if count == 1 else "places"
            return f"Renamed {old} to {new} in {count} {noun}."
        return f"Renamed {old} to {new}."
    if count is not None and target:
        noun = "line" if count == 1 else "lines"
        return f"{action.capitalize()} {count} {noun} in {target}."
    if target:
        return f"{action.capitalize()} {target}."
    return f"{action.capitalize()}."
