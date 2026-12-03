#!/usr/bin/env python3
"""Score loopback coding sessions with bounded edit and test tools."""

import argparse
import ast
from dataclasses import dataclass
import hashlib
import itertools
import json
import operator
from pathlib import Path
import time

import runner


FUNCTIONS = {
    "batches": ("items // size", "Return the number of batches of up to size items."),
    "remainder": ("items - size", "Return the number of items left after taking one batch."),
}
ORACLES = {
    "batches": lambda items, size: len(range(0, items, size)),
    "remainder": lambda items, size: max(0, items - size),
}
BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
COMPARE = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}


def compile_expression(source):
    """Interpret a single bounded integer return expression."""
    if not isinstance(source, str) or not 1 <= len(source) <= 160 or "\n" in source:
        raise ValueError("Supply one return expression of at most 160 characters.")

    def parse(node):
        if isinstance(node, ast.Name) and node.id in ("items", "size"):
            index = ("items", "size").index(node.id)
            return lambda args: args[index]
        if isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) <= 1024:
            return lambda _args: node.value
        if isinstance(node, ast.BinOp) and type(node.op) in BINARY:
            op, left, right = BINARY[type(node.op)], parse(node.left), parse(node.right)
            return lambda args: op(left(args), right(args))
        if isinstance(node, ast.IfExp):
            condition, yes, no = parse(node.test), parse(node.body), parse(node.orelse)
            return lambda args: yes(args) if condition(args) else no(args)
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in COMPARE:
            op = COMPARE[type(node.ops[0])]
            left, right = parse(node.left), parse(node.comparators[0])
            return lambda args: op(left(args), right(args))
        raise ValueError("Use items, size, integer constants, arithmetic or one comparison per condition.")

    return parse(ast.parse(source, mode="eval").body)


def tool(name, description, *arguments):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {
            "type": "object",
            "properties": {arg: {"type": "string"} for arg in arguments},
            "required": list(arguments), "additionalProperties": False,
        },
    }}


TOOLS = [
    tool("read_file", "Read the named fixture file.", "path"),
    tool("edit_return", "Replace a named function's return expression in batches.py.", "function", "expression"),
    tool("run_tests", "Run the fixture tests and show the first failure.", "function"),
]


@dataclass
class Project:
    reference: str

    def __post_init__(self):
        self.expressions = {name: expression for name, (expression, _) in FUNCTIONS.items()}
        self.verified = set()

    def test(self, name, *, scoring=False):
        expression = compile_expression(self.expressions[name])
        items = (*range(64), 255, 511, 4097) if scoring else (0, 1, 4, 7, 8)
        sizes = (*range(1, 32), 127) if scoring else (1, 2, 3, 5)
        cases = list(itertools.product(items, sizes))
        for args in cases:
            expected = ORACLES[name](*args)
            try:
                actual = expression(args)
            except ArithmeticError as error:
                return f"FAIL {name}{args}: {error}"
            if type(actual) is not int or actual != expected:
                return f"FAIL {name}{args}: got {actual}, expected {expected}"
        return f"PASS {name}: {len(cases)} cases"

    def call(self, name, args):
        if name == "read_file" and set(args) == {"path"}:
            if args["path"] == "batches.py":
                return "\n\n".join(
                    f'def {function}(items, size):\n    """{FUNCTIONS[function][1]}"""'
                    f"\n    return {expr}"
                    for function, expr in self.expressions.items()
                )
            if args["path"] == "reference.txt" and self.reference:
                return self.reference
        if name == "edit_return" and set(args) == {"function", "expression"}:
            function, expression = args["function"], args["expression"]
            if isinstance(function, str) and function in self.expressions:
                compile_expression(expression)
                self.expressions[function] = expression
                self.verified.discard(function)
                return f"Edited {function}."
        if name == "run_tests" and set(args) == {"function"}:
            function = args["function"]
            if isinstance(function, str) and function in self.expressions:
                result = self.test(function)
                if result.startswith("PASS"):
                    self.verified.add(function)
                return result
        return "Invalid tool or arguments."

    def solved(self, name):
        return name in self.verified and self.test(name, scoring=True).startswith("PASS")


class Session:
    def __init__(self, client, project, seed, task, max_turns):
        self.client, self.project, self.task = client, project, task
        self.seeds = itertools.count(seed)
        self.max_turns = max_turns
        self.history = [{"role": "system", "content": (
            "Work on the isolated batching fixture. Use the provided tools for reads, edits "
            "and tests. items is a nonnegative integer and size is positive. Allowed return "
            "expressions use items, size, integers, + - * // %, comparisons or conditional "
            "expressions. End each task with a short answer."
        )}]
        self.read_paths = set()
        self.tool_events = []

    def request(self, messages, tools, stage):
        result = self.client.request({"name": self.task}, {"tag": stage}, messages, tools, 4096,
                                     next(self.seeds), self.task)
        if result.status != "ok":
            raise RuntimeError(f"{self.task}/{stage}: {result.error}")
        return result

    def turn(self, prompt, stage, tools=TOOLS):
        self.history.append({"role": "user", "content": prompt})
        for _ in range(self.max_turns):
            result = self.request(self.history, tools, stage)
            self.history.append(result.assistant_message())
            if not result.tool_calls:
                if result.finish == "stop":
                    return result.content.strip()
                raise RuntimeError(f"{self.task}/{stage}: no complete answer ({result.finish})")
            for call in result.tool_calls:
                args = json.loads(call["arguments"])
                try:
                    output = self.project.call(call["name"], args)
                except (ValueError, SyntaxError) as error:
                    output = f"Invalid edit: {error}"
                if call["name"] == "read_file" and output != "Invalid tool or arguments.":
                    self.read_paths.add(args["path"])
                self.tool_events.append({"stage": stage, "name": call["name"], "arguments": args,
                                         "result_sha256": hashlib.sha256(output.encode()).hexdigest()})
                self.history.append({"role": "tool", "tool_call_id": call["id"], "content": output})
        raise RuntimeError(f"{self.task}/{stage}: tool turn budget exhausted")

    def compact(self):
        request = self.history + [{"role": "user", "content": (
            "Summarize the work, repository constraints and test results for continuing this session."
        )}]
        result = self.request(request, [], "compact")
        if result.finish != "stop" or not result.content.strip():
            raise RuntimeError(f"{self.task}: compaction did not produce a summary")
        self.history = self.history[:1] + [{"role": "user", "content":
            "Summary from the previous context:\n" + result.content}]


