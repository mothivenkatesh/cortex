# Cortex Agent Framework

**An AI agent framework for workflow automation — self-healing, parallel, and modular.**

Built with Python, Claude API (Anthropic), and FastAPI. Inspired by the WAT pattern (Workflows, Agent, Tools) with production features for batch processing, skill modes, browser automation, and self-modifying configurations.

> 📖 **New to agentic systems?** Read the [**Beginner's Guide to Build Agentic Workflow Systems**](./GETTING_STARTED.md) — covers concepts, architecture, and step-by-step instructions for building your own from scratch.

## Features

- **14 production-ready tools** — lead gen, partner recruitment, browser scraping, batch execution, self-modifying config
- **2 pre-built workflows** — `lead_generation` and `partner_recruitment`
- **4 skill modes** — flexible markdown-based instruction sets for different agent behaviors
- **Self-healing** — Claude Haiku diagnoses tool failures and suggests corrected inputs
- **Parallel batch processing** — run any tool against many inputs concurrently
- **Browser automation** — Playwright-based scraping for JavaScript-rendered pages
- **Self-modifying** — the agent can update its own workflows and modes based on execution results
- **FastAPI server** — REST + WebSocket endpoints for agent chat and workflow execution

## Quick Start

```bash
# 1. Install
git clone https://github.com/mothivenkatesh/cortex
cd cortex
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# 2. Optional: install browser automation
pip install -e '.[browser]'
playwright install chromium

# 3. Configure
cp .env.example .env
# Add your API keys to .env

# 4. Run
uvicorn server.app:app --reload --port 8000
```

## Architecture

```
Cortex Framework
|
+-- Agent (Claude tool_use loop)
|     |
|     +-- Skill Modes (markdown instructions)
|         - lead_gen, partner_recruit, research, outreach
|
+-- Workflow Engine (YAML execution)
|     |
|     +-- Self-Healing (Claude Haiku)
|     +-- Hot Reload
|     +-- Template Resolution {{steps.id.data}}
|
+-- Tool Registry (auto-discovered)
|     |
|     +-- Shared Tools
|     |   - web_search, url_fetcher, claude_writer
|     |   - batch_executor, browser_scraper, config_updater
|     |
|     +-- Lead Gen Tools
|     |   - web_scraper, lead_enricher
|     |   - outreach_generator, sheets_exporter
|     |
|     +-- Partner Tools
|         - partner_finder, partner_researcher
|         - partner_outreach, partner_tracker
|
+-- FastAPI Server (REST + WebSocket)
      - /agent/chat, /agent/modes, /agent/ws
      - /workflows, /workflows/reload
      - /tools, /tools/{name}/batch
```

## Tools

### Shared (6)
| Tool | Purpose |
|------|---------|
| `web_search` | Google Custom Search API |
| `url_fetcher` | Fetch + parse static web pages |
| `browser_scraper` | Playwright scraper for JS-rendered pages (falls back to httpx) |
| `claude_writer` | General Claude text generation |
| `batch_executor` | Run any tool against a list of inputs concurrently |
| `config_updater` | Update workflows/modes at runtime (self-modifying) |

### Lead Generation (4)
| Tool | Purpose |
|------|---------|
| `web_scraper` | Google Places API business scraping |
| `lead_enricher` | Email/social extraction from websites |
| `outreach_generator` | AI-written personalized outreach |
| `sheets_exporter` | Google Sheets export |

### Partner Recruitment (4)
| Tool | Purpose |
|------|---------|
| `partner_finder` | ICP-targeted partner search |
| `partner_researcher` | Claude Sonnet scoring (0-100 across 5 dimensions) |
| `partner_outreach` | Cashfree-specific WhatsApp/email generation |
| `partner_tracker` | Google Sheets pipeline management |

## Skill Modes

Modes are markdown instruction files in `modes/` that extend the agent's system prompt with specialized behavior. Pass `mode` in `/agent/chat` to activate.

| Mode | When to Use |
|------|-------------|
| `lead_gen` | Finding business leads, scraping, outreach |
| `partner_recruit` | Cashfree affiliate partner recruitment |
| `research` | Deep company/market/competitor research |
| `outreach` | Writing personalized messages across channels |

Add your own mode by creating `modes/my_mode.md`. The agent loads it dynamically.

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Status + tool/workflow count |
| GET | `/tools` | List all tools |
| POST | `/tools/{name}/run` | Run a tool directly |
| POST | `/tools/{name}/batch` | Run a tool against multiple inputs in parallel |
| GET | `/workflows` | List all workflows |
| POST | `/workflows/{name}/run` | Execute a workflow |
| POST | `/workflows/reload` | Hot-reload workflow definitions |
| GET | `/agent/modes` | List available skill modes |
| POST | `/agent/chat` | Chat with the agent (body: `{message, session_id?, mode?}`) |
| WS | `/agent/ws/{session_id}` | WebSocket streaming |

## Environment Variables

| Variable | Required | Purpose |
|----------|----------|---------|
| `CORTEX_ANTHROPIC_API_KEY` | Yes | Claude API |
| `CORTEX_GOOGLE_PLACES_KEY` | For lead gen | Google Places |
| `CORTEX_GOOGLE_CSE_KEY` | For search | Google Custom Search |
| `CORTEX_GOOGLE_CSE_CX` | For search | Search Engine ID |
| `CORTEX_GOOGLE_SHEETS_CREDENTIALS_PATH` | For Sheets | Service account JSON |
| `CORTEX_CLAUDE_MODEL` | No | Default: claude-sonnet-4-20250514 |

## Adding New Tools

Create a Python file in `tools/` with:

```python
from cortex.types import ToolSpec, ToolParam, ToolResult

tool_spec = ToolSpec(
    name="my_tool",
    description="Does something useful",
    parameters=[
        ToolParam(name="query", type="string", description="Input"),
    ],
)

async def execute(query: str, **kwargs) -> ToolResult:
    return ToolResult(success=True, data={"result": "..."})
```

The tool is auto-discovered on server startup. No registration needed.

## Adding New Modes

Create a markdown file in `modes/my_mode.md`:

```markdown
# My Mode

## When to Activate
Describe when the agent should use this mode.

## Strategy
Step-by-step instructions for the agent.

## Quality Standards
What "done" looks like.
```

The mode is loaded dynamically when `/agent/chat` is called with `"mode": "my_mode"`.

## Self-Modifying Framework

The agent has access to the `config_updater` tool, which lets it:
- Create new workflows at runtime
- Update existing workflows based on execution patterns
- Create new skill modes on the fly
- Maintain automatic backups in `state/backups/`

After config changes, call `POST /workflows/reload` to hot-reload.

## Inspiration

Cortex combines ideas from several agentic frameworks:
- **WAT pattern** — Workflows, Agent, Tools separation
- **[career-ops](https://github.com/santifer/career-ops)** — Skill modes, parallel batch processing, self-modifying config
- **Claude Code** — Tool-use loops, self-healing, auto-discovery

## Built With

- Python 3.9+
- [Anthropic SDK](https://github.com/anthropics/anthropic-sdk-python) — Claude API
- [FastAPI](https://fastapi.tiangolo.com/) — API server
- [Playwright](https://playwright.dev/python/) — Browser automation (optional)
- [gspread](https://github.com/burnash/gspread) — Google Sheets
- [httpx](https://www.python-httpx.org/) — HTTP client
- [BeautifulSoup4](https://www.crummy.com/software/BeautifulSoup/) — HTML parsing

## License

MIT
