"""What the split fix alone changes: re-split a saved eval round's final states under the current split rule.

    uv run python scripts/split_effect.py --round 2

Statuses are kept exactly as saved (the split never changes a status); only the pieces are recomputed. No model call.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.evals import runner  # noqa: E402
from app.models import BuyerEvaluation, SellIndication  # noqa: E402
from app.rules.data import load_buyers, load_scenarios  # noqa: E402
from app.rules.routing import apply_split  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--round", type=int, default=2)
    p.add_argument("--stage", default="after")
    a = p.parse_args()
    buyers = list(load_buyers())
    out = []
    for s in load_scenarios().values():
        if s.split != "report":
            continue
        rec = runner.load("report", s.id, "system", a.round)
        if rec is None:
            continue
        state = rec[a.stage]
        ind_pub = state["indication"]
        values = {k: (v["value"] if isinstance(v, dict) and "value" in v else v) for k, v in ind_pub.items()
                  if k in SellIndication.model_fields}
        ind = SellIndication(**{k: v for k, v in values.items() if v is not None})
        evals = [BuyerEvaluation(**{k: v for k, v in b.items() if k in BuyerEvaluation.model_fields})
                 for b in state["buyers"]]
        old = {e.account_id: e.allocation_usd for e in evals if e.status == "suggested"}
        new = {e.account_id: e for e in apply_split(ind, buyers, [e.model_copy(deep=True) for e in evals])
               if e.status == "suggested"}
        for aid, usd in old.items():
            b = next(x for x in buyers if x.account_id == aid)
            n = new[aid]
            if (usd or 0) != (n.allocation_usd or 0):
                out.append({"scenario_id": s.id, "account_id": aid, "account_name": b.account_name,
                            "ticket_min_usd": b.ticket_min_usd, "before_usd": usd, "after_usd": n.allocation_usd,
                            "reason": n.reasons[-1] if "no_piece" in n.flags else None})
    for r in out:
        print(f"{r['scenario_id']} {r['account_id']} {r['account_name'][:26]:26} min {r['ticket_min_usd']:>9,.0f}  "
              f"{(r['before_usd'] or 0):>12,.0f} -> {(r['after_usd'] or 0):>12,.0f}  {r['reason'] or ''}")
    print(json.dumps({"round": a.round, "stage": a.stage, "moved": out}) if "--json" in sys.argv else f"{len(out)} pieces moved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
