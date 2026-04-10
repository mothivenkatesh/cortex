"""Self-modifying config tool — lets the agent update workflows, modes, and tool configs."""

from __future__ import annotations

import os
import shutil
from datetime import datetime
from pathlib import Path

import yaml

from cortex.types import ToolParam, ToolResult, ToolSpec

tool_spec = ToolSpec(
    name="config_updater",
    description="Update workflow YAML files, skill modes, or tool configurations. Creates backups before any modification. The agent can use this to improve its own workflows based on execution results.",
    parameters=[
        ToolParam(
            name="action",
            type="string",
            description="What to update",
            enum=["update_workflow", "create_workflow", "update_mode", "create_mode", "list_configs"],
        ),
        ToolParam(
            name="target",
            type="string",
            description="Name of the workflow or mode to update (e.g., 'lead_generation', 'research')",
            required=False,
        ),
        ToolParam(
            name="content",
            type="string",
            description="New content (YAML string for workflows, markdown string for modes)",
            required=False,
        ),
        ToolParam(
            name="patch",
            type="object",
            description="Partial update dict for workflow YAML (merged into existing). Use instead of content for small changes.",
            required=False,
        ),
    ],
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
WORKFLOWS_DIR = PROJECT_ROOT / "workflows"
MODES_DIR = PROJECT_ROOT / "modes"
BACKUP_DIR = PROJECT_ROOT / "state" / "backups"


def _backup(filepath: Path) -> str:
    """Create a timestamped backup before modifying."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name = f"{filepath.stem}_{ts}{filepath.suffix}"
    backup_path = BACKUP_DIR / backup_name
    shutil.copy2(filepath, backup_path)
    return str(backup_path)


async def execute(
    action: str = "",
    target: str = None,
    content: str = None,
    patch: dict = None,
    **kwargs,
) -> ToolResult:
    """Execute a config update action."""
    try:
        if action == "list_configs":
            return _list_configs()
        elif action == "update_workflow":
            return _update_workflow(target, content, patch)
        elif action == "create_workflow":
            return _create_workflow(target, content)
        elif action == "update_mode":
            return _update_mode(target, content)
        elif action == "create_mode":
            return _create_mode(target, content)
        else:
            return ToolResult(
                success=False,
                error=f"Unknown action: {action}. Use: update_workflow, create_workflow, update_mode, create_mode, list_configs",
            )
    except Exception as e:
        return ToolResult(success=False, error=f"Config update failed: {e}")


def _list_configs() -> ToolResult:
    """List all workflows and modes."""
    workflows = []
    if WORKFLOWS_DIR.exists():
        for f in WORKFLOWS_DIR.glob("*.yaml"):
            raw = yaml.safe_load(f.read_text())
            workflows.append({
                "name": raw.get("name", f.stem),
                "description": raw.get("description", ""),
                "steps": len(raw.get("steps", [])),
                "file": f.name,
            })

    modes = []
    if MODES_DIR.exists():
        for f in MODES_DIR.glob("*.md"):
            text = f.read_text()
            first_line = text.split("\n")[0].strip("# ").strip()
            modes.append({
                "name": f.stem,
                "title": first_line,
                "file": f.name,
                "size": len(text),
            })

    return ToolResult(
        success=True,
        data={"workflows": workflows, "modes": modes},
    )


def _update_workflow(target: str, content: str, patch: dict) -> ToolResult:
    """Update an existing workflow YAML file."""
    if not target:
        return ToolResult(success=False, error="target workflow name is required")

    filepath = WORKFLOWS_DIR / f"{target}.yaml"
    if not filepath.exists():
        return ToolResult(success=False, error=f"Workflow not found: {target}.yaml")

    backup = _backup(filepath)

    if content:
        # Full replacement
        try:
            parsed = yaml.safe_load(content)
            if not isinstance(parsed, dict) or "name" not in parsed:
                return ToolResult(success=False, error="Invalid workflow YAML: must have 'name' field")
            filepath.write_text(content)
        except yaml.YAMLError as e:
            return ToolResult(success=False, error=f"Invalid YAML: {e}")
    elif patch:
        # Merge patch into existing
        existing = yaml.safe_load(filepath.read_text())
        existing.update(patch)
        filepath.write_text(yaml.dump(existing, default_flow_style=False, sort_keys=False))
    else:
        return ToolResult(success=False, error="Provide either content or patch")

    return ToolResult(
        success=True,
        data={"updated": target, "backup": backup, "file": str(filepath)},
    )


def _create_workflow(target: str, content: str) -> ToolResult:
    """Create a new workflow YAML file."""
    if not target:
        return ToolResult(success=False, error="target workflow name is required")
    if not content:
        return ToolResult(success=False, error="content (YAML) is required")

    filepath = WORKFLOWS_DIR / f"{target}.yaml"
    if filepath.exists():
        return ToolResult(
            success=False,
            error=f"Workflow already exists: {target}.yaml. Use update_workflow to modify.",
        )

    try:
        parsed = yaml.safe_load(content)
        if not isinstance(parsed, dict) or "name" not in parsed:
            return ToolResult(success=False, error="Invalid workflow YAML: must have 'name' field")
    except yaml.YAMLError as e:
        return ToolResult(success=False, error=f"Invalid YAML: {e}")

    WORKFLOWS_DIR.mkdir(exist_ok=True)
    filepath.write_text(content)
    return ToolResult(
        success=True,
        data={"created": target, "file": str(filepath)},
    )


def _update_mode(target: str, content: str) -> ToolResult:
    """Update an existing skill mode markdown file."""
    if not target:
        return ToolResult(success=False, error="target mode name is required")
    if not content:
        return ToolResult(success=False, error="content (markdown) is required")

    filepath = MODES_DIR / f"{target}.md"
    if not filepath.exists():
        return ToolResult(success=False, error=f"Mode not found: {target}.md")

    backup = _backup(filepath)
    filepath.write_text(content)

    return ToolResult(
        success=True,
        data={"updated": target, "backup": backup, "file": str(filepath)},
    )


def _create_mode(target: str, content: str) -> ToolResult:
    """Create a new skill mode markdown file."""
    if not target:
        return ToolResult(success=False, error="target mode name is required")
    if not content:
        return ToolResult(success=False, error="content (markdown) is required")

    filepath = MODES_DIR / f"{target}.md"
    if filepath.exists():
        return ToolResult(
            success=False,
            error=f"Mode already exists: {target}.md. Use update_mode to modify.",
        )

    MODES_DIR.mkdir(exist_ok=True)
    filepath.write_text(content)
    return ToolResult(
        success=True,
        data={"created": target, "file": str(filepath)},
    )
