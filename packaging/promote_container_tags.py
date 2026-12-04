#!/usr/bin/env python3
"""Promote verified GHCR release images to convenient, mutable stable aliases."""
import argparse
import hashlib
import json
import re
import subprocess
import time

from registry_status import REPO, json_request, request

IMAGE = f"ghcr.io/{REPO}"
ALIASES = {"cuda12.9": "cuda12.9", "cuda13.4": "cuda13.4", "latest": "cuda13.4"}
ACCEPT = ", ".join((
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
))
STABLE = re.compile(r"rtx4090-v(\d+)\.(\d+)\.(\d+)")


def latest_stable(releases):
    candidates = []
    for release in releases:
        match = STABLE.fullmatch(release.get("tag_name", ""))
        if match and not release.get("draft") and not release.get("prerelease"):
            candidates.append((tuple(map(int, match.groups())), release["tag_name"]))
    return max(candidates)[1] if candidates else None


def current_stable():
    raw = subprocess.check_output(
        ["gh", "api", "--paginate", "--slurp", f"repos/{REPO}/releases?per_page=100"],
        text=True,
    )
    return latest_stable(r for page in json.loads(raw) for r in page)


def public_headers():
    token = json_request(f"https://ghcr.io/token?service=ghcr.io&scope=repository:{REPO}:pull")
    return {"Authorization": "Bearer " + token["token"], "Accept": ACCEPT}


def manifest_digest(tag, headers):
    raw = request(f"https://ghcr.io/v2/{REPO}/manifests/{tag}", headers)
    if raw is None:
        return None
    manifest = json.loads(raw)
    if manifest.get("schemaVersion") != 2 or not ("config" in manifest or "manifests" in manifest):
        raise ValueError(f"Unexpected image manifest: {tag}")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def promote(version, check_only=False):
    release = "rtx4090-v" + version
    if not STABLE.fullmatch(release):
        raise ValueError("Only stable releases can be promoted")
    if current_stable() != release:
        print(f"Skip {release}: not the highest published stable version")
        return
    headers = public_headers()
    # Resolve both immutable versioned source manifests before changing any alias.
    sources = {cuda: manifest_digest(f"v{version}-{cuda}", headers)
               for cuda in sorted(set(ALIASES.values()))}
    if not all(sources.values()):
        raise RuntimeError("Both versioned CUDA images must be publicly available")
    for alias, cuda in ALIASES.items():
        expected = sources[cuda]
        if current_stable() != release:
            print("A newer stable release appeared; stop promoting older tags")
            return
        if manifest_digest(alias, headers) != expected:
            if check_only:
                raise RuntimeError(f"{alias} does not match v{version}-{cuda}")
            # Copy the exact existing manifest by digest; no rebuild or layer upload.
            subprocess.run(["docker", "buildx", "imagetools", "create",
                            "--prefer-index=false", "--tag", f"{IMAGE}:{alias}",
                            f"{IMAGE}@{expected}"], check=True)
            for attempt in range(6):
                if manifest_digest(alias, headers) == expected:
                    break
                time.sleep(2)
            else:
                raise RuntimeError(f"Public digest verification failed for {alias}")
        print(f"{IMAGE}:{alias} -> v{version}-{cuda} ({expected})")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    promote(args.version, args.check_only)


if __name__ == "__main__":
    main()
