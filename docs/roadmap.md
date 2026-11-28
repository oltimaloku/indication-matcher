# Roadmap: Sell Indication Matcher

Goal: finished on 27 November 2026, submitted by the 28th. This file replaces `docs/build-spec-draft.md` wherever the two differ. Workers read `docs/run-rules.md` first.

## What the product is

An internal tool for a rep on Clarity's trading desk. A sell indication arrives. The tool reads it, checks about 30 institutional buyers against it, and gives the rep:

1. **Suggested buyers**, ranked, each with the reasons and the quoted CRM notes behind them.
2. **Buyers that need a human look**: large buyers whose notes the tool could not read confidently, with the exact doubt.
3. **Questions for the rep**, when a missing fact would change who is suggested.
4. **A proposed split** across buyers when the seller allows partial fills.
5. **A draft introduction** for each suggested buyer: factual, non-advisory, checked before the rep sees it.

The rep approves, flags or dismisses. The tool never sends anything, never creates a match and never advises a customer. Every decision is written to an audit log.

## Decisions (from the grill, 27 November)

| Decision | Answer |
|---|---|
| Deadline | Finish today |
| What "approve" does | Writes the draft, the scores and the rep's name to the audit log. "Log to Salesforce" is a labelled mock |
| Issuers | OpenAI, Stripe, Anthropic, Databricks, Anduril, Scale AI for the reported scenarios; Lambda and Kraken for tuning. Real names; prices and buyer firms are synthetic and labelled |
| Banned buyers | A per-indication **exclusion list** (see `GLOSSARY.md`), not "Restricted List" |
| Input | A pasted seller message (the demo default) or a structured form |
| Unsure about a buyer | Large buyers go to "needs a human look" with the doubt stated; the agent asks the rep when an answer would change the outcome |
| Eval | Eight scenarios: tune on two, report on six, and say so |
| Tests | One small test file, for the rules only. Everything else is proven by the eval and a live drive |
| System One | Clairic reads the sell indication; Clef-flash judges each buyer; Clef checks each draft. All on Cloudflare Workers AI |
| System Two | Claude through the Claude Agent SDK, authenticated with `CLAUDE_CODE_OAUTH_TOKEN` |
| Hosting | A container host that can run the Agent SDK (Railway is the owner's suggestion), behind a passcode checked on the server. Not a static host |
| Guaranteed deliverable | A keyless replay mode in the repository, plus a screen recording |
| How the agent asks | Decided in the screens slice (E), from variants the owner picks between |

## How a run works

1. **Read.** Clairic extracts the sell indication's fields from the message, each with its source span and confidence. Code computes the total value.
2. **Judge.** For every buyer, one Clef-flash call answers six typed questions about fit: issuer interest, structure, share type, price, ticket size, readiness. Calls run in parallel.
3. **Rule.** Code, not a model, applies the hard rules and the score:
   - Hard rules: minimum US$25,000, eligibility (accredited investor, qualified purchaser where required), the exclusion list, and a suitability flag for Canadian buyers who are not permitted clients.
   - A score out of 100 from the Clef answers, with a small, logged ClarityPlus tie-breaker.
   - "Needs a human look": a large buyer with some issuer interest and a low-confidence answer on a critical question.
   - The partial-fill split, in rank order.
4. **Ask.** If a missing fact would move a buyer in or out, the agent asks the rep and re-runs the rules with the answer.
5. **Draft.** Claude writes a three-line brief and a draft introduction for each suggested buyer, quoting the CRM notes. Clef checks each draft for advice, projections and seller identity.
6. **Record.** Inputs, model answers, rule outcomes, questions, answers and rep actions go to the audit log.

**What "agent" means here.** Claude runs the session and chooses when to call each tool: read the indication, evaluate buyers, ask the rep, draft, check a draft. The rules live inside the "evaluate buyers" tool as ordinary code. Claude sees the outcome and explains it, but has no tool that can change a score, skip a hard rule or approve anything. This is the same shape as Neuron's director.

## Corrections to the draft spec

- **Clairic enums** use `"enum": [...]`, not `"options"`.
- **Clef `choice` and `score`** need `"criteria"`; a `noul` answer is a single probability with no separate confidence.
- **Number fields** may carry no span; find offsets in code where needed.
- **Call them "model probabilities"**, not "calibrated", until the eval measures them.
- **No streaming over the wire.** The interface polls for run events.
- **Clef has not been called yet** from the owner's account. Slice D's first act is one smoke call.
- Full detail: `research/cloudflare-setup.md`.

## Slices

One fresh Opus session per slice. A slice owns its paths and nothing else.

| Code | Slice | Owns | Needs | Done means |
|---|---|---|---|---|
| A | Design system | `frontend/` scaffold, tokens, primitives, `/design` | none | Running; see its brief |
| B | Cloudflare research | `research/cloudflare-setup.md` | none | Done |
| C | Data and rules | `backend/pyproject.toml`, `backend/app/models.py`, `backend/app/rules/`, `backend/data/`, `backend/tests/test_rules.py` | none | 30 messy buyer records and 8 scenarios with expected outcomes exist; the rules pass their test file; a script prints the routing for one scenario from canned model answers |
| D | System One client | `backend/app/system_one/`, `backend/scripts/smoke_system_one.py` | C's `models.py`; owner's `.env` | A live Clef smoke call succeeds; Clairic reads one scenario message into typed fields with spans; the 30-buyer fan-out returns typed answers; a disk cache and a spend cap (US$3) are in place |
| E | Screens on mock data | `frontend/src/app/`, `frontend/src/components/` (not `ui/`), `frontend/src/mocks/` | A | Desk Matcher and Eval Benchmark screens render from mock data shaped like the API below; three variants of the "working and questions" panel are switchable for the owner to choose |
| F | Agent and API | `backend/app/agent/`, `backend/app/api/`, `backend/app/main.py`, `backend/app/db.py` | C, D | A run started over HTTP goes read, judge, rule, ask, draft, record; a question can be answered and the rules re-run; approvals persist; a completed run can be saved as a replay file |
| G | Wire the interface | `frontend/src/lib/`, edits in `frontend/src/app/` and `components/` | E, F | Every screen runs live against the backend and in replay mode with no keys |
| H | Eval | `backend/app/evals/`, `backend/data/eval_results.json` | C, D, F | Six reported scenarios scored: precision at 3, recall at 5, share of planted hard cases caught, draft check pass rate, latency and cost per indication. The Pure-Claude baseline runs if time allows |
| I | Hosting | `Dockerfile`, host config, passcode middleware in `backend/app/api/` | G | A link that asks for a passcode, runs a live indication, and falls back to replay; a daily run cap in code |
| J | Submission | `docs/WRITEUP.md`, `docs/REFLECTION.md`, `README.md` | H | Write-up at most 400 words with real numbers; one-paragraph reflection; recording; session export |

**Order:** C now. D as soon as `.env` is filled. E when A finishes. Then F, then G and H together, then I and J.

**Cut line if time runs short**, first cut first: the Pure-Claude baseline; the hosted link (replay and recording still ship); the third panel variant.

## API shape (so E and F agree)

- `POST /api/runs` with `{scenario_id}` or `{message}` or a structured indication. Returns `{run_id}`.
- `GET /api/runs/{run_id}` returns the whole run so far:
  - `status`: `reading`, `judging`, `ruling`, `asking`, `drafting`, `done` or `failed`
  - `indication`: each field as `{value, confidence, span: [start, end] | null}`, plus `total_value_usd`
  - `buyers[]`: `{account_id, account_name, segment, eligibility, is_clarity_plus, answers: {question: {value, probabilities, confidence}}, score, score_parts, min_confidence, status, reasons[], allocation_usd, allocation_shares, flags[]}` where `status` is `suggested`, `needs_look`, `excluded` or `not_a_fit`
  - `questions[]`: `{id, account_id | null, text, quote, changes, options[], answer | null}`
  - `drafts{account_id}`: `{brief[], subject, body, checks: {name: {pass, probability}}}`
  - `events[]`: `{at, step, text}` for the working panel
  - `usage`: calls, input tokens, cost and seconds for each system
- `POST /api/runs/{run_id}/answers` with `{question_id, answer}`.
- `POST /api/runs/{run_id}/buyers/{account_id}/action` with `{action: approve | flag | dismiss, rep}`.
- `GET /api/scenarios`, `GET /api/eval/latest`, `GET /api/replays/{scenario_id}`.

## What the owner does

1. Fill `.env` from `.env.example`: the Cloudflare account ID and Workers AI token already used by the Neuron Clairic lab, and a `claude setup-token` value. Never paste a key into a chat.
2. Choose the panel variant when slice E shows them.
3. Say yes or no to a private GitHub repository and to the hosting account, when slice I is reached.
4. Record the walkthrough.
