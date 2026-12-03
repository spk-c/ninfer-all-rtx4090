"""Isolated real Qwen Code read/generate/resume qualification on Windows.

Use a fresh profile and synthetic project per arm. No shell, edit tools, MCP,
or generated code execution. The caller supplies the CLI entry and frozen
launcher JSON. This is a short read-only CLI test, not a 15-minute replay.
"""
import argparse
import ast
import hashlib
import json
import re
import os
from pathlib import Path
import shutil
import subprocess as sp
import time
from urllib.request import urlopen
import uuid

from adaptive_replay import arm_arguments, arg_value, require_window, engine_identity
from graph_budget_replay import available_host_mib, require_host_headroom
from roadmap_build_replay import binary_manifest, board_min, HOST_MIB, KV_CAPACITY, BOARD_FLOOR
from fused_copy_replay import digest, FATAL
from cli_request_capture import start_capture

PROMPTS=(
    ("read","Use the read_file tool to read records.py, then report the exact arithmetic expression in record_0017. Do not execute code or use any other tool. Give only the expression."),
    ("generate","Without using tools, output Python code assigning SQUARES a literal dictionary mapping every integer 0 through 31 to its square. One pair per line, all 32 entries explicitly, no comprehension. Only code, no fences."),
    ("repeat","Generate that same SQUARES literal again from the formula, exactly 32 entries, no tools. Only code, no fences."),
)


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def correct_answer(tag, answer):
    # Parse, never evaluate or execute generated source. Permit plain text or
    # a single surrounding Markdown code fence/backtick wrapper.
    if not isinstance(answer,str) or len(answer)>16384:
        return False
    answer=answer.strip()
    if answer.startswith("```") and answer.endswith("```"):
        lines=answer.splitlines()
        if len(lines)<3 or lines[0] not in ("```","```python","```py") or lines[-1]!="```":
            return False
        answer="\n".join(lines[1:-1])
    try:
        if tag=="read":
            actual=ast.parse(answer.strip("`").strip(),mode="eval").body
            expected=ast.parse("(value + 17) * 1",mode="eval").body
            return ast.dump(actual)==ast.dump(expected)
        if tag not in ("generate","repeat"):
            return False
        body=ast.parse(answer).body
        if len(body)!=1 or not isinstance(body[0],ast.Assign):
            return False
        stmt=body[0]
        if (len(stmt.targets)!=1 or not isinstance(stmt.targets[0],ast.Name) or
                stmt.targets[0].id!="SQUARES" or not isinstance(stmt.value,ast.Dict)):
            return False
        d=stmt.value
        return (len(d.keys)==len(d.values)==32 and
                all(isinstance(k,ast.Constant) and type(k.value) is int and
                    isinstance(v,ast.Constant) and type(v.value) is int
                    for k,v in zip(d.keys,d.values)) and
                {k.value:v.value for k,v in zip(d.keys,d.values)}=={i:i*i for i in range(32)})
    except (SyntaxError,ValueError,TypeError):
        return False


def score_stream(events, tag, project):
    terminals=[x for x in events if x.get("type")=="result"]
    def blocks(event):
        content=event.get("message",{}).get("content",[])
        return [c for c in content if isinstance(c,dict)] if isinstance(content,list) else []
    calls=[c for x in events if x.get("type")=="assistant"
           for c in blocks(x) if c.get("type")=="tool_use"]
    results=[c for x in events if x.get("type")=="user"
             for c in blocks(x) if c.get("type")=="tool_result"]
    ok=len(terminals)==1 and terminals[0].get("subtype")=="success" and terminals[0].get("is_error") is False
    terminal=terminals[0] if len(terminals)==1 else {}
    ids={x.get("session_id") for x in events if x.get("session_id")}
    correct_tool=False
    if tag=="read" and len(calls)==len(results)==1:
        call,result=calls[0],results[0]
        try:
            path=Path(call["input"]["file_path"])
            if not path.is_absolute():path=project/path
            correct_tool=(call["name"]=="read_file" and path.resolve()==(project/"records.py").resolve()
                          and call["id"]==result["tool_use_id"] and result.get("is_error") is False
                          and "def record_0017" in result["content"]
                          and "return (value + 17) * 1" in result["content"])
        except (KeyError,TypeError,ValueError,OSError):
            correct_tool=False
    elif tag in ("generate","repeat"):
        correct_tool=not calls and not results
    answer_ok=correct_answer(tag,terminal.get("result"))
    return {"tag":tag,"correct":bool(ok and correct_tool and answer_ok and len(ids)==1
                                   and not terminal.get("permission_denials")),
            "answer_correct":answer_ok,"tools_correct":correct_tool,"tool_calls":len(calls),
            "terminal_success":ok,"session_id":next(iter(ids)) if len(ids)==1 else None}


