"""Local synthetic long-context retrieval and real prefill qualification.
Not a general long-context or coding benchmark. Never runs generated code.
"""
from pathlib import Path
import os as _os, sys as _sys
_repo = Path(__file__).resolve().parents[2]
_sys.path.insert(0, str(_repo))
import subprocess,json,time,urllib.request,urllib.error,random,re
root=_repo
(root / "atomicchat-adapter").mkdir(exist_ok=True)
script=Path(_os.environ.get("NINFER_RANK1_LAUNCHER", root / "Start-Inkling2-GSQ-RCO-Rank1-RTX4090-Experimental.ps1")).resolve()
logdir=root/"atomicchat-adapter"
port=8082
url=f"http://127.0.0.1:{port}"
model="inkling2-gsq-rco-rank1-experimental"
results={}
def save(): (logdir/"long-context-ab.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
def call(path,data=None,timeout=60):
    r=urllib.request.Request(url+path,data=None if data is None else json.dumps(data).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(r,timeout=timeout) as f:return json.load(f)
try:call("/v1/models",timeout=1)
except (OSError,urllib.error.URLError):pass
else:raise RuntimeError("Port already occupied")
for context,target in [(131072,125000),(262144,250000)]:
    record={"status":"starting","context_limit":context}
    results[str(context)]=record;save()
    with (logdir/f"long-context-server-{context}.log").open("wb") as log:
        p=subprocess.Popen(["powershell","-NoProfile","-ExecutionPolicy","Bypass","-File",str(script),"-Port",str(port),"-Context",str(context),"-NoVision"],cwd=root,stdout=log,stderr=subprocess.STDOUT)
        try:
            for i in range(90):
                if p.poll() is not None:raise RuntimeError("Server exited "+str(p.returncode))
                try:call("/v1/models",timeout=2);break
                except (OSError,urllib.error.URLError):time.sleep(1)
            else:raise RuntimeError("Server startup timeout")
            rng=random.Random(context)
            lines=[f"Record {i:06d}: inventory {rng.randrange(1000,9999)}; queue {rng.randrange(10000,99999)}; region {rng.choice(['north','south','east','west'])}; status {rng.choice(['ready','pending','closed'])}." for i in range(30000)]
            needles={"ALPHA":"K7Q4Z9","BETA":"M3X8R2","GAMMA":"P6V1N5"}
            def prompt(n):
                data=lines[:n]
                for pos,(label,value) in zip([max(1,n//20),n//2,n-n//20],needles.items()):
                    data.insert(pos,f"IMPORTANT: lookup key {label} has exact code {value}.")
                return "Read the inventory records. Remember exact codes for keys ALPHA, BETA and GAMMA.\n"+"\n".join(data)+"\nReturn only the three exact codes in order ALPHA, BETA, GAMMA, separated by commas."
            def count(s):return len(call("/tokenize",{"content":s,"add_special":False},timeout=120)["tokens"])
            n=1000
            c=count(prompt(n))
            n=int(n*target/c)
            for _ in range(5):
                s=prompt(n);c=count(s)
                if abs(c-target)<500:break
                n=max(1,min(30000,int(n*target/c)))
            s=prompt(n);c=count(s)
            record.update(status="generating",raw_prompt_tokens=c,records=n,expected=list(needles.values()));save()
            print("RUN",context,c,flush=True)
            result=call("/v1/chat/completions",{"model":model,"temperature":0,"max_tokens":512,"stream":False,"messages":[{"role":"user","content":s}]},timeout=1500)
            content=result["choices"][0]["message"].get("content") or ""
            matched=[code for code in needles.values() if code in content]
            record.update(status="completed",usage=result.get("usage"),timings=result.get("timings"),finish=result["choices"][0].get("finish_reason"),answer=content,matched=matched,all_retrieved=len(matched)==3)
            print(json.dumps(record),flush=True);save()
        except BaseException as e:
            record.update(status="failed",error=repr(e));save();print(json.dumps(record),flush=True)
        finally:
            if p.poll() is None:subprocess.run(["taskkill","/PID",str(p.pid),"/T","/F"],capture_output=True,timeout=20)
