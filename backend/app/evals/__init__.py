"""The eval: tune on T-01/T-02, report on the six held-out scenarios, score saved runs in code.

- `common`   expected statuses, the large-buyer test, small helpers
- `tune`     the rules-only sweep on the tuning scenarios (System One live, no agent)
- `rep`      the scripted rep that answers questions from the scenario's ground truth
- `runner`   one live run of a scenario through the engine, saved as a raw run file
- `measures` every measure, computed from a saved raw run file
- `report`   the aggregate, written to `backend/data/eval_results.json`
"""
