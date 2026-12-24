#!/usr/bin/env python3
"""Build distribution metadata from the four verified stable native builds."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import zipfile

REPO = "spk-c/ninfer-all-rtx4090"
ROOT = Path(__file__).resolve().parents[1]
COMMANDS = ["ninfer", "ninfer-serve", "ninfer_bench", "ninfer-calibrate", "ninfer-perplexity", "ninfer-ngram-profile"]
BASE = f"https://github.com/{REPO}/releases/download"
CUDA = ("12.9", "13.4")

def run(*args, **kw):
    return subprocess.run(args, check=True, **kw)

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")

def asset_set(assets, system, cuda):
    pattern = rf"ninfer-{system}-x64-cuda{re.escape(cuda)}-sm89-[0-9a-f]{{12}}"
    manifests = [name for name in assets if re.fullmatch("SHA256SUMS-" + pattern + r"\.txt", name)]
    if len(manifests) != 1:
        raise ValueError(f"Expected exactly one {system} CUDA {cuda} manifest")
    manifest = manifests[0]
    prefix = manifest.removeprefix("SHA256SUMS-").removesuffix(".txt")
    suffix = ".7z." if system == "windows" else ".tar.gz."
    parts = sorted(n for n in assets if re.fullmatch(re.escape(prefix + suffix) + r"\d{3}", n))
    if not parts or parts != [prefix + suffix + f"{i:03d}" for i in range(1, len(parts)+1)]:
        raise ValueError("Missing or non-contiguous archive volumes")
    return prefix, manifest, parts

def download(tag, asset, directory):
    name = asset["name"]
    run("gh", "release", "download", tag, "-R", REPO, "-p", name, "-D", str(directory))
    path = directory / name
    if asset.get("digest") != "sha256:" + digest(path) or path.stat().st_size != asset["size"]:
        raise ValueError("Release asset digest/size mismatch: " + name)
    return path

def verify_manifest(path, volumes):
    entries = {}
    for line in path.read_text().splitlines():
        m = re.fullmatch(r"([0-9a-f]{64})\s+\*?(.+)", line)
        if not m or m[2] in entries:
            raise ValueError("Invalid archive checksum manifest")
        entries[m[2]] = m[1]
    if set(entries) != {p.name for p in volumes}:
        raise ValueError("Archive checksum set mismatch")
    for p in volumes:
        if digest(p) != entries[p.name]:
            raise ValueError("Archive checksum mismatch: " + p.name)

def verify_root(root, tag, system, cuda, revision):
    info = json.loads((root / "BUILD-INFO.json").read_text())
    if (info["version"] != tag or info["cuda"] != cuda or info["modified_sources"] or
        info["source_revision"] != revision or list(map(str, info["architectures"])) != ["89"] or
        info["platform"] != system + "-x64"):
        raise ValueError("Native build identity mismatch")
    for line in (root / "SHA256SUMS.txt").read_text().splitlines():
        checksum, name = line.split("  ", 1)
        p = (root / name).resolve()
        if not p.is_relative_to(root.resolve()) or digest(p) != checksum:
            raise ValueError("Extracted file mismatch: " + name)
    for command in COMMANDS:
        if not (root / (command + (".exe" if system == "windows" else ""))).is_file():
            raise ValueError("Missing binary: " + command)

def part(tag, name, size, sha):
    return {"name": name, "size": size, "sha256": sha, "url": f"{BASE}/{tag}/{name}"}

def upload(tag, path, assets):
    old = assets.get(path.name)
    if old:
        if old.get("digest") != "sha256:" + digest(path):
            raise ValueError("Refusing to overwrite an existing different asset: " + path.name)
    else:
        run("gh", "release", "upload", tag, str(path), "-R", REPO)

def make_zip(root, destination):
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED, compresslevel=3, allowZip64=True) as z:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                info = zipfile.ZipInfo(path.relative_to(root.parent).as_posix(), (2020,1,1,0,0,0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                with path.open("rb") as src, z.open(info, "w", force_zip64=True) as dst:
                    shutil.copyfileobj(src, dst, 1024*1024)
    if destination.stat().st_size >= 2 * 1024**3:
        raise ValueError("Windows ZIP exceeds GitHub's per-asset size limit")

def make_managers(out, manifest):
    version = manifest["version"]
    for folder in ("npm", "python"):
        dst = out / folder
        shutil.copytree(ROOT / "packaging" / folder, dst)
        shutil.copyfile(ROOT / "LICENSE", dst / "LICENSE")
        shutil.copyfile(ROOT / "packaging/README.md", dst / "README.md")
    p = out / "npm/package.json"
    pkg = json.loads(p.read_text()); pkg["version"] = version; write_json(p, pkg)
    p = out / "python/pyproject.toml"
    p.write_text(p.read_text().replace('version = "0.0.0"', f'version = "{version}"'))
    write_json(out / "npm/release.json", manifest)
    write_json(out / "python/ninfer_rtx4090/release.json", manifest)
    winget = out / "winget"
    winget.mkdir()
    identifier = "SPKC.NInferRTX4090"
    default = manifest["variants"]["windows-12.9"]
    p = default["parts"][0]
    common = f"PackageIdentifier: {identifier}\nPackageVersion: {version}\n"
    (winget / f"{identifier}.yaml").write_text(common + "DefaultLocale: en-US\nManifestType: version\nManifestVersion: 1.28.0\n")
    (winget / f"{identifier}.locale.en-US.yaml").write_text(common + f"""PackageLocale: en-US
