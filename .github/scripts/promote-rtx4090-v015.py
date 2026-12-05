"""One-time maintainer-approved promotion after the verified v0.1.15 matrix."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

REPO = "spk-c/ninfer-all-rtx4090"
TAG = "rtx4090-v0.1.15"
REVISION = os.environ["SOURCE_REVISION"]


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True)


def api(path):
    return json.loads(gh("api", f"repos/{REPO}/{path}"))


def version(tag):
    match = re.fullmatch(r"rtx4090-v(\d+)\.(\d+)\.(\d+)", tag)
    if not match:
        raise ValueError(f"Unexpected version: {tag}")
    return tuple(map(int, match.groups()))


def identity(release):
    return sorted((a["id"], a["name"], a["size"], a["digest"], a["state"])
                  for a in release["assets"])


def main():
    assert os.environ["GITHUB_REPOSITORY"] == REPO
    assert re.fullmatch(r"[a-f0-9]{40}", REVISION)
    refs = dict((ref, sha) for sha, ref in map(str.split, subprocess.check_output(
        ["git", "ls-remote", f"https://github.com/{REPO}.git", f"refs/tags/{TAG}",
         f"refs/tags/{TAG}^{{}}"], text=True).splitlines()))
    assert refs.get(f"refs/tags/{TAG}^{{}}", refs.get(f"refs/tags/{TAG}")) == REVISION
    release = api(f"releases/tags/{TAG}")
    assert release["tag_name"] == TAG and not release["draft"]
    assert f"Source: {REVISION}." in release["body"]
    assert "All four variants passed hosted build, package, loader and checksum verification." in release["body"]
    assets = {a["name"]: a for a in release["assets"]}
    assert len(assets) == len(release["assets"])
    expected = set()
    for platform, cuda, ext in (("windows", "13.4", "7z"), ("windows", "12.9", "7z"),
                                ("linux", "12.9", "tar.gz"), ("linux", "13.4", "tar.gz")):
        base = f"ninfer-{platform}-x64-cuda{cuda}-sm89-{REVISION[:12]}"
        manifest = f"SHA256SUMS-{base}.txt"
        volumes = sorted(n for n in assets if n.startswith(f"{base}.{ext}."))
        assert volumes and volumes == [f"{base}.{ext}.{i:03d}" for i in range(1, len(volumes)+1)]
        expected.update([manifest, *volumes])
    assert set(assets) == expected
    for a in assets.values():
        assert a["state"] == "uploaded" and a["size"] > 0
        assert re.fullmatch(r"sha256:[a-f0-9]{64}", a["digest"])
    assert version(api("releases/latest")["tag_name"]) <= version(TAG)
    before = identity(release)
    if release["prerelease"]:
        old = "**GPU-unverified prerelease.** Separate real RTX 4090 inference verification is required before stable promotion."
        new = ("**Stable release (maintainer-approved).** The four published archives passed hosted "
               "build, package, loader and checksum verification. Local RTX 4090 source-build "
               "qualification covered Vision overlay, DFlash2, media rounds and initial performance. "
               "Additional GPU tests were waived by the maintainer; exact published archive GPU "
               "qualification has not been performed.")
        assert release["body"].count(old) == 1
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "notes.md"
            path.write_text(release["body"].replace(old, new, 1), encoding="utf-8")
            assert identity(api(f"releases/tags/{TAG}")) == before
            gh("release", "edit", TAG, "-R", REPO, "--prerelease=false", "--latest",
               "--title", "NInfer RTX 4090 v0.1.15 Stable - Windows/Linux CUDA 12.9/13.4",
               "--notes-file", str(path))
    after = api(f"releases/tags/{TAG}")
    assert after["id"] == release["id"] and identity(after) == before
    assert not after["draft"] and not after["prerelease"]
    assert api("releases/latest")["tag_name"] == TAG
    print(f"{TAG} is stable; immutable source and archive identities verified.")
    # GITHUB_TOKEN release events do not start other workflows. Dispatch explicitly.
    gh("workflow", "run", "package-distribution.yml", "-R", REPO, "--ref", "master",
       "-f", f"tag={TAG}", "-f", "publish=true")
    print("Package distribution dispatched.")


if __name__ == "__main__":
    main()
