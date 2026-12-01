import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "agentic_ab"))
import analyze
import runner


def event(*, delta=None, finish=None, usage=None):
    if usage is not None:
        payload = {"choices": [], "usage": usage}
    else:
        payload = {"choices": [{"delta": delta or {}, "finish_reason": finish}]}
    return ("data: " + json.dumps(payload) + "\n\n").encode()


DONE = b"data: [DONE]\n\n"
USAGE = event(usage={"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20})


def post(monkeypatch, tmp_path, events, abort_after=None):
    class Response:
        status = 200

        def __iter__(self):
            return iter(events)

    class Connection:
        def __init__(self, *args, **kwargs):
            pass

        def request(self, *args, **kwargs):
            pass

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setattr(runner.http.client, "HTTPConnection", Connection)
    client = runner.ArmClient("control", {"personas": {}, "actors": []}, "test", tmp_path, 8192)
    return client.post([{"role": "user", "content": "Read notes.txt"}], [], 64, 42, abort_after)


def test_late_reasoning_and_split_tool_arguments(monkeypatch, tmp_path):
    result = post(monkeypatch, tmp_path, [
        event(delta={"content": "I will inspect the file."}),
        event(delta={"reasoning_content": "It may contain a regression case."}),
        event(delta={"tool_calls": [{"index": 0, "id": "call_1", "function": {
            "name": "read_file", "arguments": '{"path":',
        }}]}),
        event(delta={"tool_calls": [{"index": 0, "function": {"arguments": '"notes.txt"}'}}]}),
        event(finish="tool_calls"), USAGE, DONE,
    ])
    assert result.status == "ok", result.error
    assert result.reasoning == "It may contain a regression case."
    call, = result.assistant_message()["tool_calls"]
    assert call["id"] == "call_1"
    assert call["function"]["name"] == "read_file"
    assert json.loads(call["function"]["arguments"]) == {"path": "notes.txt"}


@pytest.mark.parametrize("events", [
    [event(finish="stop"), USAGE],
    [USAGE, DONE],
    [event(finish="stop"), DONE],
    [event(finish="stop"), USAGE, DONE, DONE],
    [event(finish="tool_calls"), USAGE, DONE],
])
def test_rejects_incomplete_or_duplicate_terminal(monkeypatch, tmp_path, events):
    result = post(monkeypatch, tmp_path, events)
    assert result.status == "error"
    assert result.error


def test_rejects_malformed_tool_arguments(monkeypatch, tmp_path):
    result = post(monkeypatch, tmp_path, [
        event(delta={"tool_calls": [{"index": 0, "id": "call_1", "function": {
            "name": "read_file", "arguments": '{"path":"notes.txt"',
        }}]}),
        event(finish="tool_calls"), USAGE, DONE,
    ])
    assert result.status == "error"
    assert "malformed JSON" in result.error



def test_scheduled_disconnect_accepts_missing_terminal(monkeypatch, tmp_path):
    class FiredTimer:
        def __init__(self, _delay, callback):
            self.callback = callback

        def start(self):
            self.callback()

        def cancel(self):
            pass

    monkeypatch.setattr(runner.threading, "Timer", FiredTimer)
    result = post(monkeypatch, tmp_path, [event(delta={"content": "Partial"})], abort_after=1)
    assert result.status == "aborted"
    assert result.finish is None



def test_server_done_does_not_override_invalid_client_stream(tmp_path):
    arm = tmp_path / "control"
    arm.mkdir()
    client = [
        {"seed": 1, "status": "error", "cls": "resume"},
        {"seed": 2, "status": "ok", "cls": "resume"},
    ]
    server = [
        {"event": "request_done", "timestamp_unix_ms": 10,
         "request": {"sampling": {"seed": seed}}, "result": {"completion_tokens": 64}}
        for seed in (1, 2)
    ]
    for name, rows in (("client.jsonl", client), ("request_log.jsonl", server)):
        (arm / name).write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    broken, complete = analyze.load_arm(tmp_path, "control")["requests"]
    assert broken["server"] is None
    assert complete["completion"] == 64
