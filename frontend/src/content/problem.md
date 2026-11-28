---
eyebrow: Step 1 of 4
headline: The problem
continue: Open the desk
---

<!--
The second half of step 1, shown before the chat. One column, read top to bottom. Edit the words
below freely. Facts about Clarity come from research/clarity-site-research-brief.md; everything
else is marked as an assumption. Hover definitions on the desk come from src/components/ui/Term.tsx.
-->

A shareholder tells Clarity that they want to sell shares in a private company. Clarity's public site says that each order is a non-binding indication of interest, and the platform does not match orders automatically. One sell indication can go to several buyers, and each match is a separate transaction.

So a person must find the right buyers. The assignment says that reps "decide who to contact, what to say, and when." The facts that decide this are often in loose notes about each buyer: "only through an SPV", "no RSUs", "paused until next year".

## Assumptions I made

- **The data is synthetic.** I wrote 30 buyers, their notes, the sellers and their emails. Nothing comes from Clarity.
- **How reps work is my assumption.** I assume that a rep finds buyers from CRM notes and from memory. I did not see how Clarity's reps work.
- **The CRM is a mock.** It holds the synthetic data in local files. The agent reads it through one small interface, which a real CRM can replace.
- **A chat is for the demo.** A chat is the easiest way to show each step. For real use, I want an automation that runs in the background. Inside Clarity, it can run as a workflow when a sell indication arrives, with no prompt from the rep.

## What the prototype does

- **From a seller:** the rep names the client. The agent finds the client in the CRM and reads the sell indication from the client's last email.
- **From a buyer:** the rep names a buyer. The agent finds the open sell indications that fit that buyer.
- It checks 30 buyers. It asks the rep a question only when one missing fact can change the result.
- It suggests buyers with the reasons, splits the shares across them, and writes a factual introduction for each.
- The rep can ask a what-if, add a fact, or record how a call went. The rules then run again.
- It never sends anything and never recommends an investment. The rep reads and approves each draft.

## How it works

- **Clairic**, a Cloudflare decision model, extracts the sell indication from the seller's email. Each field comes back with a confidence and the exact words it came from.
- **Clef-flash**, a second Cloudflare decision model, classifies each buyer. It reads the buyer's CRM record and notes and answers six fixed questions, such as "Does a direct sale suit this buyer?". It picks from fixed options with a probability for each, and never writes a sentence.
- **Code** picks the candidates: hard rules first, then a score out of 100 from the six answers. A buyer whose score clears the bar is suggested (the numbers are on "How it was built"). A large buyer with an open doubt goes to the rep. Then code splits the shares.
- **Claude** runs the conversation, asks the rep when one missing fact can change a result, and writes the drafts. It cannot change a score.
- **Clef** checks each draft for advice, forecasts and the seller's name.
- Two **MCP servers** connect it: Claude can call the matcher as tools, and the agent reads the CRM through MCP.
- **Inside Clarity**, I want it to run as a background workflow: it starts when a sell indication arrives, with no prompt. The chat is for this demo.
