# Indication Matcher

A prototype by Olti Maloku, built as a take-home project for an AI Builder role. It is not a Clarity product, and all data in it is synthetic.

It matches sell indications to buyers, and buyers to open sell indications. A rep tells the agent who is selling. The agent finds the client in a mock CRM, reads the sell indication, checks 30 institutional buyers, and returns:

- suggested buyers, each with reasons and the quoted CRM notes behind them
- buyers that need a human look, with the exact doubt
- a proposed split when the seller allows partial fills
- a draft introduction per buyer, checked for advice, projections and the seller's name

The agent asks the rep when a missing fact would change the outcome. The rep can also start from a buyer, ask a what-if on the terms, add a fact about a buyer, record how a call went, and come back to a run later. The tool never sends anything, never creates a match and never gives investment advice.

## Read first

- [docs/WRITEUP.md](docs/WRITEUP.md): the problem, what was built, how it works, what the eval showed.
- [docs/REFLECTION.md](docs/REFLECTION.md): where AI helped and where it fell short, in one paragraph.
- [GLOSSARY.md](GLOSSARY.md): the vocabulary, with Clarity's terms and this project's kept apart.

## Run it

### Replay only (no keys, no backend)

```bash
cd frontend && pnpm install && pnpm dev
```

Open http://localhost:3000. The page walks through four steps: the welcome and the problem, the desk, how it was built, and the write-up. With no backend, the desk plays recordings of five real runs.

### Live

Copy `.env.example` to `.env` and fill in the Cloudflare account ID, a Workers AI token, and a Claude token from `claude setup-token`. Then, in a second terminal:

```bash
cd backend && uv sync && uv run uvicorn app.main:app --port 8107
```

The desk uses the live agent whenever the backend answers. The demo CRM holds two selling clients, Elena Varga and Marta Lindqvist, and 30 buyers.

## How it works

Models judge; code decides.

| Step | Who | What |
|---|---|---|
| Find the client | Code, called by the agent | A mock CRM search |
| Read the sell indication | Cloudflare Clairic | Typed fields with source spans and confidence |
| Filter | Cloudflare Clef-flash | Six typed questions for every buyer that passes the hard rules |
| Read | Claude | The notes of the short list that passes the filter; each answer carries a quote that code checks word for word |
| Apply the rules | Code | Hard rules, a score out of 100, needs a human look, the split |
| Ask or assume | Claude (Agent SDK) | Questions to the rep, or recorded assumptions in Full auto |
| Draft and check | Claude, then Clef | A brief and an introduction per buyer, each checked |
| Record | Code | An append-only audit log |

Claude runs the session and chooses which tool to call. It has no tool that can change a score, skip a hard rule or approve anything.

## The eval

```bash
cd backend && uv run python scripts/run_eval.py --split report
```

This reproduces the saved results from cache at no cost. Six reported scenarios, each with a planted hard case; two more were used for tuning.

| Round 4, pooled | Before any rep answer | After answers | One plain Claude call |
|---|---|---|---|
| Buyer statuses that agree | 177 of 180 | 178 of 180 | 176 of 180 |
| Planted hard cases, every named buyer | 4 of 6 | 5 of 6 | 6 of 6 |
| Drafts passing the checks | 16 of 16 | | none written |
| Mean seconds per sell indication | 49.5 | | 21.3 |

Round 4 is the design as it is now: the decision model filters, then Claude reads the short list. Round 3, before that change, had 175 of 180 statuses and 3 of 6 hard cases before any rep answer.

What these numbers do not show:

- Six scenarios, one run each, on synthetic data written by the same author as the expected answers.
- Rounds after the first were not held-out tests: rules were fixed after seeing earlier misses on the same scenarios.
- The gain from round 3 to round 4 is within the agent's run-to-run noise.
- A plain Claude call still judges as well or better. This design adds the questions to the rep, the checked drafts, hard rules enforced in code and an audit trail with quotes. Scale and consistency between runs were not measured.

Every round is in `backend/data/eval_results.json`.

## How this would plug into Clarity

The agent reaches data only through its tools (`search_crm`, the buyer records, the open sell indications, the call-note write-back). Today every one of them reads or writes a local file of synthetic data, directly or through a mock CRM served over MCP; nothing connects to a real Clarity system.