Publisher: SPK-C
PublisherUrl: https://github.com/spk-c
PackageName: NInfer RTX 4090
PackageUrl: https://github.com/{REPO}
License: Apache-2.0
LicenseUrl: https://github.com/{REPO}/blob/master/LICENSE
ShortDescription: Native SM89 CUDA inference engine for NVIDIA RTX 4090.
ManifestType: defaultLocale
ManifestVersion: 1.28.0
""")
    nested = "".join(f"      - RelativeFilePath: {default['root']}/{c}.exe\n        PortableCommandAlias: {c}\n" for c in COMMANDS)
    (winget / f"{identifier}.installer.yaml").write_text(common + f"""InstallerType: zip
NestedInstallerType: portable
ArchiveBinariesDependOnPath: true
Dependencies:
  PackageDependencies:
    - PackageIdentifier: Microsoft.VCRedist.2015+.x64
Installers:
  - Architecture: x64
    InstallerUrl: {p['url']}
    InstallerSha256: {p['sha256'].upper()}
    NestedInstallerFiles:
{nested}ManifestType: installer
ManifestVersion: 1.28.0
""")
    for cuda in CUDA:
        v = manifest["variants"]["windows-" + cuda]
        p = v["parts"][0]
        name = "ninfer-rtx4090" if cuda == "12.9" else "ninfer-rtx4090-cuda13"
        write_json(out / "scoop" / (name + ".json"), {
            "version": version, "description": f"NInfer SM89, CUDA {cuda}",
            "homepage": f"https://github.com/{REPO}", "license": "Apache-2.0",
            "architecture": {"64bit": {"url": p["url"], "hash": p["sha256"], "extract_dir": v["root"]}},
            "bin": [c + ".exe" for c in COMMANDS],
            "notes": "Install a compatible NVIDIA driver and Microsoft VC++ 2022 runtime. Models are separate.",
            "checkver": {"url": f"https://api.github.com/repos/{REPO}/releases/latest",
                         "regex": r'"tag_name"\s*:\s*"rtx4090-v([\d.]+)"'}
        })
    choco = out / "chocolatey"
    (choco / "tools").mkdir(parents=True)
    p = default["parts"][0]
    (choco / "ninfer-rtx4090.nuspec").write_text(f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://schemas.microsoft.com/packaging/2015/06/nuspec.xsd">
  <metadata>
    <id>ninfer-rtx4090</id><version>{version}</version>
    <title>NInfer RTX 4090</title><authors>SPK-C</authors>
    <projectUrl>https://github.com/{REPO}</projectUrl>
    <licenseUrl>https://github.com/{REPO}/blob/master/LICENSE</licenseUrl>
    <requireLicenseAcceptance>false</requireLicenseAcceptance>
    <description>Native SM89 CUDA 12.9 inference engine. NVIDIA driver and VC++ 2022 runtime required. Models not included. Native CUDA libraries are subject to bundled licenses.</description>
    <summary>NInfer RTX 4090 native inference engine</summary>
    <tags>ninfer cuda nvidia rtx4090 inference</tags>
    <packageSourceUrl>https://github.com/{REPO}/tree/master/packaging</packageSourceUrl>
    <projectSourceUrl>https://github.com/{REPO}</projectSourceUrl>
    <docsUrl>https://github.com/{REPO}#readme</docsUrl>
    <bugTrackerUrl>https://github.com/{REPO}/issues</bugTrackerUrl>
    <releaseNotes>https://github.com/{REPO}/releases</releaseNotes>
  </metadata>
  <files><file src="tools\\**" target="tools" /></files>
</package>
""")
    (choco / "tools/chocolateyinstall.ps1").write_text(f"""$ErrorActionPreference = 'Stop'
if ([Environment]::Is64BitOperatingSystem -eq $false) {{ throw 'Windows x64 is required' }}
$toolsDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
Install-ChocolateyZipPackage -PackageName 'ninfer-rtx4090' -Url64bit '{p['url']}' -UnzipLocation $toolsDir -Checksum64 '{p['sha256']}' -ChecksumType64 'sha256'
""")
    write_json(out / "release.json", manifest)

