---
eyebrow: Step 3 of 4
headline: How it was built
continue: Read the write-up
---

<!--
Step 3, one article. The body has ten parts, split by lines that are exactly "+++". In order:
0 the opening (above the flow diagram), 1 the data, 2 extraction, 3 classification, 4 picking the
candidates, 5 the agent, 6 the MCP servers, 7 inside Clarity, 8 the start of the evals (above the
table), 9 the caveats (under the scenarios). The examples between the parts are real: page.tsx reads
them from a recorded run and the data files when the site is built. Numbers do not go here, except in
"What I changed", which quotes round 4 beside round 3 and the baseline (docs/handovers/t-filter-then-read.md).
Every claim about Clarity's systems is an assumption.
-->

The prototype is one agent around a small engine. Two decision models read the data, and one of them filters the buyers. Claude then reads the notes of the buyers that pass. Plain code picks the candidates. Claude also talks to the rep and writes the drafts.

The diagram is the map. Each section below explains one part of it, with a real example from a recorded run on synthetic data.

+++

## What the data looks like

The mock CRM holds two kinds of record. A **buyer record** has a few typed fields (type, eligibility, ticket range, watchlist) and free-text notes from calls and emails. The notes hold the facts that decide a match, and they are messy: dates, short forms, quotes and changes of mind.

A **seller's email** is plain text. It states the sale in the seller's own words.

All 30 buyers, the two sellers and their emails are synthetic. I wrote them.

+++

## How it extracts

**Clairic** is a Cloudflare decision model that extracts fields from text. It gets two things: the seller's email, and a list of typed fields with one line of instructions each (for example, *structure: "direct" or "fund"*).

It returns each field with a value, a confidence from 0 to 1, and the exact words in the email that it came from. Code then checks the values and computes the total. Here is the real answer for the email above.

+++

## How it classifies

**Clef-flash** is a Cloudflare decision model that classifies. It gets the sell indication and one buyer's record, notes included. Then it answers six fixed questions about that buyer.

Each question has fixed options. Clef-flash picks one option and gives a probability for each option. **It never writes a sentence**, so it cannot invent a reason. One call is made for each buyer that passes the hard rules.

Clef-flash is the **filter**. It is fast and costs little, so it runs on every buyer. Then **Claude reads the notes** of the short list that passes: every buyer who is suggested or needs a human look, the buyers just under the bar, and the large buyers with some interest. Claude answers the same six questions with the same options. For each answer it gives its confidence in one word (high, medium or low) and a quote from the notes.

Code checks each quote word for word. If a quote is not in the notes, code keeps Clef-flash's answer for that question. Claude cannot set a status or a score: the same rules run on the checked answers.

Here are both sets of answers for the buyer above. The notes say "Clarity Fund / SPV only, no direct transfers", and the sale is a direct transfer.

+++

## How the candidates are picked

Code picks the candidates, not a model. The numbers below come from the rules file, `backend/app/rules/config.py`.

+++

## Where the agent comes in

**Claude** (through the Claude Agent SDK) runs the conversation with tools. It finds the client in the CRM, starts the two models, and tells the rep what happened.

It asks the rep a question only when one missing fact can change a buyer's status. Often the notes already settle it. In the example above, Claude read Halvard Peak's price limit in the notes, and code checked the quote before the score used it.

Claude writes one factual introduction for each buyer to call. **Clef** then checks each draft for advice, forecasts and the seller's name, and code checks the facts.

Claude has no tool that can change a score, skip a hard rule or approve a draft. The rep approves, and the tool sends nothing.

+++

## The MCP servers

Two MCP servers work today, on the same synthetic data.

- **The matcher, for Claude.** Claude Code or Claude Desktop can call the matcher as tools: `find_buyers_for_seller`, `find_sell_indications_for_buyer`, `ask_about_run`, `answer_question`, `get_report`, `get_draft` and `list_runs`. A rep can then ask "who should I call for Elena's OpenAI shares?" in Claude and get the same answer as the desk. There is no approve tool, so approval stays with the rep.
- **The CRM, for the agent.** A mock CRM serves `search_crm`, `get_client`, `get_buyer`, `list_open_sell_indications` and `append_rep_note`. With `CRM_SOURCE=mcp`, the agent's CRM search, the client's record and the call notes go through it. To use a real CRM, replace the server. The agent does not change.

