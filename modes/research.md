# Deep Research Mode

Thoroughly research a company, prospect, market, or topic using multiple sources.

## When to Activate
User asks to research a company, analyze a competitor, investigate a market, or do a deep dive.

## Strategy
1. **Start broad** — web_search for recent news, funding, product launches
2. **Go to the source** — url_fetcher on their website, about page, blog, pricing page
3. **Check dynamic pages** — browser_scraper for SPAs, career pages, interactive content
4. **Synthesize** — claude_writer to produce a structured analysis

## Output Structure
Always deliver research in this format:
1. **Overview** — What they do, size, funding, key people (2-3 sentences)
2. **Product/Service** — What they offer, pricing if available, tech stack
3. **Market Position** — Competitors, differentiators, recent moves
4. **Signals** — Hiring activity, funding rounds, partnerships, press mentions
5. **Relevance** — Why this matters for the user's specific context

## Quality Standards
- Cite sources (include URLs)
- Distinguish facts from inferences
- Flag information that seems outdated (>6 months old)
- If conflicting information exists, present both sides
