# Retired upstream release workflows

These upstream workflows were not the RTX 4090 repository's independent release pipelines. They are retained for provenance and future reference, outside `.github/workflows` so GitHub Actions cannot run them. Do not copy them back unchanged: native release, reusable native Linux/Windows, Linux bootstrap and Docker publication depend on upstream-specific release assumptions. Active release instructions are in [the RTX 4090 release matrix](../../docs/rtx4090-release-matrix.md). General CI, monitor, tooling, benchmark and website checks remain active.

## Retired fork-specific one-shot workflows

The v0.1.3, v0.1.4 and v0.1.13 promotion workflows and initial discussions
publisher have completed their purpose. Their definitions remain here for audit.
Do not rerun them as current release automation. Historical GitHub Actions runs
remain available; the general stable-promotion workflow replaces version-specific
promotion for future releases. The v0.1.15 one-shot script is also archived after its successful matrix and
stable publication. Its original invocation remains in the immutable release tag.
