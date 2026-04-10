"""Fetch and parse web pages for the WAT Framework."""

import httpx
from bs4 import BeautifulSoup, Tag

from cortex.types import ToolParam, ToolResult, ToolSpec

tool_spec = ToolSpec(
    name="url_fetcher",
    description=(
        "Fetch a web page and extract its content as clean text, raw HTML, "
        "or a list of links."
    ),
    parameters=[
        ToolParam(
            name="url",
            type="string",
            description="The URL to fetch.",
        ),
        ToolParam(
            name="extract_mode",
            type="string",
            description="What to extract from the page.",
            required=False,
            enum=["text", "html", "links"],
            default="text",
        ),
    ],
)

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

TEXT_CAP = 10_000
HTML_CAP = 20_000
MAX_LINKS = 100

STRIP_TAGS = {"script", "style", "nav", "footer", "noscript", "header"}


async def execute(**kwargs) -> ToolResult:
    url: str = kwargs.get("url", "")
    if not url.strip():
        return ToolResult(success=False, error="url parameter is required")

    extract_mode: str = kwargs.get("extract_mode", "text")
    if extract_mode not in ("text", "html", "links"):
        return ToolResult(
            success=False,
            error=f"Invalid extract_mode '{extract_mode}'. Use text, html, or links.",
        )

    headers = {"User-Agent": USER_AGENT}

    try:
        async with httpx.AsyncClient(
            timeout=15, follow_redirects=True, headers=headers
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
    except httpx.TimeoutException:
        return ToolResult(success=False, error=f"Request to {url} timed out (15s)")
    except httpx.HTTPStatusError as exc:
        return ToolResult(
            success=False,
            error=f"HTTP {exc.response.status_code} from {url}",
        )
    except httpx.ConnectError:
        return ToolResult(success=False, error=f"Could not connect to {url}")
    except httpx.HTTPError as exc:
        return ToolResult(success=False, error=f"HTTP error fetching {url}: {exc}")

    content_type = resp.headers.get("content-type", "")
    html = resp.text
    meta = {
        "url": str(resp.url),
        "status_code": resp.status_code,
        "content_type": content_type,
        "content_length": len(html),
    }

    # --- HTML mode: return raw HTML capped ---
    if extract_mode == "html":
        truncated = len(html) > HTML_CAP
        return ToolResult(
            success=True,
            data=html[:HTML_CAP],
            metadata={**meta, "truncated": truncated},
        )

    soup = BeautifulSoup(html, "html.parser")

    # --- Links mode ---
    if extract_mode == "links":
        links = []
        for a in soup.find_all("a", href=True):
            if len(links) >= MAX_LINKS:
                break
            text = a.get_text(strip=True) if isinstance(a, Tag) else ""
            links.append({"text": text, "href": a["href"]})
        return ToolResult(
            success=True,
            data=links,
            metadata={**meta, "link_count": len(links)},
        )

    # --- Text mode: strip noise tags, return clean text ---
    for tag_name in STRIP_TAGS:
        for tag in soup.find_all(tag_name):
            tag.decompose()

    text = soup.get_text(separator="\n", strip=True)
    # Collapse excessive blank lines
    lines = [line for line in text.splitlines() if line.strip()]
    clean = "\n".join(lines)

    truncated = len(clean) > TEXT_CAP
    return ToolResult(
        success=True,
        data=clean[:TEXT_CAP],
        metadata={**meta, "truncated": truncated, "char_count": len(clean)},
    )
