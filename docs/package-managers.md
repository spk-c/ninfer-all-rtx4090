<div align="center">

# Install NInfer RTX 4090

**Native CUDA inference · Windows & Linux · Six distribution channels**

[![Release](https://img.shields.io/github/v/release/spk-c/ninfer-all-rtx4090?label=Release&color=76B900)](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest)
[![npm](https://img.shields.io/npm/v/ninfer-rtx4090?logo=npm&label=npm&color=CB3837)](https://www.npmjs.com/package/ninfer-rtx4090)
[![PyPI](https://img.shields.io/pypi/v/ninfer-rtx4090?logo=pypi&label=PyPI&color=3775A9)](https://pypi.org/project/ninfer-rtx4090/)
[![Distribution](https://github.com/spk-c/ninfer-all-rtx4090/actions/workflows/package-distribution.yml/badge.svg)](https://github.com/spk-c/ninfer-all-rtx4090/actions/workflows/package-distribution.yml)

[Quick install](#installation) · [First run](#first-run) · [CUDA variants](#cuda-variants) · [Docker](#docker--ghcr) · [Troubleshooting](#troubleshooting) · [Publishing](#maintainer-publishing)

</div>

---

## Choose your package manager

Every channel uses the same verified **SM89 native release binaries**, optimized for the NVIDIA RTX 4090. No local compilation. Model weights are downloaded separately.

| Distribution | Platform | CUDA | Availability |
| :--- | :--- | :--- | :--- |
| [![npm](https://img.shields.io/badge/npm-CB3837?logo=npm&logoColor=white&style=flat-square)](https://www.npmjs.com/package/ninfer-rtx4090) | Windows / Linux | Auto-select | Public |
| [![PyPI](https://img.shields.io/badge/PyPI-3775A9?logo=pypi&logoColor=white&style=flat-square)](https://pypi.org/project/ninfer-rtx4090/) | Windows / Linux | Auto-select | Public |
| [![Docker](https://img.shields.io/badge/Docker%20%2F%20GHCR-2496ED?logo=docker&logoColor=white&style=flat-square)](https://github.com/spk-c/ninfer-all-rtx4090/pkgs/container/ninfer-all-rtx4090) | Linux containers | 12.9 / 13.4 | Public |
| [![Scoop](https://img.shields.io/badge/Scoop-3949AB?logo=windows&logoColor=white&style=flat-square)](#scoop) | Windows | 12.9 / 13.4 | Direct manifests |
| [![Chocolatey](https://img.shields.io/badge/Chocolatey-80B5E3?logo=chocolatey&logoColor=white&style=flat-square)](https://community.chocolatey.org/packages/ninfer-rtx4090) | Windows | 12.9 | [Community review](https://community.chocolatey.org/packages/ninfer-rtx4090) |
| [![WinGet](https://img.shields.io/badge/WinGet-0078D4?logo=windows&logoColor=white&style=flat-square)](https://github.com/microsoft/winget-pkgs/pull/496911) | Windows | 12.9 | [Catalog submission](https://github.com/microsoft/winget-pkgs/pull/496911) |

> [!NOTE]
> Chocolatey and WinGet require registry approval before normal installation. Follow the linked package or submission for the current status. Use npm, PyPI or [GitHub Releases](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest) in the meantime.

### Verified distribution status (2026-12-05)

Exact v0.1.15 status: npm, PyPI, GHCR (both CUDA variants) and Scoop are public, as confirmed by direct registry queries. WinGet is submitted, not yet in the public catalog. Chocolatey v0.1.10 awaits initial moderation; v0.1.15 is deferred, not submitted.
The [initial v0.1.15 distribution run](https://github.com/spk-c/ninfer-all-rtx4090/actions/runs/47570068765) published the packages and passed registry verification, but npm and PyPI installation checks failed during index propagation. Subsequent independent npm and isolated PyPI installs returned package version 0.1.15. Both installation checks now have bounded retries; the PyPI test uses the official simple index explicitly. Publication is never retried blindly. Registry propagation
may lag GitHub stable publication. Check exact versions rather than inferring
availability from a release badge or a successful submission.

[Registry status workflow](https://github.com/spk-c/ninfer-all-rtx4090/actions/workflows/package-distribution.yml).

### Requirements

- NVIDIA RTX 4090 (SM89), x64 Windows or Linux, and a compatible NVIDIA driver.
- Windows: Microsoft Visual C++ 2022 runtime. Linux: runtime libraries listed in the extracted archive's `packages/multi.txt`; see the [native Linux release guide](release-archive-linux.md).
- npm: Node.js 22+ and `tar`. PyPI: Python 3.12+.
- Enough free disk space for the native binaries and your models.

## Installation

### npm

Recommended for Node.js developers and coding-agent environments.

```sh
npm install -g ninfer-rtx4090
ninfer doctor
ninfer setup
```

Upgrade with `npm install -g ninfer-rtx4090@latest`. Try without a global install: `npx ninfer-rtx4090 doctor`.

### PyPI

Recommended for Python and virtual environments.

```sh
python -m pip install ninfer-rtx4090
ninfer doctor
ninfer setup
```

Upgrade with `python -m pip install --upgrade ninfer-rtx4090`. Make sure `python` resolves to Python 3.12 or newer.

### Scoop

Install directly from the latest stable GitHub release. No custom bucket is required.

**CUDA 12.9**

```powershell
scoop install https://github.com/spk-c/ninfer-all-rtx4090/releases/latest/download/ninfer-rtx4090.json
```

**CUDA 13.4**

```powershell
scoop install https://github.com/spk-c/ninfer-all-rtx4090/releases/latest/download/ninfer-rtx4090-cuda13.json
```

For direct manifests, uninstall the installed package and reinstall from the latest URL to upgrade. A managed Scoop bucket can provide normal bucket-based updates.

### Chocolatey

Available through the community repository after moderation:

```powershell
choco install ninfer-rtx4090 -y
```

Upgrade with `choco upgrade ninfer-rtx4090 -y`. [Package status](https://community.chocolatey.org/packages/ninfer-rtx4090).

### WinGet

Available through the Windows Package Manager catalog after approval:

```powershell
winget install --id SPKC.NInferRTX4090 --exact
```

Upgrade with `winget upgrade --id SPKC.NInferRTX4090 --exact`. [Initial catalog submission](https://github.com/microsoft/winget-pkgs/pull/496911).

## First run

The npm and PyPI packages are lightweight launchers. They select a native build, download its version-pinned archive, verify its size and SHA-256 checksum, and extract it to a shared cache. Native execution is local.

| Command | Purpose |
| :--- | :--- |
| `ninfer doctor` | Inspect GPU/driver and selected CUDA variant |
| `ninfer setup` | Download and verify the native build |
| `ninfer --package-version` | Show the pinned launcher release |
| `ninfer serve [args]` | Start the native inference server |
| `ninfer benchmark [args]` | Run the native benchmark |
| `ninfer calibrate [args]` | Run native calibration |
| `ninfer perplexity [args]` | Run native perplexity evaluation |
| `ninfer update` | Print the package upgrade command and prepare the currently pinned native build |

Portable Windows packages expose the native executable names directly, such as `ninfer-serve` and `ninfer_bench`. Launcher-specific commands in this table apply to npm and PyPI.

## CUDA variants

| Native build | Windows x64 | Linux x64 |
| :--- | :---: | :---: |
| CUDA 12.9 / SM89 | Yes | Yes |
| CUDA 13.4 / SM89 | Yes | Yes |

npm and PyPI automatically select CUDA 13.4 if `nvidia-smi` reports CUDA major version 13 or later; otherwise they select CUDA 12.9. Ensure your driver supports the exact selected runtime. WinGet and Chocolatey use CUDA 12.9. Scoop and Docker let you choose explicitly.

<details>
<summary><strong>Override the CUDA selection or cache directory</strong></summary>

**PowerShell**

```powershell
$env:NINFER_CUDA_VARIANT = "12.9"
$env:NINFER_RTX4090_HOME = "D:\NInfer\cache"
ninfer setup
```

**Linux shell**

```bash
export NINFER_CUDA_VARIANT=12.9
export NINFER_RTX4090_HOME="$HOME/ninfer-cache"
ninfer setup
```

Without an override, both launchers use `~/.cache/ninfer-rtx4090`. Uninstalling a launcher does not delete the native cache or downloaded models. Keep model data outside package-managed installation directories.

</details>

## Docker / GHCR

[![GHCR](https://img.shields.io/badge/Container%20registry-GHCR-181717?logo=github&logoColor=white)](https://github.com/spk-c/ninfer-all-rtx4090/pkgs/container/ninfer-all-rtx4090)

Use the NVIDIA Container Toolkit or Docker Desktop with GPU support. Images contain the SM89 build and native runtime, but no model weights.

| Image tag | Runtime |
| :--- | :--- |
| `vX.Y.Z-cuda12.9` | CUDA 12.9 |
| `vX.Y.Z-cuda13.4` | CUDA 13.4 |

For the newest published stable container, use the floating tags:

| Moving tag | Runtime |
| :--- | :--- |
| `latest` | CUDA 13.4 (default) |
| `cuda13.4` | CUDA 13.4 |
| `cuda12.9` | CUDA 12.9 |

~~~bash
docker pull ghcr.io/spk-c/ninfer-all-rtx4090:latest
docker pull ghcr.io/spk-c/ninfer-all-rtx4090:cuda12.9
~~~

Both versioned images must exist before the workflow promotes these aliases. Backfills of older releases and prereleases do not move the stable tags. Use a versioned tag or an image digest for reproducibility. Running containers do not update automatically.

Example using release `v0.1.10`:

```bash
docker pull ghcr.io/spk-c/ninfer-all-rtx4090:v0.1.10-cuda13.4
```

Download a model into a persistent volume:

```bash
docker run --rm --gpus all -v ninfer-models:/models ghcr.io/spk-c/ninfer-all-rtx4090:v0.1.10-cuda13.4 download qwen38-27b
```

Start inference with the same model volume and a localhost-only port:

```bash
docker run --rm --gpus all -p 127.0.0.1:8080:8080 -v ninfer-models:/models ghcr.io/spk-c/ninfer-all-rtx4090:v0.1.10-cuda13.4 run qwen38-27b
```

## Troubleshooting

| Symptom | What to check |
| :--- | :--- |
| GPU or driver not detected | Run `nvidia-smi` and, for launchers, `ninfer doctor` |
| CUDA runtime mismatch | Update the NVIDIA driver or select CUDA 12.9 explicitly |
| Windows DLL error | Install the VC++ 2022 runtime |
| Linux missing library | See the [native release guide](release-archive-linux.md) |
| Wrong `ninfer` on PATH | Use `Get-Command ninfer -All` on PowerShell or `type -a ninfer` on Linux |
| Download or checksum failure | Check network connectivity and free disk space; use official release assets |
| Package not found | Check registry approval, runtime prerequisites and package name |

> [!TIP]
> Install only one launcher into the same PATH unless you intentionally want to switch between them. The npm and PyPI caches can be shared.

## Maintainer publishing

<details>
<summary><strong>Release pipeline, registry authorization and targeted backfills</strong></summary>

### Release pipeline

Stable RTX4090 releases trigger the [RTX 4090 package distribution workflow](https://github.com/spk-c/ninfer-all-rtx4090/actions/workflows/package-distribution.yml). A daily fallback checks the latest stable release and retries missing registry publications without uploading versions that are already available. The prepare job validates GitHub asset digests, original SHA-256 manifests, BUILD-INFO identity and internal checksums for all four builds. It creates portable Windows ZIPs, publishes versioned GHCR images and uploads Scoop manifests. Existing different release assets are not overwritten.

The `package-distribution` artifact contains npm, Python, WinGet, Scoop and Chocolatey packaging sources.

### Registry configuration

| Channel | Authorization | Release behavior |
| :--- | :--- | :--- |
| npm | Trusted Publishing; environment `npm`; `NINFER_PUBLISH_NPM=true` | Automated publish; first claim may require manual authentication |
| PyPI | Trusted Publisher; environment `pypi`; `NINFER_PUBLISH_PYPI=true` | Automated publish |
| Chocolatey | `CHOCO_API_KEY` environment secret; environment `chocolatey`; `NINFER_PUBLISH_CHOCO=true` | Automated submission; moderation applies |
| GHCR | GitHub Actions package permissions; public visibility | Versioned container images |
| Scoop | GitHub release assets | Generated manifests; community bucket inclusion is separate |
| WinGet | `WINGET_PUBLISH_TOKEN` environment secret; environment `winget`; `NINFER_PUBLISH_WINGET=true` | Automated PR when enabled; each version requires catalog approval |

For npm and PyPI, the trusted workflow is `package-distribution.yml` in `spk-c/ninfer-all-rtx4090`. Never commit registry credentials to Git. Enable publishing only after confirming the registry identity and package name.

### Manual dispatch

Run from `master` with a stable release tag:

```bash
gh workflow run package-distribution.yml --ref master -f tag=rtx4090-v0.1.10 -f publish=true
```

For a targeted registry backfill, set `registry` to `npm`, `pypi`, `chocolatey` or `winget`. Optionally set `reuse_run` to a successful master distribution run ID with an unexpired artifact. The workflow compares the artifact metadata against the published release before reuse; otherwise it recreates the wrappers from verified published metadata when available. Set `rebuild=true` only if native distribution assets need to be rebuilt or repaired. Existing exact registry versions are skipped. npm registry propagation is polled for up to 10 minutes before installing the launcher. Chocolatey defers a missing newer version only while the original v0.1.10 submission is in moderation and the approved-version feed is empty. The report marks this as `deferred-initial-review`, not submitted or public; the daily scheduled run retries once approval permits. Chocolatey reports active moderation as submitted, but review-waiting means maintainer action is required, even if a scan was exempted. Other missing packages, authentication failures, unknown moderation states and rejected submissions remain errors. The workflow installs the published npm and PyPI launchers, checks their pinned version, and writes a six-channel `registry-status.json` artifact and job summary. Submission is distinguished from public approval. These are launcher smoke tests, not GPU inference tests.

For WinGet, the Windows publishing job uses the pinned official WinGet Create CLI to update the existing catalog manifest, validates its output against Microsoft schema 1.28.0, checks the exact release asset digest, all six command aliases and their archive paths, the portable PATH flag and VC++ dependency, then submits the validated manifest. Existing versions and open submissions are skipped; closed submissions or orphan branches require manual review. Set the repository variable `NINFER_WINGET_LEGACY=true` to explicitly use the previous manifest generator and submission script instead. Never automatically fall back after a failed submission. Reuse the dedicated `WINGET_PUBLISH_TOKEN` secret in the `winget` environment; WinGet Create must authenticate as the publisher with write access to the fork and permission to open upstream PRs. Microsoft still controls CLA acceptance, installation validation and catalog approval. Test actual GPU execution on a real RTX 4090.

The website synchronization runs after successful package distribution and updates the Docker command to the latest distribution-ready stable release.

</details>

---

<div align="center">

**[Back to NInfer](../README.md) · [Latest release](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest) · [Report an issue](https://github.com/spk-c/ninfer-all-rtx4090/issues)**

</div>
