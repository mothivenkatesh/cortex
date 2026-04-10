"""
Outreach Generator Tool
=======================
Generates personalized cold outreach emails for each lead using Claude Haiku.
Produces a subject line, email body, and 3-day follow-up message.
"""

from __future__ import annotations

import os

import anthropic

from cortex.types import ToolParam, ToolResult, ToolSpec

tool_spec = ToolSpec(
    name="outreach_generator",
    description=(
        "Generate personalized outreach emails for a list of leads using Claude Haiku. "
        "Produces subject_line (<50 chars), email_body (<150 words), and "
        "follow_up_message (3-day follow-up) for each lead."
    ),
    parameters=[
        ToolParam(
            name="leads",
            type="array",
            description="List of lead objects with at least 'name'; optionally 'website', 'rating', 'meta_description'.",
        ),
        ToolParam(
            name="offer_description",
            type="string",
            description="What you are offering or pitching to these leads.",
        ),
        ToolParam(
            name="sender_name",
            type="string",
            description="Name of the person sending the outreach.",
        ),
        ToolParam(
            name="tone",
            type="string",
            description="Writing tone for the emails.",
            required=False,
            default="friendly",
            enum=["professional", "friendly", "premium"],
        ),
    ],
)

_SYSTEM_PROMPT = (
    "You are an expert cold-email copywriter. You write concise, personalized "
    "outreach emails that feel human — never spammy. You focus on the prospect's "
    "context and lead with value."
)

_USER_TEMPLATE = """\
Write a cold outreach email and a 3-day follow-up message for this lead.

**Lead info:**
- Business name: {name}
- Website: {website}
- Google rating: {rating}
- About (from their site): {meta_description}

**What we're offering:**
{offer_description}

**Sender name:** {sender_name}
**Tone:** {tone}

Respond in EXACTLY this format (no extra text):

SUBJECT: <subject line, under 50 characters>

BODY:
<email body, under 150 words, personalized to the lead>

FOLLOWUP:
<3-day follow-up message, under 80 words>
"""


def _parse_outreach(raw: str) -> dict:
    """Parse the structured response from Claude into fields."""
    subject = ""
    body = ""
    followup = ""

    current = None
    for line in raw.strip().splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("SUBJECT:"):
            subject = stripped[len("SUBJECT:"):].strip()
            current = None
        elif stripped.upper().startswith("BODY:"):
            current = "body"
        elif stripped.upper().startswith("FOLLOWUP:"):
            current = "followup"
        elif current == "body":
            body += line + "\n"
        elif current == "followup":
            followup += line + "\n"

    return {
        "subject_line": subject,
        "email_body": body.strip(),
        "follow_up_message": followup.strip(),
    }


async def _generate_for_lead(
    client: anthropic.AsyncAnthropic,
    lead: dict,
    offer_description: str,
    sender_name: str,
    tone: str,
) -> dict:
    """Generate outreach for a single lead and merge into the lead dict."""
    enriched = {**lead}

    prompt = _USER_TEMPLATE.format(
        name=lead.get("name", "Unknown Business"),
        website=lead.get("website", "N/A"),
        rating=lead.get("rating", "N/A"),
        meta_description=lead.get("meta_description", "N/A"),
        offer_description=offer_description,
        sender_name=sender_name,
        tone=tone,
    )

    try:
        response = await client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=600,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )

        raw_text = response.content[0].text
        outreach = _parse_outreach(raw_text)

        enriched["subject_line"] = outreach["subject_line"]
        enriched["email_body"] = outreach["email_body"]
        enriched["follow_up_message"] = outreach["follow_up_message"]
        enriched["outreach_status"] = "generated"

    except Exception as e:
        enriched["subject_line"] = None
        enriched["email_body"] = None
        enriched["follow_up_message"] = None
        enriched["outreach_status"] = f"failed: {e}"

    return enriched


async def execute(
    leads: list[dict],
    offer_description: str,
    sender_name: str,
    tone: str = "friendly",
    **kwargs,
) -> ToolResult:
    api_key = os.environ.get("CORTEX_ANTHROPIC_API_KEY")
    if not api_key:
        return ToolResult(
            success=False,
            error="CORTEX_ANTHROPIC_API_KEY environment variable is not set.",
        )

    if not leads:
        return ToolResult(success=True, data=[], metadata={"total": 0})

    try:
        client = anthropic.AsyncAnthropic(api_key=api_key)
        enriched_leads: list[dict] = []

        # Process sequentially to avoid rate-limit bursts
        for lead in leads:
            result = await _generate_for_lead(
                client, lead, offer_description, sender_name, tone
            )
            enriched_leads.append(result)

        generated = sum(1 for l in enriched_leads if l.get("outreach_status") == "generated")

        return ToolResult(
            success=True,
            data=enriched_leads,
            metadata={
                "total": len(enriched_leads),
                "generated": generated,
                "failed": len(enriched_leads) - generated,
                "tone": tone,
            },
        )

    except Exception as e:
        return ToolResult(success=False, error=f"Outreach generation failed: {e}")
