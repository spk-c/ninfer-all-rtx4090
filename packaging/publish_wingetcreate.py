#!/usr/bin/env python3
"""Update using WinGet Create, verify the exact native package, then submit."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

from registry_status import status
IDENTIFIER = "SPKC.NInferRTX4090"
REPO = "spk-c/ninfer-all-rtx4090"

COMMANDS = ("ninfer", "ninfer-serve", "ninfer_bench", "ninfer-calibrate",
            "ninfer-perplexity", "ninfer-ngram-profile")


def select_asset(release, version):
    if release["draft"] or release["prerelease"] or release["tag_name"] != f"rtx4090-v{version}":
        raise ValueError("Expected exact stable release")
    candidates = [a for a in release["assets"] if re.fullmatch(
        r"ninfer-windows-x64-cuda12\.9-sm89-[0-9a-f]{12}\.zip", a["name"])]
    if len(candidates) != 1:
        raise ValueError("Expected one CUDA 12.9 x64 ZIP")
    asset = candidates[0]
    expected_url = f"https://github.com/{REPO}/releases/download/rtx4090-v{version}/{asset['name']}"
    if asset["browser_download_url"] != expected_url or not re.fullmatch(
            r"sha256:[0-9a-f]{64}", asset.get("digest") or ""):
        raise ValueError("Invalid installer asset URL or digest")
    return asset


def validate_installer(data, asset):
    installers = data["Installers"]
    if len(installers) != 1:
        raise ValueError("Expected one installer")
    installer = installers[0]
    def effective(key):
        return installer.get(key, data.get(key))
    if (installer["Architecture"] != "x64" or effective("InstallerType") != "zip"
            or effective("NestedInstallerType") != "portable"
            or effective("ArchiveBinariesDependOnPath") is not True):
        raise ValueError("WinGet portable installer settings changed")
    if installer["InstallerUrl"] != asset["browser_download_url"] or (
            "sha256:" + installer["InstallerSha256"].lower() != asset["digest"]):
        raise ValueError("Installer URL or SHA-256 mismatch")
    dependencies = effective("Dependencies") or {}
    if not any(d["PackageIdentifier"] == "Microsoft.VCRedist.2015+.x64"
               for d in dependencies.get("PackageDependencies", [])):
        raise ValueError("VC++ runtime dependency lost")
    root = asset["name"].removesuffix(".zip")
    files = effective("NestedInstallerFiles") or []
    actual = [(f["RelativeFilePath"].replace(chr(92), "/"), f.get("PortableCommandAlias")) for f in files]
    expected = {(f"{root}/{command}.exe", command) for command in COMMANDS}
    if len(actual) != len(expected) or set(actual) != expected:
        raise ValueError("Nested executable paths or aliases changed")


def main():
    import yaml
    from submit_winget import api, manifests
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--tool", type=Path, required=True)
    args = parser.parse_args()
    version = args.version
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Expected stable version")
    existing = status("winget", version)
    if existing in ("catalog-merged", "submitted"):
        print("WinGet already", existing)
        return
    if existing != "missing":
        raise RuntimeError(f"WinGet requires manual review: {existing}")
    release = api(f"repos/{REPO}/releases/tags/rtx4090-v{version}")
    asset = select_asset(release, version)
    tool = str(args.tool.resolve(strict=True))
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([tool, "update", IDENTIFIER, "--version", version,
                        "--urls", asset["browser_download_url"] + "|x64",
                        "--out", tmp, "--no-open"], check=True)
        matches = list(Path(tmp).rglob(IDENTIFIER + ".installer.yaml"))
        if len(matches) != 1:
            raise ValueError("Expected one generated installer manifest")
        folder = matches[0].parent
        # Validate schemas and identity before submission. The generator is
        # deliberately not used to overwrite WinGet Create output.
        manifests(folder, version, release)
        validate_installer(yaml.safe_load(matches[0].read_text(encoding="utf-8-sig")), asset)
        existing = status("winget", version)
        if existing in ("catalog-merged", "submitted"):
            print("WinGet already", existing)
            return
        if existing != "missing":
            raise RuntimeError(f"WinGet requires manual review: {existing}")
        subprocess.run([tool, "submit", str(folder), "--no-open",
                        "--prtitle", f"Update: {IDENTIFIER} to {version}"], check=True)


if __name__ == "__main__":
    main()
