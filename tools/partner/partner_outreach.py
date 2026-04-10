"""
Partner Outreach Tool — Cashfree Outreach Message Generator
============================================================
Generates WhatsApp and email outreach messages tailored to a prospect's
ICP type, scores, and outreach angle. Uses Claude Haiku with strict tone
rules: never corporate, WhatsApp-first, lead with value, be specific.
"""

from __future__ import annotations

import os
from pathlib import Path

import anthropic

from cortex.types import ToolParam, ToolResult, ToolSpec

CASHFREE_SELLING_POINTS = """\
KEY SELLING POINTS TO EMBED (use naturally, not as a bullet dump):
1. Best-in-class commission: 0.25% recurring on UPI — competitive with Razorpay
2. Partner directory listing on cashfree.com/partners — free SEO + leads for the partner
3. OCC + PG + CODFIRM Shopify bundle — UNIQUE to Cashfree, no competitor has this combo
4. Dedicated partner manager with 48-hour SLA — no more support black holes
5. INR 500 bonus for first merchant referral — instant gratification, lowers activation barrier
"""

TONE_RULES = """\
STRICT TONE RULES:
- NEVER sound corporate. No "we are pleased to inform you" or "synergies".
- WhatsApp-first: write like a human texting a peer. Short sentences. Line breaks.
- Lead with VALUE for the partner, not Cashfree features.
- Be SPECIFIC with numbers (commission %, SLA hours, bonus amounts).
- Acknowledge past support gaps — "we know partner support hasn't always been great, we've fixed that with dedicated PMs".
- Use the prospect's actual name, website details, and outreach_angle.
- No emojis in email. Max 2 emojis in WhatsApp (thumbs up, handshake only).
- Email subject lines: max 8 words, curiosity-driven, no clickbait.
- Follow-up: lighter, shorter, reference the first message.
"""

GENERATION_PROMPT = """\
You are writing outreach messages for Cashfree Payments' partner recruitment team.

{selling_points}

{tone_rules}

PROSPECT DETAILS:
- Name: {name}
- Website: {url}
- ICP Type: {icp_type}
- Overall Score: {overall_score}/100
- Outreach Angle: {outreach_angle}
- Scores Breakdown: {scores}

SENDER: {sender_name}

{templates_section}

{outreach_instructions}

Return a valid JSON object with this exact structure:
{{
  "whatsapp_message": "<string — complete WhatsApp message ready to send>",
  "email_subject": "<string — max 8 words>",
  "email_body": "<string — complete email body, plain text>",
  "follow_up_message": "<string — WhatsApp follow-up for 3 days later>"
}}

Return ONLY the JSON object. No markdown fences. No explanation.
"""

tool_spec = ToolSpec(
    name="partner_outreach",
    description=(
        "Generate Cashfree-specific outreach messages (WhatsApp + email) for a partner "
        "prospect. Uses Claude Haiku with strict tone rules: never corporate, WhatsApp-first, "
        "lead with value, specific numbers, acknowledge past support gaps."
    ),
    parameters=[
        ToolParam(
            name="prospect",
            type="object",
            description=(
                "Prospect with keys: name (string), url (string), icp_type (string), "
                "scores (dict with icp_fit, client_base, etc.), outreach_angle (string)"
            ),
        ),
        ToolParam(
            name="outreach_type",
            type="string",
            description="Which messages to generate",
            required=False,
            enum=["whatsapp", "email", "both"],
            default="both",
        ),
        ToolParam(
            name="sender_name",
            type="string",
            description="Name of the person sending the outreach",
            required=False,
            default="Cashfree Partner Team",
        ),
    ],
)


