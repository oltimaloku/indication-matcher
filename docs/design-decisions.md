# Design decisions

Decisions on the Sell Indication Matcher screens, made with the owner on the Design canvas: https://claude.ai/artifact/8bN3uCvaDUaoS7FUmqLeLf

Each entry gives the date, the decision, the reason in the owner's words, and the artboard that shows it. Nothing here is signed off until an entry says so.

## 27 November 2026

1. **Explore a chat-first desk alongside E's two-column screens. Keep E's screens.**
   - Owner: "a purely chat interface … uses these components after tool calls … the user and the agent go back and forth … at some point it wraps up and it asks … would you like me to finalize the report", then "a static screen … more of like a report style … something that you can reference again." Also: "Keep what you have here though."
   - Canvas: row 5 (7a, 7b, 7c). A local prototype is at `/chat` (uncommitted, mock data).
2. **The run moves one step at a time and waits for the rep.**
   - Owner: "it feels overwhelming … first it identifies the sell indication. If there is something that it does not know it should ask the user and wait to get a response. Then it should continue on the next part based on that."
   - Canvas: row 6 (8a, 8b, 8c).
3. **The agent's words are the main layer. Everything else sits behind pills the rep opens.**
   - Owner: "The text of the agent talking sometimes gets lost … Maybe we experiment hiding things behind pills and allowing the user to open them up themselves."
   - Canvas: row 6. A question is the only card open by default.
4. **Two agent modes, Interactive and Full auto, driven by the agent's instructions. The mode is picked in the composer, like a thinking level.**
   - Owner: "It should maybe have 2 modes full auto and interactive and based on that it acts differently", and "This could be a selection in the input bar at the bottom similar to thinking level."
   - Full auto never stops. Each question it would have asked becomes an assumption with the safe default, for the rep to confirm or change.
   - Canvas: 9a (picker and what each mode does), 9b and 10b (full auto ending in assumptions).
5. **Redesign the composer.**
   - Owner: "the bottom reply bar could be designed better".
   - It becomes one box: the message on top, and a bar below with the mode picker and Send.
   - Canvas: 9a, 9b, 10a, 10b.
6. **The rep can inspect the seller and Clarity's relationship with them.**
   - Owner: "a way for us to see person who is selling and inspect their profile … our communications … if they have sold stock in the past, who has communicated with them".
   - The profile shows: the seller, who owns the relationship, past sales, contact history and holdings. Only reps see it; introductions still never name the seller.
   - Canvas: 9c. The data there is synthetic; the project has no seller records.
7. **Start in words. The agent finds the client in the CRM and builds the sell indication itself.**
   - Owner: "it should start more like a conversation, like I have a client who wants to sell some shares in OpenAI … it itself searches the CRM … pull data like last emails … previous transactions … I don't think the user should have to do this aspect."
   - The design needs a new mock tool, `search_crm`, with simplified synthetic data. It replaces pasting the seller's message and picking the seller.
   - Canvas: row 8 (10a interactive, 10b full auto).

## Still open

- E's panel variants A, B and C (row 2): are they replaced by the chat direction?
- Which pills, if any, open by default.
- The default mode.
- Whether full auto may use the seller's history to fill a gap.
- E's owner questions: "In range" does not clear Aldermoor, and a typed note never changes a status.
