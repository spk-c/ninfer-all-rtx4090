import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
import scored_replay as replay
from runner import Result


def calls(*tools):
    result = Result()
    result.status, result.finish = "ok", "tool_calls"
    result.tool_calls = [
        {"id": str(index), "name": name, "arguments": json.dumps(args)}
        for index, (name, args) in enumerate(tools)
    ]
    return result


def answer(content):
    result = Result()
    result.status, result.finish, result.content = "ok", "stop", content
    return result


class FixtureClient:
    def __init__(self, *results):
        self.results = iter(results)
        self.requests = []

    def request(self, actor, step, messages, tools, max_tokens, seed, cls):
        self.requests.append((step["tag"], list(messages), tools, seed))
        return next(self.results)


@pytest.mark.parametrize("expression", ["items.bit_length()", "__import__('os')", "items ** size"])
def test_edits_accept_only_bounded_arithmetic(expression):
    project = replay.Project("")
    with pytest.raises(ValueError):
        project.call("edit_return", {"function": "batches", "expression": expression})
    assert project.expressions["batches"] == "items // size"


def test_scoring_catches_incomplete_fix_and_tests_before_edit():
    project = replay.Project("")
    edit = {"function": "batches", "expression": "items if size == 1 else (items + size - 1) // size if items < 9 else 0"}
    project.call("edit_return", edit)
    assert project.call("run_tests", {"function": "batches"}).startswith("PASS")
    assert not project.solved("batches")
    project.call("edit_return", {"function": "batches", "expression": "(items + size - 1) // size"})
    assert not project.solved("batches")
    project.call("run_tests", {"function": "batches"})
    assert project.solved("batches")


def test_long_session_uses_tool_observations_and_compaction():
    client = FixtureClient(
        calls(("read_file", {"path": "reference.txt"}), ("read_file", {"path": "batches.py"})),
        calls(("edit_return", {"function": "batches", "expression": "(items + size - 1) // size"}),
              ("run_tests", {"function": "batches"})),
        answer("Batches is fixed."),
        answer("Batch count now rounds up."),
        calls(("edit_return", {"function": "remainder", "expression": "items - size if items >= size else 0"}),
              ("run_tests", {"function": "remainder"}), ("run_tests", {"function": "batches"})),
        answer("Both tests passed."),
    )
    score = replay.run_task(client, "long", "Pinned reference.", 42, 6)
    assert score["correct"] and score["tested"] == ["batches", "remainder"]
    assert len(score["tool_events"]) == 7
    assert [request[3] for request in client.requests] == list(range(42, 48))
    assert any(msg.get("content") == "Pinned reference." for msg in client.requests[1][1])
    assert client.requests[3][:1] == ("compact",)
    assert client.requests[3][2] == []
    after = client.requests[4][1]
    assert any("Batch count now rounds up." in msg["content"] for msg in after)
    assert not any(msg["role"] == "tool" for msg in after)
