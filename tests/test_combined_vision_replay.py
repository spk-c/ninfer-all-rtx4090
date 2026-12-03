from pathlib import Path
import copy
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from combined_vision_replay import qualify, PROMPT, OUTPUT


def arm():
    return {"text":[{"output_sha256":"abc","prompt_tokens":PROMPT,
                     "output_tokens":OUTPUT} for _ in range(2)],
            "images":[{"content":c,"usage":{"prompt_tokens":n,"completion_tokens":2}}
                      for c,n in (("RED",285),("GREEN",2069),("BLUE",8189))],
            "startup":{"kv_capacity":PROMPT+OUTPUT},"pass":True,
            "minimum_board_free_mib":1024,"fatal_diagnostics":[]}


def test_matched():
    a=arm()
    assert qualify(a,copy.deepcopy(a))["functional_pass"]


@pytest.mark.parametrize("kind",["hash","usage","capacity","safety","failed","fatal","nan"])
def test_reject(kind):
    a,b=arm(),arm()
    if kind=="hash":b["text"][1]["output_sha256"]="def"
    if kind=="usage":b["images"][1]["usage"]["prompt_tokens"]=1
    if kind=="capacity":b["startup"]["kv_capacity"]+=64
    if kind=="safety":b["minimum_board_free_mib"]=767
    if kind=="failed":b["pass"]=False
    if kind=="fatal":b["fatal_diagnostics"]=["cuda error"]
    if kind=="nan":b["minimum_board_free_mib"]=float("nan")
    assert not qualify(a,b)["functional_pass"]


def test_incomplete():
    a,b=arm(),arm()
    b["images"].pop()
    with pytest.raises(ValueError,match="coverage"):
        qualify(a,b)


def test_http_error_is_preserved_as_failed_arm():
    a,b=arm(),arm()
    a["text"].pop()
    a["http_error"]={"status":429,"body":"context cache exhausted"}
    a["pass"]=False
    result=qualify(a,b)
    assert not result["functional_pass"]
    assert result["http_errors"]=={"control":a["http_error"]}
    assert result["same_capacity"]


def qualified_arm():
    a=arm()
    a["text"][0]["cached_tokens"]=0
    a["text"][1]["cached_tokens"]=188416
    for image in a["images"]:
        image.update(correct=True,finish="stop",vision_overlay={"windows":1})
    return a


def test_single_arm_reference():
    from combined_vision_replay import qualify_arm
    result=qualify_arm(qualified_arm(),"abc")
    assert result["pass"]
    assert result["reuse_fraction"]==pytest.approx(188416/PROMPT)


@pytest.mark.parametrize("kind",["reference","cold_hash","count","image","overlay","reuse","http","reserve"])
def test_single_arm_reject(kind):
    from combined_vision_replay import qualify_arm
    a=qualified_arm()
    expected="abc"
    if kind=="reference":expected="def"
    if kind=="cold_hash":a["text"][0]["output_sha256"]="def"
    if kind=="count":a["text"][0]["output_tokens"]=OUTPUT-1
    if kind=="image":a["images"][1]["correct"]=False
    if kind=="overlay":a["images"][1]["vision_overlay"]["windows"]=0
    if kind=="reuse":a["text"][1]["cached_tokens"]=0
    if kind=="http":a["http_error"]={"status":429}
    if kind=="reserve":a["minimum_board_free_mib"]=767
    assert not qualify_arm(a,expected)["pass"]
