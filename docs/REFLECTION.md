# Reflection

AI helped most with speed and breadth. Parallel Claude Code sessions, each owning one slice, built the data, the agent, the screens and the evals in about a day. AI fell short where nothing real checked its work: a spec written with AI used request shapes the real models rejected, and the agent asked the rep questions the records already answered. Live end-to-end checks found both. My main lesson: evals, set up early, show whether an agent does what I expect. They showed that one plain Claude call judged as well as my design, which changed the design.

The code: [github.com/oltimaloku/indication-matcher](https://github.com/oltimaloku/indication-matcher)
