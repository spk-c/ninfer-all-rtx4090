"""Verify a locally built SM89 Windows archive after real extraction.

This tool expects trusted local packager output. It does not publish,
install, download or run inference. GPU smoke is a separate release gate.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess as sp

SPEC=importlib.util.spec_from_file_location("native_package",
    Path(__file__).resolve().parents[2]/"scripts/assemble-universal-release.py")
PACKAGE=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PACKAGE)


def verify_metadata(root, revision):
    info=PACKAGE.validate(root,"windows-x64","13.4",revision,architectures=["89"])
    if info.get("kernel_dll") is not True:
        raise ValueError("expected separate kernel DLL")
    for key in ("version","build_id"):
        if not isinstance(info.get(key),str) or not info[key] or info[key] in ("unknown","untagged"):
            raise ValueError("missing package "+key)
    for name in ("ninfer_kernels.dll","cublas64_13.dll","cublasLt64_13.dll",
                 "NVIDIA-CUDA-EULA.txt"):
        if not (root/"backends/cuda13"/name).is_file():
            raise ValueError("missing package dependency "+name)
    if not (root/"LICENSE").is_file():
        raise ValueError("missing package licence")
    return info


def verify_launchers(root,info):
    # Help is normally saved in the package. --version checks the actual
    # launcher, not the saved text. Backend execution remains a GPU test.
    env=dict(os.environ)
    env["PATH"]=os.pathsep.join(str(Path(env["SYSTEMROOT"])/name)
                                for name in ("System32","."))
    expected=info["version"]+"+"+info["build_id"]
    result={}
    for command in PACKAGE.COMMANDS:
        exe=root/(command+".exe")
        reported=sp.check_output([str(exe),"--version"],cwd=root,env=env,
                                 text=True,errors="replace",timeout=30).strip()
        if reported!=command+" "+expected:
            raise ValueError("launcher version mismatch: "+command)
        help_text=sp.check_output([str(exe),"--help"],cwd=root,env=env,
                                  text=True,errors="replace",timeout=30)
        if not help_text.strip():
            raise ValueError("empty launcher help: "+command)
        result[command]=reported
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dist",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--revision",required=True)
    a=p.parse_args()
    if os.name!="nt" or not re.fullmatch("[a-f0-9]{40}",a.revision):
        p.error("native Windows and full source revision required")
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    root=PACKAGE.extract(a.dist.resolve(strict=True),out/"extracted",
                         "windows-x64","13.4",a.revision,architectures=["89"])
    info=verify_metadata(root,a.revision)
    launchers=verify_launchers(root,info)
    result={"archive_integrity_pass":True,"launcher_identity_pass":True,
            "gpu_inference_tested":False,"release_approved":False,
            "root":str(root),"metadata":info,"launchers":launchers,
            "inner_manifest_sha256":PACKAGE.digest(root/"SHA256SUMS.txt")}
    (out/"summary.json").write_text(json.dumps(result,indent=2))
    print(result,flush=True)


if __name__=="__main__":
    main()
