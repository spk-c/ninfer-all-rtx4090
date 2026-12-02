import io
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


def post(monkeypatch, tmp_path, events, abort_after=None, status=200, network_error=None):
    class Response:
        def __init__(self):
            self.status = status

        def __iter__(self):
            yield from events
            if network_error is not None:
                raise network_error

        def read(self):
            return b"upstream unavailable"

    class Connection:
        sock = None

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
    assert 0 <= result.max_output_gap_ns <= result.done_ns - result.first_ns
    call, = result.assistant_message()["tool_calls"]
    assert call["id"] == "call_1"
    assert call["function"]["name"] == "read_file"
    assert json.loads(call["function"]["arguments"]) == {"path": "notes.txt"}


def test_fragmented_utf8_and_multiline_events(monkeypatch, tmp_path):
    frame = 'data: {"choices":[\r\ndata: {"delta":{"reasoning_content":"prüfen"}}]}\r\n\r\n'
    wire = frame.encode("utf-8") + event(finish="stop") + USAGE + DONE
    result = post(monkeypatch, tmp_path, [wire[i:i + 1] for i in range(len(wire))])
    assert result.status == "ok", result.error
    assert result.reasoning == "prüfen"
    assert result.sent_ns <= result.first_ns <= result.done_ns
    assert len(result.input_sha256) == 64


@pytest.mark.parametrize("bad_frame", [
    b'data: {"choices":[{"delta":{"content":"\xff"}}]}\n\n',
    b'data: {"error":{"message":"server failed"}}\n\n',
    event(usage={"prompt_tokens": 12, "completion_tokens": -8, "total_tokens": 4}),
    event(usage={"prompt_tokens": True, "completion_tokens": 8, "total_tokens": 20}),
])
def test_rejects_bad_data_even_with_terminal(monkeypatch, tmp_path, bad_frame):
    result = post(monkeypatch, tmp_path, [bad_frame, event(finish="stop"), USAGE, DONE])
    assert result.status == "error"
    assert result.error


def test_http_error_is_not_a_completed_stream(monkeypatch, tmp_path):
    result = post(monkeypatch, tmp_path, [], status=503)
    assert result.status == "error"
    assert result.error == "HTTP 503: upstream unavailable"


def test_unscheduled_timeout_is_a_failed_sample(monkeypatch, tmp_path):
    result = post(monkeypatch, tmp_path, [event(delta={"content": "Partial"})],
                  network_error=TimeoutError("stream stalled"))
    assert result.status == "error"
    assert result.error == "TimeoutError: stream stalled"


