"""Local Windows/SM89 release-candidate validation; no publishing or Git mutations."""
import argparse
import base64
import contextlib
import hashlib
import json
import os
from pathlib import Path
import secrets
import statistics
import struct
import subprocess
import time
import urllib.request
import xml.etree.ElementTree as ET
import zlib

ROOT = Path(__file__).resolve().parents[2]
FLAGS = ("UNLOCK_LT", "MMQ_TUNE", "MOE_TUNE", "FIXED_TUNE",
         "SPARSE_TUNE", "SPARSE_STREAM_TUNE", "HC_TUNE", "HC_FUSE")
WINNER = {"SPARSE_TUNE", "HC_TUNE", "HC_FUSE"}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-script", type=Path, required=True)
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--ngram", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18083)
    parser.add_argument("--jobs", type=int, default=12)
    parser.add_argument("--test-jobs", type=int, default=4)
    parser.add_argument("--host-cache-mib", type=int, default=13000)
    parser.add_argument("--soak-seconds", type=int, default=3600)
    args = parser.parse_args()
    if args.soak_seconds < 0:
        parser.error("--soak-seconds must be nonnegative (0 explicitly waives the timed soak)")
    for name in ("build_script", "build_dir", "model", "ngram", "out"):
        setattr(args, name, getattr(args, name).resolve())
    for path in (args.build_script, args.build_dir, args.model, args.ngram):
        if not path.exists():
            raise FileNotFoundError(path)
    args.out.mkdir(parents=True, exist_ok=False)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("NINFER_")}
    env["PYTHONUNBUFFERED"] = "1"
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip():
        raise RuntimeError("The candidate worktree is dirty")
    def save(name, value):
        target = args.out / name
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(target)
    def status(stage, **fields):
        value = {"stage": stage, "commit": commit, "local_time": time.strftime("%Y-%m-%d %H:%M:%S"), **fields}
        save("status.json", value)
        with (args.out / "timeline.jsonl").open("a", encoding="utf-8") as file:
            file.write(json.dumps(value) + "\n")
        print(json.dumps(value), flush=True)
    def clean_gpu():
        output = subprocess.check_output(["tasklist", "/FO", "CSV", "/NH"], text=True, errors="replace")
        for name in ("ninfer.exe", "ninfer-serve.exe", "ninfer_tests.exe", "ctest.exe",
                     "ninja.exe", "nvcc.exe", "ninfer-calibrate.exe"):
            if '"' + name.lower() + '"' in output.lower():
                raise RuntimeError("Competing process found: " + name)
    def run(name, command, run_env=None, timeout=7200):
        status(name)
        with (args.out / (name + ".log")).open("wb") as file:
            result = subprocess.run(command, cwd=ROOT, env=run_env or env,
                                    stdout=file, stderr=subprocess.STDOUT, timeout=timeout)
        if result.returncode:
            raise RuntimeError(f"{name} exited with {result.returncode}; inspect its log")
    def sha256(path):
        digest = hashlib.sha256()
        with path.open("rb") as file:
            for block in iter(lambda: file.read(8 * 1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
    def ctest(name, extra=(), run_env=None, jobs=1):
        xml = args.out / (name + ".xml")
        run(name, ["ctest", "--test-dir", str(args.build_dir), "--timeout", "900",
                   "--parallel", str(jobs), "--output-on-failure", "--output-junit", str(xml), *extra],
            run_env)
        root = ET.parse(xml).getroot()
        cases = list(root.iter("testcase"))
        skipped = [c.get("name") for c in cases if c.find("skipped") is not None
                   or c.get("status", "").lower() in {"notrun", "disabled"}]
        failed = [c.get("name") for c in cases if c.find("failure") is not None or c.find("error") is not None]
        summary = {"registered_in_report": len(cases), "passed": len(cases) - len(skipped) - len(failed),
                   "skipped": skipped, "failed": failed}
        save(name + "-summary.json", summary)
        if not cases or failed:
            raise RuntimeError(f"{name}: no tests or reported failures")
        return summary
    def gpu():
        return subprocess.check_output(
            ["nvidia-smi", "--query-gpu=timestamp,memory.used,power.draw,temperature.gpu,clocks.sm,utilization.gpu",
             "--format=csv,noheader,nounits"], text=True, timeout=20).strip()
    def http(path, body=None, timeout=300, token=None):
        data = None if body is None else json.dumps(body).encode()
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        request = urllib.request.Request(f"http://127.0.0.1:{args.port}{path}", data=data, headers=headers)
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    @contextlib.contextmanager
    def server(tag, winner=False, selective=False, vision=False):
        clean_gpu()
        if subprocess.run(["powershell", "-NoProfile", "-Command",
                           f"if (Get-NetTCPConnection -LocalPort {args.port} -State Listen -ErrorAction SilentlyContinue) {{ exit 1 }}"],
                          capture_output=True).returncode:
            raise RuntimeError("Validation port occupied")
        server_env = env.copy()
        for flag in FLAGS:
            server_env["NINFER_SM89_" + flag] = "1" if winner and flag in WINNER else "0"
        if selective:
            server_env["NINFER_KV_SELECTIVE_STAGE"] = "1"
        token = secrets.token_hex(16)
        binary = args.build_dir / "apps" / "ninfer-serve.exe"
        argv = [str(binary), str(args.model), "--ngram-table", str(args.ngram),
                "--model-id", "qwen4-35b-a3b", "--host", "127.0.0.1", "--port", str(args.port),
                "--device", "0", "--max-context", "204800", "--max-concurrency", "1",
                "--prefill-chunk", "4096", "--kv-dtype", "int8", "--kv-resident", "32768",
                "--expert-residency", "device", "--ngram-residency", "ram",
                "--host-cache-mib", str(args.host_cache_mib), "--device-profile", "auto",
                "--device-profile-path", str(args.out / "isolated-device-profile.json"),
                "--spec", "dflash2", "--draft-tokens", "6", "--draft-min-p", "0.6",
                "--cuda-graph", "--default-max-tokens", "256", "--default-reasoning-effort", "none",
                "--log-level", "info", "--log-colours", "off", "--log-stats-panel", "off",
                "--request-log-jsonl", str(args.out / (tag + "-requests.jsonl"))]
        if vision:
            argv += ["--vision", "--vision-residency", "overlay", "--vision-max-merged", "512"]
        save(tag + "-config.json", {"argv": argv, "flags": {k:v for k,v in server_env.items()
                                                           if k.startswith("NINFER_")}})
        with (args.out / (tag + "-server.log")).open("wb") as log, \
             (args.out / (tag + "-gpu.csv")).open("wb") as telemetry:
            proc = subprocess.Popen(argv + ["--admin-token", token], cwd=binary.parent, env=server_env,
                                    stdout=log, stderr=subprocess.STDOUT)
            meter = None
            try:
                meter = subprocess.Popen(
                    ["nvidia-smi", "--query-gpu=timestamp,memory.used,power.draw,temperature.gpu,clocks.sm,utilization.gpu",
                     "--format=csv", "-lms", "250"], stdout=telemetry, stderr=subprocess.STDOUT)
                deadline = time.monotonic() + 240
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        raise RuntimeError(f"{tag}: server exited {proc.returncode}")
                    try:
                        if http("/health", timeout=3).get("status") == "ok":
                            break
                    except (OSError, ValueError):
                        pass
                    time.sleep(2)
                else:
                    raise RuntimeError(f"{tag}: readiness timeout")
                yield
            finally:
                if proc.poll() is None:
                    try:
                        http("/shutdown", {}, timeout=10, token=token)
                        proc.wait(timeout=90)
                    except (OSError, ValueError, subprocess.TimeoutExpired):
                        proc.kill()
                        proc.wait()
                if meter is not None and meter.poll() is None:
                    meter.terminate()
                    meter.wait(timeout=20)
                if proc.returncode:
                    raise RuntimeError(f"{tag}: server exit code {proc.returncode}")
    def tokenize(text):
        return http("/tokenize", {"content": text}, timeout=180)["tokens"]
    def prompts():
        # A fixed, varied synthetic code corpus; exact IDs are retained across arms.
        raw = "".join(f"def helper_{i}(x): return (x * {i%97+1} + {i%123}) % 65521 # row {i}\n"
                      for i in range(18000))
        ids = tokenize(raw)
        suffix = tokenize("\n# Implement binary search over a sorted integer list.\ndef binary_search(a, target):\n")
        if len(ids) < 205000:
            raise RuntimeError("Insufficient tokens in fixture")
        return ids, suffix
    def complete(ids, generated=128, cache=False):
        start = time.monotonic()
        result = http("/completion", {"prompt": ids, "n_predict": generated, "temperature": 0,
                                     "seed": 123, "cache_prompt": cache, "ignore_eos": True,
                                     "return_tokens": True}, timeout=600)
        elapsed = time.monotonic() - start
        if result.get("truncated") or len(result.get("tokens", [])) != generated:
            raise RuntimeError("Unexpected truncation or output token count")
        if result.get("tokens_evaluated") != len(ids):
            raise RuntimeError(f"Input token count mismatch: {result.get('tokens_evaluated')} vs {len(ids)}")
        return {"wall_seconds": elapsed, "result": result, "gpu": gpu()}
    def bench():
        pairs = []
        for number, order in enumerate(("AB", "BA", "AB"), 1):
            arms = {}
            for arm in order:
                tag = f"pair{number}-{arm}"
                status("benchmark", pair=number, arm=arm)
                with server(tag, winner=arm == "B"):
                    ids, suffix = prompts()
                    complete(ids[:512], generated=16)
                    arms[arm] = {}
                    for length in (16384, 200000):
                        prompt = ids[:length-len(suffix)] + suffix
                        row = complete(prompt)
                        if row["result"].get("tokens_cached", 0):
                            raise RuntimeError("Unexpected cached tokens in cold A/B arm")
                        row["prompt_sha256"] = hashlib.sha256(json.dumps(prompt).encode()).hexdigest()
                        arms[arm][str(length)] = row
                        save(f"{tag}-{length}.json", row)
            pair = {}
            for length in ("16384", "200000"):
                a, b = arms["A"][length], arms["B"][length]
                if a["prompt_sha256"] != b["prompt_sha256"] or a["result"]["tokens"] != b["result"]["tokens"]:
                    raise RuntimeError(f"Greedy token mismatch in pair {number}, length {length}")
                pair[length] = {key: 100*(b["result"]["timings"][key]/a["result"]["timings"][key]-1)
                                for key in ("prompt_per_second", "predicted_per_second")}
                pair[length]["wall_gain_pct"] = 100*(a["wall_seconds"]/b["wall_seconds"]-1)
            pairs.append(pair)
            save("benchmark-pairs.json", pairs)
        medians = {n: {k: statistics.median(p[n][k] for p in pairs) for k in pairs[0][n]}
                   for n in pairs[0]}
        save("benchmark-summary.json", {"pairs": pairs, "medians_pct": medians,
                                        "interpretation": "same integrated binary, base vs opt-in SM89 winner; no automatic promotion"})
    def red_image():
        def chunk(name, data):
            return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
        raw = b"".join(b"\0" + bytes([255, 0, 0])*64 for _ in range(64))
        png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB",64,64,8,2,0,0,0))
        png += chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
        return "data:image/png;base64," + base64.b64encode(png).decode()
    def soak():
        status("soak-starting", requested_seconds=args.soak_seconds)
        with server("soak", winner=True, selective=True, vision=True):
            ids, suffix = prompts()
            start = time.monotonic()
            full = complete(ids[:204672], generated=128, cache=True)
            save("soak-full-context.json", full)
            cold = ids[:200000]
            expected = None
            cycle = 0
            samples = []
            while time.monotonic() - start < args.soak_seconds:
                cycle += 1
                rows = {}
                cases = {"cold": cold, "append": ids[:200064],
                         "diverge": cold[:-32] + suffix,
                         "displace": ids[100000:200000], "return": cold}
                for label, prompt in cases.items():
                    rows[label] = complete(prompt, generated=8, cache=True)
                if rows["cold"]["result"]["tokens"] != rows["return"]["result"]["tokens"]:
                    raise RuntimeError("Cached return differs from cold reference")
                if expected is not None and rows["return"]["result"]["tokens"] != expected:
                    raise RuntimeError("Greedy reference changed across soak cycles")
                expected = rows["return"]["result"]["tokens"]
                if not rows["append"]["result"].get("tokens_cached", 0):
                    raise RuntimeError("No cache reuse in append")
                vision = http("/v1/chat/completions", {"model":"qwen4-35b-a3b",
                    "messages":[{"role":"user","content":[{"type":"text","text":"What color is this image? Answer with the color in one word."},
                    {"type":"image_url","image_url":{"url":red_image()}}]}],
                    "max_tokens":64,"temperature":0,"seed":123,"reasoning_effort":"none"})
                message = vision["choices"][0]["message"]
                if "red" not in (message.get("content") or "").lower():
                    raise RuntimeError("Vision color smoke failed: " + str(message))
                tool = http("/v1/chat/completions", {"model":"qwen4-35b-a3b",
                    "messages":[{"role":"user","content":"Use the count_words tool on the text 'alpha beta gamma delta'."}],
                    "tools":[{"type":"function","function":{"name":"count_words","description":"Count words in text",
                    "parameters":{"type":"object","properties":{"text":{"type":"string"}},"required":["text"]}}}],
                    "tool_choice":"auto","max_tokens":128,"temperature":0,"seed":123,"reasoning_effort":"none"})
                calls = tool["choices"][0]["message"].get("tool_calls") or []
                if not any(c["function"]["name"] == "count_words" and
                           len(json.loads(c["function"]["arguments"])["text"].split()) == 4 for c in calls):
                    raise RuntimeError("Tool-use smoke failed")
                elapsed = time.monotonic() - start
                samples.append({"cycle":cycle, "elapsed_seconds":elapsed,
                                "append_wall_seconds":rows["append"]["wall_seconds"],
                                "return_wall_seconds":rows["return"]["wall_seconds"],
                                "gpu":gpu()})
                save(f"soak-cycle-{cycle:04d}.json", {"text":rows,"vision":vision,"tool":tool})
                save("soak-progress.json", samples)
                status("soak-running", elapsed_seconds=round(elapsed,1), cycles=cycle)
            save("soak-summary.json", {"elapsed_seconds":time.monotonic()-start, "cycles":cycle,
                 "scope":"single request slot; opt-in winner and selective staging; mixed text, restore, Vision and tool-call checks",
                 "samples":samples})
    try:
        status("preflight")
        clean_gpu()
        run("build", ["pwsh", "-NoProfile", "-File", str(args.build_script), "-Jobs", str(args.jobs),
                      "-BuildDir", str(args.build_dir)], timeout=3600)
        save("provenance.json", {"commit":commit, "gpu":gpu(),
             "model":str(args.model), "model_sha256":sha256(args.model),
             "ngram":str(args.ngram), "ngram_sha256":sha256(args.ngram),
             "server_sha256":sha256(args.build_dir/"apps"/"ninfer-serve.exe"),
             "tests_sha256":sha256(args.build_dir/"tests"/"ninfer_tests.exe")})
        suite = ctest("ctest-full", jobs=args.test_jobs)
        real_env = env | {"NINFER_QWEN4_EXP_ARTIFACT":str(args.model),
                          "NINFER_QWEN4_EXP_NGRAM_TABLE":str(args.ngram)}
        for mode, extra in (("default", {}), ("selective", {"NINFER_KV_SELECTIVE_STAGE":"1"})):
            result = ctest("ctest-real-"+mode, ["-R", "^ninfer_qwen4_exp_dflash2_contracts_real$"],
                           real_env | extra)
            if result["passed"] != 1 or result["skipped"]:
                raise RuntimeError("Real DFlash2 contract did not execute")
        bench()
        if args.soak_seconds:
            soak()
        else:
            status("soak-waived", requested_seconds=0)
        status("completed-local-validation", suite=suite, soak_waived=args.soak_seconds == 0,
               note="External stock/Linux/CUDA12.9/TP qualification and release authorization are separate.")
    except Exception as error:
        status("failed", error=str(error))
        raise

if __name__ == "__main__":
    main()
