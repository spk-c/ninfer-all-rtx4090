"""Native Windows C2 streaming prefill-pacing screen (no generated code executed).

Run against an idle single GPU and an isolated candidate executable with its matching DLLs.
The corpus is a whitespace-separated public/sanitized token-ID fixture.
"""
import argparse
import concurrent.futures
import hashlib
import http.client
import json
import subprocess as sp
import threading
import time
from pathlib import Path

ARMS = {
    "p1024-concurrent": (1024, ["--concurrent-prefill"]),
    "p2048-concurrent": (2048, ["--concurrent-prefill"]),
    "p2048-sequential": (2048, []),
    "p2048-paced250": (2048, ["--prefill-stall-budget-ms", "250"]),
    "p2048-concurrent-paced250": (2048, ["--concurrent-prefill", "--prefill-stall-budget-ms", "250"]),
}


def digest_ids(ids):
    return hashlib.sha256(json.dumps(ids, separators=(",", ":")).encode()).hexdigest()


def request(port, path, body=None, timeout=90):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("GET" if body is None else "POST", path,
                     None if body is None else json.dumps(body),
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        data = response.read()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}: {data[:400]}")
        return json.loads(data)
    finally:
        conn.close()


def percentile(xs, q):
    return sorted(xs)[min(len(xs)-1, max(0, int((len(xs)-1)*q+.5)))] if xs else None


def stream(port, ids, n, started=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=90)
    t0 = time.perf_counter()
    stamps = []
    terminal = None
    try:
        body = dict(prompt=ids, n_predict=n, stream=True, cache_prompt=False,
                    ignore_eos=True, return_tokens=True, temperature=0, seed=42)
        conn.request("POST", "/completion", json.dumps(body), {"Content-Type": "application/json"})
        resp = conn.getresponse()
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status}: {resp.read()[:400]}")
        while True:
            line = resp.readline()
            if not line:
                break
            if not line.startswith(b"data:"):
                continue
            data = json.loads(line[5:].strip())
            tick = time.perf_counter()
            if terminal is not None:
                raise RuntimeError("data after terminal event")
            if data.get("stop"):
                terminal = data
            elif data.get("content") or data.get("tokens_predicted", 0) > 0:
                stamps.append(tick)
                if started is not None:
                    started.set()
        done = time.perf_counter()
        if (terminal is None or len(terminal.get("tokens", [])) != n
                or terminal.get("stop_type") != "limit"
                or terminal.get("tokens_cached") != 0
                or terminal.get("tokens_evaluated") != len(ids) or not stamps):
            raise RuntimeError("incomplete or incomparable stream")
        gaps = [b-a for a, b in zip(stamps, stamps[1:])]
        return dict(start=t0, first=stamps[0], done=done, ttft_s=stamps[0]-t0,
                    wall_s=done-t0, chunks=len(stamps), gap_p50_s=percentile(gaps,.5),
                    gap_p95_s=percentile(gaps,.95), gap_p99_s=percentile(gaps,.99),
                    gap_max_s=max(gaps,default=0), prompt_sha256=digest_ids(ids),
                    output_sha256=digest_ids(terminal["tokens"]), timings=terminal.get("timings"),
                    relative_chunk_times_s=[v-t0 for v in stamps])
    finally:
        conn.close()


def guard(port):
    gpu = sp.check_output(["nvidia-smi", "--query-gpu=memory.used",
                          "--format=csv,noheader,nounits"], text=True).splitlines()
    if len(gpu) != 1 or int(gpu[0]) >= 3000:
        raise RuntimeError("idle single GPU required")
    processes = sp.check_output(["tasklist", "/FO", "CSV", "/NH"],
                                text=True, errors="replace").lower()
    if any('"'+n+'.exe"' in processes for n in
           ("ninfer-serve", "ninfer", "ninfer_bench", "ninfer-perplexity", "ninja")):
        raise RuntimeError("other inference or build process present")
    # Refuse an occupied port before launching; never attach to an existing server.
    import socket
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--arm", choices=ARMS, required=True)
    parser.add_argument("--rep", type=int, default=0)
    parser.add_argument("--port", type=int, default=18585)
    a = parser.parse_args()
    if a.rep < 0:
        parser.error("negative repetition")
    exe, model, corpus_file = (p.resolve(strict=True) for p in (a.exe,a.model,a.corpus))
    corpus = tuple(map(int, corpus_file.read_text(encoding="utf-8").split()))
    offset = a.rep*137
    if len(corpus) < 65536+offset+1024:
        parser.error("corpus too short")
    guard(a.port)
    a.out.mkdir(parents=True, exist_ok=True)
    stem = a.out.resolve()/f"{a.arm}-r{a.rep}"
    for suffix in (".log",".json",".journal.jsonl"):
        if Path(str(stem)+suffix).exists():
            raise FileExistsError(str(stem)+suffix)
    prefill, extra = ARMS[a.arm]
    cmd = [str(exe), str(model), "--host","127.0.0.1","--port",str(a.port),
           "--model-id","overlap","--max-context","176128","--kv-capacity","auto",
           "--kv-headroom-mib","1024","--kv-dtype","rk4v4","--gdn-state-fp16",
           "--max-concurrency","2","--spec","dflash2","--draft-tokens","5",
           "--ngram-draft-tokens","15","--ngram-min-match","12","--prefill-chunk",str(prefill),
           "--vision","--vision-residency","overlay","--use-original-prefix-caching",
           "--kv-lease-growth","--host-cache-mib","16384","--max-private-continuations","4",
           "--derive-session-keys","--auto-long-anchors","--request-log-jsonl",
           str(stem)+".journal.jsonl"]+extra
    with open(str(stem)+".log","x",encoding="utf-8") as log:
        proc = sp.Popen(cmd,cwd=exe.parent,stdout=log,stderr=sp.STDOUT)
        try:
            deadline = time.monotonic()+120
            while time.monotonic() < deadline and proc.poll() is None:
                try:
                    request(a.port,"/health",timeout=1)
                    break
                except (OSError,RuntimeError,http.client.HTTPException):
                    time.sleep(.25)
            else:
                raise RuntimeError("server not ready")
            request(a.port,"/completion",dict(prompt=corpus[-1024:],n_predict=32,
                    ignore_eos=True,temperature=0,seed=42,cache_prompt=False))
            start = threading.Event()
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                aa = pool.submit(stream,a.port,corpus[offset:offset+8192],1024,start)
                if not start.wait(45):
                    raise RuntimeError("no first stream content")
                bb = pool.submit(stream,a.port,corpus[32768+offset:65536+offset],256)
                A,B = aa.result(),bb.result()
            if not A["first"] <= B["start"] < A["done"]:
                raise RuntimeError("requests did not overlap")
            stats = request(a.port,"/stats")
            result = dict(arm=a.arm,rep=a.rep,config=cmd[2:],A=A,B=B,
                          makespan_s=max(A["done"],B["done"])-A["start"],
                          overlap_s=min(A["done"],B["done"])-B["start"],stats=stats)
            with open(str(stem)+".json","x",encoding="utf-8") as out:
                json.dump(result,out,indent=2)
            print(json.dumps({k:v for k,v in result.items() if k not in ("A","B","stats","config")}
                | {k:{kk:vv for kk,vv in result[k].items() if kk!="relative_chunk_times_s"}
                   for k in ("A","B")}),flush=True)
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=30)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)


if __name__ == "__main__":
    main()
