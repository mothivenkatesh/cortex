"""
Google Sheets Exporter Tool
============================
Pushes a list of dicts to Google Sheets (create new or append to existing).
Uses gspread with a service-account JSON credentials file.
"""

from __future__ import annotations

import json
import os
from typing import Any

import gspread
from gspread.utils import rowcol_to_a1

from cortex.types import ToolParam, ToolResult, ToolSpec

tool_spec = ToolSpec(
    name="sheets_exporter",
    description=(
        "Export a list of dicts to Google Sheets. 'create' mode makes a new spreadsheet; "
        "'append' mode adds rows to an existing one. Returns the spreadsheet URL."
    ),
    parameters=[
        ToolParam(
            name="data",
            type="array",
            description="List of objects (dicts) to export. Keys become column headers.",
        ),
        ToolParam(
            name="spreadsheet_name",
            type="string",
            description="Name of the spreadsheet to create or open.",
        ),
        ToolParam(
            name="worksheet_name",
            type="string",
            description="Name of the worksheet / tab.",
            required=False,
            default="Sheet1",
        ),
        ToolParam(
            name="mode",
            type="string",
            description="'create' for a new spreadsheet, 'append' to add to existing.",
            required=False,
            default="create",
            enum=["create", "append"],
        ),
    ],
)


def _flatten_value(value: Any) -> str:
    """Convert a value to a Sheets-friendly string."""
    if value is None:
        return ""
    if isinstance(value, (list, dict)):
        return json.dumps(value, default=str)
    return str(value)


def _build_rows(data: list[dict]) -> tuple[list[str], list[list[str]]]:
    """Extract headers from all rows (union of keys) and build cell rows."""
    # Preserve insertion order but collect all keys across all dicts
    headers_set: dict[str, None] = {}
    for row in data:
        for key in row:
            headers_set[key] = None
    headers = list(headers_set.keys())

    rows: list[list[str]] = []
    for row in data:
        rows.append([_flatten_value(row.get(h)) for h in headers])

    return headers, rows


def _format_header(worksheet: gspread.Worksheet, num_cols: int) -> None:
    """Bold the first row (header)."""
    if num_cols == 0:
        return

    end_cell = rowcol_to_a1(1, num_cols)
    header_range = f"A1:{end_cell}"

    worksheet.format(header_range, {
        "textFormat": {"bold": True},
        "backgroundColor": {"red": 0.9, "green": 0.9, "blue": 0.9},
    })


async def execute(
    data: list[dict],
    spreadsheet_name: str,
    worksheet_name: str = "Sheet1",
    mode: str = "create",
    **kwargs,
) -> ToolResult:
    creds_path = os.environ.get("CORTEX_GOOGLE_SHEETS_CREDENTIALS_PATH")
    if not creds_path:
        return ToolResult(
            success=False,
            error="CORTEX_GOOGLE_SHEETS_CREDENTIALS_PATH environment variable is not set.",
        )

    if not os.path.exists(creds_path):
        return ToolResult(
            success=False,
            error=f"Credentials file not found at: {creds_path}",
        )

    if not data:
        return ToolResult(
            success=False,
            error="No data provided to export.",
        )

    try:
        gc = gspread.service_account(filename=creds_path)
        headers, rows = _build_rows(data)

        if mode == "create":
            spreadsheet = gc.create(spreadsheet_name)
            # Rename the default first sheet
            worksheet = spreadsheet.sheet1
            worksheet.update_title(worksheet_name)

            # Write headers + data in one batch
            all_rows = [headers] + rows
            worksheet.update(range_name="A1", values=all_rows)

            # Format header row
            _format_header(worksheet, len(headers))

            # Share publicly (read-only) so the URL is accessible
            spreadsheet.share("", perm_type="anyone", role="reader")

        elif mode == "append":
            spreadsheet = gc.open(spreadsheet_name)

            try:
                worksheet = spreadsheet.worksheet(worksheet_name)
            except gspread.WorksheetNotFound:
                worksheet = spreadsheet.add_worksheet(
                    title=worksheet_name, rows=1000, cols=len(headers)
                )
                # Write headers for new worksheet
                worksheet.update(range_name="A1", values=[headers])
                _format_header(worksheet, len(headers))

            # Check if sheet is empty (needs headers)
            existing = worksheet.get_all_values()
            if not existing:
                worksheet.update(range_name="A1", values=[headers])
                _format_header(worksheet, len(headers))

            # Append data rows
            worksheet.append_rows(rows, value_input_option="USER_ENTERED")

        else:
            return ToolResult(success=False, error=f"Unknown mode: {mode}")

        url = spreadsheet.url

        return ToolResult(
            success=True,
            data={"spreadsheet_url": url, "spreadsheet_id": spreadsheet.id},
            metadata={
                "rows_written": len(rows),
                "columns": len(headers),
                "mode": mode,
                "spreadsheet_name": spreadsheet_name,
                "worksheet_name": worksheet_name,
            },
        )

    except gspread.SpreadsheetNotFound:
        return ToolResult(
            success=False,
            error=f"Spreadsheet '{spreadsheet_name}' not found. Use mode='create' to make a new one.",
        )
    except Exception as e:
        return ToolResult(success=False, error=f"Sheets export failed: {e}")
