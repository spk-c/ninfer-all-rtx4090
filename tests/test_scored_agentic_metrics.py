from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
from scored_metrics import join


@pytest.fixture
def samples():
    client = [{"seed": 42, "status": "ok", "sent_ns": 10, "first_ns": 110,
               "done_ns": 210, "max_output_gap_ns": 25,
               "usage": {"prompt_tokens": 2, "completion_tokens": 4}}]
    journal = [
        {"event": "server_start", "server_instance_id": "one"},
        {"event": "request_done", "server_instance_id": "one", "request": {"sampling": {"seed": 42}},
         "result": {"prompt_tokens": 2, "completion_tokens": 4, "model_thinking_tokens": 2,
                    "computed_prefill_tokens": 1, "prefix_cache_hit_tokens": 1,
                    "prefix_reuse_path": "reuse"},
         "timings_seconds": {"ttft": 0.0001}},
    ]
    return client, journal, [{"correct": True, "wall_s": 0.1}]


def test_join_keeps_identity_and_separates_missing_counters(samples):
    observed = join(*samples)
    assert observed["request_rows"][0]["server_instance_id"] == "one"
    assert observed["request_rows"][0]["queue_wait_s"] is None
    assert observed["client_ttft_s"]["p95"] == 1e-7
    assert observed["max_output_gap_s"]["p95"] == 2.5e-8
    assert observed["sums"]["restored_host_bytes"] is None


def test_join_refuses_duplicate_seeds_and_mismatched_counters(samples):
    client, journal, scores = samples
    with pytest.raises(ValueError, match="duplicate key"):
        join(client, journal + [journal[-1]], scores)
    client[0]["usage"]["completion_tokens"] = 5
    with pytest.raises(ValueError, match="server token counts"):
        join(client, journal, scores)


def test_join_does_not_treat_rejected_stream_as_completed(samples):
    client, journal, scores = samples
    client[0]["status"] = "error"
    assert join(client, journal, scores)["completed_requests"] == 0
    client[0]["status"] = "ok"
    with pytest.raises(ValueError, match="without server evidence"):
        join(client, journal[:1], scores)
