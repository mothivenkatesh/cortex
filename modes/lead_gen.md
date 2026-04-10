# Lead Generation Mode

Generate qualified business leads with contact info and personalized outreach.

## When to Activate
User asks to find leads, scrape businesses, build a prospect list, or generate outreach.

## Strategy
1. **Understand the target** — What business type? What location? How many? What's the offer?
2. **Choose the right source** — Google Places for local businesses, web_search for niche targets, browser_scraper for career portals
3. **Scrape first, enrich second** — Get the base list, then visit websites for emails/socials
4. **Personalize outreach** — Use specific details from each lead (rating, specialties, location)
5. **Export cleanly** — Google Sheets with all fields, formatted headers

## Quality Checks
- Deduplicate by name + address before enrichment
- Filter out permanently closed businesses
- Skip leads without any contact method (no phone, no email, no website)
- Outreach should reference something specific about the business (not generic)

## Handling Scale
- For 1-20 leads: run sequentially
- For 20-100 leads: use batch_executor for enrichment and outreach generation
- For 100+ leads: batch in chunks of 50, export incrementally

## If Something Fails
- Google Places returns 0: try web_search with different query terms
- Enrichment fails for a lead: mark as "no_website" and continue
- Sheets export fails: save as local CSV fallback
