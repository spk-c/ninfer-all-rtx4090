"""Native Windows graph-budget vision overlay and long-prefix recovery screen."""
import argparse
import base64
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess as sp
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from adaptive_replay import arg_value, require_window, summarize_gpu
from graph_budget_startup import arguments, validate
from graph_budget_replay import near_limit, PROMPT, OUTPUT, TERMINALS
from scored_metrics import read_jsonl


def launch_arguments(base, *, port, journal, allowance, host_mib, candidate_headroom):
    launch = arguments(base, port=port, journal=journal, allowance=allowance,
                       automatic=True, host_mib=host_mib, capacity=PROMPT+OUTPUT)
    if allowance and candidate_headroom is not None:
        arg_value(launch, "--kv-headroom-mib")
        launch[launch.index("--kv-headroom-mib")+1] = str(candidate_headroom)
    return launch


def png(w, h, rgb):
    # Deterministic solid color, compact PNG, no external image dependencies.
    import zlib
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag+data))
    raw = (b"\x00" + bytes(rgb)*w)*h
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w,h,8,2,0,0,0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def vision(port, model, size, color, rgb, seed):
    data = base64.b64encode(png(*size, rgb)).decode("ascii")
    body = {"model": model, "messages": [{"role":"user","content":[
        {"type":"text","text":"Which single dominant color is visible? Answer only RED, GREEN or BLUE."},
        {"type":"image_url","image_url":{"url":"data:image/png;base64,"+data}}]}],
        "temperature":0, "max_tokens":32, "enable_thinking":False, "seed":seed}
    begin = time.monotonic()
    with urlopen(Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                         data=json.dumps(body).encode(),headers={"Content-Type":"application/json"}),
                 timeout=180) as resp:
        r = json.load(resp)
    text = r["choices"][0]["message"]["content"]
    finish = r["choices"][0]["finish_reason"]
    return {"seed":seed,"size":size,"expected":color,"content":text,"finish":finish,
            "correct": isinstance(text,str) and text.strip().strip(".").upper()==color,
            "usage":r["usage"],"wall_s":time.monotonic()-begin}


