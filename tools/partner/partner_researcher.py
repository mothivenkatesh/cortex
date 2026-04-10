"""
Partner Researcher Tool — Deep Prospect Analysis
=================================================
Deep-dives a single prospect using Claude Sonnet. Fetches the prospect's
website, scores them across five dimensions, and produces an outreach-ready
profile with Cashfree-specific context.
"""

from __future__ import annotations

import os
from pathlib import Path

import anthropic
import httpx
from bs4 import BeautifulSoup

from cortex.types import ToolParam, ToolResult, ToolSpec

WEBSITE_TEXT_CAP = 5000  # chars

CASHFREE_CONTEXT = """\
You are a Cashfree Payments partner recruitment analyst. Use this context:

COMMISSION STRUCTURE:
- 0.25% recurring commission on UPI transactions (competitive with Razorpay)
- Tiered commissions: higher volume = higher rates
- Monthly payouts, no minimum threshold

PARTNER BENEFITS:
- Directory listing on cashfree.com/partners (SEO + lead gen)
- Dedicated partner manager assigned within 48 hours
- 48-hour SLA on all partner support tickets
- INR 500 bonus for first merchant referral (instant gratification)
- Co-marketing opportunities and case study features

PRODUCT BUNDLE (unique Shopify play):
- Payment Gateway (PG) — UPI, cards, netbanking, wallets
- Online Checkout (OCC) — Shopify-native checkout optimization
- CODFIRM — COD-to-prepaid conversion (reduces RTO by 30-40%)
- This PG + OCC + CODFIRM bundle is unique to Cashfree; Razorpay cannot match it

TARGET PARTNER PROFILE:
- Shopify developers building/managing 5+ stores
- Marketing agencies running D2C performance campaigns
- CA firms advising startups on payment infrastructure
- Freelancers with recurring ecommerce client relationships
"""

SCORING_PROMPT = """\
{cashfree_context}

PROSPECT INFORMATION:
- Name: {name}
- Website: {url}
- ICP Type: {icp_type}
- Initial snippet: {snippet}

WEBSITE CONTENT (first {cap} chars):
{website_text}

{knowledge_section}

TASK:
Analyze this prospect as a potential Cashfree affiliate partner. Score them 0-100 on each dimension:

1. **ICP Fit** — How well do they match the target ICP type ({icp_type})?
2. **Client Base** — Do they appear to have ecommerce/D2C/startup clients who need payment solutions?
3. **Tech Alignment** — Are they working with relevant tech (Shopify, WooCommerce, custom ecommerce)?
4. **Reachability** — Can we actually reach them? (contact form, email, social links visible)
5. **Revenue Potential** — Estimated transaction volume they could drive through merchant referrals

Also provide:
- icp_classification: one of "high_value", "medium_value", "low_value", "not_a_fit"
- key_findings: list of 3-5 specific observations from their website
- outreach_angle: the single best hook to open a conversation (be specific, reference something from their site)
- estimated_merchants_per_quarter: realistic integer estimate of merchants they could refer per quarter

Return your analysis as a valid JSON object with this exact structure:
{{
  "scores": {{
    "icp_fit": <int>,
    "client_base": <int>,
    "tech_alignment": <int>,
    "reachability": <int>,
    "revenue_potential": <int>
  }},
  "overall_score": <int>,
  "icp_classification": "<string>",
  "key_findings": ["<string>", ...],
  "outreach_angle": "<string>",
  "estimated_merchants_per_quarter": <int>
}}

Return ONLY the JSON object. No markdown fences. No explanation.
"""

tool_spec = ToolSpec(
    name="partner_researcher",
    description=(
        "Deep-dive a single prospect for Cashfree partner recruitment. Fetches their "
        "website, sends to Claude Sonnet for analysis, and returns scores across ICP Fit, "
        "Client Base, Tech Alignment, Reachability, and Revenue Potential (0-100 each)."
    ),
    parameters=[
        ToolParam(
            name="prospect",
            type="object",
            description=(
                "Prospect to research. Object with keys: name (string), url (string), "
                "snippet (string), icp_type (string)"
            ),
        ),
        ToolParam(
            name="knowledge_dir",
            type="string",
            description="Optional path to knowledge/ directory containing partner program context files",
            required=False,
            default=None,
        ),
    ],
)


