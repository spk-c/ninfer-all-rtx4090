"""Use the fixed 196K Qwen profile for the existing live protocol fixture."""
import json
from pathlib import Path

from adaptive_replay import arg_value, arm_arguments, engine_identity
from graph_budget_replay import available_host_mib, require_host_headroom

HOST_MIB = 8192
CAPACITY = 196608


def profile_arguments(base, artifact, *, port, journal, mode, concurrency):
    if mode not in ("dflash2", "dflash2-eager") or concurrency != 1:
        raise ValueError("the qualified fixed profile is DFlash2 C1 only")
    if Path(base[0]).resolve() != Path(artifact).resolve():
        raise ValueError("artifact differs from the frozen launcher")
    args = arm_arguments(base, adaptive=False, host_mib=HOST_MIB,
                         kv_capacity=CAPACITY, port=port, journal=journal)
    for name, value in {
        "--max-context": "196608", "--max-concurrency": "1",
        "--kv-dtype": "rk8v4", "--draft-tokens": "7",
        "--ngram-draft-tokens": "24", "--ngram-min-match": "12",
        "--prefill-chunk": "4096", "--default-reasoning-effort": "xhigh",
        "--default-thinking-budget": "16384",
    }.items():
        if arg_value(args, name) != value:
            raise ValueError("unexpected launcher option: " + name)
    for flag in ("--gdn-state-fp16", "--structured-output", "--vision"):
        if flag not in args:
            raise ValueError("required profile option absent: " + flag)
    arg_value(args, "--model-id")
    args[args.index("--model-id") + 1] = "structured-test"
    if "--no-cuda-graph" in args:
        raise ValueError("expected graph-enabled reference launcher")
    if mode.endswith("eager"):
        args.append("--no-cuda-graph")
    return args


def validate_profile(start, mode):
    identity = engine_identity(start, adaptive=False, host_mib=HOST_MIB,
                               kv_capacity=CAPACITY)
    expected = {"max_context":CAPACITY,"kv_capacity":CAPACITY,
                "kv_cache":"rotated-k8g64-v4g32","prefill_chunk":4096,
                "max_concurrency":1,"speculative_backend":"dflash2",
                "speculative_draft_window":7,"ngram_draft_window":24,
                "ngram_min_match":12,"gdn_state_fp16":True,
                "cuda_graph":not mode.endswith("eager")}
    if identity != expected:
        raise ValueError("effective 196K engine differs from requested profile")
    engine = start["engine"]
    if not engine["structured_output"] or not engine["vision"]:
        raise ValueError("structured output or vision missing")
    if engine["context_cache"]["mode"] != "hybrid":
        raise ValueError("hybrid context cache missing")
    server = start["server"]
    if (server["default_thinking_budget"] != 16384 or
            server["default_reasoning_effort"] != "xhigh"):
        raise ValueError("default thinking policy changed")
    return identity


def read_start(journal, mode):
    with Path(journal).open(encoding="utf-8-sig") as f:
        start = json.loads(next(f))
    require_host_headroom(available_host_mib(), 0, reserve_mib=2048)
    return validate_profile(start, mode)
