# RTX 4090 release matrix

A new exact `rtx4090-vX.Y.Z` tag on master dispatches the trusted master matrix. Windows CUDA 13.4 keeps CPU CTest; Windows CUDA 12.9 and both Linux versions run their established package/loader checks. All four artifacts must pass their identity and SHA-256 checks before a draft is created, uploaded, rechecked and published as a **GPU-unverified prerelease**. Real-GPU qualification and stable promotion remain separate. Existing releases and tags are never overwritten.

## Stable promotion

After the completed matrix publishes a prerelease, review the exact release notes
and qualification evidence. The maintainer can explicitly authorize promotion
using the reusable, version-independent workflow. Use the successful matrix run
ID for the tagged revision (the matrix dispatch must be at that exact commit).
The workflow checks the immutable tag, trusted matrix and successful publish job,
all four asset sets and checksum manifests, and prevents replacing a newer stable.
It updates only release metadata, then dispatches distribution and website refresh.

```bash
gh workflow run rtx4090-promote-stable.yml --ref master -f tag=rtx4090-vX.Y.Z -f matrix_run=RUN_ID -f approval=APPROVE-STABLE
```

Replace the placeholders before dispatching. Stable approval does not mean
exact-archive GPU verification. Record the actual scope of qualification in
release-specific notes. The historical v0.1.15 one-shot approval completed before
this general workflow was added.

Manual warm-cache comparison of an existing release:

```bash
gh workflow run rtx4090-release-matrix.yml --ref master -f tag=rtx4090-v0.1.10 -f publish=false -f warm_cache_test=true
```

This mode uses the compatibility graph for both Windows variants (matching the initial HF cache seeding), requires HF restores, skips GitHub Actions compiler/dependency cache fallback, preserves public downloads and verified release backups, and reports HF restore/save bytes, file count and elapsed time plus ccache hits/misses and build duration in job summaries. The Windows final linker also restores verified shard handoff, so its hits are not exclusively HF hits. Compare full workflow duration and compiler-only duration separately; hosted hardware and toolchain changes can affect cache reuse. A failed restore fails the warm test rather than pretending a cold build is a warm hit.

The release workflow explicitly invokes website synchronization after publishing. Human release edits and a daily schedule also refresh the current complete stable/prerelease tables on the English and German home/changelog pages. Historical v0.1.10 qualification evidence stays versioned. The site requests a Pages build explicitly after pushing with GITHUB_TOKEN. No GPU qualification is inferred from release labels alone.