@pytest.mark.parametrize("events", [
    [event(finish="stop"), USAGE],
    [USAGE, DONE],
    [event(finish="stop"), DONE],
    [event(finish="stop"), USAGE, DONE, DONE],
    [event(finish="tool_calls"), USAGE, DONE],
    [event(finish="stop"), USAGE, USAGE, DONE],
    [event(finish="stop"), event(finish="stop"), USAGE, DONE],
    [event(finish=42), USAGE, DONE],
    [event(finish=" "), USAGE, DONE],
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


@pytest.mark.parametrize("scale", [0.1, 0.3, 1.0])
def test_replay_preserves_cancellation_and_review_at_supported_scales(monkeypatch, scale):
    class PublicFixtureCorpus:
        commit = "fixture"
        by_area = {area: [f"{area}/sample.py"] for area in ("engine", "python", "tests")}

        def pick_file(self, _rng, area, **_kwargs):
            return self.by_area[area][0]

        def text(self, path):
            return "\n".join(f"def fixture_case_{i}(): return {i}  # {path}" for i in range(80))

        def lines(self, path):
            return self.text(path).splitlines()

        def commits(self, _area):
            return ["0123456789abcdef"]

        def diff(self, area, _commit):
            return self.text(area)

    monkeypatch.setattr(runner.workload, "Corpus", PublicFixtureCorpus)
    plan = runner.workload.build_plan(seed=42, scale=scale)
    session_c = next(actor for actor in plan["actors"] if actor["name"] == "C")
    cancelled, = (step for step in session_c["steps"] if step.get("abort_after"))
    assert cancelled["abort_seed"] != cancelled["seed"]
    assert cancelled["retry_delay"] > cancelled["abort_after"]
    assert any(step.get("actors") == ["review-1"] for step in session_c["steps"])



def test_comparison_summary_prints_on_windows_code_page(monkeypatch):
    buffer = io.BytesIO()
    with io.TextIOWrapper(buffer, encoding="cp1252", newline="\n") as stream:
        monkeypatch.setattr(analyze.sys, "stdout", stream)
        analyze.print_console("Delta: −1.5%")
        stream.flush()
        assert buffer.getvalue() == b"Delta: \\u22121.5%\n"


@pytest.mark.parametrize("use_launch_cache", [False, True])
def test_replay_can_preserve_separate_family_cache_policy(monkeypatch, tmp_path, capsys,
                                                         use_launch_cache):
    launch = tmp_path / "launch.bat"
    launch.write_text("ninfer-serve.exe model.ninfer --max-context 128000\n")
    monkeypatch.setattr(runner, "LAUNCH_BAT", str(launch))
    monkeypatch.setattr(runner, "MODEL", None)
    monkeypatch.setattr(runner, "help_flags", lambda _exe: {
        "--max-context", "--host", "--port", "--use-original-prefix-caching",
    })
    monkeypatch.setattr(runner.workload, "build_plan", lambda **_kwargs: {})
    monkeypatch.setattr(runner.workload, "summarize", lambda _plan: "Pinned plan")
    argv = ["runner.py", "--dry-run", "--out", str(tmp_path / "output")]
    if use_launch_cache:
        argv.append("--use-launch-cache")
    monkeypatch.setattr(sys, "argv", argv)
    runner.main()
    printed = capsys.readouterr().out
    assert ("--use-original-prefix-caching" in printed) == (not use_launch_cache)


def test_replay_alternates_and_records_matched_arm_order(monkeypatch, tmp_path):
    launch = tmp_path / "launch.bat"
    launch.write_text("ninfer-serve.exe model.ninfer --max-context 128000\n")
    exe = tmp_path / "ninfer-serve.exe"
    exe.touch()
    monkeypatch.setattr(runner, "LAUNCH_BAT", str(launch))
    monkeypatch.setattr(runner, "TREATMENT_EXE", str(exe))
    monkeypatch.setattr(runner, "CONTROL_EXE", str(exe))
    monkeypatch.setattr(runner, "help_flags", lambda _exe: {
        "--max-context", "--host", "--port", "--use-original-prefix-caching",
    })
    monkeypatch.setattr(runner.workload, "build_plan",
                        lambda seed, scale: {"seed": seed, "corpus_commit": "pinned"})
    monkeypatch.setattr(runner.workload, "summarize", lambda _plan: "Pinned plan")
    monkeypatch.setattr(analyze, "main", lambda _args: None)
    monkeypatch.setattr(analyze, "aggregate", lambda *_args: None)
    calls = []

    def run_arm(arm, _exe, _model, flags, plan, _out, ctx):
        assert dict(flags)["--max-context"] == str(ctx)
        calls.append((plan["seed"], arm))
        return None, []

    monkeypatch.setattr(runner, "run_arm", run_arm)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["runner.py", "--out", str(out), "--ctx", "196608",
                                    "--seeds", "12,13,14", "--alternate-order"])
    runner.main()
    assert calls == [(12, "treatment"), (12, "control"), (13, "control"),
                     (13, "treatment"), (14, "treatment"), (14, "control")]
    middle = json.loads((out / "seed-13" / "config.json").read_text())
    assert middle["arm_order"] == ["control", "treatment"]
