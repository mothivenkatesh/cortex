"""Google Custom Search API wrapper for the WAT Framework."""

import os

import httpx

from cortex.types import ToolParam, ToolResult, ToolSpec

tool_spec = ToolSpec(
    name="web_search",
    description=(
        "Search the web using Google Custom Search API. "
        "Returns titles, URLs, and snippets for each result."
    ),
    parameters=[
        ToolParam(
            name="query",
            type="string",
            description="The search query string.",
        ),
        ToolParam(
            name="num_results",
            type="integer",
            description="Number of results to return (1-10).",
            required=False,
            default=5,
        ),
    ],
)

GOOGLE_CSE_ENDPOINT = "https://www.googleapis.com/customsearch/v1"


async def execute(**kwargs) -> ToolResult:
    api_key = os.environ.get("CORTEX_GOOGLE_CSE_KEY")
    if not api_key:
        return ToolResult(success=False, error="CORTEX_GOOGLE_CSE_KEY not configured")

    cx = os.environ.get("CORTEX_GOOGLE_CSE_CX")
    if not cx:
        return ToolResult(success=False, error="CORTEX_GOOGLE_CSE_CX not configured")

    query: str = kwargs.get("query", "")
    if not query.strip():
        return ToolResult(success=False, error="query parameter is required")

    num_results: int = min(max(int(kwargs.get("num_results", 5)), 1), 10)

    params = {
        "key": api_key,
        "cx": cx,
        "q": query,
        "num": num_results,
    }

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(GOOGLE_CSE_ENDPOINT, params=params)
            resp.raise_for_status()
            data = resp.json()
    except httpx.TimeoutException:
        return ToolResult(success=False, error="Google CSE request timed out")
    except httpx.HTTPStatusError as exc:
        return ToolResult(
            success=False,
            error=f"Google CSE returned HTTP {exc.response.status_code}",
        )
    except httpx.HTTPError as exc:
        return ToolResult(success=False, error=f"HTTP error: {exc}")

    items = data.get("items", [])
    results = [
        {
            "title": item.get("title", ""),
            "url": item.get("link", ""),
            "snippet": item.get("snippet", ""),
        }
        for item in items
    ]

    return ToolResult(
        success=True,
        data=results,
        metadata={
            "total_results": int(
                data.get("searchInformation", {}).get("totalResults", 0)
            ),
            "search_time": data.get("searchInformation", {}).get(
                "formattedSearchTime", ""
            ),
            "query": query,
        },
    )