def _load_templates_and_playbooks() -> str:
    """Load outreach templates and playbooks from knowledge/ if available."""
    sections: list[str] = []

    # Look for knowledge directory relative to the tools/partner/ location
    knowledge_candidates = [
        Path(__file__).parent.parent.parent / "knowledge",
        Path(__file__).parent.parent.parent / "data" / "knowledge",
        Path.cwd() / "knowledge",
    ]

    knowledge_dir: Path | None = None
    for candidate in knowledge_candidates:
        if candidate.is_dir():
            knowledge_dir = candidate
            break

    if not knowledge_dir:
        return ""

    for subdir_name in ("templates", "playbooks"):
        subdir = knowledge_dir / subdir_name
        if not subdir.is_dir():
            continue
        for f in sorted(subdir.glob("*.md")):
            try:
                content = f.read_text(encoding="utf-8")[:2000]
                sections.append(f"--- {subdir_name}/{f.name} ---\n{content}")
            except Exception:
                continue

    if not sections:
        return ""

    return "REFERENCE TEMPLATES AND PLAYBOOKS:\n" + "\n\n".join(sections)


async def execute(
    prospect: dict,
    outreach_type: str = "both",
    sender_name: str = "Cashfree Partner Team",
    **kwargs,
) -> ToolResult:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return ToolResult(
            success=False,
            error="ANTHROPIC_API_KEY environment variable is not set.",
        )

    # Extract prospect fields
    name = prospect.get("name", "Unknown")
    url = prospect.get("url", "")
    icp_type = prospect.get("icp_type", "unknown")
    scores = prospect.get("scores", {})
    outreach_angle = prospect.get("outreach_angle", "")
    overall_score = prospect.get("overall_score", 0)

    if not name or name == "Unknown":
        return ToolResult(
            success=False,
            error="Prospect must have a 'name' field.",
        )

    # Build type-specific instructions
    if outreach_type == "whatsapp":
        outreach_instructions = (
            "Generate ONLY the whatsapp_message and follow_up_message. "
            "Set email_subject and email_body to empty strings."
        )
    elif outreach_type == "email":
        outreach_instructions = (
            "Generate ONLY the email_subject and email_body. "
            "Set whatsapp_message and follow_up_message to empty strings."
        )
    else:
        outreach_instructions = "Generate ALL four fields: whatsapp_message, email_subject, email_body, follow_up_message."

    templates_section = _load_templates_and_playbooks()

    prompt = GENERATION_PROMPT.format(
        selling_points=CASHFREE_SELLING_POINTS,
        tone_rules=TONE_RULES,
        name=name,
        url=url,
        icp_type=icp_type,
        overall_score=overall_score,
        outreach_angle=outreach_angle,
        scores=str(scores),
        sender_name=sender_name,
        templates_section=templates_section,
        outreach_instructions=outreach_instructions,
    )

    try:
        client = anthropic.AsyncAnthropic(api_key=api_key)
        message = await client.messages.create(
            model="claude-haiku-4-20250414",
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )

        response_text = message.content[0].text.strip()

        # Handle potential markdown fences
        if response_text.startswith("```"):
            lines = response_text.split("\n")
            response_text = "\n".join(lines[1:-1]) if lines[-1].startswith("```") else "\n".join(lines[1:])

        import json
        result = json.loads(response_text)

        return ToolResult(
            success=True,
            data={
                "prospect_name": name,
                "outreach_type": outreach_type,
                "whatsapp_message": result.get("whatsapp_message", ""),
                "email_subject": result.get("email_subject", ""),
                "email_body": result.get("email_body", ""),
                "follow_up_message": result.get("follow_up_message", ""),
            },
            metadata={
                "model": "claude-haiku-4-20250414",
                "icp_type": icp_type,
                "overall_score": overall_score,
                "templates_loaded": bool(templates_section),
            },
        )

    except json.JSONDecodeError as e:
        return ToolResult(
            success=False,
            error=f"Failed to parse Haiku response as JSON: {e}",
            metadata={"raw_response": response_text[:500] if "response_text" in dir() else ""},
        )
    except Exception as e:
        return ToolResult(success=False, error=f"Partner outreach generation failed: {e}")