def run(cfg, directory, args, corpus, allowance, seed, *, fixed_capacity=False, server_env=None):
    directory.mkdir()
    journal = directory/"journal.jsonl"
    if fixed_capacity:
        launch = arguments(cfg["Arguments"], port=args.port, journal=journal,
                           allowance=allowance, automatic=False, host_mib=args.host_mib,
                           capacity=PROMPT+OUTPUT)
    else:
        launch = launch_arguments(cfg["Arguments"], port=args.port, journal=journal,
                                  allowance=allowance, host_mib=args.host_mib,
                                  candidate_headroom=args.candidate_headroom)
    exe = Path(cfg["Executable"]).resolve(strict=True)
    model = arg_value(launch,"--model-id")
    require_window(args.port)
    (directory/"launch.json").write_text(json.dumps([str(exe),*launch],indent=2))
    row = {"allowance":allowance,"images":[],"text":[],
           "configured_headroom_mib":None if fixed_capacity else int(arg_value(launch,"--kv-headroom-mib"))}
    with (directory/"server.log").open("xb") as log, (directory/"gpu.csv").open("xb") as gpu:
        monitor = sp.Popen(["nvidia-smi","--query-gpu=timestamp,temperature.gpu,clocks.current.sm,"
                            "clocks.current.memory,power.limit,power.draw,memory.used,memory.free,utilization.gpu",
                            "--format=csv","-lms","250"],stdout=gpu,stderr=sp.STDOUT,
                           creationflags=sp.CREATE_NO_WINDOW)
        proc = None
        try:
            proc = sp.Popen([str(exe),*launch],cwd=exe.parent,stdout=log,stderr=sp.STDOUT,
                            env=server_env,creationflags=sp.CREATE_NO_WINDOW)
            deadline = time.monotonic()+90
            while time.monotonic()<deadline and proc.poll() is None:
                try:
                    with urlopen(f"http://127.0.0.1:{args.port}/health",timeout=1) as resp:
                        if json.load(resp).get("status")=="ok":
                            break
                except (OSError,ValueError):
                    pass
                time.sleep(.25)
            else:
                raise RuntimeError("server not ready")
            row["startup"]=validate(read_jsonl(journal)[0],allowance=allowance,automatic=not fixed_capacity,
                                    capacity=PROMPT+OUTPUT,host_mib=args.host_mib)
            print(directory.name,"fill near-limit cache",flush=True)
            row["text"].append(near_limit(args.port,model,corpus,seed))
            (directory/"progress.json").write_text(json.dumps(row,indent=2))
            for i,(size,color,rgb) in enumerate((((512,512),"RED",(255,0,0)),
                                                ((1920,1080),"GREEN",(0,255,0)),
                                                ((3840,2160),"BLUE",(0,0,255)))):
                print(directory.name,"vision",size,flush=True)
                row["images"].append(vision(args.port,model,size,color,rgb,seed+1+i))
                (directory/"progress.json").write_text(json.dumps(row,indent=2))
            print(directory.name,"recover near-limit cache",flush=True)
            row["text"].append(near_limit(args.port,model,corpus,seed+4))
            terminal=[e for e in read_jsonl(journal) if e["event"] in TERMINALS]
            by_seed={e["request"]["sampling"].get("seed"):e for e in terminal}
            if len(terminal)!=5 or set(by_seed)!=set(range(seed,seed+5)):
                raise ValueError("unexpected terminal journal coverage")
            for item in row["text"]+row["images"]:
                e=by_seed[item["seed"]]
                if e["event"]!="request_done":
                    raise ValueError("request failed in journal")
                r=e["result"]
                expected=(item["prompt_tokens"],item["output_tokens"]) if "output_sha256" in item else (
                    item["usage"]["prompt_tokens"],item["usage"]["completion_tokens"])
                if (r["prompt_tokens"],r["completion_tokens"])!=expected:
                    raise ValueError("client/server token mismatch")
                item["server_result"]=r
                item["materialization"]=e.get("materialization")
                item["vision_overlay"]=e.get("vision_overlay")
                item["timings_seconds"]=e["timings_seconds"]
                if "expected" in item and (not item["vision_overlay"] or item["vision_overlay"]["windows"] < 1):
                    raise ValueError("image did not execute a vision overlay window")
            row["pass"]=all(i["correct"] and i["finish"]=="stop" for i in row["images"])
            row["pass"] &= row["text"][0]["output_sha256"]==row["text"][1]["output_sha256"]
            row["pass"] &= proc.poll() is None
        except HTTPError as exc:
            # Preserve the failed arm and the response body. An idle admission
            # failure is a real test result, not a reason to skip its comparator.
            row["http_error"]={"status":exc.code,
                               "body":exc.read(16384).decode("utf-8",errors="replace")}
            row["pass"]=False
            (directory/"progress.json").write_text(json.dumps(row,indent=2))
        finally:
            for process in (proc,monitor):
                if process is not None and process.poll() is None:
                    process.terminate()
                    process.wait(timeout=20)
    row["gpu"]=summarize_gpu(directory/"gpu.csv")
    with (directory/"gpu.csv").open(encoding="utf-8-sig",newline="") as stream:
        free=[]
        for sample in csv.DictReader(stream,skipinitialspace=True):
            try:
                free.append(float(sample["memory.free [MiB]"].split()[0]))
            except (KeyError,ValueError,IndexError,AttributeError):
                continue
    row["minimum_board_free_mib"]=min(free) if free else None
    logtext=(directory/"server.log").read_text(encoding="utf-8",errors="replace").lower()
    row["fatal_diagnostics"]=[s for s in ("fatal ","cuda_error","out of memory","cuda error",
                                         "invariant failure") if s in logtext]
    row["pass"] &= not row["fatal_diagnostics"]
    (directory/"result.json").write_text(json.dumps(row,indent=2))
    return row


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--launcher",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--host-mib",type=int,default=8192,choices=(8192,12288,24576))
    p.add_argument("--port",type=int,default=18189)
    p.add_argument("--pairs",type=int,default=2,choices=(1,2))
    p.add_argument("--candidate-headroom",type=int,choices=(1024,1536,1664,1792,2048))
    args=p.parse_args()
    if sys.platform!="win32" or not 1024<=args.port<=65535:
        p.error("native Windows and unprivileged loopback port required")
    root=Path(__file__).resolve().parents[2]
    cfg=json.loads(args.launcher.resolve(strict=True).read_text(encoding="utf-8-sig"))
    corpus=[int(x) for x in (root/"bench/fixtures/bench_corpus.ids").read_text().split()]
    tokens=[corpus[i%len(corpus)] for i in range(PROMPT)]
    require_window(args.port)
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    (out/"config.json").write_text(json.dumps({"launcher_sha256":hashlib.sha256(args.launcher.read_bytes()).hexdigest(),
        "prompt_sha256":hashlib.sha256(json.dumps(tokens).encode()).hexdigest(),
        "host_mib":args.host_mib,"pairs":args.pairs,"minimum_board_free_mib":768,
        "candidate_headroom_mib":args.candidate_headroom},indent=2))
    rows=[]
    for rep in range(args.pairs):
        pair={"rep":rep}
        rows.append(pair)
        try:
            for allowance in ((0,512) if rep%2==0 else (512,0)):
                pair[str(allowance)]=run(cfg,out/f"{rep}-{allowance}",args,tokens,allowance,600000+rep*10000)
            a,b=pair["0"],pair["512"]
            pair["matched_outputs"]=all(x["output_sha256"]==y["output_sha256"] for x,y in zip(a["text"],b["text"]))
            pair["matched_vision"]=all(x["content"]==y["content"] and x["usage"]==y["usage"] for x,y in zip(a["images"],b["images"]))
            pair["release_screen_pass"]=bool(a["pass"] and b["pass"] and pair["matched_outputs"]
                and pair["matched_vision"] and a["startup"]["within_allowance"] and b["startup"]["within_allowance"]
                and b["minimum_board_free_mib"] is not None and b["minimum_board_free_mib"]>=768)
        finally:
            (out/"pairs.json").write_text(json.dumps(rows,indent=2))
    summary={"release_screen_pairs":sum(bool(r.get("release_screen_pass")) for r in rows),"expected_pairs":args.pairs}
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(summary,flush=True)
    return 0 if summary["release_screen_pairs"]==args.pairs else 1


if __name__=="__main__":
    raise SystemExit(main())
