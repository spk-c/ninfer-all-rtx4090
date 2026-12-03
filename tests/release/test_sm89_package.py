"""SM89-only archive verification with actual 7-Zip, no GPU use."""
import importlib.util
import json
from pathlib import Path
import shutil
import pytest

ROOT=Path(__file__).resolve().parents[2]
SPEC=importlib.util.spec_from_file_location("verify_sm89",ROOT/"bench/agentic_ab/verify_sm89_package.py")
VERIFY=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VERIFY)
PACKAGE=VERIFY.PACKAGE
REV="a"*40
NAME=f"ninfer-windows-x64-cuda13.4-sm89-{REV[:12]}"


def hashes(root):
    (root/"SHA256SUMS.txt").write_text("".join(
        f"{PACKAGE.digest(p)}  {p.relative_to(root).as_posix()}\n"
        for p in sorted(root.rglob("*")) if p.is_file() and p.name!="SHA256SUMS.txt"))


@pytest.fixture
def package(tmp_path):
    root=tmp_path/NAME
    root.mkdir()
    files={"BUILD-INFO.json":json.dumps(dict(layout="shared-runtime-v1",source_revision=REV,
        modified_sources=False,platform="windows-x64",cuda="13.4",architectures=["89"],
        commands=PACKAGE.COMMANDS,kernel_dll=True,version="fixture",build_id=REV)),
        "LICENSE":"fixture",
        "backends/cuda13/architectures.txt":"89",
        **{"backends/cuda13/"+name:"fixture" for name in ("ninfer-runtime.dll","ninfer_kernels.dll",
            "cublas64_13.dll","cublasLt64_13.dll","NVIDIA-CUDA-EULA.txt")},
        **{c+".exe":"not executable" for c in PACKAGE.COMMANDS},
        **{f"help/{c}.txt":"help" for c in PACKAGE.COMMANDS}}
    for name,data in files.items():
        p=root/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(data)
    hashes(root)
    return root


def test_sm89_metadata_and_required_dlls(package):
    assert VERIFY.verify_metadata(package,REV)["architectures"]==["89"]
    (package/"backends/cuda13/ninfer_kernels.dll").unlink()
    hashes(package)
    with pytest.raises(ValueError,match="missing package dependency"):
        VERIFY.verify_metadata(package,REV)


def test_wrong_architecture_rejected(package):
    p=package/"BUILD-INFO.json"
    d=json.loads(p.read_text());d["architectures"]=["86"];p.write_text(json.dumps(d))
    hashes(package)
    with pytest.raises(ValueError,match="metadata"):
        VERIFY.verify_metadata(package,REV)


def test_noncanonical_checksum_path_rejected(package):
    p=package/"SHA256SUMS.txt"
    p.write_text(p.read_text().replace("  LICENSE","  ./LICENSE"))
    with pytest.raises(ValueError,match="Invalid package checksum path"):
        VERIFY.verify_metadata(package,REV)


@pytest.mark.skipif(shutil.which("7z") is None,reason="7-Zip unavailable")
def test_real_7zip_extract_and_unlisted_volume(package):
    PACKAGE.archive(package,"windows-x64")
    root=PACKAGE.extract(package.parent,package.parent/"extract","windows-x64","13.4",REV,architectures=["89"])
    assert VERIFY.verify_metadata(root,REV)["build_id"]==REV
    extra=package.parent/(NAME+".7z.002")
    assert not extra.exists()
    extra.write_bytes(b"unexpected archive part")
    with pytest.raises(ValueError,match="cover all volumes"):
        PACKAGE.extract(package.parent,package.parent/"bad","windows-x64","13.4",REV,architectures=["89"])
    assert not (package.parent/"bad").exists()

def test_launcher_verification_with_uppercase_windows_environment(package, monkeypatch):
    # Windows os.environ normalizes keys to uppercase when copied to dict.
    monkeypatch.setattr(VERIFY.os, "environ", {"SYSTEMROOT": r"C:\Windows", "PATH": "untrusted"})
    calls = []

    def output(args, *, cwd, env, **kwargs):
        assert cwd == package
        assert env["PATH"] == VERIFY.os.pathsep.join(
            str(Path(r"C:\Windows") / name) for name in ("System32", "."))
        assert "untrusted" not in env["PATH"]
        calls.append(args)
        return Path(args[0]).stem + " fixture+" + REV if args[1] == "--version" else "help"

    monkeypatch.setattr(VERIFY.sp, "check_output", output)
    info = VERIFY.verify_metadata(package, REV)
    assert len(VERIFY.verify_launchers(package, info)) == len(PACKAGE.COMMANDS)
    assert len(calls) == 2 * len(PACKAGE.COMMANDS)
