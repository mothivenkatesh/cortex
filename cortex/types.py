"""Core data models for the WAT Framework."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# --- Tool Models ---


class ToolParam(BaseModel):
    """Single parameter for a tool."""

    name: str
    type: str = "string"  # string, integer, number, boolean, array, object
    description: str
    required: bool = True
    enum: Optional[List[str]] = None
    default: Any = None


class ToolSpec(BaseModel):
    """Full tool definition — used by the registry and passed to Claude."""

    name: str
    description: str
    parameters: List[ToolParam] = []

    def to_claude_tool(self) -> dict:
        """Convert to Anthropic SDK tool format for messages.create(tools=...)."""
        properties = {}
        required = []
        for p in self.parameters:
            prop: dict[str, Any] = {"type": p.type, "description": p.description}
            if p.enum:
                prop["enum"] = p.enum
            if p.default is not None:
                prop["default"] = p.default
            properties[p.name] = prop
            if p.required:
                required.append(p.name)

        return {
            "name": self.name,
            "description": self.description,
            "input_schema": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        }


class ToolResult(BaseModel):
    """Standardized return from every tool execution."""

    success: bool
    data: Any = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


# --- Workflow Models ---


class StepErrorAction(str, Enum):
    RETRY = "retry"
    SKIP = "skip"
    ABORT = "abort"


class WorkflowStep(BaseModel):
    """A single step within a workflow."""

    id: str
    name: str
    tool: str  # tool name to invoke
    inputs: Dict[str, Any] = Field(default_factory=dict)
    depends_on: List[str] = Field(default_factory=list)
    condition: Optional[str] = None  # optional Python expression
    retry_count: int = 1
    timeout_seconds: int = 120
    on_error: StepErrorAction = StepErrorAction.ABORT


class WorkflowDef(BaseModel):
    """Full workflow parsed from YAML."""

    name: str
    description: str
    version: str = "1.0"
    input_schema: Dict[str, Any] = Field(default_factory=dict)
    output_schema: Dict[str, Any] = Field(default_factory=dict)
    steps: List[WorkflowStep] = Field(default_factory=list)
    error_handling: Dict[str, str] = Field(default_factory=dict)


class RunStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class WorkflowRun(BaseModel):
    """Tracks one execution of a workflow."""

    run_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    workflow_name: str
    status: RunStatus = RunStatus.QUEUED
    inputs: Dict[str, Any] = Field(default_factory=dict)
    step_results: Dict[str, ToolResult] = Field(default_factory=dict)
    step_statuses: Dict[str, str] = Field(default_factory=dict)
    outputs: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# --- Agent / Memory Models ---


class Message(BaseModel):
    """Single conversation message."""

    role: str  # user, assistant, tool_use, tool_result
    content: Any  # str or list of content blocks
    tool_use_id: Optional[str] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
