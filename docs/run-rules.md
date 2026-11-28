# Run rules

Every session working in this repository reads this file first. It overrides the session's brief.

The process is the owner's Neuron process, cut down for a one-day build. Deadline: 28 November 2026.

## How the work is organised

- **One coordinator session** plans, briefs and checks. Worker sessions are named with a family code: `A · …`, `B · …`.
- **One fresh session per slice.** A session builds one thing, writes its hand-over, and ends.
- **Split by files.** Two sessions never edit the same files at the same time. Your brief names the paths you own; touch nothing else.
- **At most 3 sessions build at once.** Before a build or install, run `df -k /System/Volumes/Data`. Under 8 GB free: stop and report.
- **Shared checkout, `main` branch.** Commit only the paths you own, with `git add <your paths>`, never `git add -A`. If `git` reports a lock, wait and retry; do not delete the lock.
- **Push after each commit.** The remote is the private repository `oltimaloku/block-to-buyer-matcher`. Run `git push origin main`. If the push is rejected because another session pushed first, run `git pull --rebase origin main` and push again. Never force-push.

## What "done" means for any slice

1. The brief's "Done means" list is met.
2. It builds: `pnpm build` and `pnpm lint` for the frontend; the backend imports and starts.
3. You drove it for real: opened the page or called the endpoint, and looked at the result.
4. A hand-over is written to `docs/handovers/<code>-<name>.md`: what was built, how to run it, what was checked and how, what is not done, what you would do next.
5. Your own paths are committed.

Report failures plainly. Never claim a check passed that you did not run.

## Rules the code holds

- **Use Clarity's words.** `GLOSSARY.md` at the repo root is the vocabulary: sell indication, buy indication, PPS, match, STN, ROFR, direct investment, fund investment. If a term is missing, add it there.
- **The tool never sends anything and never recommends an investment.** It suggests buyers to a rep and drafts factual text for the rep to approve.
- **Design: check before you style.** `frontend/DESIGN.md` (the rules), `frontend/src/styles/clarity-tokens.css` (the tokens) and the `/design` page (the same rules rendered) must agree. Use the tokens and the primitives in `frontend/src/components/ui/`; no raw colours.
- **Screens are simple.** Start from what the rep is trying to do; use as few words and controls as that needs.
- **Copy names things.** No "it" or "this" where the reader would have to guess.
- **Files stay under 1,000 lines.**
- **No copied assets.** No Clarity font files, logo files or images in the repository.
- **Synthetic data is labelled synthetic.** Never invent a statistic about Clarity. Facts about Clarity come from `research/clarity-site-research-brief.md`.
- **Secrets** live in `.env` (ignored by git). Never print, commit or paste a key.

## Owner questions

If you hit a decision that belongs to the owner, do not stop. Take the default your brief names, or the most conservative option, write the question and the default you took at the top of your hand-over, and carry on.

## Money

Model calls: keep a run under US$5 unless your brief says otherwise. No paid services, accounts, deployments or domain changes without the owner's yes.
