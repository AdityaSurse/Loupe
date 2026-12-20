"""Tests for Phase 11 (reference resolution, dictation mode, undo/redo, edit summaries)."""

from __future__ import annotations

from pathlib import Path

from docx import Document

from loupe.brain import RecentContext, format_edit_summary, resolve_reference
from loupe.tools import (
    DictationSession,
    UndoManager,
    convert_spoken_symbols,
    is_redo_phrase,
    is_start_dictating_phrase,
    is_stop_dictating_phrase,
    is_undo_phrase,
)


def test_resolve_spoken_references_from_recent_context() -> None:
    ctx = RecentContext()
    ctx.record_file("src/loupe/agent.py", created=True)
    ctx.record_symbol("plan", "src/loupe/agent.py", line=40)
    ctx.record_deck("q4_review.pptx", slide_count=5)
    ctx.record_sheet("budget.xlsx", ["Item", "Q3", "Q4", "Variance"])

    line_ref = resolve_reference("jump to line 40", ctx)
    assert line_ref is not None
    assert line_ref.kind == "line"
    assert line_ref.value == 40

    file_ref = resolve_reference("open the file we just made", ctx)
    assert file_ref is not None
    assert file_ref.kind == "file"
    assert file_ref.value == "src/loupe/agent.py"

    slide_ref = resolve_reference("change the second slide", ctx)
    assert slide_ref is not None
    assert slide_ref.kind == "slide"
    assert slide_ref.value == 2

    last_slide = resolve_reference("go to the last slide", ctx)
    assert last_slide is not None
    assert last_slide.value == 5

    col_ref = resolve_reference("highlight the last column", ctx)
    assert col_ref is not None
    assert col_ref.kind == "column"
    assert col_ref.value == "D:Variance"

    fn_ref = resolve_reference("refactor that function", ctx)
    assert fn_ref is not None
    assert fn_ref.kind == "function"
    assert fn_ref.value == "plan"
    assert fn_ref.file == "agent.py"
    assert not fn_ref.ambiguous


def test_ambiguous_reference_asks_one_short_question() -> None:
    ctx = RecentContext()
    ctx.record_symbol("run", "src/loupe/brain/agent.py", line=100)
    ctx.record_symbol("run", "src/loupe/session.py", line=200)

    ref = resolve_reference("rename that function", ctx)
    assert ref is not None
    assert ref.ambiguous
    assert ref.question == "The one in agent.py or session.py?"

    named = resolve_reference("edit run", ctx)
    assert named is not None
    assert named.ambiguous
    assert named.question == "The one in agent.py or session.py?"


def test_convert_spoken_symbols_and_phrases() -> None:
    assert is_start_dictating_phrase("start dictating")
    assert is_stop_dictating_phrase("Stop dictating.")
    assert not is_start_dictating_phrase("stop dictating")

    converted = convert_spoken_symbols(
        "if x equals equals open bracket 1 comma 2 close bracket colon new line pass"
    )
    assert converted == "if x == [1, 2]:\npass"


def test_dictation_writes_text_and_docx_and_supports_undo_redo(tmp_path: Path) -> None:
    undo = UndoManager(tmp_path / "undo")
    txt_file = tmp_path / "snippet.py"
    txt_file.write_text("x = 1\n", encoding="utf-8")

    dictation = DictationSession(undo=undo)
    msg = dictation.start(txt_file)
    assert "snippet.py" in msg
    assert dictation.active

    dictation.write("if x equals equals 1 colon new line print open paren x close paren")
    stop_msg = dictation.stop()
    assert "Added 1 line." in stop_msg
    assert not dictation.active

    after_dictation = txt_file.read_text(encoding="utf-8")
    assert "if x == 1:\nprint(x)" in after_dictation

    # Undo & redo round-trip using Phase 8 snapshots.
    assert is_undo_phrase("undo that")
    assert is_redo_phrase("redo that")
    assert undo.undo_last() is not None
    assert txt_file.read_text(encoding="utf-8") == "x = 1\n"
    assert undo.redo_last() is not None
    assert txt_file.read_text(encoding="utf-8") == after_dictation

    # Dictation into a Word .docx file.
    docx_file = tmp_path / "notes.docx"
    dictation.start(docx_file)
    dictation.write("First line new line Second line")
    dictation.stop()

    doc = Document(str(docx_file))
    paragraphs = [p.text for p in doc.paragraphs if p.text]
    assert paragraphs == ["First line", "Second line"]


def test_format_edit_summary() -> None:
    assert (
        format_edit_summary("rename", old="run", new="execute", count=4)
        == "Renamed run to execute in 4 places."
    )
    assert (
        format_edit_summary("updated", count=1, target="agent.py") == "Updated 1 line in agent.py."
    )
