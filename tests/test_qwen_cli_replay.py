"""Offline semantic scoring and tool-boundary checks for the real CLI fixture."""
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from qwen_cli_replay import correct_answer,score_stream,make_settings

SQUARES="SQUARES = {"+",".join(f"{i}: {i*i}" for i in range(32))+"}"


@pytest.mark.parametrize("tag,answer,ok",[
    ("read","(value + 17) * 1",True),
    ("read","`(value + 17) * 1`",True),
    ("read","value + 17",False),
    ("read","__import__('os').system('x')",False),
    ("generate",SQUARES,True),
    ("repeat",SQUARES,True),
    ("generate","SQUARES={i:i*i for i in range(32)}",False),
    ("generate",SQUARES+"\nprint(SQUARES)",False),
    ("generate",SQUARES.replace("31: 961","30: 900"),False),
    ("generate",SQUARES.replace("0: 0","False: 0"),False),
    ("generate",SQUARES.replace("31: 961","31: 962"),False),
])
def test_answer(tag,answer,ok):
    assert correct_answer(tag,answer)==ok


def stream(project):
    return [{"type":"assistant","session_id":"fixture","message":{"content":[{
        "type":"tool_use","id":"call_x","name":"read_file","input":{"file_path":str(project/"records.py")}}]}},
        {"type":"user","session_id":"fixture","message":{"content":[{
        "type":"tool_result","tool_use_id":"call_x","is_error":False,
        "content":"def record_0017(value):\n    return (value + 17) * 1"}]}},
        {"type":"result","subtype":"success","session_id":"fixture","is_error":False,
         "result":"(value + 17) * 1","permission_denials":[]}]


def test_valid_read(tmp_path):
    assert score_stream(stream(tmp_path),"read",tmp_path)["correct"]


@pytest.mark.parametrize("case",["path","tool","id","error","session","duplicate","permission","answer"])
def test_invalid_read(tmp_path,case):
    s=stream(tmp_path)
    call=s[0]["message"]["content"][0]
    result=s[1]["message"]["content"][0]
    if case=="path":call["input"]["file_path"]=str(tmp_path.parent/"records.py")
    if case=="tool":call["name"]="run_shell_command"
    if case=="id":result["tool_use_id"]="other"
    if case=="error":result["is_error"]=True
    if case=="session":s[0]["session_id"]="other"
    if case=="duplicate":s.append(s[-1].copy())
    if case=="permission":s[-1]["permission_denials"]=[{}]
    if case=="answer":s[-1]["result"]="value"
    assert not score_stream(s,"read",tmp_path)["correct"]


def test_generate_refuses_tools(tmp_path):
    s=stream(tmp_path)
    s[-1]["result"]=SQUARES
    assert not score_stream(s,"generate",tmp_path)["correct"]
    assert score_stream(s[-1:],"generate",tmp_path)["correct"]


def test_local_read_only_settings():
    settings=make_settings("fixture",18589)
    assert settings["mcpServers"]=={}
    assert settings["tools"]["core"]==["read_file"]
    assert settings["modelProviders"]["openai"][0]["baseUrl"]=="http://127.0.0.1:18589/v1"
    assert settings["telemetry"]["enabled"] is False


def test_cli_bundle_changes_detected(tmp_path):
    from qwen_cli_replay import cli_manifest
    entry=tmp_path/"cli-entry.js"
    entry.write_text("entry")
    (tmp_path/"cli.js").write_text("implementation")
    (tmp_path/"package.json").write_text("{}")
    with pytest.raises(ValueError,match="incomplete"):
        cli_manifest(entry)
    chunks=tmp_path/"chunks"
    chunks.mkdir()
    chunk=chunks/"chunk-a.js"
    chunk.write_text("old")
    original=cli_manifest(entry)
    assert len(original["files"])==4
    assert original==cli_manifest(entry)
    chunk.write_text("new")
    assert original!=cli_manifest(entry)


def test_cli_help_preflight():
    from qwen_cli_replay import check_cli_help,REQUIRED_CLI_FLAGS
    text=" ".join(REQUIRED_CLI_FLAGS)+" [stream-json]"
    check_cli_help(text)
    with pytest.raises(ValueError,match="required options"):
        check_cli_help(text.replace("--resume",""))
    with pytest.raises(ValueError,match="required options"):
        check_cli_help(text.replace("stream-json",""))


def test_cli_timeout_targets_only_owned_process(monkeypatch,tmp_path):
    import qwen_cli_replay as replay
    calls=[]
    class Process:
        pid=12345
        returncode=None
        def poll(self):
            return self.returncode
        def wait(self,timeout):
            if self.returncode is None:
                raise replay.sp.TimeoutExpired("node",timeout)
            return self.returncode
    proc=Process()
    monkeypatch.setattr(replay.sp,"Popen",lambda *a,**k:proc)
    monkeypatch.setattr(replay.sp,"CREATE_NO_WINDOW",0,raising=False)
    def kill(cmd,**kwargs):
        calls.append(cmd)
        proc.returncode=1
    monkeypatch.setattr(replay.sp,"run",kill)
    with pytest.raises(replay.sp.TimeoutExpired):
        replay.run_cli(["node"],cwd=tmp_path,env={},stdout=None,stderr=None,timeout=1)
    assert calls==[["taskkill","/PID","12345","/T","/F"]]
