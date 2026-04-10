"""Batch executor tool — run any tool against multiple inputs concurrently."""

from __future__ import annotations

import asyncio
import os

from cortex.types import ToolParam, ToolResult, ToolSpec

tool_spec = ToolSpec(
    name="batch_executor",
    description="Run any registered tool against a list of inputs concurrently. Useful for processing multiple leads, prospects, or URLs in parallel.",
    parameters=[
        ToolParam(
            name="tool_name",
            type="string",
            description="Name of the tool to execute (e.g., 'partner_researcher', 'lead_enricher')",
        ),
        ToolParam(
            name="inputs_list",
            type="array",
            description="List of input dicts, one per execution. Each dict contains the params for a single tool call.",
        ),
        ToolParam(
            name="max_concurrent",
            type="integer",
            description="Max parallel executions",
            required=False,
            default=5,
        ),
    ],
)


async def execute(
    tool_name: str = "",
    inputs_list: list = None,
    max_concurrent: int = 5,
    **kwargs,
) -> ToolResult:
    """Execute a tool against multiple inputs in parallel."""
    if not tool_name:
        return ToolResult(success=False, error="tool_name is required")
    if not inputs_list:
        return ToolResult(success=False, error="inputs_list is required and must be non-empty")

    try:
        from cortex.tool_registry import ToolRegistry
        from cortex.batch import BatchRunner

        # Build a fresh registry (batch_executor is itself a tool, so we need the registry)
        registry = ToolRegistry()
        registry.discover("tools")

        if tool_name not in registry.list_names():
            return ToolResult(
                success=False,
                error=f"Tool '{tool_name}' not found. Available: {registry.list_names()}",
            )

        runner = BatchRunner(registry, max_concurrent=max_concurrent)
        summary = await runner.run(tool_name, inputs_list)

        # Extract just the data from successful results
        output_data = []
        for r in summary["results"]:
            if r and r.success:
                output_data.append(r.data)
            elif r:
                output_data.append({"error": r.error})
            else:
                output_data.append({"error": "No result"})

        return ToolResult(
            success=True,
            data=output_data,
            metadata={
                "total": summary["total"],
                "succeeded": summary["succeeded"],
                "failed": summary["failed"],
            },
        )
    except Exception as e:
        return ToolResult(success=False, error=f"Batch execution failed: {e}")
