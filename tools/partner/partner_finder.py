"""
Partner Finder Tool — Cashfree Affiliate Partner Discovery
==========================================================
Searches for potential Cashfree partners by ICP type using Google Custom
Search. Deduplicates by domain and returns structured prospect records.
"""

from __future__ import annotations

import os
from urllib.parse import urlparse

import httpx

from cortex.types import ToolParam, ToolResult, ToolSpec

GOOGLE_CSE_URL = "https://www.googleapis.com/customsearch/v1"

SEARCH_TEMPLATES: dict[str, list[str]] = {
    "shopify_developer": [
        "Shopify developer partner India {location}",
        "Shopify app developer {location} payment gateway",
    ],
    "marketing_agency": [
        "digital marketing agency ecommerce {location}",
        "performance marketing agency D2C {location}",
    ],
    "ca_incubator": [
        "chartered accountant firm startup advisory {location}",
        "startup incubator fintech {location}",
    ],
    "freelancer": [
        "freelance web developer payment gateway {location}",
        "freelance ecommerce developer {location}",
    ],
}

tool_spec = ToolSpec(
    name="partner_finder",
    description=(
        "Search for potential Cashfree affiliate partners by ICP type. "
        "Uses Google Custom Search to find prospects matching Shopify developers, "
        "marketing agencies, CA/incubators, or freelancers. Deduplicates by domain."
    ),
    parameters=[
        ToolParam(
            name="icp_type",
            type="string",
            description="ICP segment to search for",
            enum=["shopify_developer", "marketing_agency", "ca_incubator", "freelancer"],
        ),
        ToolParam(
            name="location",
            type="string",
            description="Geographic focus for the search, e.g. 'Mumbai' or 'Bangalore'",
            required=False,
            default="India",
        ),
        ToolParam(
            name="max_results",
            type="integer",
            description="Maximum number of deduplicated prospects to return (cap 50)",
            required=False,
            default=20,
        ),
    ],
)


def _extract_domain(url: str) -> str:
    """Pull the root domain from a URL for deduplication."""
    try:
        parsed = urlparse(url)
        host = parsed.netloc or parsed.path
        # Strip www.
        if host.startswith("www."):
            host = host[4:]
        return host.lower()
    except Exception:
        return url.lower()


async def _search_cse(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
    cse_cx: str,
    num: int = 10,
    start: int = 1,
) -> list[dict]:
    """Run a single Google Custom Search Engine request."""
    params = {
        "key": api_key,
        "cx": cse_cx,
        "q": query,
        "num": min(num, 10),  # CSE max per page
        "start": start,
    }
    resp = await client.get(GOOGLE_CSE_URL, params=params)
    resp.raise_for_status()
    data = resp.json()
    return data.get("items", [])


async def execute(
    icp_type: str,
    location: str = "India",
    max_results: int = 20,
    **kwargs,
) -> ToolResult:
    api_key = os.environ.get("CORTEX_GOOGLE_CSE_KEY")
    cse_cx = os.environ.get("CORTEX_GOOGLE_CSE_CX")

    if not api_key or not cse_cx:
        return ToolResult(
            success=False,
            error=(
                "Missing environment variables. Set both CORTEX_GOOGLE_CSE_KEY and "
                "CORTEX_GOOGLE_CSE_CX to use the partner finder."
            ),
        )

    templates = SEARCH_TEMPLATES.get(icp_type)
    if not templates:
        return ToolResult(
            success=False,
            error=f"Unknown icp_type '{icp_type}'. Must be one of: {list(SEARCH_TEMPLATES.keys())}",
        )

    max_results = min(max_results, 50)

    try:
        seen_domains: set[str] = set()
        prospects: list[dict] = []

        async with httpx.AsyncClient(timeout=30) as client:
            for template in templates:
                query = template.format(location=location)

                # Fetch up to 2 pages (20 results) per query template
                for start in (1, 11):
                    if len(prospects) >= max_results:
                        break

                    items = await _search_cse(
                        client, query, api_key, cse_cx, num=10, start=start
                    )

                    for item in items:
                        if len(prospects) >= max_results:
                            break

                        url = item.get("link", "")
                        domain = _extract_domain(url)

                        # Deduplicate by domain
                        if domain in seen_domains:
                            continue
                        seen_domains.add(domain)

                        prospects.append(
                            {
                                "name": item.get("title", "").strip(),
                                "url": url,
                                "snippet": item.get("snippet", "").strip(),
                                "domain": domain,
                                "icp_type": icp_type,
                            }
                        )

                    if len(items) < 10:
                        break  # No more pages for this query

        return ToolResult(
            success=True,
            data=prospects,
            metadata={
                "total_found": len(prospects),
                "icp_type": icp_type,
                "location": location,
                "queries_used": [t.format(location=location) for t in templates],
            },
        )

    except httpx.HTTPStatusError as e:
        return ToolResult(
            success=False,
            error=f"Google CSE API error {e.response.status_code}: {e.response.text[:300]}",
        )
    except Exception as e:
        return ToolResult(success=False, error=f"Partner finder failed: {e}")