def make_settings(model,port):
    return {"$version":4,"security":{"auth":{"selectedType":"openai"},"folderTrust":{"enabled":False}},
        "model":{"name":model,"reasoningEffort":"xhigh","maxSessionTurns":8,"maxToolCalls":4},
        "modelProviders":{"openai":[{"id":model,"name":"Local benchmark","envKey":"ROADMAP_LOCAL_API_KEY",
            "baseUrl":f"http://127.0.0.1:{port}/v1","generationConfig":{"contextWindowSize":196608,
            "timeout":90000,"streamIdleTimeoutMs":90000,"maxRetries":0,"schemaCompliance":"openapi_30",
            "samplingParams":{"temperature":0},"customHeaders":{"X-NInfer-Draft-Session":"${session_id}"}}}]},
        "outboundCorrelation":{"allowDynamicHeaderValues":True},
        "general":{"enableAutoUpdate":False,"batchAutoCollect":False},"telemetry":{"enabled":False},
        "memory":{"enableManagedAutoMemory":False,"enableManagedAutoDream":False,"enableAutoSkill":False},
        "context":{"autoCompactThreshold":0.1},
        "tools":{"core":["read_file"],"truncateToolOutputThreshold":-1,"truncateToolOutputLines":-1,
                 "lspEnabled":False},"mcpServers":{}}


REQUIRED_CLI_FLAGS=(
    "--model","--approval-mode","--core-tools","--max-session-turns",
    "--max-wall-time","--output-format","--telemetry","--advisor",
    "--session-id","--resume",
)


def cli_manifest(entry):
    """Fingerprint the bundled JS implementation, not just its bin wrapper.

    Does not claim to pin every external dependency or OS binary.
    """
    base=entry.parent
    files=[entry,base/"cli.js",base/"package.json",*sorted((base/"chunks").rglob("*.js"))]
    if len(files)<4 or any(not p.is_file() for p in files):
        raise ValueError("incomplete Qwen Code bundle")
    hashes={p.relative_to(base).as_posix():digest(p) for p in files}
    payload=json.dumps(hashes,sort_keys=True,separators=(",",":")).encode()
    return {"files":hashes,"bundle_sha256":hashlib.sha256(payload).hexdigest()}


def check_cli_help(help_text):
    flags=set(re.findall(r"--[a-z][a-z0-9-]*",help_text))
    missing=sorted(set(REQUIRED_CLI_FLAGS)-flags)
    if missing or "stream-json" not in help_text:
        raise ValueError("CLI help does not advertise required options: "+", ".join(missing))


def run_cli(cmd, *, cwd, env, stdout, stderr, timeout):
    # The Windows bin wrapper may spawn a child Node.js process. Kill only
    # this invocation's process tree on timeout, not unrelated Node agents.
    proc=sp.Popen(cmd,cwd=cwd,env=env,stdin=sp.DEVNULL,stdout=stdout,stderr=stderr,
                  creationflags=sp.CREATE_NO_WINDOW)
    try:
        return proc.wait(timeout=timeout)
    except sp.TimeoutExpired:
        if proc.poll() is None:
            try:
                sp.run(["taskkill","/PID",str(proc.pid),"/T","/F"],
                       stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=10,check=True)
            finally:
                stop(proc)
        raise


def stop(proc):
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:proc.wait(timeout=20)
        except sp.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)


