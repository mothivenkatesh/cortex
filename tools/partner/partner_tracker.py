"""
Partner Tracker Tool — Google Sheets Pipeline Manager
=====================================================
Manages a Cashfree partner recruitment pipeline in Google Sheets.
Supports creating new pipelines, updating prospect status, and
retrieving the full pipeline as structured data.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

import gspread

from cortex.types import ToolParam, ToolResult, ToolSpec

PIPELINE_COLUMNS = [
    "Name",
    "Website",
    "ICP Type",
    "Score",
    "Status",
    "Outreach Date",
    "Outreach Type",
    "Response",
    "Merchants Potential",
    "Notes",
    "Last Updated",
]

DEFAULT_STATUSES = [
    "Identified",
    "Researched",
    "Outreach Sent",
    "Responded",
    "In Discussion",
    "Onboarded",
    "Churned",
    "Not a Fit",
]

tool_spec = ToolSpec(
    name="partner_tracker",
    description=(
        "Manage a Cashfree partner recruitment pipeline in Google Sheets. "
        "Create a new pipeline sheet, update prospect status, or retrieve "
        "the full pipeline as structured data."
    ),
    parameters=[
        ToolParam(
            name="action",
            type="string",
            description="Pipeline operation to perform",
            enum=["create_pipeline", "update_status", "get_pipeline"],
        ),
        ToolParam(
            name="data",
            type="object",
            description=(
                "Action-specific data. "
                "create_pipeline: {prospects: [{name, website, icp_type, score, merchants_potential, notes}]}. "
                "update_status: {name: str, status: str, response: str (optional)}. "
                "get_pipeline: {} (no data needed)."
            ),
            required=False,
            default=None,
        ),
        ToolParam(
            name="spreadsheet_name",
            type="string",
            description="Name of the Google Sheets spreadsheet",
            required=False,
            default="Cashfree Partner Pipeline",
        ),
    ],
)


def _get_gspread_client() -> gspread.Client:
    """Authenticate with Google Sheets using a service account."""
    creds_path = os.environ.get("CORTEX_GOOGLE_SHEETS_CREDENTIALS_PATH")
    if not creds_path:
        raise EnvironmentError(
            "CORTEX_GOOGLE_SHEETS_CREDENTIALS_PATH environment variable is not set. "
            "Point it to your Google service account JSON key file."
        )

    if not os.path.isfile(creds_path):
        raise FileNotFoundError(f"Service account credentials file not found at: {creds_path}")

    return gspread.service_account(filename=creds_path)


def _find_or_create_spreadsheet(
    gc: gspread.Client,
    spreadsheet_name: str,
) -> gspread.Spreadsheet:
    """Find an existing spreadsheet by name, or create a new one."""
    try:
        return gc.open(spreadsheet_name)
    except gspread.SpreadsheetNotFound:
        return gc.create(spreadsheet_name)


def _now_str() -> str:
    """ISO timestamp string for Last Updated."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


async def _create_pipeline(
    gc: gspread.Client,
    spreadsheet_name: str,
    data: dict,
) -> ToolResult:
    """Create a new pipeline sheet and populate it with prospect data."""
    prospects = data.get("prospects", [])
    if not prospects:
        return ToolResult(
            success=False,
            error="create_pipeline requires data.prospects — a list of prospect dicts.",
        )

    spreadsheet = _find_or_create_spreadsheet(gc, spreadsheet_name)
    worksheet = spreadsheet.sheet1

    # Set up header row
    worksheet.clear()
    worksheet.update(range_name="A1", values=[PIPELINE_COLUMNS])

    # Format header row bold
    worksheet.format("A1:K1", {"textFormat": {"bold": True}})

    # Build rows from prospect data
    now = _now_str()
    rows: list[list] = []
    for p in prospects:
        rows.append([
            p.get("name", ""),
            p.get("website", ""),
            p.get("icp_type", ""),
            p.get("score", 0),
            "Identified",
            "",  # Outreach Date — empty until outreach
            "",  # Outreach Type
            "",  # Response
            p.get("merchants_potential", 0),
            p.get("notes", ""),
            now,
        ])

    if rows:
        worksheet.update(
            range_name=f"A2:K{1 + len(rows)}",
            values=rows,
        )

    return ToolResult(
        success=True,
        data={
            "spreadsheet_url": spreadsheet.url,
            "spreadsheet_id": spreadsheet.id,
            "prospects_added": len(rows),
        },
        metadata={
            "spreadsheet_name": spreadsheet_name,
            "columns": PIPELINE_COLUMNS,
        },
    )


