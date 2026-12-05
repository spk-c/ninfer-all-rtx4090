"""Refresh the stable download section without replacing binary assets."""
import argparse
import json
from pathlib import Path
import re
import tempfile

from generate import REPO, CUDA, asset_set, run, upload

START = "<!-- rtx4090-downloads:start -->"
END = "<!-- rtx4090-downloads:end -->"


def render(tag, assets):
    url = f"https://github.com/{REPO}/releases/download/{tag}/"
    def link(name, label):
        return f"[{label}]({url}{name})"

    def checked(name):
        a = assets[name]
        if (a.get("state") != "uploaded" or not re.fullmatch(r"sha256:[0-9a-f]{64}", a.get("digest") or "")
                or not isinstance(a.get("size"), int) or a["size"] <= 0):
            raise ValueError(f"Unverified release asset: {name}")
        return a

    def mb(names):
        return f"{sum(checked(n)['size'] for n in names) / 1_000_000:,.0f} MB"

    rows = [START, "## Downloads", "",
            "Choose **one** OS/CUDA combination. Windows ZIP files are easiest to extract; 7-Zip archives are smaller. CUDA 13.4 is the preferred starting point with a compatible driver; use 12.9 if your driver requires it.",
            "", "| Platform | CUDA | Compact archive | Windows ZIP | Checksums |",
            "| --- | --- | --- | --- | --- |"]
    names = []
    for system in ("windows", "linux"):
        for cuda in reversed(CUDA):
            root, manifest, parts = asset_set(assets, system, cuda)
            names.extend(parts)
            checked(manifest)
            links = ", ".join(link(n, "Download" if len(parts) == 1 else n.rsplit(".", 1)[-1]) for n in parts)
            compact = f"{links} ({mb(parts)})"
            z = root + ".zip"
            zip_link = "-"
            if system == "windows":
                names.append(z)
                zip_link = link(z, mb([z]))
            rows.append(f"| {system.title()} x64 | {cuda} | {compact} | {zip_link} | {link(manifest, 'SHA-256 (compact)')} |")
    sums = "".join(f"{checked(n)['digest'][7:]}  {n}\n" for n in sorted(names))
    rows += ["", f"**{link('SHA256SUMS.txt', 'SHA-256 checksums for every binary archive (including ZIP)')}**",
             "", "Download all numbered parts of your selected compact archive. On Windows, extract the ZIP normally or open .7z.001 in 7-Zip. On Linux, concatenate the numbered parts in order and pipe to tar -xz (a single .001 can be extracted directly with tar -xzf). Verify only the files you downloaded against the manifest.",
             "", "## Installation", "", "With Node.js 22+ and tar:", "", "```sh",
             f"npm install -g ninfer-rtx4090@{tag.removeprefix('rtx4090-v')}", "ninfer doctor", "ninfer setup", "```",
             "", "Or with Python 3.12+:", "", "```sh",
             f"python -m pip install ninfer-rtx4090=={tag.removeprefix('rtx4090-v')}", "ninfer doctor", "ninfer setup", "```",
             "", "Registry publication can lag GitHub; use the manual downloads above if the requested version is not yet available. WinGet and Chocolatey may require catalog approval.",
             "", "## Requirements", "", "- RTX 4090 (24 GB VRAM, SM89), a compatible NVIDIA driver, and sufficient system RAM/disk for the selected model and offload configuration.",
             "- Windows x64: Microsoft Visual C++ 2022 x64 runtime. Linux x64: Debian 13 / glibc 2.41 or newer plus the required system libraries.",
             "- CUDA runtime libraries are bundled; no local CUDA Toolkit or compilation is needed. Model weights are separate. Large models and contexts may require host offloading.",
             "", f"[Installation and driver guide](https://github.com/{REPO}/blob/{tag}/docs/package-managers.md) | [Linux compatibility](https://github.com/{REPO}/blob/{tag}/docs/rtx4090-linux-release.md)",
             END]
    return "\n".join(rows), sums


def replace_section(body, section):
    if body.count(START) != 1 or body.count(END) != 1 or body.index(START) > body.index(END):
        raise ValueError("Invalid download markers")
    return body[:body.index(START)] + section + body[body.index(END) + len(END):]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--notes-file", type=Path)
    parser.add_argument("--title")
    args = parser.parse_args()
    tag = args.tag
    if not re.fullmatch(r"rtx4090-v\d+\.\d+\.\d+", tag):
        raise ValueError("Invalid release tag")
    release = json.loads(run("gh", "api", f"repos/{REPO}/releases/tags/{tag}", capture_output=True, text=True).stdout)
    if release["draft"] or release["prerelease"]:
        raise ValueError("Only stable releases can be updated")
    body = args.notes_file.read_text(encoding="utf-8") if args.notes_file else release["body"]
    if START not in body and END not in body and not args.notes_file:
        print("Legacy release without managed markers; unchanged.")
        return
    assets = {a["name"]: a for a in release["assets"]}
    section, sums = render(tag, assets)
    updated = replace_section(body, section)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "SHA256SUMS.txt"
        path.write_bytes(sums.encode("utf-8"))
        upload(tag, path, assets)
        notes = Path(tmp) / "notes.md"
        notes.write_bytes(updated.encode("utf-8"))
        if updated != release["body"] or (args.title and args.title != release["name"]):
            extra = ["--title", args.title] if args.title else []
            run("gh", "release", "edit", tag, "-R", REPO, "--notes-file", str(notes), *extra)
    print("Verified archive metadata and refreshed stable release downloads")


if __name__ == "__main__":
    main()