def from_published(tag, release, revision, out):
    """Reuse the immutable, already verified distribution assets for registry retries."""
    assets = {a["name"]: a for a in release["assets"]}
    with tempfile.TemporaryDirectory() as tmp:
        metadata = download(tag, assets["release.json"], Path(tmp))
        manifest = json.loads(metadata.read_text(encoding="utf-8"))
    if manifest["tag"] != tag or manifest["version"] != tag.removeprefix("rtx4090-v"):
        raise ValueError("Published distribution version mismatch")
    expected = {system + "-" + cuda for system in ("windows", "linux") for cuda in CUDA}
    if set(manifest["variants"]) != expected:
        raise ValueError("Unexpected distribution matrix")
    for system in ("windows", "linux"):
        for cuda in CUDA:
            root, checksum, names = asset_set(assets, system, cuda)
            v = manifest["variants"][system + "-" + cuda]
            if v["root"] != root or not root.endswith(revision[:12]):
                raise ValueError("Published distribution root mismatch")
            names = [root + ".zip"] if system == "windows" else names
            expected_parts = [part(tag, name, assets[name]["size"], assets[name]["digest"].removeprefix("sha256:")) for name in names]
            if v["parts"] != expected_parts:
                raise ValueError("Published distribution asset mismatch")
    make_managers(out, manifest)
    print("Recreated registry wrappers from verified published metadata")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--publish-assets", action="store_true")
    parser.add_argument("--containers", action="store_true")
    parser.add_argument("--from-published", action="store_true")
    args = parser.parse_args()
    tag = args.tag
    if not re.fullmatch(r"rtx4090-v\d+\.\d+\.\d+", tag):
        raise ValueError("Only stable RTX4090 tags are distributable")
    release = json.loads(run("gh", "api", f"repos/{REPO}/releases/tags/{tag}", capture_output=True, text=True).stdout)
    if release["draft"] or release["prerelease"]:
        raise ValueError("Not a stable release")
    version = tag.removeprefix("rtx4090-v")
    assets = {a["name"]: a for a in release["assets"]}
    revision = run("git", "rev-parse", f"refs/tags/{tag}^{{commit}}", capture_output=True, text=True).stdout.strip()
    if args.from_published:
        from_published(tag, release, revision, args.out)
        return
    manifest = {"version": version, "tag": tag, "variants": {}}
    combinations = [(s,c,*asset_set(assets,s,c)) for s in ("windows","linux") for c in CUDA]
    for system, cuda, prefix, checksum, names in combinations:
        print(f"Packaging {system} CUDA {cuda}", flush=True)
        if not prefix.endswith(revision[:12]):
            raise ValueError("Asset revision mismatch")
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            check = download(tag, assets[checksum], directory)
            volumes = [download(tag, assets[name], directory) for name in names]
            verify_manifest(check, volumes)
            unpack = directory / "unpack"; unpack.mkdir()
            if system == "windows":
                run("7z", "x", str(volumes[0]), "-o" + str(unpack), "-y", stdout=subprocess.DEVNULL)
            else:
                joined = directory / "native.tar.gz"
                with joined.open("wb") as target:
                    for p in volumes:
                        with p.open("rb") as source:
                            shutil.copyfileobj(source, target, 1024*1024)
                with tarfile.open(joined) as t:
                    t.extractall(unpack, filter="data")
                joined.unlink()
            root = unpack / prefix
            verify_root(root, tag, system, cuda, revision)
            if system == "windows":
                zip_path = directory / (prefix + ".zip")
                make_zip(root, zip_path)
                metadata = [part(tag, zip_path.name, zip_path.stat().st_size, digest(zip_path))]
                if args.publish_assets:
                    upload(tag, zip_path, assets)
            else:
                metadata = [part(tag, n, assets[n]["size"], assets[n]["digest"].split(":")[1]) for n in names]
                if args.containers:
                    if not (root / "Dockerfile").exists():
                        raise ValueError("Linux archive lacks its release Dockerfile")
                    image = f"ghcr.io/{REPO}:v{version}-cuda{cuda}"
                    run("docker", "build", "--build-arg", f"CUDA_REQUIREMENT=cuda>={cuda.split('.')[0]}.0",
                        "--label", f"org.opencontainers.image.source=https://github.com/{REPO}",
                        "--label", f"org.opencontainers.image.revision={revision}",
                        "-t", image, str(root))
                    run("docker", "run", "--rm", "--entrypoint", "/opt/ninfer/multi/ninfer-serve", image, "--version")
                    run("docker", "push", image)
                    run("docker", "image", "rm", image)
            manifest["variants"][system+"-"+cuda] = {"root": prefix, "parts": metadata}
    make_managers(args.out, manifest)
    if args.publish_assets:
        for path in [*(args.out / "scoop").glob("*.json"), args.out / "release.json"]:
            upload(tag, path, assets)
    print("Prepared all six distribution channels")

if __name__ == "__main__":
    main()
