"""Browser automation tool — Playwright-based scraper for JavaScript-rendered pages."""

from __future__ import annotations

import os

from cortex.types import ToolParam, ToolResult, ToolSpec

tool_spec = ToolSpec(
    name="browser_scraper",
    description="Scrape JavaScript-rendered web pages using Playwright browser automation. Use this for SPAs, career portals, dynamic content that httpx can't handle. Falls back to httpx if Playwright is not installed.",
    parameters=[
        ToolParam(
            name="url",
            type="string",
            description="URL to scrape",
        ),
        ToolParam(
            name="wait_for",
            type="string",
            description="CSS selector to wait for before extracting (e.g., '.job-listing', 'table')",
            required=False,
        ),
        ToolParam(
            name="selector",
            type="string",
            description="CSS selector to extract content from (e.g., '.results-container'). If omitted, extracts full page.",
            required=False,
        ),
        ToolParam(
            name="extract_mode",
            type="string",
            description="What to extract: 'text' (clean text), 'html' (raw HTML), 'links' (all links), 'screenshot' (base64 PNG)",
            required=False,
            default="text",
            enum=["text", "html", "links", "screenshot"],
        ),
        ToolParam(
            name="scroll_to_bottom",
            type="boolean",
            description="Scroll to bottom of page before extracting (for infinite scroll pages)",
            required=False,
            default=False,
        ),
        ToolParam(
            name="timeout_ms",
            type="integer",
            description="Page load timeout in milliseconds",
            required=False,
            default=30000,
        ),
    ],
)


async def execute(
    url: str = "",
    wait_for: str = None,
    selector: str = None,
    extract_mode: str = "text",
    scroll_to_bottom: bool = False,
    timeout_ms: int = 30000,
    **kwargs,
) -> ToolResult:
    """Scrape a page using Playwright, falling back to httpx."""
    if not url:
        return ToolResult(success=False, error="url is required")

    # Try Playwright first
    try:
        return await _scrape_with_playwright(
            url, wait_for, selector, extract_mode, scroll_to_bottom, timeout_ms
        )
    except ImportError:
        # Playwright not installed — fall back to httpx
        if extract_mode == "screenshot":
            return ToolResult(
                success=False,
                error="Screenshots require Playwright. Install with: pip install 'cortex[browser]' && playwright install chromium",
            )
        return await _scrape_with_httpx(url, selector, extract_mode)
    except Exception as e:
        return ToolResult(success=False, error=f"Browser scrape failed: {e}")


async def _scrape_with_playwright(
    url: str,
    wait_for: str,
    selector: str,
    extract_mode: str,
    scroll_to_bottom: bool,
    timeout_ms: int,
) -> ToolResult:
    """Full Playwright-based scraping."""
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

        try:
            await page.goto(url, timeout=timeout_ms, wait_until="networkidle")

            if wait_for:
                await page.wait_for_selector(wait_for, timeout=timeout_ms)

            if scroll_to_bottom:
                await _scroll_page(page)

            target = page
            if selector:
                element = await page.query_selector(selector)
                if not element:
                    await browser.close()
                    return ToolResult(
                        success=False,
                        error=f"Selector '{selector}' not found on page",
                    )
                target = element

            if extract_mode == "text":
                if selector and target != page:
                    content = await target.inner_text()
                else:
                    content = await page.inner_text("body")
                content = content[:15000]  # Cap at 15K chars
                data = {"text": content, "url": url, "char_count": len(content)}

            elif extract_mode == "html":
                if selector and target != page:
                    content = await target.inner_html()
                else:
                    content = await page.content()
                content = content[:30000]
                data = {"html": content, "url": url, "char_count": len(content)}

            elif extract_mode == "links":
                links = await page.eval_on_selector_all(
                    "a[href]",
                    """elements => elements.map(el => ({
                        text: el.innerText.trim().substring(0, 100),
                        href: el.href
                    })).filter(l => l.href && !l.href.startsWith('javascript:'))"""
                )
                data = {"links": links[:200], "url": url, "total_links": len(links)}

            elif extract_mode == "screenshot":
                import base64
                screenshot = await page.screenshot(full_page=True)
                b64 = base64.b64encode(screenshot).decode()
                data = {"screenshot_base64": b64, "url": url}

            else:
                data = {"error": f"Unknown extract_mode: {extract_mode}"}

            await browser.close()
            return ToolResult(
                success=True,
                data=data,
                metadata={"engine": "playwright", "url": url},
            )

        except Exception as e:
            await browser.close()
            raise


async def _scroll_page(page) -> None:
    """Scroll to bottom for infinite-scroll pages."""
    for _ in range(10):  # Max 10 scroll iterations
        previous_height = await page.evaluate("document.body.scrollHeight")
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(1500)
        new_height = await page.evaluate("document.body.scrollHeight")
        if new_height == previous_height:
            break


async def _scrape_with_httpx(
    url: str, selector: str, extract_mode: str
) -> ToolResult:
    """Fallback scraper using httpx + BeautifulSoup."""
    import httpx
    from bs4 import BeautifulSoup

    try:
        async with httpx.AsyncClient(
            timeout=15,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"},
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "html.parser")

        if selector:
            element = soup.select_one(selector)
            if not element:
                return ToolResult(success=False, error=f"Selector '{selector}' not found")
            soup = element

        if extract_mode == "text":
            for tag in soup.find_all(["script", "style", "nav", "footer"]):
                tag.decompose()
            text = soup.get_text(separator="\n", strip=True)[:10000]
            return ToolResult(
                success=True,
                data={"text": text, "url": url, "char_count": len(text)},
                metadata={"engine": "httpx_fallback"},
            )
        elif extract_mode == "html":
            html = str(soup)[:20000]
            return ToolResult(
                success=True,
                data={"html": html, "url": url, "char_count": len(html)},
                metadata={"engine": "httpx_fallback"},
            )
        elif extract_mode == "links":
            links = [
                {"text": a.get_text(strip=True)[:100], "href": a.get("href", "")}
                for a in soup.find_all("a", href=True)
            ][:200]
            return ToolResult(
                success=True,
                data={"links": links, "url": url, "total_links": len(links)},
                metadata={"engine": "httpx_fallback"},
            )
        else:
            return ToolResult(success=False, error=f"Unsupported mode for httpx fallback: {extract_mode}")

    except Exception as e:
        return ToolResult(success=False, error=f"httpx fallback failed: {e}")
