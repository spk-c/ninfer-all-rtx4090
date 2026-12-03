"""Cancel only active pull_request runs demonstrably belonging to closed PRs."""
import json
import os
import subprocess
from urllib.parse import urlencode

ACTIVE = ("queued", "in_progress", "waiting", "pending", "requested")


def obsolete(run, api):
    if run.get("event") != "pull_request" or run.get("status") not in ACTIVE:
        return False
    # Prefer GitHub's explicit PR association; never infer solely from a commit SHA.
    numbers = {pr["number"] for pr in run.get("pull_requests", []) if pr.get("number")}
    if numbers:
        prs = [api(f"pulls/{number}") for number in sorted(numbers)]
        return all(pr.get("state") == "closed" for pr in prs)
    head = run.get("head_repository") or {}
    owner = (head.get("owner") or {}).get("login")
    branch = run.get("head_branch")
    if not owner or not branch or not head.get("full_name") or not run.get("head_sha"):
        return False
    prs = api("pulls?" + urlencode({"state": "all", "head": f"{owner}:{branch}", "per_page": 100}), pages=True)
    # A branch reused in an open PR is not safe to cancel. A missing match is also
    # ambiguous (e.g. GitHub has dropped fork metadata); leave it to normal CI.
    if any(pr.get("state") != "closed" for pr in prs):
        return False
    return any(pr.get("head", {}).get("sha") == run["head_sha"]
               and (pr.get("head", {}).get("repo") or {}).get("full_name") == head["full_name"]
               and pr.get("head", {}).get("ref") == branch
               for pr in prs)


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    dry = os.environ.get("DRY_RUN", "").lower() == "true"

    def api(path, pages=False):
        args = ["gh", "api"]
        if pages:
            args += ["--paginate", "--slurp"]
        data = json.loads(subprocess.check_output(args + [f"repos/{repo}/{path}"], text=True))
        if pages and path.startswith("pulls?"):
            return [item for page in data for item in page]
        return data

    seen = set()
    for status in ACTIVE:
        pages = api("actions/runs?" + urlencode({"event": "pull_request", "status": status, "per_page": 100}), pages=True)
        for page in pages:
            for run in page["workflow_runs"]:
                ident = run["id"]
                if ident in seen:
                    continue
                seen.add(ident)
                if not obsolete(run, api):
                    continue
                # Re-read before cancellation; another workflow may have finished it.
                current = api(f"actions/runs/{ident}")
                if not obsolete(current, api):
                    continue
                if dry:
                    print(f"Would cancel closed-PR run {ident}", flush=True)
                    continue
                result = subprocess.run(["gh", "api", "-X", "POST",
                                         f"repos/{repo}/actions/runs/{ident}/cancel", "--silent"],
                                        capture_output=True, text=True)
                if result.returncode:
                    if api(f"actions/runs/{ident}")["status"] == "completed":
                        continue
                    print(f"::warning::Could not cancel closed-PR run {ident}: exit {result.returncode}", flush=True)
                else:
                    print(f"Cancellation requested for closed-PR run {ident}", flush=True)


if __name__ == "__main__":
    main()