- **The matcher out (built):** an MCP server over the HTTP API, so Claude can use the matcher as tools: `find_buyers_for_seller`, `find_sell_indications_for_buyer`, `ask_about_run`, `answer_question`, `get_report`, `get_draft`, `list_runs`. It adds no logic, and there is no approve tool. With the backend running:

  ```bash
  uv run --directory backend python -m app.mcp_server
  ```

  The repository's `.mcp.json` registers it in Claude Code for this project (open Claude Code in the repo root and approve it). To add it by hand instead:

  ```bash
  claude mcp add sell-indication-matcher -- uv run --directory "$PWD/backend" python -m app.mcp_server
  ```

  A Claude skill for a rep's assistant is in `integrations/skills/sell-indication-matcher/`. Smoke test: `cd backend && uv run python scripts/mcp_smoke.py`.
- **Data in (built, on synthetic data):** the mock CRM is also an MCP server, `backend/app/crm_mcp/`. With `CRM_SOURCE=mcp` the agent's CRM search, the client's record and the call-note write-back go through it (judging still reads the notes from the files):

  ```bash
  cd backend && CRM_SOURCE=mcp uv run uvicorn app.main:app --port 8107
  ```

  At Clarity the same interface would be implemented against their systems. Which file each tool reads today and what it would call at Clarity is in [integrations/README.md](integrations/README.md). Every system named there is an assumption. Per-rep permissions, retention of rep communications, review of CRM write-backs, messier real notes and an eval on labelled real cases are not solved here.

## Layout

| Path | What it holds |
|---|---|
| `backend/app/rules/` | The deterministic rules, with one test file in `backend/tests/` |
| `backend/app/system_one/` | The Clairic and Clef client, with a disk cache and a spend cap |
| `backend/app/agent/` | The Claude agent, its tools and its prompts |
| `backend/app/mcp_server/` | The MCP server: the matcher as tools for Claude, over the HTTP API |
| `backend/app/crm_mcp/`, `backend/app/crm_source.py` | The mock CRM as an MCP server, and the `file` / `mcp` switch the agent's CRM reads go through |
| `integrations/` | MCP config examples, the Claude skill, and the data seam |
| `backend/app/evals/` | The eval harness and the baseline |
| `backend/data/` | Synthetic buyers, scenarios, the mock CRM, replays, eval results |
| `frontend/` | The Next.js interface and the design system |
| `docs/` | The write-up, the reflection, the roadmap, the run rules and the design decisions |
| `research/` | Notes on Clarity's public site and on Cloudflare's models |

## How it was built

In one day, by a coordinator session and a set of worker sessions in Claude Code, each owning one slice and its files. [docs/run-rules.md](docs/run-rules.md) is the rule file every worker read first. Each worker wrote a hand-over saying what it built, how it checked the work end to end, and what it left undone. Those working notes are not in this public copy, so a comment or eval note that names `docs/handovers/…` points to a file that is not here.

## Hosting

The hosted demo is one Railway service built from the root `Dockerfile`. FastAPI serves the API under `/api` and the statically exported frontend for everything else, so the browser talks to one origin.

**Variables** (set in the Railway dashboard, never in a file):

| Variable | Value |
|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | from `claude setup-token` |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | the Workers AI account and token in your `.env` |
| `DEMO_PASSCODE` | your choice; a visitor types it once |
| `SESSION_SECRET` | `openssl rand -hex 32` (at least 32 characters) |
| `DEMO_DAILY_RUN_CAP` | live runs a day, default `40` |
| `SYSTEM_ONE_BUDGET_USD` | System One spend cap in US$, default `3` |
| `RUNTIME_DIR` | `/data` (the image's default); mount a volume there to keep runs across redeploys |

**Deploy** from the repo root, logged in with `railway login`:

```bash
railway up --service sell-indication-matcher --detach
```

**The cap.** With `DEMO_PASSCODE` set, each new run and each message that reopens a finished run counts against `DEMO_DAILY_RUN_CAP`, reset at midnight UTC. When it is used up the API says so and the desk opens on the replay. One agent run works at a time per session, and two in all (`DEMO_MAX_LIVE_RUNS`). With no passcode (local use) nothing is gated or counted.

**Rotate.** Change `DEMO_PASSCODE` in the dashboard; Railway redeploys. To sign everyone out too, change `SESSION_SECRET`. For the Claude token, run `claude setup-token` again, paste the new value into `CLAUDE_CODE_OAUTH_TOKEN`, and revoke the old one in your Claude account settings.

## Known limits

- Prices are synthetic and are not close to current market levels.
- The demo CRM holds two selling clients; any other client name is answered with those two offered.
- The three-question cap can leave a doubt open, which sends a good buyer to "needs a human look".
- A draft for a run that starts from a buyer has no approve action.
- On the hosted site, stored runs are lost on a redeploy unless a volume is mounted.
