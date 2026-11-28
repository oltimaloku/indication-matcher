# Reflection notes (long form)

The longer reflection that was on the site until 28 November 2026. It is not part of the submission; the submitted reflection is the one paragraph in `docs/REFLECTION.md`.

## Why this problem

I chose this problem because it is at the core of Clarity's business. A sell indication helps nobody until a buyer takes it. If a tool can find the right buyers quickly, and say why, it gives the most value to the company. So I wanted to build the part that matters most, and do it well.

## What I wanted to explore

I wanted to see how decision models work in a real workflow. In my view, they are very good at classification. I also wanted to explore text extraction.

So the prototype uses two kinds of decision model. Clairic extracts: it reads a seller's email and returns the fields of the sell indication. Clef-flash and Clef decide: they answer narrow questions about buyer notes and about each draft. Code then applies the rules to those answers, and Claude runs the conversation.

## How I built it

This part is about my development process, not about the product.

I ran parallel Claude Code sessions. Each session owned one slice and its files: the data and rules, the model client, the agent, the screens, the evals, the hosting. A coordinator session wrote the briefs and checked the hand-overs.

I took my development flow from Neuron, my own product, where I use the same habits each day:

- **One rules file.** Each session reads the rules file first. It says which files the session owns, what "done" means, and how to hand over.
- **Questions before code.** One session asked me hard questions about the design until each decision was clear. Another session did the research from primary sources and wrote it down.
- **One vocabulary.** A glossary holds the words of the domain, so each session uses the same terms.
- **End-to-end checks.** A session cannot say "done" from unit tests only. It must run the real flow: start the servers, use the page in a browser, call the live models, and look at the result. The coordinator then ran the same checks again.

I used eval-driven development. I wrote the test scenarios and their correct answers early. Before the reported runs, I froze the rules, the measures and the checks. Then each change got a number, not an opinion. This makes development faster, because I can see at once if a change helps or breaks something.

## Where AI helped most

AI helped most with speed and breadth. The parallel sessions built the data, the model client, the agent, the screens and the eval in about one day. Each session also wrote a hand-over, so I can check its work. The end-to-end checks found the important problems: the wrong request shapes, a port mismatch that hid the live agent, and five things a rep could not do.

## Where it fell short

AI fell short where nothing real checked its work.

- The build spec, which I wrote with an AI, used request shapes that Cloudflare's models rejected (errors 422 and 400). Only live calls found that.
- In live runs, the agent asked the rep questions that the buyer records already answered. I moved that check into code and let the agent quote the notes. The eval's questions went from 16 to 5, but recall after the rep's answers went down.
- On the first eval, one plain Claude call, with the same rules and buyers, caught every planted hard case. The system did not, before the rep answered.

My lesson is about evals. Setting them up early is how I know whether an agent does what I expect. I trust the parts that a live call, an eval or my own test in the browser checked.

## What I would build next

The experiment changed how I would design the agent. I compared my design with one plain Claude call, and the plain call judged the buyers as well or better. The weak part was the small decision model that reads the notes. The rules were not the weak part.

So I changed the architecture to two stages: filter, then read. It is built and measured.

- **Filter.** The decision model and the hard rules go through the whole book of buyers. This step is fast and costs little for each buyer. It removes the buyers that clearly do not fit.
- **Read.** Claude reads the notes of the buyers that pass and answers the same six questions, with a quote for each answer. Code checks every quote. This is the careful step, and it runs on a short list only.

Code still applies the rules, computes the score and writes the audit trail. I wrote the rule for switching it on before I ran it. On the same six scenarios, before the rep answers, the result was a little better than before: 177 of 180 statuses right, against 175. The plain Claude call is still better on the planted hard cases, and the scenarios were not new. So the honest result is a small gain, not a win. Next, I would run each scenario several times, to see how much of the gain is noise.

I built a chat because it is the clearest way to show each step of the same engine. Inside Clarity, I want to build this as a background workflow that works continuously, with no prompt. When a sell indication arrives, Clairic reads it and the two stages find the candidates. Then Claude prepares the drafts. When new notes, buy indications or call outcomes arrive, it runs again. The rep sees the suggested buyers and the open doubts where they already work, answers the doubts and approves the drafts. The two MCP servers are the connection points: the CRM server reads Clarity's real systems, and the matcher server lets Claude use the engine.
