"""General-purpose Claude text generation for the WAT Framework."""

import os

import anthropic

from cortex.types import ToolParam, ToolResult, ToolSpec

tool_spec = ToolSpec(
    name="claude_writer",
    description=(
        "Generate text using Claude. Accepts a prompt and optional system "
        "instruction. Returns the generated text and token usage metadata."
    ),
    parameters=[
        ToolParam(
            name="prompt",
            type="string",
            description="The user prompt to send to Claude.",
        ),
        ToolParam(
            name="system_instruction",
            type="string",
            description="Optional system-level instruction to guide generation.",
            required=False,
        ),
        ToolParam(
            name="max_tokens",
            type="integer",
            description="Maximum tokens in the response.",
            required=False,
            default=2048,
        ),
    ],
)

MODEL = "claude-sonnet-4-20250514"


async def execute(**kwargs) -> ToolResult:
    api_key = os.environ.get("CORTEX_ANTHROPIC_API_KEY")
    if not api_key:
        return ToolResult(
            success=False, error="CORTEX_ANTHROPIC_API_KEY not configured"
        )

    prompt: str = kwargs.get("prompt", "")
    if not prompt.strip():
        return ToolResult(success=False, error="prompt parameter is required")

    system_instruction: str | None = kwargs.get("system_instruction")
    max_tokens: int = int(kwargs.get("max_tokens", 2048))

    client = anthropic.Anthropic(api_key=api_key)

    message_kwargs: dict = {
        "model": MODEL,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system_instruction:
        message_kwargs["system"] = system_instruction

    try:
        response = client.messages.create(**message_kwargs)
    except anthropic.AuthenticationError:
        return ToolResult(
            success=False, error="Invalid CORTEX_ANTHROPIC_API_KEY"
        )
    except anthropic.RateLimitError:
        return ToolResult(
            success=False, error="Anthropic API rate limit exceeded"
        )
    except anthropic.APIError as exc:
        return ToolResult(
            success=False, error=f"Anthropic API error: {exc}"
        )

    # Extract text from the first text content block
    text_parts = [
        block.text for block in response.content if block.type == "text"
    ]
    generated_text = "\n".join(text_parts)

    return ToolResult(
        success=True,
        data=generated_text,
        metadata={
            "model": response.model,
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
            "stop_reason": response.stop_reason,
        },
    )