+++

## Inside Clarity

*This section is my assumption. I have not seen Clarity's systems.*

Inside Clarity, I want to run this as a **background workflow, with no prompt**. When a sell indication arrives, the workflow reads it, checks every buyer and writes the drafts. It runs again when new notes, buy indications or call outcomes come in. The rep sees the suggested buyers and the open doubts where they already work, for example as a task on the account.

The CRM server is the place to connect. *My assumption:* a CRM holds accounts and activity notes, a shared inbox holds client emails, and the platform holds live buy indications and watchlists.

The chat exists for this demo. It is the clearest way to show the same engine step by step.

Before real data, these questions need answers:

- Which rep can see which buyer.
- Who reviews a call note before it goes into the CRM.
- How the judging works on real notes, which are shorter and less tidy than these.

+++

## How the evals work

An eval is a set of test cases with known correct answers. Each case here is a synthetic sell indication, with the correct status for each of the 30 buyers and one planted hard case.

The system ran one time on each case. The table gives three columns:

- **Before the rep answers:** the result before the rep answers anything.
- **After the rep answers:** the result after the rep answers the agent's questions. A script gave the answers from the answer key.
- **One plain Claude call:** one Claude call with no tools, the same rules in words and the same buyers, for comparison. It first ran in round 1. I ran it once more in round 4, with today's rules in its prompt, so the comparison is fair. The column shows the round 4 run.

+++

### What these numbers do not show

- There are only six scenarios, with one live run each.
- The data is synthetic, and the same person wrote the buyers, the scenarios and the correct answers.
- The later rounds were not on unseen cases. I changed rules and prompts after round 1, so the six scenarios were known. The reader in round 4 came from those results too.

### The plain Claude call matched my design

I tested my design against the simplest alternative: one Claude call that gets the email, all 30 buyers and the rules in words. In rounds 1 to 3, the plain call did as well as my design or better on the planted hard cases. My design did not win on judgement.

The reason is simple. Thirty short records fit in one prompt, and Claude reads better than Clef-flash, which is a small, low-cost model. The hard cases are reading traps. That result led to the change below.

The time and cost columns do not compare the same work. The plain call only sorts the buyers. My design also asks the rep questions, writes each introduction and checks it.

### What my design adds

- **Questions to the rep** when one missing fact can change a result.
- **Checked drafts.** Every draft passed the checks, in every round.
- **An audit trail.** Each result is a rule, with score parts and quoted notes.
- **Hard rules in code.** Eligibility and the exclusion list are applied the same way each time.
- **A low cost for each buyer.** The decision models cost less than one US cent for one sell indication.

### What I changed

The weak part was the small decision model, not the rules. So I kept the rules, the score and the audit trail in code. Clef-flash is now the first filter. Then Claude reads the notes of the buyers that pass. I wrote the rule for switching the reader on before the runs: round 4 must be at least as good as round 3 on statuses and on hard cases, with no failed draft check.

Round 4 met that rule, so the reader is on. Before the rep answers anything:

- **Buyer statuses that agree:** 177 of 180 in round 4, against 175 in round 3. The plain call gets 176.
- **Hard cases, stricter count:** 4 of 6 in round 4, against 3 of 6 in round 3. The plain call still gets 6 of 6.
- **Drafts:** all 16 passed their checks.
- **Cost and time:** the reader cost about US$0.05 for each indication. The total stayed about US$0.16, because the agent used fewer turns. Each indication took about 9 seconds more. Claude read the notes of 3 to 10 buyers in each scenario, not all 30.

The gain is small. A one-buyer difference is within the run-to-run noise of the agent. The plain call is still better on the planted hard cases. Claude also made reading errors of its own. It did not turn a required discount into "out of range", so a trap buyer was suggested. It also read a suitability note as "paused", which repeated Clef-flash's error on a planted case.

### What I did not measure

Two of my reasons are arguments. They are not results.

- **Scale.** One prompt cannot hold a real book of buyers. The filter keeps the read short, but I tested 30 buyers only. How the short list grows with a real book is not measured.
- **Consistency.** Code gives the same answer each time. I did not measure how much the plain call, or the reader, changes from run to run.

Now measured: the two-stage design on the same six scenarios, with the reader's own cost, time and number of buyers read.
