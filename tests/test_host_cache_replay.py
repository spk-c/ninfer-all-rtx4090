from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
from host_cache_replay import BUDGETS, order_for, reduce_round


def fixture():
    return {"arms": {
        str(b): {"engine_comparison": {"kv_capacity": 196608},
                 "host_cache_mib": b, "applied_draft_policy": "fixed",
                 "replay_status": 0, "metrics_status": 0, "correct_tasks": 3,
                 "tasks": 3, "requests": 15, "completed_requests": 15,
                 "wall_s": wall, "by_task": {"read": 1, "mixed": 2, "long": wall - 3}}
        for b, wall in zip(BUDGETS, (95, 98, 100))}}


def test_order_rotates_every_budget_through_every_position():
    orders = [order_for(rep) for rep in range(3)]
    for position in range(3):
        assert {order[position] for order in orders} == set(BUDGETS)


def test_reducer_requires_identical_engine_and_fixed_policy():
    row = fixture()
    assert reduce_round(row)["wall_change_pct_vs_24g"] == pytest.approx(
        {"8192": -5, "12288": -2, "24576": 0})
    for key, value in (("engine_comparison", {"kv_capacity": 227008}),
                       ("applied_draft_policy", "adaptive"), ("host_cache_mib", 8192)):
        row = fixture()
        row["arms"]["12288"][key] = value
        assert reduce_round(row) == {"configuration_mismatch": True}


def test_reducer_rejects_missing_or_unsuccessful_arm():
    row = fixture()
    del row["arms"]["24576"]
    assert reduce_round(row) == {"qualification_failed": True}
    row = fixture()
    row["arms"]["8192"]["correct_tasks"] = 2
    assert reduce_round(row) == {"qualification_failed": True}