def run(cfg,exe,cli,d,port,rep,capture_port=None):
    if capture_port is not None:
        require_window(capture_port)
    require_window(port)
    require_host_headroom(available_host_mib(),HOST_MIB)
    d.mkdir()
    home,project,runtime=(d/name for name in ("qwen-home","project","qwen-runtime"))
    for path in (home,project,runtime):path.mkdir()
    fixture="\n".join(f"def record_{i:04d}(value: int) -> int:\n    return (value + {i}) * {i%17+1}  # synthetic fixture {i:04d}" for i in range(600))+"\n"
    source=project/"records.py"
    source.write_text(fixture,encoding="utf-8")
    (project/"README.md").write_text("Synthetic read-only benchmark.\n",encoding="utf-8")
    syssettings=d/"system.json"
    syssettings.write_text("{}")
    journal=d/"journal.jsonl"
    launch=arm_arguments(cfg["Arguments"],adaptive=False,host_mib=HOST_MIB,
                         kv_capacity=KV_CAPACITY,port=port,journal=journal)
    model=arg_value(launch,"--model-id")
    client_port=port if capture_port is None else capture_port
    settings=make_settings(model,client_port)
    (home/"settings.json").write_text(json.dumps(settings,indent=2),encoding="utf-8")
    # Also isolate the ordinary OS home/settings lookup for older CLI builds.
    user_home=d/"user-home"
    fallback=user_home/".qwen"
    fallback.mkdir(parents=True)
    (fallback/"settings.json").write_text(json.dumps(settings,indent=2),encoding="utf-8")
    for name in ("AppData/Roaming","AppData/Local","Temp"):
        (user_home/name).mkdir(parents=True)
    env={k:v for k,v in os.environ.items() if k.upper() in {
        "PATH","SYSTEMROOT","WINDIR","COMSPEC","PATHEXT","TEMP","TMP","USERPROFILE",
        "HOMEDRIVE","HOMEPATH","LOCALAPPDATA","APPDATA","PROGRAMDATA","SYSTEMDRIVE",
        "NUMBER_OF_PROCESSORS","PROCESSOR_ARCHITECTURE","OS"}}
    env.update(HOME=str(user_home),USERPROFILE=str(user_home),
        HOMEDRIVE=user_home.drive,HOMEPATH=str(user_home)[len(user_home.drive):],
        APPDATA=str(user_home/"AppData/Roaming"),LOCALAPPDATA=str(user_home/"AppData/Local"),
        TEMP=str(user_home/"Temp"),TMP=str(user_home/"Temp"),
        QWEN_HOME=str(home),QWEN_RUNTIME_DIR=str(runtime),
        QWEN_CODE_SYSTEM_SETTINGS_PATH=str(syssettings),QWEN_CODE_SYSTEM_DEFAULTS_PATH=str(syssettings),
        ROADMAP_LOCAL_API_KEY="local-benchmark-only",OPENAI_API_KEY="local-benchmark-only",
        OPENAI_BASE_URL=f"http://127.0.0.1:{client_port}/v1",NO_PROXY="127.0.0.1,localhost",
        QWEN_CODE_MODELS_DEV="0",QWEN_CODE_MODELS_DEV_REFRESH="0",CI="true")
    node=shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is required")
    with (d/"cli-help.txt").open("xb") as stdout,(d/"cli-help.stderr.log").open("xb") as stderr:
        status=run_cli([node,str(cli),"--help"],cwd=project,env=env,
                       stdout=stdout,stderr=stderr,timeout=30)
    if status!=0:
        raise RuntimeError("CLI help preflight failed")
    check_cli_help((d/"cli-help.txt").read_text(encoding="utf-8-sig"))
    server_env={k:v for k,v in os.environ.items() if not k.startswith(
        ("NINFER_EXPERIMENTAL_","NINFER_SHARED_PREFILL_","NINFER_HYBRID_","NINFER_DIAGNOSTIC_",
         "NINFER_CACHE_TRACE_","NINFER_TARGET_TRACE","NINFER_PROMPT_"))}
    server_env.update(NINFER_PREFILL_ALIGN="1",NINFER_KV_COPY_TRACE="0")
    manifest={"binary":binary_manifest(exe),"cli_sha256":digest(cli),"fixture_sha256":digest(source),
              "args":launch,"settings":settings,"rep":rep}
    (d/"meta.json").write_text(json.dumps(manifest,indent=2))
    gpu="timestamp,temperature.gpu,clocks.current.sm,clocks.current.memory,power.limit,power.draw,memory.used,memory.free,utilization.gpu"
    scores=[]
    proc=monitor=capture=None
    with (d/"server.log").open("xb") as log,(d/"gpu.csv").open("xb") as gpu_log:
        try:
            monitor=sp.Popen(["nvidia-smi","--query-gpu="+gpu,"--format=csv","-lms","250"],
                             stdout=gpu_log,stderr=sp.STDOUT,creationflags=sp.CREATE_NO_WINDOW)
            proc=sp.Popen([str(exe),*launch],cwd=exe.parent,env=server_env,stdout=log,
                          stderr=sp.STDOUT,creationflags=sp.CREATE_NO_WINDOW)
            deadline=time.monotonic()+120
            while time.monotonic()<deadline and proc.poll() is None:
                try:
                    with urlopen(f"http://127.0.0.1:{port}/health",timeout=1) as response:
                        if json.load(response).get("status")=="ok":break
                except (OSError,ValueError):pass
                time.sleep(.25)
            else:raise RuntimeError("server not ready")
            start=rows(journal)[0]
            identity=engine_identity(start,adaptive=False,host_mib=HOST_MIB,kv_capacity=KV_CAPACITY)
            if start["memory"]["available_after_startup_bytes"]<BOARD_FLOOR*2**20:
                raise RuntimeError("startup board reserve below floor")
            if capture_port is not None:
                capture=start_capture(capture_port,port,d/"captured-requests")
            sid=str(uuid.uuid4())
            common=[node,str(cli),"--model",model,"--approval-mode","plan",
                    "--core-tools","read_file","--max-session-turns","8","--max-wall-time","100",
                    "--output-format","stream-json","--telemetry=false","--advisor","off"]
            count=0
            for index,(tag,prompt) in enumerate(PROMPTS):
                path=d/f"{tag}.stdout.jsonl"
                cmd=common+(["--session-id",sid] if index==0 else ["--resume",sid])+["-p",prompt]
                began=time.monotonic()
                with path.open("xb") as stdout,(d/f"{tag}.stderr.log").open("xb") as stderr:
                    status=run_cli(cmd,cwd=project,env=env,stdout=stdout,stderr=stderr,timeout=110)
                wall=time.monotonic()-began
                score=score_stream(rows(path),tag,project)
                terminal=[x for x in rows(journal) if x["event"] in
                          ("request_done","request_error","request_rejected")]
                fresh=terminal[count:]
                count=len(terminal)
                score.update(wall_s=wall,exit_status=status,requests=len(fresh),
                             server_pass=bool(fresh and all(x["event"]=="request_done" and
                               x["server_instance_id"]==start["server_instance_id"] for x in fresh)))
                score["correct"] &= status==0 and score["server_pass"] and score["session_id"]==sid
                scores.append(score)
                (d/"scores.json").write_text(json.dumps(scores,indent=2))
                print(tag,score["correct"],wall,flush=True)
                if not score["correct"]:break
        finally:
            if capture is not None:
                capture.shutdown()
                capture.server_close()
            stop(proc)
            stop(monitor)
    fatal=[x for x in FATAL if x in (d/"server.log").read_text(encoding="utf-8",errors="replace").lower()]
    reserve=board_min(d/"gpu.csv")
    terminal=[x for x in rows(journal) if x["event"] in ("request_done","request_error","request_rejected")]
    captured_count=None if capture is None else capture.sequence
    result={"captured_requests":captured_count,
            "scores":scores,"correct_tasks":sum(x["correct"] for x in scores),
            "wall_s":sum(x["wall_s"] for x in scores),"engine_comparison":identity,
            "minimum_board_free_mib":reserve,"fatal_diagnostics":fatal,"requests":len(terminal),
            "max_prompt_tokens":max((x.get("result",{}).get("prompt_tokens",0) for x in terminal),default=0),
            "pass":len(scores)==3 and all(x["correct"] for x in scores) and not fatal and
                   reserve>=BOARD_FLOOR and digest(source)==manifest["fixture_sha256"] and
                   len(terminal)==sum(x["requests"] for x in scores) and
                   (captured_count is None or captured_count==len(terminal))}
    (d/"result.json").write_text(json.dumps(result,indent=2))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--launcher",type=Path,required=True)
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--cli",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--rep",type=int,choices=range(5),default=0)
    p.add_argument("--port",type=int,default=18589)
    p.add_argument("--capture-port",type=int,help="opt-in capture of synthetic CLI request bodies on a separate loopback port")
    a=p.parse_args()
    if os.name!="nt" or not 1024<=a.port<=65535:p.error("native Windows required")
    if a.capture_port is not None and (not 1024<=a.capture_port<=65535 or a.capture_port==a.port):
        p.error("capture requires a different unprivileged loopback port")
    cfg=json.loads(a.launcher.read_text(encoding="utf-8-sig"))
    binaries={"control":Path(cfg["Executable"]).resolve(strict=True),
              "candidate":a.candidate.resolve(strict=True)}
    root=Path(__file__).resolve().parents[2]
    if binaries["candidate"]!=(root/"build/roadmap-sm89/portable/ninfer-serve.exe").resolve():
        p.error("candidate must be the isolated development build")
    cli=a.cli.resolve(strict=True)
    version=json.loads((cli.parent/"package.json").read_text())["version"]
    package_hash=digest(cli.parent/"package.json")
    bundle=cli_manifest(cli)
    node=shutil.which("node")
    if not node:p.error("Node.js is required")
    node_version=sp.check_output([node,"--version"],text=True,timeout=10).strip()
    manifests={k:binary_manifest(v) for k,v in binaries.items()}
    if manifests["control"]==manifests["candidate"]:p.error("identical binaries")
    out=a.out.resolve()
    require_window(a.port)
    require_host_headroom(available_host_mib(),HOST_MIB)
    out.mkdir(parents=True,exist_ok=False)
    cli_hash=digest(cli)
    order=("control","candidate") if a.rep%2==0 else ("candidate","control")
    (out/"config.json").write_text(json.dumps({"cli":str(cli),"cli_version":version,
        "cli_sha256":cli_hash,"cli_package_sha256":package_hash,
        "cli_bundle":bundle,"node_version":node_version,
        "binaries":manifests,"order":order,"rep":a.rep,
        "launcher_sha256":digest(a.launcher),"host_mib":HOST_MIB,"physical_kv":KV_CAPACITY,
        "capture_port":a.capture_port},indent=2))
    result={"arms":{}}
    try:
        for name in order:
            if (digest(cli)!=cli_hash or digest(cli.parent/"package.json")!=package_hash
                    or cli_manifest(cli)!=bundle or
                    binary_manifest(binaries[name])!=manifests[name]):
                raise RuntimeError("binary or CLI changed during replay")
            print(name,flush=True)
            result["arms"][name]=run(cfg,binaries[name],cli,out/name,a.port,a.rep,a.capture_port)
            (out/"result.json").write_text(json.dumps(result,indent=2))
            if cli_manifest(cli)!=bundle or binary_manifest(binaries[name])!=manifests[name]:
                raise RuntimeError("binary or CLI changed during arm")
        x,y=(result["arms"][k] for k in ("control","candidate"))
        result["functional_pass"]=bool(x["pass"] and y["pass"] and
                                       x["engine_comparison"]==y["engine_comparison"])
    except (RuntimeError,ValueError,OSError,sp.SubprocessError) as exc:
        result["error"]=str(exc)
        print("aborted:",str(exc),flush=True)
    finally:
        (out/"result.json").write_text(json.dumps(result,indent=2))
    return 0 if result.get("functional_pass") else 1


if __name__=="__main__":
    raise SystemExit(main())
