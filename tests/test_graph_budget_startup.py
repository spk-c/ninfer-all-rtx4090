from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
from graph_budget_startup import MIB, arguments, validate

BASE = ["model.ninfer", "--host", "127.0.0.1", "--port", "8080",
        "--spec", "dflash2", "--max-context", "196608", "--kv-capacity", "auto",
        "--kv-headroom-mib", "1024", "--host-cache-mib", "24576",
        "--request-log-jsonl", "production.jsonl", "--draft-tokens", "7"]


def test_isolated_explicit_and_auto_controls():
    kw = dict(port=18189, journal="isolated.jsonl", allowance=128,
              host_mib=8192, capacity=196608)
    fixed = arguments(BASE, automatic=False, **kw)
    auto = arguments(BASE, automatic=True, **kw)
    assert "--kv-headroom-mib" not in fixed
    assert fixed[fixed.index("--kv-capacity")+1] == "196608"
    assert auto[auto.index("--kv-capacity")+1] == "auto"
    assert auto[auto.index("--kv-headroom-mib")+1] == "1024"
    assert auto[-2:] == ["--cuda-graph-allowance-mib", "128"]
    assert BASE[BASE.index("--port")+1] == "8080"
    with pytest.raises(ValueError):
        arguments(BASE + ["--no-cuda-graph"], automatic=False, **kw)


def fixture():
    return {"engine": {"max_context": 196608, "kv_capacity": 196608,
                       "kv_capacity_mode": "explicit", "mtp_policy": "fixed",
                       "speculative_backend": "dflash2", "cuda_graph": True},
            "memory": {"host_cache_budget_bytes": 8192*MIB,
                       "cuda_graph_allowance_bytes": 128*MIB,
                       "cuda_graph_measured_bytes": 64*MIB,
                       "cuda_graph_free_before_bytes": 1024*MIB,
                       "cuda_graph_free_after_bytes": 960*MIB,
                       "kv_payload_bytes": 4896*MIB,
                       "available_after_startup_bytes": 960*MIB,
                       "runtime_reservation_bytes": 7000*MIB}}


def test_graph_observation_requires_positive_unsaturated_decrease():
    kw = dict(allowance=128, automatic=False, capacity=196608, host_mib=8192)
    assert validate(fixture(), **kw)["within_allowance"]
    for change in ({"cuda_graph_measured_bytes": None},
                   {"cuda_graph_free_after_bytes": 0},
                   {"cuda_graph_free_after_bytes": 1025*MIB}):
        f = fixture()
        f["memory"].update(change)
        assert not validate(f, **kw)["measurement_valid"]
    f = fixture()
    f["memory"]["cuda_graph_measured_bytes"] = 129*MIB
    assert not validate(f, **kw)["within_allowance"]
    f = fixture()
    f["engine"]["kv_capacity"] = 227008
    with pytest.raises(ValueError):
        validate(f, **kw)
