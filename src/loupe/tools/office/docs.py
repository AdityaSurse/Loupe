"""Word document tools built with python-docx (headings, paragraphs, bullets, tables, breaks)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from docx import Document

from loupe.tools.base import RiskLevel, ToolRegistry, WorkspaceGuard, tool
from loupe.tools.office import format_created_message, resolve_output_path


def build_document(
    output_path: Path,
    blocks: list[dict[str, Any]],
    *,
    title: str | None = None,
) -> Path:
    """Create a ``.docx`` document from structured blocks.

    Supported block types:
    - ``{"type": "heading", "text": "...", "level": 1}``
    - ``{"type": "paragraph", "text": "..."}``
    - ``{"type": "bullets", "items": ["...", "..."]}``
    - ``{"type": "table", "headers": [...], "rows": [[...]]}``
    - ``{"type": "page_break"}``
    """
    doc = Document()
    if title:
        doc.add_heading(title, level=0)

    for block in blocks:
        kind = str(block.get("type", "paragraph")).lower()
        if kind == "heading":
            level = int(block.get("level", 1))
            doc.add_heading(str(block.get("text", "")), level=max(0, min(9, level)))
        elif kind == "paragraph":
            doc.add_paragraph(str(block.get("text", "")))
        elif kind == "bullets":
            for item in block.get("items", []):
                doc.add_paragraph(str(item), style="List Bullet")
        elif kind == "table":
            headers = [str(h) for h in block.get("headers", [])]
            rows = block.get("rows", [])
            col_count = max(
                len(headers),
                max((len(r) for r in rows), default=0),
                1,
            )
            table = doc.add_table(rows=0, cols=col_count)
            table.style = "Table Grid"
            if headers:
                hdr_cells = table.add_row().cells
                for idx, text in enumerate(headers):
                    hdr_cells[idx].text = text
                    if hdr_cells[idx].paragraphs and hdr_cells[idx].paragraphs[0].runs:
                        hdr_cells[idx].paragraphs[0].runs[0].bold = True
            for row in rows:
                row_cells = table.add_row().cells
                for idx, value in enumerate(row):
                    if idx < col_count:
                        row_cells[idx].text = str(value)
        elif kind == "page_break":
            doc.add_page_break()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    return output_path


def register_doc_tools(
    registry: ToolRegistry,
    *,
    output_workspace: WorkspaceGuard | None = None,
) -> None:
    """Register the Word document creation tool on ``registry``."""

    @tool(
        name="create_document",
        risk=RiskLevel.WRITE,
        summarize=lambda args: f"I'll create document {args['filename']}. Confirm?",
        touched_paths=lambda args: (
            [resolve_output_path(args["filename"], workspace=output_workspace, extension=".docx")]
            if output_workspace is not None
            else []
        ),
    )
    def create_document(
        filename: str,
        blocks: list[dict[str, Any]],
        title: str | None = None,
    ) -> str:
        """Create a Word document (.docx) with headings, paragraphs, bullets, tables, and breaks."""
        path = resolve_output_path(filename, workspace=output_workspace, extension=".docx")
        build_document(path, blocks, title=title)
        return format_created_message(path, summary="Created Word document.")

    registry.register(create_document)