def run_task(client, name, reference, seed, max_turns):
    project = Project(reference)
    session = Session(client, project, seed, name, max_turns)
    start = time.perf_counter_ns()
    if name == "read":
        answer = session.turn(
            "Read batches.py and return the exact original return expression of batches. "
            "Reply only with the expression.", "review", TOOLS[:1])
        correct = answer.strip("`").strip() == FUNCTIONS["batches"][0]
    else:
        extra = "Read reference.txt before touching the code. " if name == "long" else ""
        session.turn(extra + "Inspect batches.py, fix only batches so it rounds up for nonempty "
                     "partial batches, then run its tests.", "first_edit")
        first = project.solved("batches")
        if name == "long":
            session.compact()
            project.verified.clear()
            session.turn("Fix remainder so it gives zero when fewer than size items are available. "
                         "Keep the batches fix and test both functions.", "second_edit")
        correct = first and project.solved("batches")
        if name == "long":
            correct = correct and "reference.txt" in session.read_paths and project.solved("remainder")
        else:
            correct = correct and project.expressions["remainder"] == FUNCTIONS["remainder"][0]
    correct = correct and "batches.py" in session.read_paths
    done = time.perf_counter_ns()
    return {"task": name, "correct": correct, "seed": seed, "sent_ns": start, "done_ns": done,
            "wall_s": (done - start) / 1e9, "expressions": project.expressions,
            "reads": sorted(session.read_paths), "tested": sorted(project.verified),
            "tool_events": session.tool_events}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--model-id", default="qwen3.8-27b")
    parser.add_argument("--task", choices=("read", "mixed", "long"), action="append", required=True)
    parser.add_argument("--reference", type=Path, help="Pinned public UTF-8 repository context for long.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-turns", type=int, default=10)
    parser.add_argument("--duration-seconds", type=int,
                        help="repeat task order until this task-admission window ends")
    args = parser.parse_args()
    if "long" in args.task and args.reference is None:
        parser.error("--reference is required for long")
    if args.max_turns < 1:
        parser.error("--max-turns must be positive")
    if args.duration_seconds is not None and not 1 <= args.duration_seconds <= 900:
        parser.error("--duration-seconds must be in 1..900")
    reference = args.reference.read_text(encoding="utf-8") if args.reference else ""
    args.out.mkdir(parents=True, exist_ok=False)
    runner.HOST, runner.PORT = "127.0.0.1", args.port
    runner.SAMPLING = {"temperature": 0.0, "top_p": 1.0, "top_k": 1}
    client = runner.ArmClient("scored", {"personas": {}, "actors": []}, args.model_id, args.out, 196608)
    config = {"task_order": args.task, "initial_seed": args.seed, "sampling": runner.SAMPLING,
              "max_turns": args.max_turns, "model": args.model_id, "port": args.port,
              "reference_sha256": hashlib.sha256(reference.encode("utf-8")).hexdigest()}
    (args.out / "scored-config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    success = True
    start_ns = time.perf_counter_ns()
    deadline_ns = (start_ns + args.duration_seconds * 1_000_000_000
                   if args.duration_seconds is not None else None)
    if deadline_ns is not None:
        # Keep individual stalled requests bounded; the parent also enforces a
        # whole-process deadline. No mid-task interruption on the normal window.
        runner.REQUEST_TIMEOUT_S = 120
        config["duration_seconds"] = args.duration_seconds
        config["request_timeout_s"] = runner.REQUEST_TIMEOUT_S
        (args.out / "scored-config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    order = itertools.cycle(args.task) if deadline_ns is not None else iter(args.task)
    with (args.out / "scores.jsonl").open("x", encoding="utf-8") as output:
        for index, name in enumerate(order):
            if deadline_ns is not None and time.perf_counter_ns() >= deadline_ns:
                break
            seed = args.seed + index * (3 * args.max_turns + 1)
            try:
                score = run_task(client, name, reference, seed, args.max_turns)
            except RuntimeError as error:
                score = {"task": name, "seed": seed, "correct": False, "error": str(error)}
            if deadline_ns is not None:
                score["within_window"] = score.get("done_ns", deadline_ns + 1) <= deadline_ns
            print(json.dumps(score), file=output, flush=True)
            success = success and score["correct"]
            if deadline_ns is not None and not score["correct"]:
                # Retain failure and stop rather than repeatedly retrying a broken arm.
                break
    if deadline_ns is not None:
        (args.out / "window.json").write_text(json.dumps({
            "start_ns": start_ns, "deadline_ns": deadline_ns, "end_ns": time.perf_counter_ns(),
            "duration_seconds": args.duration_seconds,
        }, indent=2), encoding="utf-8")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
