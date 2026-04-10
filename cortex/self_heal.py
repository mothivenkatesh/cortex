"""Self-healing: uses Claude Haiku to diagnose tool errors and suggest fixes."""

from __future__ import annotations

import json
import logging

import anthropic

from cortex.config import Settings

logger = logging.getLogger(__name__)

DIAGNOSIS_PROMPT = """You are a debugging assistant. A tool execution failed. Analyze the error and suggest a fix.

Tool: {tool_name}
Inputs: {inputs}
Error: {error}

Respond with ONLY a JSON object:
{{
  "diagnosis": "brief explanation of what went wrong",
  "can_fix": true/false,
  "corrected_inputs": {{...}} or null,
  "suggestion": "what the user should do if can_fix is false"
}}

If this is an auth error, missing API key, or configuration issue, set can_fix to false.
If the inputs can be corrected (wrong format, missing field, etc.), set can_fix to true and provide corrected_inputs."""


class SelfHealer:
    """Diagnoses tool failures and suggests corrected inputs."""

    def __init__(self, settings: Settings) -> None:
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self.model = "claude-haiku-4-5-20251001"

    def attempt_fix(
        self, tool_name: str, inputs: dict, error: str
    ):
        """Ask Haiku to diagnose the error. Returns corrected inputs or None."""
        try:
            prompt = DIAGNOSIS_PROMPT.format(
                tool_name=tool_name,
                inputs=json.dumps(inputs, default=str),
                error=error,
            )
            response = self.client.messages.create(
                model=self.model,
                max_tokens=1024,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.content[0].text.strip()
            # Extract JSON from response
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            result = json.loads(text)
            if result.get("can_fix") and result.get("corrected_inputs"):
                logger.info(
                    "Self-heal: %s — %s", tool_name, result.get("diagnosis", "")
                )
                return result["corrected_inputs"]
            logger.warning(
                "Self-heal cannot fix %s: %s",
                tool_name,
                result.get("suggestion", result.get("diagnosis", "")),
            )
            return None
        except Exception as e:
            logger.error("Self-heal failed for %s: %s", tool_name, e)
            return None
