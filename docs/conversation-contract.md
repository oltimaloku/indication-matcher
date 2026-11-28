# Contract: the five conversation gaps

Written by the coordinator on 27 November 2026 for workers O (backend) and P (frontend). Both build to this file. If one of you must change it, edit this file in the same commit and tell the other.

The tag `demo-v1` is the known-good demo from before this work. Nothing here may break what `demo-v1` does: the four-step flow, Interactive and Full auto, and keyless replay.

## What a rep must be able to do

Each of these was tested live on 27 November and failed or half-worked.

1. **Talk at any time, including after the report.** Today the rep can only answer an open question; after "done" the server refuses.
2. **Ask "what if" on the terms** and see who moves and how the split changes, without changing the real terms.
3. **Challenge a result and add a fact** ("why isn't Duskfield on the list? They told me Tuesday they're back in at up to $320") and have that buyer judged again with the fact on record.
4. **Record what happened on a call** ("Halvard passed, too rich; Quillfeather wants the full $400k"): the buyer's state changes, the split is re-planned, and the note is written to the buyer's CRM record so the next run reads it.
5. **Come back later:** a list of sell indications in progress, each reopenable, surviving a server restart.
6. **Start from a buyer** ("Halvard Peak has $2M for AI names. What do we have for them?"): the same judgements and rules, run across the open sell indications.

Also: no raw error text ever reaches the rep, and the split respects each buyer's minimum ticket.

## API

### Messages

`POST /api/runs/{run_id}/messages` with `{text, rep}`.

- Allowed when the run is `asking` or `done`. Returns `{ok: true, status}`.
- While the agent is working: `409` with `{detail: "busy"}`. The interface holds the message and sends it when the run next stops.
- A message on a `done` run reopens it. The run works, then stops at `asking` or `done` again.
- `POST .../answers` keeps working for clicked options.
- On a `failed` run: `409` with a plain `detail` (start a new run). On a scripted run: `409` (only the agent reads messages). *(Added by O.)*
- While a question is open, a message that answers it is taken as the rep's answer (logged as the rep's) and mapped by the agent; a message that does not leaves the question open and the run returns to `asking`. *(Added by O.)*

### Run state additions (`GET /api/runs/{run_id}`)

- `direction`: `"seller"` (as now) or `"buyer"`.
- `messages[]`: `{id, from: "rep" | "agent", text, at, t}` in order. Agent replies to a rep message appear here as well as in `events`.
- `what_ifs[]`: `{id, asked, change: {field, from, to}, before: {suggested[], needs_look[], split[]}, after: {suggested[], needs_look[], split[]}, moved[]: {account_id, account_name, from, to, reason}, note, at}`. A what-if never changes `indication`. `split[]` items are `{account_id, account_name, usd, shares}`.
- `rep_facts[]`: `{id, account_id, account_name, text, rep, at}`. A fact the rep stated about a buyer. It is appended to what the judge reads for that buyer, marked as the rep's statement.
- `outcomes[]`: `{id, account_id, account_name, outcome: "passed" | "interested" | "wants_amount", amount_usd | null, note, rep, at, written_to_crm: boolean}`.
- Each buyer gains `outcome` (the latest, or null) and `rejudged_at` (or null). *As built (O):* a passed buyer carries the flag `passed`; a suggested buyer with no valid piece carries `no_piece`, `allocation_usd: null` and a last reason starting "No piece in the split:". Drafts gain `stale` (null, or why the draft must be redrafted after a re-plan). `what_ifs[]` entries also carry `cost_usd`, `calls`, `cached_calls`; `before/after.suggested[]` and `needs_look[]` items are `{account_id, account_name, score}`. `rep_facts[]` and `outcomes[]` also carry `message_id`, and `before`/`after`: `{status, score}` for a fact (after = straight after the re-judge), `{status, score, allocation_usd}` for an outcome. `GET /api/runs` items also carry `passed` (a count), and `suggested` leaves passed buyers out. A buyer who passed takes no part of the split and is shown as passed; their rule status is kept in the trail.
- `reopened`: how many times a done run was reopened.
- `updated_at`.
- A failed run carries `failure: {reason}` in plain words. `error` (the raw text) stays for the audit log only.

### Buyer direction

`POST /api/runs` with `{opening, mode}` as now. The agent works out the direction from the rep's words and the CRM search, which now also finds buyers.

For `direction: "buyer"` the state carries:

- `buyer`: the buyer's record (as in `GET /api/buyers`).
- `indications[]`: one per open sell indication: `{indication_id, issuer, share_type, transaction_type, pps, quantity, total_value_usd, partial_fill_allowed, expiry_date, answers, score, score_parts, status, reasons[], flags[], piece_usd | null}` with the same four statuses.
- `questions[]`, `assumptions[]`, `drafts{indication_id}` and `summary` as in the seller direction. A draft tells the buyer about one anonymous sell indication; the same checks apply.

Buyer runs, as built *(added by O)*: `indications[]` items also carry `min_partial_usd`, `rank` (suggested only) and `rejudged_at`. `piece_usd` is the piece this buyer alone could take of that indication (its own minimum and top ticket, the piece minimum), or null with a `no_piece` flag and reason. Questions in a buyer run carry `indication_id` (also in `account_id`); drafts are keyed by `indication_id` (`SI-SC-01` …). `buyers[]` is empty.

`GET /api/indications` lists the open sell indications: `{synthetic: true, indications: [{indication_id, issuer, total_value_usd, pps, share_type, transaction_type, expiry_date, client_id | null}]}`.

### Coming back

- `GET /api/runs` returns `{runs: [{run_id, direction, client: {id, name} | null, buyer: {account_id, account_name} | null, issuer, mode, status, created_at, updated_at, suggested, needs_look, open_questions, expiry_date}]}`, newest first.
- Items also carry `scenario_id` and `reopened` *(added by O)*.
- Runs are stored in SQLite and restored when the server starts. A run that was mid-work at shutdown is restored at its last stop.

### CRM write-back

Rep-entered notes and call outcomes are appended to a runtime overlay (git-ignored), never to `backend/data/buyers.json`. `GET /api/buyers` returns each record with its overlay notes merged and marked `{source: "rep", at, run_id}`. *As built (O):* `crm_notes` stays the record as written; `rep_notes[]` holds the overlay notes `{account_id, text, source: "rep", rep, at, run_id, kind}`; `crm_notes_merged` is the text judging reads. Show `rep_notes[]` beside `crm_notes`, not `crm_notes_merged`, to avoid showing a note twice. Judging reads the merged notes. `DELETE /api/crm/overlay` clears it (for demos and the eval).

## Rules that still hold

- Code decides. A rep fact or outcome is recorded by code; a status changes only because the rules ran again on new inputs, or because the rep recorded an outcome.
- A rep's statement is logged as the rep's, the agent's reading as the agent's, a model answer as the model's.
- The agent still cannot change a score, skip a hard rule or approve anything.
- Every new action writes an audit row.
- The eval path (scenario runs) keeps the prompt and rules it was measured with, except the split fix, which needs a new eval round.
