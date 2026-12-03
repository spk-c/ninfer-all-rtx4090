"""Offline profile and effective-engine checks for the live protocol suite."""
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from structured_profile import profile_arguments, validate_profile

BASE=["fixture.ninfer","--host","127.0.0.1","--port","8080",
      "--spec","dflash2","--max-context","196608","--kv-capacity","auto",
      "--kv-headroom-mib","1024","--host-cache-mib","24576",
      "--request-log-jsonl","production.jsonl","--model-id","qwen",
      "--max-concurrency","1","--kv-dtype","rk8v4","--draft-tokens","7",
      "--ngram-draft-tokens","24","--ngram-min-match","12",
      "--prefill-chunk","4096","--default-reasoning-effort","xhigh",
      "--default-thinking-budget","16384","--gdn-state-fp16",
      "--structured-output","--vision"]


def args(base=BASE,mode="dflash2",concurrency=1,artifact="fixture.ninfer"):
    return profile_arguments(base,artifact,port=18189,journal="isolated.jsonl",
                             mode=mode,concurrency=concurrency)


def test_profile_preserves_thinking_and_source():
    old=BASE[:]
    a=args()
    assert BASE==old
    for key,value in (("--max-context","196608"),("--kv-capacity","196608"),
                      ("--host-cache-mib","8192"),("--port","18189"),
                      ("--default-thinking-budget","16384"),
                      ("--default-reasoning-effort","xhigh"),
                      ("--model-id","structured-test"),
                      ("--request-log-jsonl","isolated.jsonl")):
        assert a[a.index(key)+1]==value
    assert "--kv-headroom-mib" not in a
    assert args(mode="dflash2-eager")==a+["--no-cuda-graph"]


@pytest.mark.parametrize("kwargs",[
    {"mode":"mtp"},{"concurrency":2},{"artifact":"other.ninfer"},
    {"base":BASE+["--adaptive-mtp"]},
    {"base":BASE+["--no-cuda-graph"]},
    {"base":["4096" if x=="16384" else x for x in BASE]},
    {"base":[x for x in BASE if x!="--gdn-state-fp16"]},
])
def test_bad_profiles_rejected(kwargs):
    with pytest.raises(ValueError):
        args(**kwargs)


def startup():
    return {"engine":{"max_context":196608,"kv_capacity":196608,
            "kv_cache":"rotated-k8g64-v4g32","prefill_chunk":4096,
            "max_concurrency":1,"speculative_backend":"dflash2",
            "speculative_draft_window":7,"ngram_draft_window":24,
            "ngram_min_match":12,"gdn_state_fp16":True,"cuda_graph":True,
            "mtp_policy":"fixed","structured_output":True,"vision":True,
            "context_cache":{"mode":"hybrid"}},
            "memory":{"host_cache_budget_bytes":8192<<20},
            "server":{"default_thinking_budget":16384,
                      "default_reasoning_effort":"xhigh"}}


@pytest.mark.parametrize("section,key,value",[
    ("engine","kv_capacity",204800),("engine","gdn_state_fp16",False),
    ("engine","cuda_graph",False),("engine","structured_output",False),
    ("engine","context_cache",{"mode":"legacy"}),
    ("memory","host_cache_budget_bytes",12288<<20),
    ("server","default_thinking_budget",8192),
])
def test_effective_profile_mismatch(section,key,value):
    s=startup()
    assert validate_profile(s,"dflash2")["kv_capacity"]==196608
    s[section][key]=value
    with pytest.raises(ValueError):
        validate_profile(s,"dflash2")


def test_eager_validation():
    s=startup()
    s["engine"]["cuda_graph"]=False
    assert not validate_profile(s,"dflash2-eager")["cuda_graph"]
