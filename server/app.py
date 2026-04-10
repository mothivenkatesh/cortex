"""FastAPI application factory with lifespan management."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from server.deps import AppState
from server.routes import agent as agent_routes
from server.routes import tools as tools_routes
from server.routes import workflows as workflow_routes
from cortex.agent import Agent
from cortex.config import get_settings
from cortex.memory import Memory
from cortex.self_heal import SelfHealer
from cortex.tool_registry import ToolRegistry
from cortex.workflow_engine import WorkflowEngine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: discover tools, load workflows, create agent. Shutdown: cleanup."""
    settings = get_settings()

    # Build components
    registry = ToolRegistry()
    registry.discover("tools")
    logger.info("Discovered %d tools: %s", len(registry.list_names()), registry.list_names())

    memory = Memory(settings)
    healer = SelfHealer(settings)
    engine = WorkflowEngine(registry, healer, memory, settings)
    engine.load_workflows()
    logger.info("Loaded %d workflows", len(engine.list_workflows()))

    agent = Agent(registry, memory, settings)

    # Store in app state
    state = AppState()
    state.registry = registry
    state.engine = engine
    state.agent = agent
    state.memory = memory
    state.settings = settings
    app.state.cortex = state

    logger.info("Cortex Agent Framework ready — %d tools, %d workflows",
                len(registry.list_names()), len(engine.list_workflows()))
    yield
    logger.info("Cortex Agent Framework shutting down")


def create_app() -> FastAPI:
    """Application factory."""
    app = FastAPI(
        title="Cortex Agent Framework",
        description="AI Agent Framework — Workflows, Tools, Modes, and Self-Healing",
        version="0.1.0",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routes
    app.include_router(workflow_routes.router)
    app.include_router(tools_routes.router)
    app.include_router(agent_routes.router)

    @app.get("/health")
    async def health():
        ctx = app.state.cortex
        return {
            "status": "ok",
            "tools": len(ctx.registry.list_names()),
            "workflows": len(ctx.engine.list_workflows()),
            "tool_names": ctx.registry.list_names(),
        }

    return app


# Allow running with: uvicorn server.app:app --reload
app = create_app()
