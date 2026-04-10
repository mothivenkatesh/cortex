"""Parse YAML workflows, resolve step dependencies, and execute with retries."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import yaml

from cortex.config import Settings
from cortex.memory import Memory
from cortex.self_heal import SelfHealer
from cortex.tool_registry import ToolRegistry
from cortex.types import (
    RunStatus,
    StepErrorAction,
    ToolResult,
    WorkflowDef,
    WorkflowRun,
    WorkflowStep,
)

logger = logging.getLogger(__name__)

# Pattern for {{steps.step_id.data.field}} or {{inputs.field}}
TEMPLATE_RE = re.compile(r"\{\{([\w.]+)\}\}")


class WorkflowEngine:
    """Loads YAML workflows and executes them step-by-step."""

    def __init__(
        self,
        registry: ToolRegistry,
        healer: SelfHealer,
        memory: Memory,
        settings: Settings,
    ) -> None:
        self.registry = registry
        self.healer = healer
        self.memory = memory
        self.settings = settings
        self._workflows: dict[str, WorkflowDef] = {}

    def load_workflows(self, directory: Path | None = None) -> None:
        """Read all .yaml files from the workflows directory."""
        d = directory or self.settings.workflows_dir
        if not d.exists():
            logger.warning("Workflows directory not found: %s", d)
            return
        for path in d.glob("*.yaml"):
            try:
                raw = yaml.safe_load(path.read_text())
                steps = []
                for s in raw.get("steps", []):
                    steps.append(WorkflowStep(**s))
                wf = WorkflowDef(
                    name=raw["name"],
                    description=raw.get("description", ""),
                    version=raw.get("version", "1.0"),
                    input_schema=raw.get("input_schema", {}),
                    output_schema=raw.get("output_schema", {}),
                    steps=steps,
                    error_handling=raw.get("error_handling", {}),
                )
                self._workflows[wf.name] = wf
                logger.info("Loaded workflow: %s (%d steps)", wf.name, len(wf.steps))
            except Exception as e:
                logger.error("Failed to load workflow %s: %s", path.name, e)

    def reload_workflows(self) -> None:
        """Hot-reload all workflows from disk. Called after config_updater modifies a file."""
        self._workflows.clear()
        self.load_workflows()
        logger.info("Hot-reloaded workflows: %d loaded", len(self._workflows))

    def get(self, name: str):
        return self._workflows.get(name)

    def list_workflows(self):
        return [
            {
                "name": w.name,
                "description": w.description,
                "version": w.version,
                "steps": len(w.steps),
            }
            for w in self._workflows.values()
        ]

    async def run(
        self,
        workflow_name: str,
        inputs,
        on_progress=None,
    ) -> WorkflowRun:
        """Execute a workflow. Returns the completed WorkflowRun."""
        wf = self._workflows.get(workflow_name)
        if not wf:
            run = WorkflowRun(workflow_name=workflow_name, status=RunStatus.FAILED)
            run.error = f"Workflow not found: {workflow_name}"
            return run

        run = WorkflowRun(
            workflow_name=workflow_name,
            status=RunStatus.RUNNING,
            inputs=inputs,
        )
        self.memory.save_run(run)

        context: dict[str, Any] = {"inputs": inputs}

        for step in wf.steps:
            # Check condition
            if step.condition:
                try:
                    if not eval(step.condition, {"__builtins__": {}}, context):  # noqa: S307
                        run.step_statuses[step.id] = "skipped_condition"
                        if on_progress:
                            on_progress(step.id, "skipped", {})
                        continue
                except Exception:
                    pass  # Eval failed, proceed anyway

            run.step_statuses[step.id] = "running"
            if on_progress:
                on_progress(step.id, "running", {})

            resolved_inputs = self._resolve_inputs(step.inputs, context)
            result = await self._execute_with_retry(step, resolved_inputs)

            run.step_results[step.id] = result
            context[f"steps.{step.id}"] = {
                "data": result.data,
                "success": result.success,
                "error": result.error,
            }
            # Also make it accessible as context["steps"]["step_id"]
            if "steps" not in context:
                context["steps"] = {}
            context["steps"][step.id] = context[f"steps.{step.id}"]

            if result.success:
                run.step_statuses[step.id] = "completed"
                if on_progress:
                    on_progress(step.id, "completed", {"data_preview": str(result.data)[:200]})
            else:
                run.step_statuses[step.id] = "failed"
                if on_progress:
                    on_progress(step.id, "failed", {"error": result.error})

                if step.on_error == StepErrorAction.ABORT:
                    run.status = RunStatus.FAILED
                    run.error = f"Step '{step.id}' failed: {result.error}"
                    run.updated_at = datetime.now(timezone.utc)
                    self.memory.save_run(run)
                    return run
                elif step.on_error == StepErrorAction.SKIP:
                    logger.warning("Step %s failed, skipping: %s", step.id, result.error)
                    continue
                # RETRY is handled inside _execute_with_retry

        # Determine final status
        if run.status == RunStatus.RUNNING:
            run.status = RunStatus.COMPLETED
            # Collect outputs from the last successful step
            for step in reversed(wf.steps):
                if step.id in run.step_results and run.step_results[step.id].success:
                    run.outputs = {"final_data": run.step_results[step.id].data}
                    break

        run.updated_at = datetime.now(timezone.utc)
        self.memory.save_run(run)
        return run

    async def _execute_with_retry(
        self, step: WorkflowStep, inputs: dict[str, Any]
    ) -> ToolResult:
        """Execute a tool with retry + self-heal logic."""
        current_inputs = inputs
        for attempt in range(step.retry_count):
            result = await self.registry.execute(step.tool, **current_inputs)
            if result.success:
                return result

            if attempt < step.retry_count - 1:
                logger.info(
                    "Step %s attempt %d failed, trying self-heal...",
                    step.id, attempt + 1,
                )
                fixed = self.healer.attempt_fix(step.tool, current_inputs, result.error or "Unknown error")
                if fixed:
                    current_inputs = fixed
                else:
                    await asyncio.sleep(self.settings.retry_delay_seconds)

        return result  # Last attempt's result

    def _resolve_inputs(
        self, inputs: dict[str, Any], context: dict[str, Any]
    ) -> dict[str, Any]:
        """Replace {{path.to.value}} templates with actual values from context."""
        resolved = {}
        for key, value in inputs.items():
            if isinstance(value, str):
                resolved[key] = self._resolve_string(value, context)
            elif isinstance(value, dict):
                resolved[key] = self._resolve_inputs(value, context)
            elif isinstance(value, list):
                resolved[key] = [
                    self._resolve_string(v, context) if isinstance(v, str) else v
                    for v in value
                ]
            else:
                resolved[key] = value
        return resolved

    def _resolve_string(self, value: str, context: dict[str, Any]) -> Any:
        """Resolve a single template string."""
        # If the entire value is a single template, return the raw value (preserves type)
        match = TEMPLATE_RE.fullmatch(value)
        if match:
            return self._navigate(match.group(1), context)

        # Otherwise do string interpolation
        def replacer(m: re.Match) -> str:
            val = self._navigate(m.group(1), context)
            return str(val) if val is not None else m.group(0)

        return TEMPLATE_RE.sub(replacer, value)

    def _navigate(self, path: str, context: dict[str, Any]) -> Any:
        """Navigate a dot-separated path through the context dict."""
        parts = path.split(".")
        current: Any = context
        for part in parts:
            if isinstance(current, dict):
                current = current.get(part)
            else:
                return None
            if current is None:
                return None
        return current
