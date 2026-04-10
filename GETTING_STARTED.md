# Beginner's Guide to Build Agentic Workflow Systems

**Build AI systems that can think, plan, and take action — without needing a PhD in computer science.**

This guide walks you through the concepts, architecture, and practical steps to build your own agentic workflow system from scratch. We use **Cortex** (this repo) as the reference implementation, but the principles apply to any framework.

---

## Table of Contents

1. [What Is an Agentic Workflow System?](#part-1-what-is-an-agentic-workflow-system)
2. [The 3 Building Blocks](#part-2-the-3-building-blocks)
3. [Understanding the Agent Loop](#part-3-understanding-the-agent-loop)
4. [Designing Your First System](#part-4-designing-your-first-system)
5. [Building It Step by Step](#part-5-building-it-step-by-step)
6. [Advanced Patterns](#part-6-advanced-patterns)
7. [Common Mistakes](#part-7-common-mistakes)
8. [Where to Go From Here](#part-8-where-to-go-from-here)

---

## Part 1: What Is an Agentic Workflow System?

Let's start with the simplest possible explanation.

### Traditional Software
You tell the computer EXACTLY what to do, step by step. If you miss a step, it breaks.

**Example:** An Excel formula. If you forget a parenthesis, it won't work.

### Traditional Automation (n8n, Zapier, Make)
You drag and drop boxes that represent actions. Better than code, but you still have to design every step yourself.

**Example:** "When a form is submitted → send an email → add to Google Sheet → notify on Slack". You built that sequence.

### Agentic Workflow System
You describe the GOAL. The system figures out the steps, executes them, handles errors, and reports back.

**Example:** You say "Find me 50 dentists in Chicago and write personalized outreach to each." The system:
1. Decides to use a business search tool
2. Gets 50 results
3. Visits each website to find emails
4. Writes 50 unique emails
5. Puts everything in a spreadsheet
6. If something fails, tries a different approach

**You didn't tell it HOW. You told it WHAT.**

### Why "Agentic"?

"Agentic" means the system behaves like an independent agent — it reasons, decides, and acts on its own. Instead of ONE big AI trying to do everything, an agentic system uses:
- A **brain** that decides what to do (the agent)
- Many **small specialists** that each do one thing (tools)
- Optional **playbooks** for repeatable tasks (workflows)
- Optional **personalities** for different contexts (modes)

Think of it like a restaurant:
- **Head chef (agent)** — decides what dishes to make
- **Sous chefs (tools)** — each one specializes (grill, pasta, dessert)
- **Recipes (workflows)** — pre-written instructions for common dishes
- **Cuisine style (modes)** — Italian night vs. Japanese night

The key shift: **the agent decides what to do next, dynamically**. Traditional automation follows a pre-set path. Agentic systems pick their own path based on what they discover along the way.

---

## Part 2: The 3 Building Blocks

Every agentic workflow system, at its core, has three layers. This is the **WAT pattern** — Workflows, Agent, Tools.

### Layer 1: Tools
**What:** Small, focused functions that do ONE thing well.

**Examples:**
- `web_search` — searches Google, returns results
- `read_email` — reads an inbox
- `send_slack_message` — posts to Slack
- `generate_pdf` — creates a PDF file

**Rule of thumb:** If you can describe what a tool does in one sentence, it's well-scoped. If you need multiple sentences, break it into smaller tools.

**Good tool:** `search_google_places(query, location)` — searches for businesses
**Bad tool:** `do_marketing_stuff()` — too vague, too broad

### Layer 2: Agent
**What:** The "brain" that reads your request, figures out which tools to use, in what order, and what to do with the results.

**The agent doesn't do the actual work** — it decides what work needs to happen. It's a manager, not a worker.

**How it thinks:**
1. User says: "Find dentists in Chicago and email them"
2. Agent looks at its available tools
3. Agent decides: "I need `search_google_places` first, then `lead_enricher`, then `outreach_generator`"
4. Agent calls tool 1, reads the result
5. Agent calls tool 2 with the result from tool 1
6. Agent keeps going until the goal is achieved
7. Agent reports back to the user

This is called the **agent loop** — we'll dig deeper in Part 3.

### Layer 3: Workflows
**What:** Pre-written "recipes" for tasks you do over and over.

**Why:** Sometimes you know the exact steps ahead of time, so it's faster to define them upfront than to have the agent figure it out every time.

**Example workflow (lead generation):**
```
Step 1: Scrape leads
Step 2: Visit each website to find emails (use output of step 1)
Step 3: Write outreach for each lead (use output of step 2)
Step 4: Export everything to Google Sheets
```

You define this ONCE, then trigger it with:
> "Run the lead_generation workflow for Italian restaurants in Austin"

### Optional Layer 4: Modes
**What:** Instructions that change how the agent behaves for different tasks.

**Example:** A `partner_recruit` mode tells the agent:
- "Focus on Cashfree's ICPs: Shopify devs, marketing agencies, CAs"
- "Lead outreach with value, not corporate-speak"
- "Always mention the 0.25% commission"

When you activate this mode, the agent follows these rules for that specific task.

### Putting It Together

```
You ask: "Find 20 Shopify developers in Bangalore who could become Cashfree partners"
    |
    v
Agent reads the request
    |
    v
Agent sees it's a partner recruitment task — activates "partner_recruit" mode
    |
    v
Agent decides which tools to use:
    1. partner_finder  (searches for Shopify developers)
    2. partner_researcher  (scores each prospect)
    3. partner_outreach  (generates emails using Cashfree selling points)
    4. partner_tracker  (saves pipeline to Google Sheets)
    |
    v
Agent executes them in order, passing results between each
    |
    v
Agent reports back: "Found 20 prospects, 14 scored above 60, pipeline at [sheet URL]"
```

---

## Part 3: Understanding the Agent Loop

This is the magic. The agent loop is what makes a system "agentic" — it's the difference between rigid automation and intelligent behavior.

### The Loop in 5 Steps

```
1. Read the user's request
2. Decide: do I need to use a tool?
   - If YES: pick a tool, call it, get the result
   - If NO: write the final answer, STOP
3. Add the tool result to memory
4. Go back to step 2
5. When you have enough to answer, STOP
```

### A Concrete Example

**User:** *"Who's the CEO of Cashfree?"*

**Turn 1:**
- Agent thinks: "I don't know this from memory. I need to search."
- Agent calls: `web_search(query="Cashfree CEO")`
- Tool returns: `[{title: "Cashfree Payments | LinkedIn", snippet: "Akash Sinha, CEO..."}]`

**Turn 2:**
- Agent thinks: "I have the answer now. I don't need more tools."
- Agent responds: *"The CEO of Cashfree is Akash Sinha."*

That's 2 turns. Simple request → 1 tool call.

### A Complex Example

**User:** *"Find 10 dentists in Chicago with websites, and write them personalized emails offering my AI consulting services."*

**Turn 1:**
- Agent: "I need to search for dentists first."
- Calls: `web_scraper(query="dentists", location="Chicago, IL", max_results=10)`
- Gets: `[10 dentist dicts with names, addresses, phones]`

**Turn 2:**
- Agent: "I have the list, but I need emails. I need to enrich them."
- Calls: `lead_enricher(leads=<the 10 dentists>)`
- Gets: `[10 dentists with emails and social profiles]`

**Turn 3:**
- Agent: "Now I'll write personalized emails."
- Calls: `outreach_generator(leads=<enriched leads>, offer="AI consulting", tone="friendly")`
- Gets: `[10 dentists with subject lines and email bodies]`

**Turn 4:**
- Agent: "Everything is ready. Let me summarize."
- Responds: *"Found 10 dentists in Chicago, enriched 8 with emails, generated outreach for all. Example: Dr. Smith Dental (4.8 stars, 240 reviews) — subject: 'Quick question about your patient experience'..."*

4 turns. 3 tool calls. The user just said "find and email dentists" — the agent figured out the 3 steps itself.

### Why This Is Powerful

- **No rigid pipeline.** If the enrichment step fails, the agent can try a different tool or skip ahead.
- **Self-correcting.** If a tool returns an unexpected error, the agent reads the error and adjusts.
- **Flexible.** The same agent can handle "find dentists" or "research Cashfree's competitors" without reconfiguration.

---

## Part 4: Designing Your First System

Before you write code, decide what problem your system solves. Here's a framework.

### The 5 Questions

**1. What's the outcome?**
Not "I want a lead scraper." Rather: *"I want a list of 100 qualified prospects with emails and personalized outreach, ready to send."*

Be specific. The outcome determines everything else.

**2. What data sources do I need?**
- Google Places? (local businesses)
- LinkedIn? (people)
- GitHub? (developers)
- Company websites? (technical details)
- A CRM? (existing contacts)

List every source. Each will probably become a tool.

**3. What transformations happen?**
Between "raw data" and "final output", what has to happen?
- Dedupe
- Enrich (add missing fields)
- Score (rank by quality)
- Generate (write emails, summaries)
- Format (put into a spreadsheet)

Each transformation = another tool.

**4. What's the output format?**
- Google Sheets row?
- Email draft in Gmail?
- Slack message?
- Markdown report?
- PDF?

The last tool in your chain usually exports to one of these.

**5. What could go wrong?**
- Website is down → skip and continue
- API rate limit → wait and retry
- No results found → try a different search term
- Bad data → mark as "needs review" and continue

The agent handles these automatically IF you design tools that fail gracefully.

### Example: Designing a "Competitor Monitor"

Let's say you want a system that watches your competitors and alerts you when they do something new.

**1. Outcome:** Weekly Slack digest of competitor activity (product launches, pricing changes, hires, press mentions)

**2. Data sources:**
- Competitor websites (blogs, changelog, pricing pages)
- Google News
- LinkedIn (hiring pages)
- Twitter/X (their official accounts)

**3. Transformations:**
- Fetch each source
- Extract only NEW content (vs. last week)
- Categorize (product / pricing / hiring / press)
- Summarize each item
- Rank by importance

**4. Output format:** Slack message with sections and links

**5. Failure cases:**
- Website changed structure → use browser_scraper as fallback
- Rate limited → try next source, come back later
- No new content → send "quiet week" message

**Your tools list:**
- `url_fetcher` — fetches a page
- `browser_scraper` — for JS-heavy pages
- `web_search` — for Google News
- `content_diff` — compares current vs. last fetch
- `categorizer` — uses Claude to tag content
- `summarizer` — writes one-line summaries
- `slack_poster` — sends the final digest

**Your workflow:** `competitor_monitor.yaml`
```yaml
steps:
  - fetch_all_sources
  - diff_against_last_week
  - categorize_new_items
  - summarize
  - rank_by_importance
  - post_to_slack
```

Run it weekly via a cron job. Done.

---

## Part 5: Building It Step by Step

Now let's actually build something. We'll use Cortex as the framework, but the concepts are universal.

### Step 1: Install Python

You need Python 3.9 or newer. If you don't have it:
- **Mac:** Open Terminal, type `python3 --version`. If it says "not found", download from https://www.python.org/downloads/
- **Windows:** Download from https://www.python.org/downloads/ and CHECK "Add Python to PATH" during install

### Step 2: Download Cortex

```bash
cd ~/Documents
git clone https://github.com/mothivenkatesh/cortex
cd cortex
```

### Step 3: Set Up a Virtual Environment

A virtual environment is a sandbox for your project's dependencies. It keeps things clean.

```bash
python3 -m venv .venv
source .venv/bin/activate     # Mac/Linux
# OR
.venv\Scripts\activate        # Windows
```

You'll see `(.venv)` in your terminal prompt.

### Step 4: Install Dependencies

```bash
pip install -e .
```

This reads `pyproject.toml` and installs everything Cortex needs.

### Step 5: Get an API Key

Cortex needs Claude to do the thinking. Get an API key:

1. Sign up at https://console.anthropic.com/
2. Add $5 credit (pay-as-you-go)
3. Create an API key
4. Copy it

### Step 6: Configure

```bash
cp .env.example .env
```

Open `.env` in a text editor and paste your key:
```
CORTEX_ANTHROPIC_API_KEY=sk-ant-api03-your-key-here
```

### Step 7: Start the Server

```bash
uvicorn server.app:app --port 8000
```

You should see:
```
Cortex Agent Framework ready — 14 tools, 2 workflows
```

### Step 8: Talk to Your Agent

Open a new terminal window and run:

```bash
curl -X POST http://localhost:8000/agent/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Hi, what can you do?"}'
```

Or open http://localhost:8000/docs in your browser for a clickable UI.

**Congrats — you have a working agentic workflow system.**

### Step 9: Build Your First Custom Tool

This is where it gets interesting. Let's add a new tool.

Create a file at `tools/shared/word_counter.py`:

```python
from cortex.types import ToolSpec, ToolParam, ToolResult

tool_spec = ToolSpec(
    name="word_counter",
    description="Counts the number of words in a piece of text",
    parameters=[
        ToolParam(
            name="text",
            type="string",
            description="The text to count words in"
        ),
    ],
)

async def execute(text: str = "", **kwargs) -> ToolResult:
    if not text:
        return ToolResult(success=False, error="text is required")
    word_count = len(text.split())
    return ToolResult(
        success=True,
        data={"word_count": word_count, "text_preview": text[:100]}
    )
```

**That's a complete tool.** Three parts:
1. A spec that tells the agent what the tool does and what it needs
2. An async execute function that does the work
3. Returns a `ToolResult` (never raises exceptions)

Restart the server. Cortex auto-discovers new tools on startup. Now the agent knows `word_counter` exists and will use it when relevant.

### Step 10: Build Your First Workflow

Create `workflows/summarize_url.yaml`:

```yaml
name: summarize_url
description: Fetch a URL and generate a summary
version: "1.0"

input_schema:
  url:
    type: string
    required: true
  max_words:
    type: integer
    default: 100

steps:
  - id: fetch
    name: Fetch the page
    tool: url_fetcher
    inputs:
      url: "{{inputs.url}}"
      extract_mode: text
    on_error: abort

  - id: count
    name: Count words
    tool: word_counter
    inputs:
      text: "{{steps.fetch.data.text}}"
    depends_on: [fetch]
    on_error: skip

  - id: summarize
    name: Generate summary
    tool: claude_writer
    inputs:
      prompt: "Summarize this in {{inputs.max_words}} words:\n\n{{steps.fetch.data.text}}"
    depends_on: [fetch]
    on_error: abort
```

Notice:
- Each step has an `id`, a `tool` to call, and `inputs`
- Inputs can reference previous steps with `{{steps.step_id.data.field}}`
- `on_error` decides what happens if the step fails (abort, skip, retry)

Reload workflows:
```bash
curl -X POST http://localhost:8000/workflows/reload
```

Run it:
```bash
curl -X POST http://localhost:8000/workflows/summarize_url/run \
  -H "Content-Type: application/json" \
  -d '{"inputs": {"url": "https://en.wikipedia.org/wiki/Anthropic", "max_words": 50}}'
```

**You now have a reusable workflow.** Every time you run it, it goes through fetch → count → summarize automatically.

---

## Part 6: Advanced Patterns

Once you've built a few tools and workflows, these patterns unlock real power.

### Pattern 1: Parallel Batch Processing

Problem: You have 100 URLs to scrape. Doing them one at a time takes forever.

Solution: Use the `batch_executor` tool.

```json
POST /tools/url_fetcher/batch
{
  "inputs_list": [
    {"url": "https://example.com/page1"},
    {"url": "https://example.com/page2"},
    ...
    {"url": "https://example.com/page100"}
  ],
  "max_concurrent": 10
}
```

This runs 10 at a time, 10x faster than sequential. The `max_concurrent` parameter is your throttle — too high and you'll get rate-limited, too low and it's slow.

### Pattern 2: Skill Modes

Problem: The agent sometimes writes outreach in a too-corporate tone.

Solution: Create a mode file at `modes/casual_outreach.md`:

```markdown
# Casual Outreach Mode

## Tone Rules
- Write like a human, not a marketing email
- Keep messages under 100 words
- No "I hope this finds you well"
- Lead with a specific observation about the recipient
- End with ONE clear question (not a sales pitch)

## Examples of Good Opens
- "Saw your post on [X], quick thought..."
- "Your work on [Y] caught my eye — specifically the part about..."
- "Random question: how are you handling [Z]?"
```

Now when you chat:
```json
POST /agent/chat
{
  "message": "Write outreach to a SaaS founder named Alex at Basecamp",
  "mode": "casual_outreach"
}
```

The agent applies your rules.

### Pattern 3: Self-Modifying System

Problem: You realize your workflow is missing a step.

Solution: The agent can update the workflow itself using the `config_updater` tool.

Example conversation:
> **You:** The lead_generation workflow keeps failing on the enrich step because some websites don't have contact pages. Add a fallback step that tries searching LinkedIn for the business name.
>
> **Agent:** I'll update the workflow. *[Calls `config_updater` with a patch]* Done. I added a new step `linkedin_fallback` that runs after `enrich` if the enrich step returns no emails.

Then reload: `POST /workflows/reload`

**The system improved itself based on your feedback.** This is the "self-healing" part of agentic systems.

### Pattern 4: Sub-Agents

Problem: A single agent managing 14 tools gets confused. Too many choices.

Solution: Create a "manager" agent that delegates to specialist "sub-agents."

Rough sketch:
```
Manager Agent
    |
    +-- Research Specialist (only has research tools)
    +-- Writer Specialist (only has content tools)
    +-- Export Specialist (only has sheets/email tools)
```

The manager decides which specialist to call. Each specialist has a small, focused toolset and does its job well.

**Cortex doesn't have sub-agents built in yet**, but you can implement this pattern by having the manager agent call `/agent/chat` on a separate session that's configured with a specific mode. This gives you a rough multi-agent setup using a single framework.

### Pattern 5: Scheduled Workflows

Problem: You want your competitor monitor to run every Monday at 9am.

Solution: Use a scheduled job. On Linux/Mac:

```bash
# Run: crontab -e
# Add this line:
0 9 * * 1 curl -X POST http://localhost:8000/workflows/competitor_monitor/run
```

Or use a service like GitHub Actions, Railway Cron, or AWS EventBridge.

---

## Part 7: Common Mistakes

Having built a few of these, here are the traps to avoid.

### Mistake 1: Tools That Do Too Much

**Bad:**
```python
tool_spec = ToolSpec(
    name="do_marketing",
    description="Handles all marketing tasks including leads, emails, and reports"
)
```

**Good:**
```python
# Three separate tools
ToolSpec(name="find_leads", ...)
ToolSpec(name="write_email", ...)
ToolSpec(name="generate_report", ...)
```

Small, composable tools are easier to test, debug, and reuse.

### Mistake 2: Vague Tool Descriptions

The agent picks tools based on their descriptions. Vague descriptions = wrong tool choices.

**Bad:** `"Processes data"`
**Good:** `"Takes a list of business leads and removes duplicates based on phone number or email"`

### Mistake 3: Tools That Raise Exceptions

**Bad:**
```python
async def execute(url: str, **kwargs):
    response = requests.get(url)  # Could throw!
    return ToolResult(success=True, data=response.text)
```

**Good:**
```python
async def execute(url: str, **kwargs):
    try:
        response = requests.get(url, timeout=15)
        response.raise_for_status()
        return ToolResult(success=True, data=response.text)
    except Exception as e:
        return ToolResult(success=False, error=f"Fetch failed: {e}")
```

Tools should NEVER crash the agent. Return errors as data.

### Mistake 4: Not Using Workflows for Repeatable Tasks

If you keep typing "find leads, enrich them, write outreach, export to sheets" over and over, make it a workflow. One command instead of four.

### Mistake 5: Trusting the Agent Blindly

The agent is smart but not magic. Always:
- Review output before sending emails or making purchases
- Start with small batches (10 leads, not 1000) to verify quality
- Log everything for debugging
- Set budget limits on API calls

### Mistake 6: Overengineering Early

Start with the simplest thing that works. Don't build:
- 10 fallback strategies before you know which ones matter
- A plugin system before you have 3+ plugins
- A UI before you've tested the API

**Build → Use → Improve.** In that order.

---

## Part 8: Where to Go From Here

You've learned the concepts. You have Cortex running. What's next?

### Level 1: Use What Exists
Run the built-in workflows. Chat with the agent. Get comfortable with how it behaves. Notice where it's smart and where it's dumb.

### Level 2: Add Your Own Tools
Pick ONE thing you do manually every week. Build a tool for it. Start small — the word counter from Part 5 is a real example.

### Level 3: Build a Custom Workflow
Chain 3-4 of your tools together into a workflow. Run it. Iterate. Make it fail-proof.

### Level 4: Add Modes
Notice patterns in how you want the agent to behave differently for different tasks. Write those as modes.

### Level 5: Deploy It
Push Cortex to a cloud service (Railway, Render, Fly.io). Connect it to webhooks (Zapier, Make, direct API). Now it works while you sleep.

### Level 6: Self-Improve
Let the agent update its own workflows using `config_updater`. Teach it to learn from failures. This is the frontier.

---

## Appendix: Cheat Sheet

### Key Concepts
| Term | Meaning |
|------|---------|
| **Tool** | A function that does one thing (search, fetch, write, export) |
| **Agent** | The brain that decides which tools to use |
| **Workflow** | A pre-defined chain of tool calls for repeatable tasks |
| **Mode** | A set of instructions that changes agent behavior for a task |
| **Tool use loop** | The back-and-forth where the agent calls tools, reads results, decides next action |
| **Self-healing** | The agent automatically retries/adjusts when tools fail |

### Cortex-Specific Commands

```bash
# Install
pip install -e .

# Run
uvicorn server.app:app --port 8000

# Health check
curl http://localhost:8000/health

# List tools
curl http://localhost:8000/tools

# List workflows
curl http://localhost:8000/workflows

# List modes
curl http://localhost:8000/agent/modes

# Chat with agent
curl -X POST http://localhost:8000/agent/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "...", "mode": "optional_mode"}'

# Run a workflow
curl -X POST http://localhost:8000/workflows/NAME/run \
  -H "Content-Type: application/json" \
  -d '{"inputs": {...}}'

# Batch run a tool
curl -X POST http://localhost:8000/tools/NAME/batch \
  -H "Content-Type: application/json" \
  -d '{"inputs_list": [...], "max_concurrent": 5}'

# Reload workflows after editing
curl -X POST http://localhost:8000/workflows/reload
```

### File Structure Recap

```
cortex/
  cortex/           The framework code
  tools/            Your tools (add new ones here)
  workflows/        Your workflows (YAML files)
  modes/            Your modes (markdown files)
  knowledge/        Reference data the agent can use
  server/           FastAPI server
  .env              Your API keys (never commit this)
```

---

## Final Thoughts

Building an agentic workflow system used to require a team of ML engineers. Now, with frameworks like Cortex and APIs like Claude, one person can build sophisticated AI systems in a weekend.

The hard part isn't the code. It's the **design** — knowing what to automate, how to break a big problem into small tools, and how to let the agent figure out the rest.

Start small. Build one tool. Chain three tools into a workflow. Run it against a real task. Watch it fail. Fix it. Run it again. That's the loop.

The best way to learn is to build something you'll actually use. Don't build a "demo app" — build the thing you wish existed last week.

---

**Resources:**
- Cortex repo: https://github.com/mothivenkatesh/cortex
- Anthropic docs: https://docs.anthropic.com
- FastAPI docs: https://fastapi.tiangolo.com
- Inspiration: [career-ops](https://github.com/santifer/career-ops) by Santiago Fernandez

**Questions? Issues?** Open an issue at https://github.com/mothivenkatesh/cortex/issues
