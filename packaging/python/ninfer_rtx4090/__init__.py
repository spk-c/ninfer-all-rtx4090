"""Install and run an immutable native NInfer release."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

MANIFEST = json.loads(Path(__file__).with_name("release.json").read_text())
WIN = sys.platform == "win32"
HOME = Path(os.environ.get("NINFER_RTX4090_HOME", Path.home() / ".cache/ninfer-rtx4090"))
COMMANDS = {"serve": "ninfer-serve", "benchmark": "ninfer_bench", "calibrate": "ninfer-calibrate", "perplexity": "ninfer-perplexity"}

def exe(name):
    return name + (".exe" if WIN else "")

def cuda():
    explicit = os.environ.get("NINFER_CUDA_VARIANT")
    if explicit:
        if explicit not in ("12.9", "13.4"):
            raise ValueError("NINFER_CUDA_VARIANT must be 12.9 or 13.4")
        return explicit
    try:
        text = subprocess.run(["nvidia-smi"], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        text = ""
    match = re.search(r"CUDA Version:\s*(\d+)", text)
    return "13.4" if match and int(match[1]) >= 13 else "12.9"

def download(part, target):
    if not part["url"].startswith("https://github.com/spk-c/ninfer-all-rtx4090/releases/download/"):
        raise ValueError("Unexpected release URL")
    h = hashlib.sha256()
    size = 0
    with urllib.request.urlopen(part["url"], timeout=120) as response:
        while chunk := response.read(1024 * 1024):
            h.update(chunk)
            size += len(chunk)
            target.write(chunk)
    if h.hexdigest() != part["sha256"] or size != part["size"]:
        raise ValueError("Checksum or size mismatch: " + part["name"])

def setup(variant):
    if sys.platform not in ("win32", "linux") or platform.machine().lower() not in ("amd64", "x86_64"):
        raise ValueError("Only Windows/Linux x64 supported")
    key = ("windows" if WIN else "linux") + "-" + variant
    asset = MANIFEST["variants"][key]
    parent = HOME / MANIFEST["version"]
    parent.mkdir(parents=True, exist_ok=True)
    final = parent / key
    if (final / exe("ninfer")).is_file():
        return final
    with tempfile.TemporaryDirectory(prefix=".stage-", dir=parent) as tmp:
        tmp = Path(tmp)
        archive = tmp / ("native.zip" if WIN else "native.tar.gz")
        with archive.open("xb") as target:
            for part in asset["parts"]:
                download(part, target)
        out = tmp / "out"
        out.mkdir()
        if WIN:
            with zipfile.ZipFile(archive) as z:
                for entry in z.infolist():
                    if not (out / entry.filename).resolve().is_relative_to(out.resolve()):
                        raise ValueError("Unsafe ZIP path")
                z.extractall(out)
        else:
            with tarfile.open(archive, "r:gz") as t:
                t.extractall(out, filter="data")
        root = out / asset["root"]
        if not (root / exe("ninfer-serve")).is_file():
            raise ValueError("Unexpected archive layout")
        try:
            root.rename(final)
        except OSError:
            if not (final / exe("ninfer")).is_file():
                raise
    return final

def main(args=None):
    args = list(sys.argv[1:] if args is None else args)
    try:
        variant = cuda()
        if args[:1] == ["--package-version"]:
            print(MANIFEST["version"])
            return 0
        if args[:1] == ["doctor"]:
            print("NInfer", MANIFEST["version"], "CUDA", variant)
            return subprocess.call(["nvidia-smi"])
        if args[:1] in (["setup"], ["update"]):
            if args[0] == "update":
                print("Upgrade the Python package: pip install -U ninfer-rtx4090")
            print(setup(variant))
            return 0
        command = COMMANDS.get(args[0], "ninfer") if args else "ninfer"
        if args and args[0] in COMMANDS:
            args.pop(0)
        return subprocess.call([str(setup(variant) / exe(command)), *args])
    except (OSError, ValueError, KeyError) as error:
        print("NInfer:", error, file=sys.stderr)
        return 1

def serve():
    return main(["serve", *sys.argv[1:]])
