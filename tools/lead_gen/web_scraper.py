"""
Web Scraper Tool — Google Places Lead Generation
=================================================
Scrapes Google Places API for business leads matching a query + location.
Paginates via next_page_token (up to 3 pages / 60 results max).
"""

from __future__ import annotations

import asyncio
import os

import httpx

from cortex.types import ToolParam, ToolResult, ToolSpec

PLACES_BASE = "https://maps.googleapis.com/maps/api/place"

tool_spec = ToolSpec(
    name="web_scraper",
    description=(
        "Scrape Google Places for business leads. Returns name, address, phone, "
        "website, rating, total_ratings, place_id, google_maps_url, types, and "
        "business_status for each result."
    ),
    parameters=[
        ToolParam(name="query", type="string", description="Search query, e.g. 'restaurants in Austin TX'"),
        ToolParam(name="location", type="string", description="Lat,lng string for proximity bias, e.g. '30.2672,-97.7431'"),
        ToolParam(
            name="max_results",
            type="integer",
            description="Maximum number of leads to return (capped at 60)",
            required=False,
            default=20,
        ),
    ],
)


async def _geocode_location(client: httpx.AsyncClient, location: str, api_key: str) -> str:
    """If location looks like a place name rather than lat,lng, geocode it first."""
    parts = location.split(",")
    if len(parts) == 2:
        try:
            float(parts[0].strip())
            float(parts[1].strip())
            return location  # already lat,lng
        except ValueError:
            pass

    resp = await client.get(
        f"{PLACES_BASE}/findplacefromtext/json",
        params={
            "input": location,
            "inputtype": "textquery",
            "fields": "geometry",
            "key": api_key,
        },
    )
    data = resp.json()
    candidates = data.get("candidates", [])
    if not candidates:
        return location  # fall back to raw string

    loc = candidates[0]["geometry"]["location"]
    return f"{loc['lat']},{loc['lng']}"


async def _text_search(
    client: httpx.AsyncClient,
    query: str,
    location: str,
    api_key: str,
    max_results: int,
) -> list[dict]:
    """Run Text Search with pagination (up to 3 pages)."""
    all_results: list[dict] = []
    page_token: str | None = None
    max_pages = min(3, -(-max_results // 20))  # ceil division, cap at 3

    for _ in range(max_pages):
        params: dict = {
            "query": query,
            "location": location,
            "radius": 50000,  # 50 km
            "key": api_key,
        }
        if page_token:
            params["pagetoken"] = page_token

        resp = await client.get(f"{PLACES_BASE}/textsearch/json", params=params)
        data = resp.json()

        if data.get("status") not in ("OK", "ZERO_RESULTS"):
            break

        all_results.extend(data.get("results", []))
        if len(all_results) >= max_results:
            break

        page_token = data.get("next_page_token")
        if not page_token:
            break

        # Google requires a short delay before the next_page_token is valid
        await asyncio.sleep(2)

    return all_results[:max_results]


async def _get_place_details(client: httpx.AsyncClient, place_id: str, api_key: str) -> dict:
    """Fetch detailed info for a single place."""
    fields = (
        "name,formatted_address,formatted_phone_number,website,"
        "rating,user_ratings_total,place_id,url,types,business_status"
    )
    resp = await client.get(
        f"{PLACES_BASE}/details/json",
        params={"place_id": place_id, "fields": fields, "key": api_key},
    )
    data = resp.json()
    result = data.get("result", {})
    return {
        "name": result.get("name"),
        "address": result.get("formatted_address"),
        "phone": result.get("formatted_phone_number"),
        "website": result.get("website"),
        "rating": result.get("rating"),
        "total_ratings": result.get("user_ratings_total"),
        "place_id": result.get("place_id"),
        "google_maps_url": result.get("url"),
        "types": result.get("types", []),
        "business_status": result.get("business_status"),
    }


async def execute(
    query: str,
    location: str,
    max_results: int = 20,
    **kwargs,
) -> ToolResult:
    api_key = os.environ.get("CORTEX_GOOGLE_PLACES_KEY")
    if not api_key:
        return ToolResult(
            success=False,
            error="CORTEX_GOOGLE_PLACES_KEY environment variable is not set.",
        )

    max_results = min(max_results, 60)

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            # Resolve location to lat,lng if needed
            resolved_location = await _geocode_location(client, location, api_key)

            # Text search with pagination
            raw_results = await _text_search(client, query, resolved_location, api_key, max_results)

            if not raw_results:
                return ToolResult(
                    success=True,
                    data=[],
                    metadata={"total_found": 0, "query": query, "location": location},
                )

            # Fetch details concurrently (batches of 10 to stay polite)
            leads: list[dict] = []
            batch_size = 10
            place_ids = [r["place_id"] for r in raw_results if "place_id" in r]

            for i in range(0, len(place_ids), batch_size):
                batch = place_ids[i : i + batch_size]
                details = await asyncio.gather(
                    *[_get_place_details(client, pid, api_key) for pid in batch],
                    return_exceptions=True,
                )
                for d in details:
                    if isinstance(d, dict):
                        leads.append(d)

        return ToolResult(
            success=True,
            data=leads,
            metadata={
                "total_found": len(leads),
                "query": query,
                "location": location,
            },
        )

    except Exception as e:
        return ToolResult(success=False, error=f"Web scraper failed: {e}")
