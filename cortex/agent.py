"""Claude tool_use orchestration loop — the intelligence layer of Cortex."""

from __future__ import annotations

import json
import logging
from typing import Any

import anthropic

from cortex.config import Settings
from cortex.memory import Memory
from cortex.tool_registry import ToolRegistry

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are Cortex — an AI automation agent that orchestrates tools, workflows, and skill modes to accomplish complex tasks.

Your capabilities:
1. You have access to specialized tools for lead generation, partner recruitment, web scraping, data enrichment, outreach generation, and Google Sheets export.
2. You can execute multi-step workflows by chaining tools together.
3. You can self-heal: if a tool fails, analyze the error and try a different approach.

How to work:
- When a user asks you to do something, think about which tools to use and in what order.
- Call tools one at a time, inspect results, then decide next steps.
- If a tool fails, read the error carefully, adjust inputs, and retry.
- Always report progress and final results clearly to the user.
- If you need information you don't have, ask the user.

Available tools:
{tool_descriptions}

Guidelines:
- Be concise in your responses. Lead with results, not process.
- When returning data, summarize key findings rather than dumping raw output.
- If a workflow has multiple steps, execute them sequentially and report progress.
- Never fabricate data. If a scrape returns 0 results, say so.
"""


class Agent:
    """Orchestrates Claude tool_use conversations with the tool registry."""

    def __init__(
        self,
        registry: ToolRegistry,
        memory: Memory,
        settings: Settings,
    ) -> None:
        self.registry = registry
        self.memory = memory
        self.settings = settings
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self._modes_dir = settings.project_root / "modes"

    def _load_mode(self, mode_name: str) -> str:
        """Load a skill mode markdown file and return its content."""
        # Always load shared context
        shared_path = self._modes_dir / "_shared.md"
        shared = shared_path.read_text() if shared_path.exists() else ""

        if not mode_name:
            return shared

        mode_path = self._modes_dir / f"{mode_name}.md"
        if mode_path.exists():
            return f"{shared}\n\n---\n\n{mode_path.read_text()}"
        return shared

    def list_modes(self) -> list:
        """Return available skill modes."""
        if not self._modes_dir.exists():
            return []
        return [
            f.stem for f in self._modes_dir.glob("*.md")
            if not f.stem.startswith("_")
        ]

    def _build_system_prompt(self, mode: str = None) -> str:
        """Build system prompt with current tool descriptions and optional mode."""
        descs = []
        for spec in self.registry.list_tools():
            params = ", ".join(
                f"{p.name}: {p.type}" + ("" if p.required else f" (default: {p.default})")
                for p in spec.parameters
            )
            descs.append(f"- **{spec.name}**({params}): {spec.description}")

        base = SYSTEM_PROMPT.format(tool_descriptions="\n".join(descs))

        # Inject mode instructions
        mode_text = self._load_mode(mode)
        if mode_text:
            base += f"\n\n## Active Mode Instructions\n\n{mode_text}"

        available = self.list_modes()
        if available:
            base += f"\n\nAvailable modes: {', '.join(available)}"

        return base

    async def chat(self, user_message: str, session_id: str = "default", mode: str = None) -> str:
        """Run the agentic loop: user message → tool calls → final response."""
        # Load history and add user message
        self.memory.add_raw_message(session_id, "user", user_message)
        messages = self.memory.get_anthropic_messages(session_id)

        system = self._build_system_prompt(mode=mode)
        tools = self.registry.to_claude_tools()

        for turn in range(self.settings.max_agent_turns):
            try:
                response = self.client.messages.create(
                    model=self.settings.claude_model,
                    max_tokens=self.settings.claude_max_tokens,
                    system=system,
                    messages=messages,
                    tools=tools if tools else anthropic.NOT_GIVEN,
                )
            except anthropic.AuthenticationError:
                return "Error: Invalid Anthropic API key. Please check WAT_ANTHROPIC_API_KEY."
            except anthropic.RateLimitError:
                return "Error: Rate limited by Anthropic API. Please wait and try again."
            except anthropic.APIError as e:
                return f"Error: Anthropic API error — {e}"

            # Process response content blocks
            text_parts: list[str] = []
            tool_uses: list[dict] = []

            for block in response.content:
                if block.type == "text":
                    text_parts.append(block.text)
                elif block.type == "tool_use":
                    tool_uses.append({
                        "id": block.id,
                        "name": block.name,
                        "input": block.input,
                    })

            # If no tool calls, we're done — return the text
            if response.stop_reason == "end_turn" or not tool_uses:
                final_text = "\n".join(text_parts)
                self.memory.add_raw_message(session_id, "assistant", final_text)
                return final_text

            # Store assistant message with tool_use blocks
            assistant_content = []
            for block in response.content:
                if block.type == "text":
                    assistant_content.append({"type": "text", "text": block.text})
                elif block.type == "tool_use":
                    assistant_content.append({
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.input,
                    })
            messages.append({"role": "assistant", "content": assistant_content})

            # Execute each tool call and build tool_result messages
            tool_results = []
            for tu in tool_uses:
                logger.info("Executing tool: %s with %s", tu["name"], json.dumps(tu["input"], default=str)[:200])
                result = await self.registry.execute(tu["name"], **tu["input"])
                result_content = self._format_tool_result(result)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tu["id"],
                    "content": result_content,
                })

            messages.append({"role": "user", "content": tool_results})

        # Max turns reached
        fallback = "I've reached the maximum number of steps for this conversation. Here's what I've done so far. Please provide more specific guidance if needed."
        self.memory.add_raw_message(session_id, "assistant", fallback)
        return fallback

    def _format_tool_result(self, result: ToolResult) -> str:
        """Format a ToolResult for Claude to interpret."""
        if not result.success:
            return f"ERROR: {result.error}"
        if isinstance(result.data, (dict, list)):
            serialized = json.dumps(result.data, default=str)
            # Truncate very large results to avoid context overflow
            if len(serialized) > 8000:
                return serialized[:8000] + "\n... [truncated, total length: {}]".format(len(serialized))
            return serialized
        return str(result.data)

    async def chat_stream(self, user_message: str, session_id: str = "default"):
        """Generator that yields intermediate events for WebSocket streaming."""
        self.memory.add_raw_message(session_id, "user", user_message)
        messages = self.memory.get_anthropic_messages(session_id)
        system = self._build_system_prompt()
        tools = self.registry.to_claude_tools()

        for turn in range(self.settings.max_agent_turns):
            try:
                response = self.client.messages.create(
                    model=self.settings.claude_model,
                    max_tokens=self.settings.claude_max_tokens,
                    system=system,
                    messages=messages,
                    tools=tools if tools else anthropic.NOT_GIVEN,
                )
            except Exception as e:
                yield {"type": "error", "message": str(e)}
                return

            text_parts = []
            tool_uses = []
            for block in response.content:
                if block.type == "text":
                    text_parts.append(block.text)
                    yield {"type": "text", "content": block.text}
                elif block.type == "tool_use":
                    tool_uses.append({
                        "id": block.id,
                        "name": block.name,
                        "input": block.input,
                    })
                    yield {"type": "tool_call", "tool": block.name, "input": block.input}

            if response.stop_reason == "end_turn" or not tool_uses:
                final_text = "\n".join(text_parts)
                self.memory.add_raw_message(session_id, "assistant", final_text)
                yield {"type": "done", "content": final_text}
                return

            # Build messages for next turn
            assistant_content = []
            for block in response.content:
                if block.type == "text":
                    assistant_content.append({"type": "text", "text": block.text})
                elif block.type == "tool_use":
                    assistant_content.append({
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.input,
                    })
            messages.append({"role": "assistant", "content": assistant_content})

            tool_results = []
            for tu in tool_uses:
                result = await self.registry.execute(tu["name"], **tu["input"])
                yield {"type": "tool_result", "tool": tu["name"], "success": result.success, "preview": str(result.data)[:300] if result.data else result.error}
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tu["id"],
                    "content": self._format_tool_result(result),
                })
            messages.append({"role": "user", "content": tool_results})

        yield {"type": "done", "content": "Max turns reached."}
