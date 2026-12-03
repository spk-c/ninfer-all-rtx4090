# RTX 4090 Linux releases

The fork's independent [Linux release workflow](https://github.com/spk-c/ninfer-all-rtx4090/actions/workflows/rtx4090-linux-release.yml) builds an existing release tag on Debian 13 for CUDA 12.9.2 or 13.4.3 and native SM89. It uses public toolchain downloads, GitHub Actions cache fallback and this fork's own private Hugging Face bucket (`SPK1337/ninfer-rtx4090-cache`), not the upstream bucket. Trusted master dispatches restore compiler objects, checkpoint every ten minutes during compilation, save final objects and verify release backups. Set the repository Actions secret `HF_BUILD_CACHE_TOKEN` to a bucket-scoped read/write token. Cache failures do not waive package verification.

Maintainers can run it on `master` with:

```bash
gh workflow run rtx4090-linux-release.yml --ref master -f tag=rtx4090-v0.1.10 -f cuda=13.4.3 -f publish=true
```

Set `publish=false` to build an Actions artifact only. Publishing adds Linux archive volumes and a SHA256 manifest to an existing release; it never replaces Windows assets or moves the tag. A published Linux package has passed build, package, loader and checksum checks, not real GPU inference unless separately documented.

## Install on Linux

Both CUDA variants are now present on the [release page](https://github.com/spk-c/ninfer-all-rtx4090/releases). Download all Linux volumes and their corresponding checksum file. For v0.1.10, the source commit is `a50caa5c0ebe78a762b666b175f252d39984a77c`.

```bash
name=ninfer-linux-x64-cuda13.4-sm89-a50caa5c0ebe
# For CUDA 12.9 use ninfer-linux-x64-cuda12.9-sm89-a50caa5c0ebe
sha256sum -c "SHA256SUMS-$name.txt"
cat "$name".tar.gz.[0-9][0-9][0-9] | tar -xz
cd "$name"
sha256sum -c SHA256SUMS.txt
sudo apt-get update
xargs -a packages/multi.txt sudo apt-get install -y ca-certificates curl
./ninfer-serve --help
```

Requires Debian 13 or a compatible newer glibc (2.41 or later), appropriate system libraries and a compatible NVIDIA driver. CUDA runtime libraries are bundled; model weights are not. Keep the backend directory with the executables. See the included archive README and [Linux archive documentation](release-archive-linux.md).

## CUDA 12.9 and 13.4 variants

Both platforms support independent release builds for native SM89 using CUDA 12.9.2 or CUDA 13.4.3. To add compatibility packages to an existing release without rebuilding its other assets:

```bash
gh workflow run rtx4090-linux-release.yml --ref master -f tag=rtx4090-v0.1.10 -f cuda=12.9.2 -f publish=true
gh workflow run rtx4090-windows-compat-release.yml --ref master -f tag=rtx4090-v0.1.10 -f cuda=12.9.2 -f publish=true
```

Select `cuda=13.4.3` for the newer toolkit; omit publication for a build-only artifact. Windows uses four object shards. Linux CUDA 12.9 uses the pinned upstream Debian 13 glibc compatibility patch. All compatibility assets published by these workflows are GPU-unverified unless an actual GPU test is separately documented. The primary Windows CUDA 13.4 local qualification does not certify these variants. Download only one platform/CUDA variant and its matching checksum manifest.

## First persistent-cache builds (2026-12-03)

| Variant | Run | Approx. cold build to publish | Final compiler snapshot |
| --- | --- | --- | --- |
| Linux CUDA 12.9.2 | [47193215887](https://github.com/spk-c/ninfer-all-rtx4090/actions/runs/47193215887) | 2 h 13 min | 439,603,200 bytes |
| Linux CUDA 13.4.3 | [47193210002](https://github.com/spk-c/ninfer-all-rtx4090/actions/runs/47193210002) | 2 h 40 min | 434,298,880 bytes |

Both runs completed periodic saves and SHA-256-verified release backups. These are cold-build observations, not measured warm-cache speedups. The four active platform/toolkit families are protected from age-based retirement; each writer retires older snapshots after publishing a replacement. Retention runs daily and can be dispatched in dry-run mode.
