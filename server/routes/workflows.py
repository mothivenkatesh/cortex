"""Workflow API endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter(prefix="/workflows", tags=["workflows"])


class WorkflowRunRequest(BaseModel):
    inputs: dict = {}


@router.get("")
async def list_workflows(request: Request):
    engine = request.app.state.cortex.engine
    return engine.list_workflows()


@router.get("/{name}")
async def get_workflow(name: str, request: Request):
    engine = request.app.state.cortex.engine
    wf = engine.get(name)
    if not wf:
        return {"error": f"Workflow not found: {name}"}
    return wf.model_dump()


@router.post("/{name}/run")
async def run_workflow(name: str, body: WorkflowRunRequest, request: Request):
    engine = request.app.state.cortex.engine
    run = await engine.run(name, body.inputs)
    return run.model_dump(mode="json")


@router.get("/{name}/status/{run_id}")
async def get_run_status(name: str, run_id: str, request: Request):
    memory = request.app.state.cortex.memory
    run = memory.load_run(run_id)
    if not run:
        return {"error": f"Run not found: {run_id}"}
    return run.model_dump(mode="json")


@router.post("/reload")
async def reload_workflows(request: Request):
    """Hot-reload all workflow definitions from disk."""
    engine = request.app.state.cortex.engine
    engine.reload_workflows()
    return {"status": "reloaded", "workflows": engine.list_workflows()}
