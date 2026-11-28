# Integrations: how the matcher would plug into Clarity

Both directions run today, locally. **The matcher out:** an MCP server, so Claude (Code, Desktop, or an internal agent) can use the matcher as tools. **Data in:** a mock CRM served as an MCP server, on synthetic data. With `CRM_SOURCE=mcp`, the agent's CRM search, the client's record and the call-note write-back go through it. At Clarity the same interface would be implemented against their systems. Nothing in this repository connects to a real Clarity system.

Everything in the right-hand column below is an assumption about systems the author has not seen.

## The matcher out: the MCP server

`backend/app/mcp_server/` is a thin client of the HTTP API (`docs/conversation-contract.md`). It adds no logic. The agent, the judging and the rules stay behind the API.

| Tool | What it does |
|---|---|
| `find_buyers_for_seller(request, mode)` | Starts a run from the rep's words about a client who wants to sell, waits, returns the sell indication as read, suggested buyers (score, reasons, piece), buyers needing a look (the doubt), the split, questions or assumptions, the run id. |
| `find_sell_indications_for_buyer(request, mode)` | The same, starting from a buyer firm, across the open sell indications. |
| `ask_about_run(run_id, message)` | The rep's message (a what-if, "why isn't X on the list", a buyer fact, a call outcome). Returns the agent's reply and what changed. |
| `answer_question(run_id, question_id, answer)` | The rep's answer to an open question. |
| `get_report(run_id)`, `get_draft(run_id, account_id)`, `list_runs()` | Read the run, one draft with its checks, and the stored runs. |

There is no approve tool. Approving a draft stays a human act in the interface. Every result ends with one line saying the tool is an internal rep tool on synthetic data, that it is not investment advice, and that nothing is sent.

Run it:

```bash
cd backend && uv run uvicorn app.main:app --port 8107
```

```bash
uv run --directory backend python -m app.mcp_server
```

- **Claude Code:** the repository's `.mcp.json` registers the server for this project (a copy is `claude-code.mcp.json`). Open Claude Code in the repository root and approve the server when asked.
- **Claude Desktop:** merge `claude-desktop.json` into `claude_desktop_config.json` and set the absolute path. Desktop may not find `uv` on its `PATH`; if so, put the full path from `which uv` in `command`.
- **The skill:** `skills/sell-indication-matcher/SKILL.md` tells Claude when to use the tools, what to ask first, to show every doubt, and never to advise. Copy the folder to `~/.claude/skills/` or a project's `.claude/skills/`.
- Settings: `MATCHER_API_URL` (default `http://localhost:8107`), `MATCHER_PASSCODE` (sent as an `X-Matcher-Passcode` header, a placeholder: the local backend checks no passcode, and the hosting contract in `docs/handovers/n-presentation.md` uses `POST /api/auth` and a session cookie instead), `MATCHER_REP` (the rep name logged on messages and answers), `MATCHER_WAIT_SECONDS` (how long one call waits for a run, default 540).
- A run takes about 30 seconds to three minutes. If the MCP client gives up on a call before the run stops, the run carries on in the backend: call `list_runs`, then `get_report` on the newest run. Claude Code's own tool timeout (the `MCP_TOOL_TIMEOUT` setting) and Claude Desktop's were not checked against a long run.
- Check it: `cd backend && uv run python scripts/mcp_smoke.py` (one live run).

## Data in: the mock CRM over MCP

The agent reaches data only through its tools (`backend/app/agent/tools.py`, `crm.py`, `buyer_direction.py`, `crm_overlay.py`). `backend/app/crm_source.py` puts one interface in front of the CRM, with two implementations chosen by `CRM_SOURCE`:

- `file` (the default): the local synthetic files, as before.
- `mcp`: an MCP client that calls the mock CRM server, `backend/app/crm_mcp/` (`cd backend && uv run python -m app.crm_mcp`, stdio). The server answers from the same files and labels every result synthetic. Its tools: `search_crm`, `get_client` (record and last email), `get_buyer` (record, notes, rep notes), `list_open_sell_indications`, `append_rep_note` (to the overlay, never `buyers.json`).

Routed through the interface today: the CRM search (client or buyer), the client's record and last email, and the call-note write-back. **Not routed:** judging reads the buyers' notes from `crm_overlay.merged_buyers()`, and the buyer direction reads the open sell indications from their file. Both stay on the file side tonight, so the eval's inputs never depend on the source; the server already has the tools for them. The agent's tools, their names and their powers are unchanged: `search_crm` still sets the run's seller message, scenario and facts in code. The eval's scenario runs never call the CRM, so they are unaffected.

Run with it: `CRM_SOURCE=mcp uv run uvicorn app.main:app --port 8107` from `backend/`. Each CRM call opens a short stdio connection (about half a second).

At Clarity, a third implementation of the same interface would call their systems. The table below says which, and every system in it is an assumption:

| Agent tool or store | Reads or writes today (local, synthetic; through the mock CRM server with `CRM_SOURCE=mcp` where marked) | Would call at Clarity (**assumption**: systems not seen) |
|---|---|---|
| `search_crm`: find the client who wants to sell | Reads `backend/data/crm.json` (clients, past sales, contacts). **Through MCP** | *Assumed:* Salesforce accounts and contacts, searched by name |
| The client's last email (the seller's message) | Reads the scenario's message in `backend/data/scenarios.json`, through `crm.json`. **Through MCP** | *Assumed:* the latest Front conversation with that client |
| `search_crm` (buyer direction), `read_buyer`, `evaluate_buyers`: the buyer records | Reads `backend/data/buyers.json` (eligibility, ticket range, watchlist, CRM notes) | *Assumed:* Salesforce buyer accounts and activity notes; watchlists and buy indications from Clarity's own platform |
| `record_call_outcome`: the write-back | Appends to `backend/data/runtime/crm_overlay.json` (git-ignored), never to `buyers.json`. **Through MCP** | *Assumed:* a Salesforce activity note or task on the buyer's account, after review |
| `record_rep_fact`: a fact the rep stated | Kept in the run (`backend/data/runtime/runs.sqlite3`) and the audit log | *Assumed:* the same CRM activity, marked as the rep's statement |
| `evaluate_indications`: the open sell indications | Reads `backend/data/open_indications.json` (the eight scenario indications) | *Assumed:* live sell indications from Clarity's platform |
| Drafts, approvals and the audit trail | `backend/data/runtime/runs.sqlite3` and `backend/data/audit/audit.sqlite3`; nothing is sent | *Assumed:* a record of each draft and approval where Clarity keeps rep communications; sending stays in Front or email, by the rep |

## What moving to real data would need, and what this prototype does not solve

- **Per-rep permissions.** Who may see which buyer, and which seller's identity. Today every tool sees every record.
- **Retention of rep communications.** Where drafts, approvals and the rep's messages are recorded and kept, under the rules that apply to a broker-dealer (Clarity Capital Limited is SEC-registered and a FINRA member, per `research/clarity-site-research-brief.md`). Today they sit in local SQLite files.
- **Review of write-backs.** A call note written into the CRM should be reviewed before it lands. Today it is appended to a local overlay at once.
- **Real notes are sparser and messier** than the synthetic ones, which the same author wrote along with the expected answers. The judging and the note readings have not met real notes.
- **Evaluation on labelled real cases.** The six scenarios are synthetic. A real round needs past sell indications with the buyers that actually took part, labelled by reps.
- **Authentication for the MCP server.** It runs over stdio on one machine. A shared deployment needs per-user auth so each call carries the rep's identity and permissions.
