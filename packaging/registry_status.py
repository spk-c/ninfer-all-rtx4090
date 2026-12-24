#!/usr/bin/env python3
"""Check exact release versions without exposing credentials or confusing review with availability."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

REPO = "spk-c/ninfer-all-rtx4090"
NAME = "ninfer-rtx4090"
CHANNELS = ("npm", "pypi", "ghcr", "scoop", "chocolatey", "winget")
# First community submission. Chocolatey forbids additional submissions while
# the first package is in moderation and no version has been approved.
CHOCO_INITIAL_VERSION = "0.1.10"
CHOCO_DEFERRED = "deferred-initial-review"
# Known outstanding submission; serialize newer uploads until it clears.
CHOCO_PENDING_VERSION = "0.1.21"
CHOCO_BACKLOG = "deferred-moderation-backlog"
CHOCO_FEED = "https://community.chocolatey.org/api/v2/"


def request(url, headers=None):
    """Retry transient responses; only HTTP 404 means an absent package."""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(
                url, headers={"User-Agent": "ninfer-release-check", **(headers or {})}), timeout=20) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)
    raise RuntimeError("unreachable")


def json_request(url, headers=None):
    data = request(url, headers)
    return json.loads(data) if data is not None else None


def github(path):
    token = os.environ.get("GH_TOKEN")
    return json_request("https://api.github.com/" + path,
                        {"Authorization": f"Bearer {token}"} if token else {})


def chocolatey_exact(version):
    data = request(CHOCO_FEED + f"Packages(Id='{NAME}',Version='{version}')")
    if data is None:
        return "missing"
    fields = {n.tag.split("}")[-1]: n.text for n in ET.fromstring(data).iter()}
    if fields.get("Version") != version:
        raise ValueError("Unexpected Chocolatey package identity")
    if (fields.get("IsApproved") or "").lower() == "true":
        return "public"
    state = (fields.get("PackageStatus") or "").strip().lower()
    submission = (fields.get("PackageSubmittedStatus") or "").strip().lower()
    terminal = {"rejected", "failed", "withdrawn", "disabled", "closed"}
    for value in (state, submission):
        if value in terminal:
            return "review-" + value
    # A manually exempted package can be downloadable despite Waiting and IsApproved=false.
    if state == "exempted" and fields.get("PackageReviewedDate") and fields.get("PackageReviewer") and all(
            (fields.get(k) or "").lower() == "passing" for k in ("PackageTestResultStatus", "PackageValidationResultStatus")):
        if request(CHOCO_FEED + f"package/{NAME}/{version}") is not None:
            return "public-exempted"
    # Other Waiting submissions still require review.
    if submission == "waiting" or state == "waiting":
        return "review-waiting"
    for field in ("PackageTestResultStatus", "PackageValidationResultStatus",
                  "PackageScanStatus"):
        if (fields.get(field) or "").strip().lower() in {"failing", "failed"}:
            return "review-failed"
    if submission in {"pending", "ready", "responded", "updated"} and state in {
            "submitted", "exempted", "pending", "ready", "responded", "updated"}:
        return "submitted"
    if state == "submitted" and not submission:
        return "submitted"
    return "review-unknown"


def accepted_status(channel, result):
    return result in {"public", "submitted", "catalog-merged", "public-exempted"} or (
        channel == "chocolatey" and result in {CHOCO_DEFERRED, CHOCO_BACKLOG})


def status(channel, version):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Expected stable version")
    if channel == "npm":
        package = json_request(f"https://registry.npmjs.org/{NAME}/{version}")
        if package is None:
            return "missing"
        if package.get("version") != version or package.get("name") != NAME:
            raise ValueError("Unexpected npm package identity")
        return "public"
    if channel == "pypi":
        package = json_request(f"https://pypi.org/pypi/{NAME}/{version}/json")
        if package is None:
            return "missing"
        if package["info"]["version"] != version:
            raise ValueError("Unexpected PyPI package identity")
        kinds = {f["packagetype"] for f in package["urls"] if not f.get("yanked")}
        if not {"bdist_wheel", "sdist"} <= kinds:
            return "incomplete"
        return "public"
    if channel == "chocolatey":
        result = chocolatey_exact(version)
        if result == "missing" and version != CHOCO_INITIAL_VERSION:
            # Only defer on affirmative evidence of the original submission
            # and an empty approved-version feed. Never mask API/auth failures.
            if chocolatey_exact(CHOCO_INITIAL_VERSION) == "submitted":
                data = request(CHOCO_FEED + f"FindPackagesById()?id='{NAME}'")
                if data is not None:
                    root = ET.fromstring(data)
                    atom = "{http://www.w3.org/2005/Atom}"
                    if root.tag != atom + "feed":
                        raise ValueError("Unexpected Chocolatey version feed")
                    if not root.findall(atom + "entry") and not any(
                            link.get("rel") == "next" for link in root.findall(atom + "link")):
                        return CHOCO_DEFERRED
        return result
    if channel == "ghcr":
        token = json_request(f"https://ghcr.io/token?service=ghcr.io&scope=repository:{REPO}:pull")
        if token is None:
            return "missing"
        headers = {"Authorization": "Bearer " + token["token"],
                   "Accept": ", ".join(("application/vnd.oci.image.index.v1+json",
                                        "application/vnd.oci.image.manifest.v1+json",
                                        "application/vnd.docker.distribution.manifest.v2+json",
                                        "application/vnd.docker.distribution.manifest.list.v2+json"))}
        for cuda in ("12.9", "13.4"):
            if json_request(f"https://ghcr.io/v2/{REPO}/manifests/v{version}-cuda{cuda}", headers) is None:
                return "missing"
        return "public"
    if channel == "scoop":
        release = github(f"repos/{REPO}/releases/tags/rtx4090-v{version}")
        if release is None:
            return "missing"
        if release.get("draft") or release.get("prerelease"):
            return "missing"
        assets = {a["name"]: a for a in release["assets"]}
        for name, cuda in (("ninfer-rtx4090.json", "12.9"), ("ninfer-rtx4090-cuda13.json", "13.4")):
            asset = assets.get(name)
            if not asset:
                return "missing"
            manifest = json_request(asset["browser_download_url"])
            if not manifest or manifest.get("version") != version:
                return "incomplete"
            build = manifest["architecture"]["64bit"]
            zip_asset = assets.get(build["url"].rsplit("/", 1)[-1])
            if not zip_asset or f"cuda{cuda}-sm89-" not in zip_asset["name"] or (
                    build["url"] != zip_asset["browser_download_url"] or
                    zip_asset.get("digest") != "sha256:" + build["hash"]):
                return "incomplete"
        return "public"
    if channel == "winget":
        path = f"manifests/s/SPKC/NInferRTX4090/{version}"
        if github(f"repos/microsoft/winget-pkgs/contents/{path}?ref=master") is not None:
            return "catalog-merged"
        query = urllib.parse.urlencode({"state": "all", "head": f"spk-c:ninfer-rtx4090-{version}", "base": "master"})
        prs = github(f"repos/microsoft/winget-pkgs/pulls?{query}") or []
        if any(pr.get("state") == "open" for pr in prs):
            return "submitted"
        # WinGet Create uses a UUID branch suffix. Check actual refs first,
        # since search may not index a freshly submitted PR immediately.
        prefix = f"SPKC.NInferRTX4090-{version}-"
        refs = github(f"repos/spk-c/winget-pkgs/git/matching-refs/heads/{prefix}")
        if refs is None:
            raise RuntimeError("Cannot inspect WinGet publisher branches")
        for ref in refs:
            branch = ref["ref"].removeprefix("refs/heads/")
            if not branch.startswith(prefix):
                continue
            query = urllib.parse.urlencode({"state": "all", "head": f"spk-c:{branch}", "base": "master"})
            matches = github(f"repos/microsoft/winget-pkgs/pulls?{query}")
            if matches is None:
                raise RuntimeError("Cannot inspect WinGet Create submission")
            if not matches:
                raise RuntimeError("WinGet Create branch without PR; inspect before retrying")
            prs.extend(matches)
        if any(pr.get("state") == "open" for pr in prs):
            return "submitted"
        # Also recognize closed submissions after their source branches are deleted.
        title = f"Update: SPKC.NInferRTX4090 to {version}"
        q = urllib.parse.urlencode({"q": f'repo:microsoft/winget-pkgs is:pr author:spk-c in:title "{title}"', "per_page": 100})
        result = github(f"search/issues?{q}")
        if result is None or result.get("incomplete_results") or result.get("total_count", 0) > 100:
            raise RuntimeError("Incomplete WinGet PR search")
        prs.extend(pr for pr in result["items"] if pr.get("title") == title)
        if any(pr.get("state") == "open" for pr in prs):
            return "submitted"
        return "review-closed" if prs else "missing"
    raise ValueError("Unknown channel")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--channel", choices=CHANNELS)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--require", nargs="*", choices=CHANNELS, default=[])
    parser.add_argument("--wait", type=int, default=0, help="Seconds to poll for public package")
    args = parser.parse_args()
    if args.channel:
        deadline = time.monotonic() + args.wait
        while True:
            result = status(args.channel, args.version)
            if result not in ("missing", "incomplete") or time.monotonic() >= deadline:
                break
            time.sleep(min(10, max(0, deadline - time.monotonic())))
        print(result)
        return
    results = {}
    for channel in CHANNELS:
        try:
            results[channel] = status(channel, args.version)
        except Exception as exc:
            results[channel] = "error"
            print(f"{channel}: {type(exc).__name__}", file=sys.stderr)
    report = {"version": args.version, "channels": results}
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(f"## Distribution status — v{args.version}\n\n| Channel | Exact-version status |\n| --- | --- |\n")
            for channel, result in results.items():
                f.write(f"| {channel} | {result} |\n")
            f.write("\nCommunity moderation and catalog propagation are external. review-waiting means Chocolatey requires maintainer action; submitted is awaiting review, not public. deferred-initial-review means the requested Chocolatey version has not been submitted; the first submission still awaits approval. deferred-moderation-backlog means an older known submission is still awaiting review; the requested version has not been uploaded. Public status is not GPU qualification.\n")
    if any(not accepted_status(c, results[c]) for c in args.require):
        sys.exit(1)


if __name__ == "__main__":
    main()
