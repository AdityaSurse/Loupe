"""Excel spreadsheet tools built with openpyxl (formulas, formats, charts, freeze panes)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from loupe.tools.base import RiskLevel, ToolRegistry, WorkspaceGuard, tool
from loupe.tools.office import format_created_message, resolve_output_path

NUMBER_FORMAT_PRESETS: dict[str, str] = {
    "currency": "$#,##0.00",
    "percent": "0.0%",
    "integer": "#,##0",
    "float": "#,##0.00",
}


def _resolve_format(fmt: str) -> str:
    return NUMBER_FORMAT_PRESETS.get(fmt.lower().strip(), fmt)


def _coerce_cell_value(value: Any) -> Any:
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith("="):
            return stripped
        try:
            return int(stripped)
        except ValueError:
            pass
        try:
            return float(stripped)
        except ValueError:
            return value
    return value


def build_spreadsheet(
    output_path: Path,
    headers: list[str],
    rows: list[list[Any]],
    *,
    sheet_name: str = "Sheet1",
    formulas: dict[str, str] | None = None,
    number_formats: dict[str, str] | None = None,
    chart_type: Literal["bar", "line"] | None = None,
    chart_title: str = "Summary",
    freeze_header: bool = True,
) -> Path:
    """Create a formatted ``.xlsx`` workbook with real formulas, chart, and frozen header."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = sheet_name

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="0B2545", end_color="0B2545", fill_type="solid")

    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill

    for row_idx, row in enumerate(rows, start=2):
        for col_idx, value in enumerate(row, start=1):
            ws.cell(row=row_idx, column=col_idx, value=_coerce_cell_value(value))

    if formulas:
        for cell_ref, formula in formulas.items():
            ws[cell_ref] = formula if formula.startswith("=") else f"={formula}"

    if number_formats:
        for target, fmt_name in number_formats.items():
            fmt = _resolve_format(fmt_name)
            if target.isalpha():
                # Whole column letter (e.g. "B").
                for row_idx in range(2, ws.max_row + 1):
                    ws[f"{target.upper()}{row_idx}"].number_format = fmt
            else:
                ws[target.upper()].number_format = fmt

    if freeze_header:
        ws.freeze_panes = "A2"

    # Comfortable column widths.
    for col_idx in range(1, max(1, len(headers)) + 1):
        col_letter = get_column_letter(col_idx)
        max_len = max(
            (
                len(str(ws.cell(row=r, column=col_idx).value or ""))
                for r in range(1, ws.max_row + 1)
            ),
            default=10,
        )
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 40)

    if chart_type and len(headers) >= 2 and len(rows) >= 1:
        data_end_row = 1 + len(rows)
        chart: BarChart | LineChart = BarChart() if chart_type == "bar" else LineChart()
        chart.title = chart_title
        data_ref = Reference(ws, min_col=2, max_col=len(headers), min_row=1, max_row=data_end_row)
        cats_ref = Reference(ws, min_col=1, min_row=2, max_row=data_end_row)
        chart.add_data(data_ref, titles_from_data=True)
        chart.set_categories(cats_ref)
        anchor = f"{get_column_letter(len(headers) + 2)}2"
        ws.add_chart(chart, anchor)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(output_path))
    return output_path


def update_cell(
    workbook_path: Path,
    cell: str,
    value: Any,
    *,
    sheet_name: str | None = None,
) -> Path:
    """Update a single cell (e.g. ``"B4"``) inside an existing ``.xlsx`` workbook."""
    wb = load_workbook(str(workbook_path))
    ws = wb[sheet_name] if sheet_name else wb.active
    assert ws is not None
    ws[cell.upper()] = _coerce_cell_value(value)
    wb.save(str(workbook_path))
    return workbook_path


def register_sheet_tools(
    registry: ToolRegistry,
    *,
    output_workspace: WorkspaceGuard | None = None,
) -> None:
    """Register Excel spreadsheet creation and cell-editing tools on ``registry``."""

    @tool(
        name="create_spreadsheet",
        risk=RiskLevel.WRITE,
        summarize=lambda args: f"I'll create spreadsheet {args['filename']}. Confirm?",
        touched_paths=lambda args: (
            [resolve_output_path(args["filename"], workspace=output_workspace, extension=".xlsx")]
            if output_workspace is not None
            else []
        ),
    )
    def create_spreadsheet(
        filename: str,
        headers: list[str],
        rows: list[list[Any]],
        sheet_name: str = "Sheet1",
        formulas: dict[str, str] | None = None,
        number_formats: dict[str, str] | None = None,
        chart_type: Literal["bar", "line"] | None = None,
        chart_title: str = "Summary",
        freeze_header: bool = True,
    ) -> str:
        """Create an Excel workbook (.xlsx) with formulas, formats, chart, and frozen header."""
        path = resolve_output_path(filename, workspace=output_workspace, extension=".xlsx")
        build_spreadsheet(
            path,
            headers,
            rows,
            sheet_name=sheet_name,
            formulas=formulas,
            number_formats=number_formats,
            chart_type=chart_type,
            chart_title=chart_title,
            freeze_header=freeze_header,
        )
        return format_created_message(path, summary=f"Created spreadsheet with {len(rows)} rows.")

    @tool(
        name="edit_cell",
        risk=RiskLevel.WRITE,
        summarize=lambda args: (
            f"I'll put {args['value']} in {args['cell']} of {args['filename']}. Confirm?"
        ),
        touched_paths=lambda args: (
            [resolve_output_path(args["filename"], workspace=output_workspace, extension=".xlsx")]
            if output_workspace is not None
            else []
        ),
    )
    def edit_cell(
        filename: str,
        cell: str,
        value: str,
        sheet_name: str | None = None,
    ) -> str:
        """Set a cell value or formula (e.g. 'put 500 in B4') in an existing workbook."""
        path = resolve_output_path(filename, workspace=output_workspace, extension=".xlsx")
        update_cell(path, cell, value, sheet_name=sheet_name)
        return f"Put {value} in {cell.upper()} of {path.name}."

    for fn in (create_spreadsheet, edit_cell):
        registry.register(fn)
