"""Tool API endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter(prefix="/tools", tags=["tools"])


class ToolRunRequest(BaseModel):
    params: dict = {}


class BatchRunRequest(BaseModel):
    inputs_list: list = []
    max_concurrent: int = 5


@router.get("")
async def list_tools(request: Request):
    registry = request.app.state.cortex.registry
    return [spec.to_claude_tool() for spec in registry.list_tools()]


@router.get("/{name}")
async def get_tool(name: str, request: Request):
    registry = request.app.state.cortex.registry
    spec = registry.get_spec(name)
    if not spec:
        return {"error": f"Tool not found: {name}"}
    return spec.to_claude_tool()


@router.post("/{name}/run")
async def run_tool(name: str, body: ToolRunRequest, request: Request):
    registry = request.app.state.cortex.registry
    result = await registry.execute(name, **body.params)
    return result.model_dump(mode="json")


@router.post("/{name}/batch")
async def batch_run_tool(name: str, body: BatchRunRequest, request: Request):
    """Run a tool against multiple inputs concurrently."""
    from cortex.batch import BatchRunner

    registry = request.app.state.cortex.registry
    if name not in registry.list_names():
        return {"error": f"Tool not found: {name}"}

    runner = BatchRunner(registry, max_concurrent=body.max_concurrent)
    summary = await runner.run(name, body.inputs_list)

    return {
        "total": summary["total"],
        "succeeded": summary["succeeded"],
        "failed": summary["failed"],
        "results": [r.model_dump(mode="json") if r else None for r in summary["results"]],
    }
