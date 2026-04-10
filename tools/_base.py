"""
Tool Interface Documentation
============================

Every tool module in tools/ must export exactly TWO things:

1. tool_spec: ToolSpec
   - Describes the tool name, description, and parameters
   - Used by the ToolRegistry to register and by the Agent to pass to Claude

2. async execute(**kwargs) -> ToolResult
   - The actual tool logic
   - Must return ToolResult(success=True, data=...) on success
   - Must return ToolResult(success=False, error="...") on failure
   - Should NEVER raise exceptions to callers

Example:
-------
    from cortex.types import ToolSpec, ToolParam, ToolResult

    tool_spec = ToolSpec(
        name="my_tool",
        description="Does something useful",
        parameters=[
            ToolParam(name="query", type="string", description="Search query"),
            ToolParam(name="limit", type="integer", description="Max results", required=False, default=10),
        ],
    )

    async def execute(query: str, limit: int = 10, **kwargs) -> ToolResult:
        try:
            results = do_something(query, limit)
            return ToolResult(success=True, data=results)
        except Exception as e:
            return ToolResult(success=False, error=str(e))
"""
