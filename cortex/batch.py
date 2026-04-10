"""Parallel batch processing — run tools concurrently with controlled concurrency."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable, Optional

from cortex.tool_registry import ToolRegistry
from cortex.types import ToolResult

logger = logging.getLogger(__name__)


class BatchRunner:
    """Runs a tool against multiple inputs concurrently with a semaphore limit."""

    def __init__(self, registry: ToolRegistry, max_concurrent: int = 5) -> None:
        self.registry = registry
        self.max_concurrent = max_concurrent

    async def run(
        self,
        tool_name: str,
        inputs_list: list,
        on_progress: Optional[Callable] = None,
    ) -> dict:
        """Execute a tool against each item in inputs_list concurrently.

        Returns:
            {
                "total": int,
                "succeeded": int,
                "failed": int,
                "results": [ToolResult, ...],
                "errors": [{"index": int, "error": str}, ...]
            }
        """
        semaphore = asyncio.Semaphore(self.max_concurrent)
        results: list = [None] * len(inputs_list)
        errors: list = []

        async def process_one(index: int, inputs: dict) -> None:
            async with semaphore:
                try:
                    result = await self.registry.execute(tool_name, **inputs)
                    results[index] = result
                    if on_progress:
                        on_progress(index, len(inputs_list), result.success)
                except Exception as e:
                    logger.error("Batch item %d failed: %s", index, e)
                    results[index] = ToolResult(success=False, error=str(e))
                    errors.append({"index": index, "error": str(e)})

        tasks = [
            process_one(i, inp if isinstance(inp, dict) else {"prospect": inp})
            for i, inp in enumerate(inputs_list)
        ]
        await asyncio.gather(*tasks)

        succeeded = sum(1 for r in results if r and r.success)
        failed = len(inputs_list) - succeeded

        return {
            "total": len(inputs_list),
            "succeeded": succeeded,
            "failed": failed,
            "results": results,
            "errors": errors,
        }
