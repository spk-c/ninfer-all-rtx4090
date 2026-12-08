#!/usr/bin/env python3
"""Submit a single official WinGet manifest version using a dedicated publisher credential."""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import subprocess
import urllib.parse
import urllib.request
import yaml
import jsonschema

FORK = "spk-c/winget-pkgs"
UPSTREAM = "microsoft/winget-pkgs"
IDENTIFIER = "SPKC.NInferRTX4090"
SCHEMA = "1.28.0"
REPO = "spk-c/ninfer-all-rtx4090"


def api(path, data=None, allow_404=False):
    args = ["gh", "api", path]
    if data is not None:
        args += ["--method", "POST", "--input", "-"]
    p = subprocess.run(args, input=json.dumps(data) if data is not None else None,
                       capture_output=True, text=True, encoding="utf-8")
    if p.returncode:
        if allow_404 and "(HTTP 404)" in p.stderr:
            return None
        raise RuntimeError(f"GitHub API request failed: {path} (exit {p.returncode})")
    return json.loads(p.stdout)


def manifests(folder, version, release):
    names = {IDENTIFIER + suffix + ".yaml": kind for suffix, kind in
             (("", "version"), (".installer", "installer"), (".locale.en-US", "defaultLocale"))}
    if {p.name for p in folder.glob("*.yaml")} != set(names):
        raise ValueError("Unexpected manifest set")
    assets = {a["browser_download_url"]: a for a in release["assets"]}
    result = {}
    for name, kind in names.items():
        data = yaml.safe_load((folder / name).read_text(encoding="utf-8"))
        if (data["PackageIdentifier"], data["PackageVersion"], data["ManifestType"]) != (IDENTIFIER, version, kind):
            raise ValueError("WinGet manifest identity mismatch")
        if kind == "installer":
            # PyYAML resolves a plain ISO date, but WinGet expects a string.
            if type(data.get("ReleaseDate")) is date:
                data["ReleaseDate"] = data["ReleaseDate"].isoformat()
            for installer in data["Installers"]:
                asset = assets[installer["InstallerUrl"]]
                if asset.get("digest") != "sha256:" + installer["InstallerSha256"].lower():
                    raise ValueError("Installer SHA-256 mismatch")
        url = f"https://aka.ms/winget-manifest.{kind}.{SCHEMA}.schema.json"
        data["ManifestVersion"] = SCHEMA
        with urllib.request.urlopen(url, timeout=30) as f:
            jsonschema.validate(data, json.load(f))
        result[name] = "# yaml-language-server: $schema=" + url + "\n\n" + yaml.safe_dump(data, sort_keys=False)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--manifests", type=Path, required=True)
    args = parser.parse_args()
    version = args.version
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Only stable releases can be submitted")
    branch = f"ninfer-rtx4090-{version}"
    prefix = f"manifests/s/SPKC/NInferRTX4090/{version}/"
    release = api(f"repos/{REPO}/releases/tags/rtx4090-v{version}")
    if release["draft"] or release["prerelease"]:
        raise ValueError("Release is not stable")
    entries = manifests(args.manifests, version, release)
    if api(f"repos/{UPSTREAM}/contents/{prefix.rstrip('/')}?ref=master", allow_404=True):
        print("Version already merged in WinGet catalog")
        return
    query = urllib.parse.urlencode({"state": "all", "head": f"spk-c:{branch}", "base": "master"})
    prs = api(f"repos/{UPSTREAM}/pulls?{query}")
    if prs:
        if prs[0]["state"] == "open":
            print("Already submitted:", prs[0]["html_url"])
            return
        raise RuntimeError("Previous PR closed; inspect Microsoft review before resubmitting")
    # Use the current upstream base without cloning the enormous winget-pkgs repository.
    base = api(f"repos/{UPSTREAM}/git/ref/heads/master")["object"]["sha"]
    if not api(f"repos/{FORK}/git/commits/{base}", allow_404=True):
        api(f"repos/{FORK}/merge-upstream", {"branch": "master"})
    tree = api(f"repos/{FORK}/git/commits/{base}")["tree"]["sha"]
    existing = api(f"repos/{FORK}/git/ref/heads/{branch}", allow_404=True)
    if existing:
        # Never overwrite a branch; verify it contains exactly the expected manifests.
        import base64
        for name, expected in entries.items():
            item = api(f"repos/{FORK}/contents/{prefix}{name}?ref={branch}")
            if base64.b64decode(item["content"]).decode("utf-8") != expected:
                raise RuntimeError("Existing submission branch differs; manual review required")
    else:
        newtree = api(f"repos/{FORK}/git/trees", {"base_tree": tree, "tree": [
            {"path": prefix + name, "mode": "100644", "type": "blob", "content": value}
            for name, value in entries.items()]})["sha"]
        commit = api(f"repos/{FORK}/git/commits", {"message": f"Update: {IDENTIFIER} to {version}",
                     "tree": newtree, "parents": [base]})["sha"]
        api(f"repos/{FORK}/git/refs", {"ref": f"refs/heads/{branch}", "sha": commit})
    pr = api(f"repos/{UPSTREAM}/pulls", {"title": f"Update: {IDENTIFIER} to {version}",
              "head": f"spk-c:{branch}", "base": "master", "body":
              "Automated publisher submission for the stable RTX 4090 portable CUDA 12.9 release.\n\n"
              "- [x] One package version; official JSON schemas validated\n"
              "- [x] Installer SHA-256 matches GitHub release asset digest\n"
              "- [ ] Local WinGet installation test (catalog validation pending)\n\n"
              f"Release: {release['html_url']}"})
    print("Submitted:", pr["html_url"])


if __name__ == "__main__":
    main()
