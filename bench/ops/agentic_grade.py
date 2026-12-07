"""Functional coding score with an in-house isolated executor (roadmap 9.2).

The roadmap listed "an isolated code executor" as the prerequisite for grading functional coding
outcomes. This is one: each task asks the server for a function, the answer is written to a fresh
temporary directory, and a child Python process imports it and runs the task tests with a timeout.
The child gets no more than the standard library and the temporary directory; nothing here reaches
the network or the repository.

Usage:
  python bench/ops/agentic_grade.py --port 18097 [--tasks N] [--timeout 6]
"""

import argparse
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import urllib.request

TASKS = [
    {
        "name": "nth_prime",
        "prompt": "Write a Python function `nth_prime(n)` that returns the n-th prime (1 gives 2). "
                  "Reply with the function only, in one ```python block.",
        "tests": [
            "assert nth_prime(1) == 2",
            "assert nth_prime(5) == 11",
            "assert nth_prime(10) == 29",
        ],
    },
    {
        "name": "merge_sorted",
        "prompt": "Write a Python function `merge_sorted(a, b)` that merges two sorted lists into one "
                  "sorted list without using sorted() or .sort(). Reply with the function only, in one "
                  "```python block.",
        "tests": [
            "assert merge_sorted([1, 3, 5], [2, 4, 6]) == [1, 2, 3, 4, 5, 6]",
            "assert merge_sorted([], [1]) == [1]",
            "assert merge_sorted([2, 2], [2]) == [2, 2, 2]",
        ],
    },
    {
        "name": "word_counts",
        "prompt": "Write a Python function `word_counts(text)` that returns a dict of lowercase words "
                  "to their counts, splitting on whitespace and ignoring punctuation at word ends. "
                  "Reply with the function only, in one ```python block.",
        "tests": [
            "assert word_counts(\"a b a\") == {\"a\": 2, \"b\": 1}",
            "assert word_counts(\"Hi, hi!\") == {\"hi\": 2}",
        ],
    },
    {
        "name": "run_lengths",
        "prompt": "Write a Python function `run_lengths(items)` that returns a list of (value, count) "
                  "pairs of consecutive equal items. Reply with the function only, in one ```python block.",
        "tests": [
            "assert run_lengths([1, 1, 2, 3, 3, 3]) == [(1, 2), (2, 1), (3, 3)]",
            "assert run_lengths([]) == []",
        ],
    },
    {
        "name": "binary_search",
        "prompt": "Write a Python function `binary_search(items, target)` that returns the index of "
                  "target in a sorted list, or -1. Reply with the function only, in one ```python block.",
        "tests": [
            "assert binary_search([1, 3, 5, 7], 5) == 2",
            "assert binary_search([1, 3, 5, 7], 4) == -1",
            "assert binary_search([], 1) == -1",
        ],
    },
    {
        "name": "roman",
        "prompt": "Write a Python function `roman(n)` that converts an integer from 1 to 20 to a Roman "
                  "numeral and raises ValueError below 1. Reply with the function only, in one "
                  "```python block.",
        "tests": [
            "assert roman(4) == \"IV\"",
            "assert roman(19) == \"XIX\"",
            "assert roman(20) == \"XX\"",
            "try:\n    roman(0)\nexcept ValueError:\n    pass\nelse:\n    raise AssertionError",
        ],
    },
    {
        "name": "flatten_once",
        "prompt": "Write a Python function `flatten_once(items)` that flattens one level of nesting, "
                  "leaving non-list items as they are. Reply with the function only, in one "
                  "```python block.",
        "tests": [
            "assert flatten_once([1, [2, 3], 4]) == [1, 2, 3, 4]",
            "assert flatten_once([]) == []",
            "assert flatten_once([[1], [2]]) == [1, 2]",
        ],
    },
    {
        "name": "clamp",
        "prompt": "Write a Python function `clamp(value, low, high)` that raises ValueError when "
                  "low > high and otherwise returns value limited to the range. Reply with the function "
                  "only, in one ```python block.",
        "tests": [
            "assert clamp(5, 1, 3) == 3",
            "assert clamp(-5, 1, 3) == 1",
            "assert clamp(2, 1, 3) == 2",
            "try:\n    clamp(1, 3, 1)\nexcept ValueError:\n    pass\nelse:\n    raise AssertionError",
        ],
    },
    {
        "name": "parse_pairs",
        "prompt": "Write a Python function `parse_pairs(text)` for input like \"a=1;b=2\" that returns "
                  "a dict of str to int, and raises ValueError if a part has no \"=\" or a non-integer "
                  "value. Reply with the function only, in one ```python block.",
        "tests": [
            "assert parse_pairs(\"a=1;b=2\") == {\"a\": 1, \"b\": 2}",
            "try:\n    parse_pairs(\"a\")\nexcept ValueError:\n    pass\nelse:\n    raise AssertionError",
            "try:\n    parse_pairs(\"a=x\")\nexcept ValueError:\n    pass\nelse:\n    raise AssertionError",
        ],
    },
    {
        "name": "matrix_transpose",
        "prompt": "Write a Python function `transpose(matrix)` that returns the transpose of a list of "
                  "equal-length lists, and an empty list for an empty input. Reply with the function "
                  "only, in one ```python block.",
        "tests": [
            "assert transpose([[1, 2, 3], [4, 5, 6]]) == [[1, 4], [2, 5], [3, 6]]",
            "assert transpose([]) == []",
        ],
    },
    {
        "name": "deep_sum",
        "prompt": "Write a Python function `deep_sum(items)` that sums a nested list of numbers of any "
                  "depth, ignoring empty sublists. Reply with the function only, in one ```python block.",
        "tests": [
            "assert deep_sum([1, [2, [3, [4]]]]) == 10",
            "assert deep_sum([]) == 0",
            "assert deep_sum([[], [[]], 5]) == 5",
        ],
    },
    {
        "name": "iter_chunks",
        "prompt": "Write a Python function `iter_chunks(items, size)` that yields consecutive chunks of "
                  "at most `size` items and raises ValueError for size below 1. Reply with the function "
                  "only, in one ```python block.",
        "tests": [
            "assert list(iter_chunks([1,2,3,4,5], 2)) == [[1,2],[3,4],[5]]",
            "assert list(iter_chunks([], 3)) == []",
            "try:\n    list(iter_chunks([1], 0))\nexcept ValueError:\n    pass\nelse:\n    raise AssertionError",
        ],
    },
    {
        "name": "merge_dicts",
        "prompt": "Write a Python function `merge_dicts(a, b)` that returns a new dict with b overriding "
                  "a where keys collide, without modifying either input. Reply with the function only, "
                  "in one ```python block.",
        "tests": [
            "assert merge_dicts({\"x\": 1, \"y\": 2}, {\"y\": 3}) == {\"x\": 1, \"y\": 3}",
            "a = {\"k\": 1}; b = {}; merge_dicts(a, b); assert a == {\"k\": 1} and b == {}",
        ],
    },
    {
        "name": "safe_int",
        "prompt": "Write a Python function `safe_int(text, default=0)` that returns the integer a string "
                  "represents, or `default` when it does not represent one. Reply with the function only, "
                  "in one ```python block.",
        "tests": [
            "assert safe_int(\"42\") == 42",
            "assert safe_int(\"4.2\") == 0",
            "assert safe_int(\"abc\", -1) == -1",
        ],
    },
]

