"""FastAPI dependency injection — shared instances."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from cortex.agent import Agent
    from cortex.config import Settings
    from cortex.memory import Memory
    from cortex.tool_registry import ToolRegistry
    from cortex.workflow_engine import WorkflowEngine


class AppState:
    """Holds all shared framework instances, set during app lifespan."""

    registry: ToolRegistry
    engine: WorkflowEngine
    agent: Agent
    memory: Memory
    settings: Settings
