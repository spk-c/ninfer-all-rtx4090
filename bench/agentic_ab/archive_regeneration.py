"""Current Huihui launcher, exact source-absent regeneration and archive isolation."""
import argparse, ast, hashlib, http.client, json, os, socket, subprocess as sp, time
from pathlib import Path
PORT=18588
def sha(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def req(path,body=None,headers=None,timeout=90):
    c=http.client.HTTPConnection("127.0.0.1",PORT,timeout=timeout)
    try:
        c.request("GET" if body is None else "POST",path,None if body is None else json.dumps(body),{"Content-Type":"application/json"}|(headers or {}))
        r=c.getresponse();data=r.read()
        if r.status!=200:raise RuntimeError(f"HTTP {r.status} {data[:400]}")
        return json.loads(data),dict((k.lower(),v) for k,v in r.getheaders())
    finally:c.close()
def score(content,name,power):
    try:
        tree=ast.parse(content.strip())
        if len(tree.body)!=1 or not isinstance(tree.body[0],ast.Assign):return False
        a=tree.body[0]
        if len(a.targets)!=1 or not isinstance(a.targets[0],ast.Name) or a.targets[0].id!=name:return False
        if not isinstance(a.value,ast.Dict) or len(a.value.keys)!=32:return False
        return ast.literal_eval(a.value)=={i:i**power for i in range(32)}
    except (ValueError,SyntaxError,TypeError):return False
def main():
    global PORT
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--launcher",type=Path,required=True,help="PowerShell launcher exposing JSON via -CheckOnly")
    p.add_argument("--exe",type=Path,help="Optional isolated comparison binary; default uses launcher executable")
    p.add_argument("--port",type=int,default=18588)
    p.add_argument("--archive",type=int,choices=(0,512),required=True)
    p.add_argument("--rep",type=int,default=0)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    PORT=a.port
    launcher=a.launcher.resolve(strict=True)
    gpu=sp.check_output(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits"],text=True).splitlines()
    if len(gpu)!=1 or int(gpu[0])>=3000:raise RuntimeError("GPU busy")
    processes=sp.check_output(["tasklist","/FO","CSV","/NH"],text=True,errors="replace").lower()
    if any('"'+n+'.exe"' in processes for n in ("ninfer-serve","ninfer","ninfer_bench","ninfer-perplexity","ninja","nvcc")):raise RuntimeError("other inference/build present")
    with socket.socket() as sock:sock.bind(("127.0.0.1",PORT))
    config=json.loads(sp.check_output(["pwsh","-NoProfile","-File",str(launcher),"-CheckOnly"],text=True,encoding="utf-8-sig"))
    assert config["ModelExists"]
    args=list(config["Arguments"])
    exe=(a.exe or Path(config["Executable"])).resolve(strict=True)
    model_id=args[args.index("--model-id")+1]
    a.out.mkdir(parents=True,exist_ok=True)
    stem=a.out.resolve()/f"archive{a.archive}-r{a.rep}"
    def setflag(flag,value):args[args.index(flag)+1]=str(value)
    setflag("--port",PORT);setflag("--request-log-jsonl",str(stem)+".journal.jsonl")
    if "--ngram-archive-mib" in args or "--ngram-session-mib" in args:
        raise ValueError("launcher must not already enable archive; compare only the explicit arm")
    if a.archive:args+=["--ngram-archive-mib",str(a.archive),"--ngram-session-mib","128"]
    meta=dict(archive=a.archive,rep=a.rep,launcher_sha256=sha(launcher),exe_sha256=sha(exe),dll_sha256={x.name:sha(x) for x in (exe.parent/"backends/cuda13").glob("ninfer*.dll")},args=args)
    with open(str(stem)+".meta.json","x",encoding="utf-8") as f:json.dump(meta,f,indent=2)
    with open(str(stem)+".log","x",encoding="utf-8") as log,open(str(stem)+".results.jsonl","x",encoding="utf-8") as out:
        proc=sp.Popen([str(exe)]+args,cwd=exe.parent,stdout=log,stderr=sp.STDOUT)
        try:
            deadline=time.monotonic()+120
            while time.monotonic()<deadline and proc.poll() is None:
                try:req("/health",timeout=1);break
                except (OSError,RuntimeError,http.client.HTTPException):time.sleep(.25)
            else:raise RuntimeError("not ready")
            def run(tag,session,name,power,extra=None):
                what="square" if power==2 else "cube"
                prompt=f"Output Python code assigning {name} a dictionary literal mapping every integer key 0 through 31 to its {what}. Use one key/value pair per line. Include all 32 entries explicitly, no comprehension or helper functions. Only code, no prose or Markdown fences."
                body=dict(model=model_id,messages=[dict(role="user",content=prompt)],enable_thinking=False,temperature=0,seed=42,max_tokens=1024,stream=False)
                headers={"X-NInfer-Draft-Session":session}|(extra or {}) if session else {}
                t=time.perf_counter();r,h=req("/v1/chat/completions",body,headers);wall=time.perf_counter()-t
                choice=r["choices"][0];content=choice["message"].get("content") or ""
                row=dict(tag=tag,session=session,expected_name=name,power=power,correct=score(content,name,power),finish=choice["finish_reason"],content=content,usage=r["usage"],wall_s=wall,generation=h.get("x-ninfer-draft-generation"),prompt_sha256=hashlib.sha256(json.dumps(body,sort_keys=True).encode()).hexdigest(),output_sha256=hashlib.sha256(content.encode()).hexdigest())
                print(json.dumps(row),file=out,flush=True)
                print(json.dumps({k:v for k,v in row.items() if k!="content"}),flush=True)
                return row
            seed=run("parent-seed","parent","SQUARES",2)
            for i in range(3):last=run(f"parent-repeat-{i}","parent","SQUARES",2)
            gen=last["generation"] or "1"
            run("fork","child","SQUARES",2,{"X-NInfer-Draft-Parent":"parent","X-NInfer-Draft-Generation":gen})
            run("unrelated","unrelated","SQUARES",2)
            run("reset","parent","SQUARES",2,{"X-NInfer-Draft-Reset":"1"})
            run("different-source","cube","CUBES",3)
            run("different-repeat","cube","CUBES",3)
            run("unbound",None,"SQUARES",2)
            with open(str(stem)+".stats.json","x",encoding="utf-8") as f:json.dump(req("/stats")[0],f,indent=2)
        finally:
            if proc.poll() is None:proc.terminate()
            try:proc.wait(timeout=30)
            except sp.TimeoutExpired:proc.kill();proc.wait(timeout=10)
if __name__=="__main__":main()
