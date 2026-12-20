"""Hands-free dictation mode converting spoken symbols into open text or Word files."""

from __future__ import annotations

import re
from pathlib import Path

from loupe.tools.base import UndoManager

_PUNCT_RE = re.compile(r"[^\w\s']+")

# Ordered longest-first so multi-word phrases convert before single words.
_SYMBOL_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("equals equals", "=="),
    ("double equals", "=="),
    ("not equals", "!="),
    ("open parenthesis", "("),
    ("close parenthesis", ")"),
    ("open paren", "("),
    ("close paren", ")"),
    ("open bracket", "["),
    ("close bracket", "]"),
    ("left bracket", "["),
    ("right bracket", "]"),
    ("open curly brace", "{"),
    ("close curly brace", "}"),
    ("open brace", "{"),
    ("close brace", "}"),
    ("new paragraph", "\n\n"),
    ("new line", "\n"),
    ("newline", "\n"),
    ("double quote", '"'),
    ("single quote", "'"),
    ("semicolon", ";"),
    ("underscore", "_"),
    ("equals", "="),
    ("colon", ":"),
    ("comma", ","),
    ("period", "."),
    ("arrow", "->"),
    ("quote", '"'),
    ("hash", "#"),
    ("plus", "+"),
    ("minus", "-"),
    ("dot", "."),
    ("tab", "\t"),
)

_SYMBOL_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(rf"\b{re.escape(phrase)}\b", re.IGNORECASE), symbol)
    for phrase, symbol in _SYMBOL_REPLACEMENTS
)


def is_start_dictating_phrase(text: str) -> bool:
    """Return True if the user says ``"start dictating"``."""
    norm = " ".join(_PUNCT_RE.sub(" ", text).lower().split())
    return norm in ("start dictating", "loupe start dictating", "begin dictating")


def is_stop_dictating_phrase(text: str) -> bool:
    """Return True if the user says ``"stop dictating"``."""
    norm = " ".join(_PUNCT_RE.sub(" ", text).lower().split())
    return norm in ("stop dictating", "loupe stop dictating", "end dictating")


def convert_spoken_symbols(text: str) -> str:
    """Convert spoken programming/punctuation phrases into literal characters."""
    result = text
    for pattern, symbol in _SYMBOL_PATTERNS:
        result = pattern.sub(symbol, result)

    # Tidy spacing around newlines, tabs, opening/closing delimiters, and punctuation.
    result = re.sub(r"[ \t]*\n[ \t]*", "\n", result)
    result = re.sub(r"([(\[{])\s+", r"\1", result)
    result = re.sub(r"\s+([)\]}.,;:])", r"\1", result)
    result = re.sub(
        r"\b(?!(?:if|elif|while|for|return|and|or|not|in|is)\b)(\w+)[ \t]+\(",
        r"\1(",
        result,
    )
    result = re.sub(r"\s*_\s*", "_", result)
    return result.strip(" ")


def _append_to_docx(path: Path, text: str) -> None:
    from docx import Document

    doc = Document(str(path)) if path.is_file() else Document()
    for chunk in text.split("\n"):
        if chunk or text == "\n":
            doc.add_paragraph(chunk)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))


class DictationSession:
    """Captures spoken transcripts straight into an open text/code file or ``.docx`` doc."""

    def __init__(self, undo: UndoManager | None = None) -> None:
        self._undo = undo
        self._active: bool = False
        self._target: Path | None = None
        self._chunks_written: int = 0

    @property
    def active(self) -> bool:
        """Whether Loupe is currently dictating into a file."""
        return self._active

    @property
    def target_path(self) -> Path | None:
        """File receiving dictated speech."""
        return self._target

    def start(self, target_path: str | Path) -> str:
        """Enter dictation mode and snapshot ``target_path`` for undo."""
        path = Path(target_path)
        self._target = path
        self._active = True
        self._chunks_written = 0
        if self._undo is not None:
            self._undo.snapshot("dictate", [path])
        return f"Dictating into {path.name}. Say 'stop dictating' when finished."

    def stop(self) -> str:
        """Leave dictation mode and return a short spoken summary."""
        target_name = self._target.name if self._target is not None else "file"
        count = self._chunks_written
        self._active = False
        self._chunks_written = 0
        noun = "line" if count == 1 else "lines"
        return f"Stopped dictating into {target_name}. Added {count} {noun}."

    def write(self, spoken_text: str) -> str:
        """Convert spoken symbols and append ``spoken_text`` to the active target file."""
        if not self._active or self._target is None:
            raise RuntimeError("Dictation mode is not active.")
        converted = convert_spoken_symbols(spoken_text)
        path = self._target
        if path.suffix.lower() == ".docx":
            _append_to_docx(path, converted)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            prefix = ""
            if path.is_file():
                existing = path.read_text(encoding="utf-8")
                if (
                    existing
                    and not existing.endswith(("\n", " "))
                    and not converted.startswith("\n")
                ):
                    prefix = " "
            with path.open("a", encoding="utf-8") as handle:
                handle.write(f"{prefix}{converted}")
        self._chunks_written += 1
        return converted
