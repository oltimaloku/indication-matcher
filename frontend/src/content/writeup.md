<!-- Copied from docs/WRITEUP.md by scripts/sync-data.mjs before dev and build. Edit docs/WRITEUP.md, not this copy. -->
# Indication Matcher: write-up

## The problem, and why

I chose Sales and Trading. Clarity's public disclosures say the platform does not match orders automatically: every order is a non-binding indication of interest, and someone must respond to it. When a sell indication arrives, a rep must work out who to call and what to say. As I understand it, the answer sits in CRM notes: a fund that buys only through SPVs, a paused investment committee, a price limit mentioned on a call. That reading is slow for a person and suits an agent, provided the agent keeps to Clarity's own line: no investment recommendations.

## What I built

A chat-first tool for a rep. The rep names the seller. The agent finds the client, reads the sell indication, checks 30 buyers, and returns suggested buyers with quoted reasons, buyers that need a human look, a proposed split when partial fills are allowed, and a draft introduction for each. It asks the rep when a missing fact would change the outcome. It sends nothing.

## How it works

Models judge; code decides.

- **Read:** Cloudflare's Clairic extracts the sell indication's fields with source spans.
- **Filter, then read:** Clef-flash answers six typed questions per buyer. Claude reads the notes of those that pass; code checks every quote.
- **Decide:** code applies the hard rules (US$25,000 minimum, eligibility, exclusion list), a score, and the split.
- **Ask and draft:** Claude, through the Agent SDK, runs the session with tools. It has no tool that can change a score or approve anything. Clef checks each draft for advice, projections and the seller's name.
- **Record:** every answer, rule outcome and rep action goes to an audit log.

## What the eval showed

Six scenarios, each with a planted hard case. A single plain Claude call caught 6 of 6. My earlier design caught 3 before any rep answer, so I made the small model a filter and added Claude's read. Round 4: 4 of 6, 177 of 180 statuses right (175 before), all 16 drafts passed, US$0.16 per indication. That gain is within noise. The design does not out-judge Claude; it adds asking, checked drafts and a quoted audit trail.

The data is mine, and later rounds were not clean tests.

## Assumptions

All data is synthetic, including prices. Buyer records are Salesforce-shaped, so a real export could replace them.
