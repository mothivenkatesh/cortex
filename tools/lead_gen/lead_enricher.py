"""
Lead Enricher Tool
==================
Visits each lead's website and extracts emails, social profiles, and
meta descriptions to enrich the lead record.
"""

from __future__ import annotations

import re

import httpx

from cortex.types import ToolParam, ToolResult, ToolSpec

tool_spec = ToolSpec(
    name="lead_enricher",
    description=(
        "Enrich a list of lead dicts by visiting each lead's website. "
        "Extracts email addresses (excluding generic ones), social profile "
        "URLs (LinkedIn, Twitter/X, Instagram, Facebook), and meta description. "
        "Each lead receives an enrichment_status field."
    ),
    parameters=[
        ToolParam(
            name="leads",
            type="array",
            description="List of lead objects. Each should have at least a 'name' key; 'website' key triggers enrichment.",
        ),
        ToolParam(
            name="timeout_per_site",
            type="integer",
            description="HTTP timeout in seconds per website fetch",
            required=False,
            default=15,
        ),
    ],
)

# Emails we consider too generic to be useful outreach targets
_GENERIC_PREFIXES = frozenset({
    "noreply", "no-reply", "no_reply",
    "info", "support", "help", "admin",
    "webmaster", "postmaster", "mailer-daemon",
    "sales", "marketing", "contact", "hello",
    "abuse", "security", "privacy",
})

_EMAIL_RE = re.compile(
    r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}",
)

_SOCIAL_PATTERNS: dict[str, re.Pattern] = {
    "linkedin": re.compile(r"https?://(?:www\.)?linkedin\.com/(?:company|in)/[^\s\"'<>]+", re.I),
    "twitter": re.compile(r"https?://(?:www\.)?(?:twitter\.com|x\.com)/[^\s\"'<>]+", re.I),
    "instagram": re.compile(r"https?://(?:www\.)?instagram\.com/[^\s\"'<>]+", re.I),
    "facebook": re.compile(r"https?://(?:www\.)?facebook\.com/[^\s\"'<>]+", re.I),
}

_META_DESC_RE = re.compile(
    r'<meta\s+[^>]*name=["\']description["\']\s+[^>]*content=["\']([^"\']*)["\']',
    re.I,
)
_META_DESC_RE_ALT = re.compile(
    r'<meta\s+[^>]*content=["\']([^"\']*)["\'][^>]*name=["\']description["\']',
    re.I,
)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


def _filter_emails(raw_emails: list[str]) -> list[str]:
    """Remove generic/noise addresses and deduplicate."""
    seen: set[str] = set()
    filtered: list[str] = []
    for email in raw_emails:
        email_lower = email.lower()
        prefix = email_lower.split("@")[0]
        if prefix in _GENERIC_PREFIXES:
            continue
        # skip image-like false positives (e.g. image@2x.png)
        if email_lower.endswith((".png", ".jpg", ".svg", ".gif", ".webp")):
            continue
        if email_lower not in seen:
            seen.add(email_lower)
            filtered.append(email)
    return filtered


def _extract_social(html: str) -> dict[str, str | None]:
    """Return first match per social platform."""
    socials: dict[str, str | None] = {}
    for platform, pattern in _SOCIAL_PATTERNS.items():
        match = pattern.search(html)
        socials[platform] = match.group(0).rstrip("/") if match else None
    return socials


def _extract_meta_description(html: str) -> str | None:
    match = _META_DESC_RE.search(html) or _META_DESC_RE_ALT.search(html)
    if match:
        desc = match.group(1).strip()
        return desc[:500] if desc else None
    return None


async def _enrich_single(
    client: httpx.AsyncClient,
    lead: dict,
    timeout: int,
) -> dict:
    """Enrich a single lead dict in place and return it."""
    enriched = {**lead}  # shallow copy

    website = lead.get("website")
    if not website:
        enriched["emails"] = []
        enriched["social_profiles"] = {}
        enriched["meta_description"] = None
        enriched["enrichment_status"] = "no_website"
        return enriched

    try:
        resp = await client.get(
            website,
            timeout=timeout,
            follow_redirects=True,
        )
        resp.raise_for_status()
        html = resp.text

        raw_emails = _EMAIL_RE.findall(html)
        enriched["emails"] = _filter_emails(raw_emails)
        enriched["social_profiles"] = _extract_social(html)
        enriched["meta_description"] = _extract_meta_description(html)
        enriched["enrichment_status"] = "enriched"

    except Exception:
        enriched["emails"] = []
        enriched["social_profiles"] = {}
        enriched["meta_description"] = None
        enriched["enrichment_status"] = "fetch_failed"

    return enriched


async def execute(
    leads: list[dict],
    timeout_per_site: int = 15,
    **kwargs,
) -> ToolResult:
    if not leads:
        return ToolResult(success=True, data=[], metadata={"total": 0})

    try:
        headers = {"User-Agent": _USER_AGENT}
        async with httpx.AsyncClient(headers=headers, timeout=timeout_per_site) as client:
            enriched_leads: list[dict] = []
            # Process sequentially to be respectful to target servers
            for lead in leads:
                enriched = await _enrich_single(client, lead, timeout_per_site)
                enriched_leads.append(enriched)

        # Summary counts
        statuses = [l["enrichment_status"] for l in enriched_leads]
        summary = {
            "total": len(enriched_leads),
            "enriched": statuses.count("enriched"),
            "no_website": statuses.count("no_website"),
            "fetch_failed": statuses.count("fetch_failed"),
        }

        return ToolResult(success=True, data=enriched_leads, metadata=summary)

    except Exception as e:
        return ToolResult(success=False, error=f"Lead enrichment failed: {e}")
