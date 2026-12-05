"""Promote a completed verified native matrix only on explicit maintainer approval."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

REPO = "spk-c/ninfer-all-rtx4090"
TAG_PATTERN = r"rtx4090-v(\d+)\.(\d+)\.(\d+)"
VARIANTS = (("windows", "13.4", "7z"), ("windows", "12.9", "7z"),
            ("linux", "12.9", "tar.gz"), ("linux", "13.4", "tar.gz"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True)


def api(path):
    return json.loads(gh("api", f"repos/{REPO}/{path}"))


def version(tag):
    match = re.fullmatch(TAG_PATTERN, tag)
    require(match, "Invalid release tag")
    return tuple(map(int, match.groups()))


def identity(release):
    return sorted((a["id"], a["name"], a["size"], a["digest"], a["state"])
                  for a in release["assets"])


def validate_assets(release, revision, directory):
    assets = {a["name"]: a for a in release["assets"]}
    require(len(assets) == len(release["assets"]), "Duplicate assets")
    expected = set()
    for platform, cuda, ext in VARIANTS:
        base = f"ninfer-{platform}-x64-cuda{cuda}-sm89-{revision[:12]}"
        manifest = f"SHA256SUMS-{base}.txt"
        volumes = sorted(n for n in assets if n.startswith(f"{base}.{ext}."))
        require(volumes and volumes == [f"{base}.{ext}.{i:03d}"
                                        for i in range(1, len(volumes)+1)],
                f"Missing or incomplete volumes for {base}")
        expected.update([manifest, *volumes])
        require(manifest in assets, f"Missing manifest {manifest}")
        gh("release", "download", release["tag_name"], "-R", REPO,
           "--pattern", manifest, "--dir", str(directory))
        path = directory / manifest
        require(assets[manifest]["digest"] == "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
                "Manifest asset digest mismatch")
        rows = [line.split() for line in path.read_text().splitlines() if line.strip()]
        require(len(rows) == len(volumes), "Incomplete checksum list")
        for row, name in zip(rows, volumes):
            require(len(row) == 2 and row[1].lstrip("*") == name
                    and assets[name]["digest"] == "sha256:" + row[0],
                    f"Volume checksum mismatch: {name}")
    require(set(assets) == expected, "Unexpected prerelease assets")
    for a in assets.values():
        require(a["state"] == "uploaded" and a["size"] > 0
                and re.fullmatch(r"sha256:[a-f0-9]{64}", a["digest"]),
                "Invalid uploaded asset")


def main():
    require(os.environ["GITHUB_REPOSITORY"] == REPO, "Wrong repository")
    require(os.environ["APPROVAL"] == "APPROVE-STABLE", "Explicit approval required")
    tag, run_id = os.environ["RELEASE_TAG"], os.environ["MATRIX_RUN"]
    version(tag)
    require(re.fullmatch(r"[0-9]+", run_id), "Invalid matrix run ID")
    refs = dict((ref, sha) for sha, ref in map(str.split, subprocess.check_output(
        ["git", "ls-remote", f"https://github.com/{REPO}.git", f"refs/tags/{tag}",
         f"refs/tags/{tag}^{{}}"], text=True).splitlines()))
    revision = refs.get(f"refs/tags/{tag}^{{}}", refs.get(f"refs/tags/{tag}"))
    require(revision and re.fullmatch(r"[a-f0-9]{40}", revision), "Tag not found")
    run = api(f"actions/runs/{run_id}")
    require(run["path"].split("@", 1)[0] == ".github/workflows/rtx4090-release-matrix.yml"
            and run["head_branch"] == "master" and run["head_sha"] == revision
            and run["status"] == "completed" and run["conclusion"] == "success"
            and run["head_repository"]["full_name"] == REPO,
            "Successful trusted matrix for this exact revision required")
    pages = json.loads(gh("api", "--paginate", "--slurp",
                          f"repos/{REPO}/actions/runs/{run_id}/jobs?per_page=100"))
    require(any(j["name"] == "publish" and j["conclusion"] == "success"
                for page in pages for j in page["jobs"]), "Successful publish job required")
    release = api(f"releases/tags/{tag}")
    require(release["tag_name"] == tag and not release["draft"], "Published release required")
    if not release["prerelease"]:
        print("Already stable; no changes or duplicate distribution dispatch.")
        return
    require(f"Source: {revision}." in release["body"], "Release source differs")
    require("All four variants passed hosted build, package, loader and checksum verification."
            in release["body"], "Missing native verification evidence")
    require(version(api("releases/latest")["tag_name"]) <= version(tag),
            "Refusing to replace a newer stable release")
    before = identity(release)
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        validate_assets(release, revision, directory)
        old = "**GPU-unverified prerelease.** Separate real RTX 4090 inference verification is required before stable promotion."
        require(release["body"].count(old) == 1, "Unexpected qualification marker")
        new = ("**Stable release (maintainer-approved).** The four published archives passed hosted "
               "build, package, loader and checksum verification. Consult the release-specific "
               "qualification notes: stable promotion does not itself certify exact-archive GPU inference.")
        path = directory / "notes.md"
        path.write_text(release["body"].replace(old, new, 1), encoding="utf-8")
        current = api(f"releases/tags/{tag}")
        require(current["prerelease"] and not current["draft"]
                and current["id"] == release["id"] and current["body"] == release["body"]
                and identity(current) == before, "Concurrent release modification")
        require(version(api("releases/latest")["tag_name"]) <= version(tag),
                "Newer stable release appeared during verification")
        gh("release", "edit", tag, "-R", REPO, "--prerelease=false", "--latest",
           "--title", f"NInfer RTX 4090 v{tag.removeprefix('rtx4090-v')} Stable - Windows/Linux CUDA 12.9/13.4",
           "--notes-file", str(path))
    after = api(f"releases/tags/{tag}")
    require(after["id"] == release["id"] and identity(after) == before
            and not after["draft"] and not after["prerelease"], "Promotion verification failed")
    require(api("releases/latest")["tag_name"] == tag, "Latest verification failed")
    print(f"{tag}: stable promotion verified; tag and native assets unchanged.")
    gh("workflow", "run", "package-distribution.yml", "-R", REPO, "--ref", "master",
       "-f", f"tag={tag}", "-f", "publish=true")
    gh("workflow", "run", "website-release-sync.yml", "-R", REPO, "--ref", "master")
    print("Distribution and website refresh dispatched.")


if __name__ == "__main__":
    main()