async def _fetch_website_text(url: str) -> str:
    """Fetch a prospect's website and extract visible text, capped at WEBSITE_TEXT_CAP chars."""
    try:
        async with httpx.AsyncClient(
            timeout=15,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (WAT Partner Researcher)"},
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
    except Exception as e:
        return f"[Could not fetch website: {e}]"

    soup = BeautifulSoup(resp.text, "html.parser")

    # Remove script, style, and nav elements
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()

    text = soup.get_text(separator="\n", strip=True)
    # Collapse multiple newlines
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    text = "\n".join(lines)

    return text[:WEBSITE_TEXT_CAP]


def _load_knowledge(knowledge_dir: str | None) -> str:
    """Load any available knowledge files for richer context."""
    if not knowledge_dir:
        return ""

    knowledge_path = Path(knowledge_dir)
    if not knowledge_path.exists():
        return ""

    sections: list[str] = []
    for subdir in ("templates", "playbooks", "context"):
        dir_path = knowledge_path / subdir
        if dir_path.is_dir():
            for f in sorted(dir_path.glob("*.md")):
                try:
                    content = f.read_text(encoding="utf-8")[:2000]
                    sections.append(f"--- {f.name} ---\n{content}")
                except Exception:
                    continue

    if not sections:
        return ""

    return "ADDITIONAL KNOWLEDGE:\n" + "\n\n".join(sections)


async def execute(
    prospect: dict,
    knowledge_dir: str | None = None,
    **kwargs,
) -> ToolResult:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return ToolResult(
            success=False,
            error="ANTHROPIC_API_KEY environment variable is not set.",
        )

    # Validate prospect dict
    name = prospect.get("name", "")
    url = prospect.get("url", "")
    snippet = prospect.get("snippet", "")
    icp_type = prospect.get("icp_type", "unknown")

    if not name or not url:
        return ToolResult(
            success=False,
            error="Prospect must have at least 'name' and 'url' fields.",
        )

    try:
        # Step 1: Fetch website text
        website_text = await _fetch_website_text(url)

        # Step 2: Load knowledge context
        knowledge_section = _load_knowledge(knowledge_dir)

        # Step 3: Build prompt and call Claude Sonnet
        prompt = SCORING_PROMPT.format(
            cashfree_context=CASHFREE_CONTEXT,
            name=name,
            url=url,
            icp_type=icp_type,
            snippet=snippet,
            cap=WEBSITE_TEXT_CAP,
            website_text=website_text,
            knowledge_section=knowledge_section,
        )

        client = anthropic.AsyncAnthropic(api_key=api_key)
        message = await client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )

        # Step 4: Parse response
        response_text = message.content[0].text.strip()

        # Handle potential markdown fences
        if response_text.startswith("```"):
            lines = response_text.split("\n")
            response_text = "\n".join(lines[1:-1]) if lines[-1].startswith("```") else "\n".join(lines[1:])

        import json
        analysis = json.loads(response_text)

        # Validate and ensure all expected keys
        scores = analysis.get("scores", {})
        overall = analysis.get("overall_score")
        if overall is None:
            score_values = list(scores.values())
            overall = round(sum(score_values) / len(score_values)) if score_values else 0

        return ToolResult(
            success=True,
            data={
                "prospect_name": name,
                "prospect_url": url,
                "icp_type": icp_type,
                "scores": scores,
                "overall_score": overall,
                "icp_classification": analysis.get("icp_classification", "unknown"),
                "key_findings": analysis.get("key_findings", []),
                "outreach_angle": analysis.get("outreach_angle", ""),
                "estimated_merchants_per_quarter": analysis.get("estimated_merchants_per_quarter", 0),
            },
            metadata={
                "model": "claude-sonnet-4-20250514",
                "website_text_length": len(website_text),
                "knowledge_loaded": bool(knowledge_section),
            },
        )

    except json.JSONDecodeError as e:
        return ToolResult(
            success=False,
            error=f"Failed to parse Claude response as JSON: {e}",
            metadata={"raw_response": response_text[:500] if "response_text" in dir() else ""},
        )
    except Exception as e:
        return ToolResult(success=False, error=f"Partner researcher failed: {e}")
