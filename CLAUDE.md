# Cortex Agent Framework

## What This Is

An AI agent framework built on the **WAT pattern** (Workflows, Agent, Tools) with production features for batch processing, skill modes, browser automation, and self-modifying configs.

## Core Concepts

### Three Layers
1. **Tools** (`tools/`) — Python modules that do one thing well. Each exports `tool_spec` and `execute()`. Auto-discovered at startup.
2. **Workflows** (`workflows/`) — YAML definitions chaining tools into deterministic multi-step processes.
3. **Modes** (`modes/`) — Markdown instruction sets that extend the agent's system prompt for specialized behavior.

### Agent
The agent (`cortex/agent.py`) is a Claude-powered orchestrator using `tool_use` to decide which tools to call. Modes are injected into the system prompt at chat time.

### Self-Healing
On tool failure, `cortex/self_heal.py` uses Claude Haiku to diagnose the error and suggest corrected inputs. The workflow engine retries with the fix.

### Self-Modifying
The `config_updater` tool lets the agent create/update workflows and modes at runtime. Changes create backups in `state/backups/`. Call `POST /workflows/reload` to hot-reload.

## File Structure

```
cortex-agent/
  cortex/          Core framework
    types.py       Pydantic models
    config.py      Settings (env vars with CORTEX_ prefix)
    tool_registry.py   Auto-discovery
    workflow_engine.py Parse YAML, execute steps, hot-reload
    agent.py       Claude tool_use loop with mode loading
    batch.py       Parallel batch runner
    memory.py      File-based state persistence
    self_heal.py   Claude Haiku error diagnosis
  tools/           Auto-discovered tool modules
    shared/        web_search, url_fetcher, claude_writer, batch_executor, browser_scraper, config_updater
    lead_gen/      web_scraper, lead_enricher, outreach_generator, sheets_exporter
    partner/       partner_finder, partner_researcher, partner_outreach, partner_tracker
  workflows/       YAML workflow definitions
    lead_generation.yaml
    partner_recruitment.yaml
  modes/           Markdown skill modes
    _shared.md     Always loaded
    lead_gen.md
    partner_recruit.md
    research.md
    outreach.md
  knowledge/       Domain knowledge (SuperAffiliate data)
  server/          FastAPI application
    app.py, deps.py, routes/
  state/           Runtime state (gitignored)
    runs/, memory/, backups/
```

## Tool Convention

Every tool in `tools/` exports:
```python
from cortex.types import ToolSpec, ToolParam, ToolResult

tool_spec = ToolSpec(name="...", description="...", parameters=[...])

async def execute(**kwargs) -> ToolResult:
    ...
```

Tools never raise exceptions. They return `ToolResult(success=False, error="...")`.

## Running

```bash
pip install -e .
cp .env.example .env
# Edit .env with CORTEX_ANTHROPIC_API_KEY etc.
uvicorn server.app:app --reload --port 8000
```

## Key Endpoints

- `GET /health` — Status
- `GET /tools` — List tools
- `POST /tools/{name}/run` — Run a tool
- `POST /tools/{name}/batch` — Batch run a tool
- `GET /workflows` — List workflows
- `POST /workflows/{name}/run` — Execute workflow
- `POST /workflows/reload` — Hot-reload workflows
- `GET /agent/modes` — List skill modes
- `POST /agent/chat` — Chat (body: `{message, session_id?, mode?}`)
- `WS /agent/ws/{session_id}` — Streaming chat
