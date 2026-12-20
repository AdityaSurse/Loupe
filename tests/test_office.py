"""Tests for loupe.tools.office (slides, sheets, docs — create, edit, and re-open)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from docx import Document
from openpyxl import load_workbook
from PIL import Image
from pptx import Presentation

from loupe.events import EventBus, EventType
from loupe.tools import AuditLog, ConfirmationGate, ToolRegistry, UndoManager, WorkspaceGuard
from loupe.tools.office import (
    DEFAULT_OFFICE_OUTPUT_DIR,
    is_open_it_phrase,
    register_office_tools,
    resolve_output_path,
)
from loupe.tools.office.slides import THEMES


def _make_office_registry(workspace: Path, tmp_path: Path) -> ToolRegistry:
    bus = EventBus()

    async def auto_confirm(_prompt: str) -> None:
        await asyncio.sleep(0)
        await bus.emit(EventType.TRANSCRIPT, source="test", text="confirm")

    registry = ToolRegistry(
        workspace=WorkspaceGuard(workspace),
        gate=ConfirmationGate(bus=bus, speak=auto_confirm, timeout_s=1.0),
        undo=UndoManager(tmp_path / "undo"),
        audit=AuditLog(tmp_path / "logs"),
    )
    register_office_tools(registry, use_workspace_output=True)
    return registry


def test_output_path_defaults_and_open_it_phrase(tmp_path: Path) -> None:
    assert is_open_it_phrase("open it")
    assert is_open_it_phrase("Yes, open it!")
    assert not is_open_it_phrase("open README.md")

    ws = WorkspaceGuard(tmp_path)
    assert resolve_output_path("report", workspace=ws, extension=".docx") == (
        tmp_path.resolve() / "report.docx"
    )
    # Without a workspace, resolves under ~/Loupe/outputs/.
    default_path = resolve_output_path("demo", workspace=None, extension=".pptx")
    assert default_path == (DEFAULT_OFFICE_OUTPUT_DIR / "demo.pptx").resolve()


async def test_slides_create_reopen_and_edit(tmp_path: Path) -> None:
    assert set(THEMES.keys()) == {"dark", "light", "entc_blue"}

    ws = tmp_path / "work"
    ws.mkdir()
    img_path = ws / "chart.png"
    Image.new("RGB", (64, 64), color=(59, 130, 246)).save(img_path)

    registry = _make_office_registry(ws, tmp_path)
    out = await registry.execute(
        "create_deck",
        {
            "filename": "q4_review",
            "theme": "entc_blue",
            "slides": [
                {
                    "type": "title",
                    "title": "Q4 Review",
                    "subtitle": "ENTC Department",
                    "notes": "Welcome everyone.",
                },
                {
                    "type": "bullets",
                    "title": "Highlights",
                    "bullets": ["Shipped Loupe v1", "Cut latency 40%"],
                    "notes": "Mention MLX speedup.",
                },
                {
                    "type": "image",
                    "title": "Architecture",
                    "image_path": "chart.png",
                    "caption": "System diagram",
                },
            ],
        },
    )
    assert "q4_review.pptx" in out
    assert "open it" in out.lower()

    deck_path = ws / "q4_review.pptx"
    assert deck_path.is_file()

    # Edit slide 3's title and insert a new slide after slide 2.
    await registry.execute(
        "edit_slide_title",
        {"filename": "q4_review.pptx", "slide_number": 3, "new_title": "Updated Diagram"},
    )
    await registry.execute(
        "add_slide_after",
        {
            "filename": "q4_review.pptx",
            "after_slide": 2,
            "title": "Roadmap",
            "bullets": ["Phase 11 memory", "Phase 12 vision"],
            "theme": "dark",
        },
    )

    reopened = Presentation(str(deck_path))
    assert len(reopened.slides) == 4
    assert reopened.slides[0].notes_slide.notes_text_frame.text == "Welcome everyone."
    assert any(
        "Roadmap" in s.text_frame.text for s in reopened.slides[2].shapes if s.has_text_frame
    )
    assert any(
        "Updated Diagram" in s.text_frame.text
        for s in reopened.slides[3].shapes
        if s.has_text_frame
    )


async def test_sheets_create_reopen_and_edit_cell(tmp_path: Path) -> None:
    ws = tmp_path / "work"
    ws.mkdir()
    registry = _make_office_registry(ws, tmp_path)

    out = await registry.execute(
        "create_spreadsheet",
        {
            "filename": "budget",
            "headers": ["Category", "Q3", "Q4"],
            "rows": [
                ["Compute", 1000, 1200],
                ["Storage", 400, 450],
                ["Audio", 200, 250],
            ],
            "formulas": {"B5": "=SUM(B2:B4)", "C5": "=AVERAGE(C2:C4)"},
            "number_formats": {"B": "currency", "C": "currency"},
            "chart_type": "bar",
            "chart_title": "Quarterly Spend",
            "freeze_header": True,
        },
    )
    assert "budget.xlsx" in out
    assert "open it" in out.lower()

    xlsx_path = ws / "budget.xlsx"
    assert xlsx_path.is_file()

    # Edit cell by voice: "put 500 in B4".
    await registry.execute(
        "edit_cell",
        {"filename": "budget.xlsx", "cell": "B4", "value": "500"},
    )

    wb = load_workbook(str(xlsx_path), data_only=False)
    sheet = wb.active
    assert sheet is not None
    assert sheet.freeze_panes == "A2"
    assert sheet["A1"].value == "Category"
    assert sheet["B4"].value == 500
    assert sheet["B5"].value == "=SUM(B2:B4)"
    assert sheet["C5"].value == "=AVERAGE(C2:C4)"
    assert sheet["B2"].number_format == "$#,##0.00"
    assert len(sheet._charts) == 1


async def test_docs_create_and_reopen(tmp_path: Path) -> None:
    ws = tmp_path / "work"
    ws.mkdir()
    registry = _make_office_registry(ws, tmp_path)

    out = await registry.execute(
        "create_document",
        {
            "filename": "client_memo",
            "title": "Design Review Memo",
            "blocks": [
                {"type": "heading", "text": "Summary", "level": 1},
                {"type": "paragraph", "text": "Loupe now supports office files."},
                {"type": "bullets", "items": ["Slides", "Sheets", "Docs"]},
                {
                    "type": "table",
                    "headers": ["Tool", "Library"],
                    "rows": [["Slides", "python-pptx"], ["Sheets", "openpyxl"]],
                },
                {"type": "page_break"},
                {"type": "heading", "text": "Next Steps", "level": 1},
                {"type": "paragraph", "text": "Build memory and vision layers."},
            ],
        },
    )
    assert "client_memo.docx" in out
    assert "open it" in out.lower()

    docx_path = ws / "client_memo.docx"
    assert docx_path.is_file()

    reopened = Document(str(docx_path))
    texts = [p.text for p in reopened.paragraphs if p.text]
    assert "Design Review Memo" in texts
    assert "Summary" in texts
    assert "Loupe now supports office files." in texts
    assert "Slides" in texts
    assert "Next Steps" in texts
    assert len(reopened.tables) == 1
    assert reopened.tables[0].rows[1].cells[1].text == "python-pptx"