async def _update_status(
    gc: gspread.Client,
    spreadsheet_name: str,
    data: dict,
) -> ToolResult:
    """Find a prospect by name and update their status, response, and timestamp."""
    prospect_name = data.get("name", "")
    new_status = data.get("status", "")
    response_text = data.get("response", "")

    if not prospect_name:
        return ToolResult(
            success=False,
            error="update_status requires data.name — the prospect name to update.",
        )

    if not new_status:
        return ToolResult(
            success=False,
            error="update_status requires data.status — the new status value.",
        )

    try:
        spreadsheet = gc.open(spreadsheet_name)
    except gspread.SpreadsheetNotFound:
        return ToolResult(
            success=False,
            error=f"Spreadsheet '{spreadsheet_name}' not found. Create it first with create_pipeline.",
        )

    worksheet = spreadsheet.sheet1

    # Find the prospect row by name (column A)
    try:
        cell = worksheet.find(prospect_name, in_column=1)
    except gspread.exceptions.CellNotFound:
        return ToolResult(
            success=False,
            error=f"Prospect '{prospect_name}' not found in the pipeline.",
        )

    row = cell.row
    now = _now_str()

    # Update Status (col E), Response (col H), Last Updated (col K)
    updates = [
        {"range": f"E{row}", "values": [[new_status]]},
        {"range": f"K{row}", "values": [[now]]},
    ]

    if response_text:
        updates.append({"range": f"H{row}", "values": [[response_text]]})

    # If status indicates outreach was sent and Outreach Date is empty, set it
    if new_status in ("Outreach Sent", "Responded", "In Discussion"):
        current_outreach_date = worksheet.acell(f"F{row}").value
        if not current_outreach_date:
            updates.append({"range": f"F{row}", "values": [[now]]})

    worksheet.batch_update(updates)

    return ToolResult(
        success=True,
        data={
            "prospect_name": prospect_name,
            "new_status": new_status,
            "response": response_text,
            "updated_at": now,
            "row": row,
        },
        metadata={"spreadsheet_name": spreadsheet_name},
    )


async def _get_pipeline(
    gc: gspread.Client,
    spreadsheet_name: str,
) -> ToolResult:
    """Retrieve the full pipeline as a list of dicts."""
    try:
        spreadsheet = gc.open(spreadsheet_name)
    except gspread.SpreadsheetNotFound:
        return ToolResult(
            success=False,
            error=f"Spreadsheet '{spreadsheet_name}' not found. Create it first with create_pipeline.",
        )

    worksheet = spreadsheet.sheet1
    all_values = worksheet.get_all_values()

    if len(all_values) < 2:
        return ToolResult(
            success=True,
            data=[],
            metadata={
                "spreadsheet_url": spreadsheet.url,
                "total_prospects": 0,
            },
        )

    headers = all_values[0]
    rows = all_values[1:]

    pipeline: list[dict] = []
    for row in rows:
        entry = {}
        for i, header in enumerate(headers):
            entry[header] = row[i] if i < len(row) else ""
        pipeline.append(entry)

    # Compute summary stats
    status_counts: dict[str, int] = {}
    for entry in pipeline:
        status = entry.get("Status", "Unknown")
        status_counts[status] = status_counts.get(status, 0) + 1

    return ToolResult(
        success=True,
        data=pipeline,
        metadata={
            "spreadsheet_url": spreadsheet.url,
            "total_prospects": len(pipeline),
            "status_breakdown": status_counts,
        },
    )


async def execute(
    action: str,
    data: dict | None = None,
    spreadsheet_name: str = "Cashfree Partner Pipeline",
    **kwargs,
) -> ToolResult:
    if action not in ("create_pipeline", "update_status", "get_pipeline"):
        return ToolResult(
            success=False,
            error=f"Unknown action '{action}'. Must be one of: create_pipeline, update_status, get_pipeline.",
        )

    try:
        gc = _get_gspread_client()
    except (EnvironmentError, FileNotFoundError) as e:
        return ToolResult(success=False, error=str(e))
    except Exception as e:
        return ToolResult(success=False, error=f"Google Sheets authentication failed: {e}")

    data = data or {}

    try:
        if action == "create_pipeline":
            return await _create_pipeline(gc, spreadsheet_name, data)
        elif action == "update_status":
            return await _update_status(gc, spreadsheet_name, data)
        elif action == "get_pipeline":
            return await _get_pipeline(gc, spreadsheet_name)
    except Exception as e:
        return ToolResult(success=False, error=f"Partner tracker ({action}) failed: {e}")

    # Unreachable, but keeps linters happy
    return ToolResult(success=False, error="Unexpected code path.")
