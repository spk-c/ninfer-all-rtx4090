from pathlib import Path
import os as _os, sys as _sys
_repo = Path(__file__).resolve().parents[2]
_sys.path.insert(0, str(_repo))
import subprocess,os,json,re
root=_repo
(root / "atomicchat-adapter").mkdir(exist_ok=True)
apps=root/"build-rank1-sm89"/"apps"
model=Path(_os.environ.get("NINFER_RANK1_MODELS", root / "models")).resolve()/"Inkling-2-Mini-GSQ-RCO-IQ3S-Rank1-EXPERIMENTAL.ninfer"
env=dict(os.environ)
env["PATH"]=_os.pathsep.join(filter(None, [_os.environ.get("NINFER_RANK1_EXTRA_PATH"), env["PATH"]]))
results={}
for context in (131072,196608,262144):
    cmd=[str(apps/"ninfer.exe"),str(model),"--max-context",str(context),"--kv-dtype","rk8v4","--expert-residency","device","--spec","dflash2","--draft-tokens","7","--draft-min-p","0.5","--greedy","--max-new","32","--prompt","Return the number 42."]
    p=subprocess.run(cmd,cwd=apps,env=env,capture_output=True,timeout=100)
    log=(p.stderr+p.stdout).decode("utf-8",errors="replace")
    (root/"atomicchat-adapter"/f"capacity-{context}.log").write_text(log,encoding="utf-8")
    def metric(key):
        m=re.search(r"summary\s+"+key+r"\s+([^\r\n]+)",log)
        return m.group(1).strip() if m else None
    results[str(context)]={"exit_code":p.returncode,"max_context":metric("max context"),"kv_capacity":metric("KV capacity"),"prompt":metric("prompt tokens"),"generated":metric("generated tokens"),"free_after_startup":metric("free after startup"),"planned_total":metric("planned device total"),"kv_payload":metric("kv cache payload")}
    if p.returncode:results[str(context)]["error"]=log[-1800:]
    print(context,json.dumps(results[str(context)]),flush=True)
    (root/"atomicchat-adapter"/"capacity.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
