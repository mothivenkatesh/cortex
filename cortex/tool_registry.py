"""Auto-discovers, registers, and executes tool modules."""

from __future__ import annotations

import importlib
import logging
import pkgutil
from types import ModuleType
from typing import Any

from cortex.types import ToolResult, ToolSpec

logger = logging.getLogger(__name__)


class ToolRegistry:
    """Bridge between the framework and tool modules."""

    def __init__(self) -> None:
        self._tools: dict[str, ModuleType] = {}
        self._specs: dict[str, ToolSpec] = {}

    def discover(self, package_name: str = "tools") -> None:
        """Walk tools/ subpackages and register valid tool modules."""
        try:
            package = importlib.import_module(package_name)
        except ModuleNotFoundError:
            logger.error("Cannot import package: %s", package_name)
            return

        package_path = getattr(package, "__path__", None)
        if not package_path:
            return

        for _importer, modname, ispkg in pkgutil.walk_packages(
            package_path, prefix=f"{package_name}."
        ):
            if modname.endswith("__init__") or modname.endswith("_base"):
                continue
            if ispkg:
                continue
            try:
                mod = importlib.import_module(modname)
                spec = getattr(mod, "tool_spec", None)
                execute = getattr(mod, "execute", None)
                if spec and execute and isinstance(spec, ToolSpec) and callable(execute):
                    self._tools[spec.name] = mod
                    self._specs[spec.name] = spec
                    logger.info("Registered tool: %s (from %s)", spec.name, modname)
                else:
                    logger.debug("Skipping %s: missing tool_spec or execute", modname)
            except Exception as e:
                logger.warning("Failed to import tool module %s: %s", modname, e)

    def get(self, name: str) -> ModuleType | None:
        """Get a tool module by name."""
        return self._tools.get(name)

    def get_spec(self, name: str) -> ToolSpec | None:
        """Get a tool spec by name."""
        return self._specs.get(name)

    def list_tools(self) -> list[ToolSpec]:
        """Return all registered tool specs."""
        return list(self._specs.values())

    def list_names(self) -> list[str]:
        """Return all registered tool names."""
        return list(self._specs.keys())

    def to_claude_tools(self) -> list[dict]:
        """Return all tools in Anthropic API format for messages.create(tools=...)."""
        return [spec.to_claude_tool() for spec in self._specs.values()]

    async def execute(self, tool_name: str, **kwargs: Any) -> ToolResult:
        """Execute a tool by name. Catches exceptions and wraps in ToolResult."""
        mod = self._tools.get(tool_name)
        if not mod:
            return ToolResult(
                success=False, error=f"Tool not found: {tool_name}"
            )
        try:
            result = await mod.execute(**kwargs)
            if not isinstance(result, ToolResult):
                return ToolResult(success=True, data=result)
            return result
        except Exception as e:
            logger.exception("Tool %s raised an exception", tool_name)
            return ToolResult(success=False, error=f"{type(e).__name__}: {e}")