BLOCK = re.compile(r"```(?:python)?\s*(.*?)```", re.DOTALL)


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Current weather for a city",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}, "unit": {"type": "string"}},
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_numbers",
            "description": "Add two numbers",
            "parameters": {
                "type": "object",
                "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
                "required": ["a", "b"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "count_words",
            "description": "Count the words of a text",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        },
    },
]

# (prompt, expected tool name or None, argument checks)
TOOL_CASES = [
    ("What is the weather in Berlin?", "get_weather", {"city": lambda v: "berlin" in str(v).lower()}),
    ("Add 17 and 25.", "add_numbers", {"a": lambda v: float(v) == 17, "b": lambda v: float(v) == 25}),
    ("How many words are in 'one two three'?", "count_words", {"text": lambda v: str(v).strip("'\" ") == "one two three"}),
    ("Reply with the single word: hello. Do not call any function.", None, {}),
    ("Use the count_words tool on the text 'alpha beta gamma delta'.", "count_words", {"text": lambda v: len(str(v).split()) == 4}),
]


def ask_tools(port: int, prompt: str, tools) -> dict:
    body = json.dumps(
        {
            "model": "qwen4-35b-a3b",
            "messages": [{"role": "user", "content": prompt}],
            "tools": tools,
            "tool_choice": "auto",
            "temperature": 0,
            "max_tokens": 256,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.loads(response.read().decode("utf-8"))


def grade_tools(port: int) -> int:
    passed = 0
    for prompt, expected, checks in TOOL_CASES:
        answer = ask_tools(port, prompt, TOOLS)
        message = answer["choices"][0]["message"]
        calls = message.get("tool_calls") or []
        if expected is None:
            ok = not calls
            detail = "no call" if ok else f"called {calls[0]['function']['name']}"
        elif not calls:
            ok, detail = False, "no tool call"
        else:
            call = calls[0]["function"]
            name = call.get("name", "")
            if name != expected:
                ok, detail = False, f"called {name}, expected {expected}"
            else:
                try:
                    arguments = json.loads(call.get("arguments") or "{}")
                except json.JSONDecodeError as error:
                    arguments = {}
                    detail = f"arguments are not JSON: {error}"
                ok = all(check(arguments.get(key)) for key, check in checks.items())
                detail = f"{name}({arguments})"
        passed += 1 if ok else 0
        print(f"tool {prompt[:34]!r}: {'pass' if ok else 'FAIL'} ({detail})")
    print(f"tool-use score: {passed}/{len(TOOL_CASES)}")
    return passed


def ask(port: int, prompt: str, max_tokens: int = 700) -> str:
    body = json.dumps({
        "model": "qwen4-35b-a3b",
        "prompt": prompt,
        "max_tokens": max_tokens,
        "temperature": 0,
    }).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/completions",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.loads(response.read().decode("utf-8"))["choices"][0]["text"]


def extract(answer: str) -> str:
    match = BLOCK.search(answer)
    return match.group(1) if match else answer


def grade(task: dict, source: str, timeout: float) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as workdir:
        path = pathlib.Path(workdir) / "candidate.py"
        path.write_text(source, encoding="utf-8")
        runner = pathlib.Path(workdir) / "run.py"
        lines = ["from candidate import *"]
        for test in task["tests"]:
            lines.append(test)
        lines.append("print(\"ok\")")
        runner.write_text("\n".join(lines), encoding="utf-8")
        try:
            completed = subprocess.run(
                # Running the file (rather than -c or -I) puts its directory on sys.path, which is
                # what lets it import the candidate; -S keeps site-packages out of the child.
                [sys.executable, "-S", str(runner)],
                cwd=workdir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return False, f"timeout after {timeout}s"
        if completed.returncode != 0:
            return False, (completed.stderr.strip().splitlines() or ["failed"])[-1]
        return completed.stdout.strip().endswith("ok"), "passed"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--timeout", type=float, default=6.0)
    parser.add_argument("--tasks", type=int, default=len(TASKS))
    parser.add_argument("--mode", choices=("code", "tools", "both"), default="both")
    arguments = parser.parse_args()
    if arguments.mode in ("tools", "both"):
        grade_tools(arguments.port)
        if arguments.mode == "tools":
            return 0
    passed = 0
    chosen = TASKS[: arguments.tasks]
    for task in chosen:
        answer = ask(arguments.port, task["prompt"])
        source = extract(answer)
        ok, detail = grade(task, source, arguments.timeout)
        passed += 1 if ok else 0
        print(f"{task['name']}: {'pass' if ok else 'FAIL'} ({detail})")
        if not ok:
            print("  --- candidate ---")
            print("\n".join("  " + line for line in source.strip().splitlines()[:20]))
    print(f"score: {passed}/{len(chosen)}")
    return 0 if passed == len(chosen) else 1


if __name__ == "__main__":
    raise SystemExit(main())
