# Package-manager distribution (RTX 4090)

All distributions use the same verified SM89 native binaries from stable
RTX4090 releases; no compilation and no bundled model weights. A compatible
NVIDIA driver is required; Windows also requires the VC++ 2022 runtime.
Linux native installs require the Debian runtime dependencies recorded in
packages/multi.txt. See the [native release guide](release-archive-linux.md).

## Installation

The registry commands below become available only after the package has
actually been published and approved by the relevant registry. Until then,
use [GitHub Releases](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest).

| Channel | Command after publication |
| --- | --- |
| npm (Node 22+) | npm install -g ninfer-rtx4090 |
| PyPI (Python 3.12+) | pip install ninfer-rtx4090 |
| WinGet | winget install --id SPKC.NInferRTX4090 --exact |
| Chocolatey | choco install ninfer-rtx4090 |
| Scoop (CUDA 12.9) | scoop install https://github.com/spk-c/ninfer-all-rtx4090/releases/latest/download/ninfer-rtx4090.json |
| Scoop (CUDA 13.4) | scoop install https://github.com/spk-c/ninfer-all-rtx4090/releases/latest/download/ninfer-rtx4090-cuda13.json |

npm and pip provide the same launcher:
- ninfer doctor: display GPU/driver and selected CUDA variant.
- ninfer setup: download and verify the native archive.
- ninfer serve [native server arguments]: run the native server.
- ninfer benchmark / calibrate / perplexity [arguments]: run native commands.
- ninfer --package-version: show the launcher package's pinned release.
- ninfer update: show the appropriate package upgrade command and install the pinned version.

They select CUDA 13.4 when nvidia-smi reports CUDA major 13 or later, else
CUDA 12.9. Set NINFER_CUDA_VARIANT=12.9 or 13.4 to override the choice.
The two wrappers share ~/.cache/ninfer-rtx4090 (NINFER_RTX4090_HOME overrides it);
uninstalling a wrapper does not delete the native cache or downloaded models.
The npm launcher requires tar (built into supported Windows releases and most Linux distributions).
Do not install both npm and pip shims into the same PATH unless you intend to
choose which one runs. WinGet and Chocolatey use CUDA 12.9; Scoop has both variants.
Keep model data outside the package manager's installation directory.

## Docker / GHCR

Versioned tags are vX.Y.Z-cuda12.9 and vX.Y.Z-cuda13.4. For example, after
publishing v0.1.10:

~~~sh
docker run --rm --gpus all -v ninfer-models:/models ghcr.io/spk-c/ninfer-all-rtx4090:v0.1.10-cuda13.4 download qwen38-27b
docker run --rm --gpus all -p 127.0.0.1:8080:8080 -v ninfer-models:/models ghcr.io/spk-c/ninfer-all-rtx4090:v0.1.10-cuda13.4 run qwen38-27b
~~~

Install NVIDIA Container Toolkit or configure Docker Desktop GPU access first.
The images contain only the SM89 build and native runtime, not model weights.

## Maintainer publishing

Run the **RTX 4090 package distribution** workflow from master with the stable
tag and publish=true. A human release promotion triggers it; a daily fallback checks the latest stable release for missing distribution metadata. Explicit dispatch can backfill a release or retry registry publishing.

The prepare job checks GitHub asset digests, original SHA256 manifests,
BUILD-INFO identity and internal checksums for all four builds, creates
Windows ZIPs for portable package managers and publishes versioned GHCR images.
It uploads Scoop manifests as release assets; the package-distribution workflow
artifact includes npm, Python, WinGet, Scoop and Chocolatey packaging sources.
It refuses to overwrite an existing different release asset.

The first publication needs registry-side authorization:
- npm: register/claim ninfer-rtx4090 under the maintainer account; configure
  Trusted Publishing for repository spk-c/ninfer-all-rtx4090,
  workflow package-distribution.yml, environment npm; set repository variable
  NINFER_PUBLISH_NPM=true after setup. Initial package publication may require
  an authenticated manual npm publish.
- PyPI: configure pending/existing Trusted Publisher for the same repository
  and workflow, environment pypi; set NINFER_PUBLISH_PYPI=true.
- Chocolatey: configure secret CHOCO_API_KEY in environment chocolatey;
  set NINFER_PUBLISH_CHOCO=true. Community moderation still applies.
- WinGet: submit the generated three YAML files as a PR to
  microsoft/winget-pkgs under manifests/s/SPKC/NInferRTX4090/X.Y.Z,
  after running winget validate on the files. Each update needs registry approval.
- Scoop: use the direct release manifest URLs; optional community bucket
  inclusion requires separate approval. Update with scoop uninstall/install
  or a managed bucket carrying the new manifest.
- GHCR: set package visibility to public after the initial push if not already
  public. Test pulling anonymously and running on a real RTX 4090.

No registry token belongs in Git. Keep publishing disabled until the
corresponding identity and package name have been confirmed.
