# Inkling 2 Rank-1 experiment tooling

The original historical scripts are organized by purpose; they are not required to run the premerged AtomicChat Modern AD-IQ3_S artifact.

- `bench/inkling2/`: coding, context, drafting, HumanEval generation and isolated grading.
- `scripts/inkling2/`: Windows build and smoke launch helpers.
- `tests/inkling2/`: reference and guarded-runtime checks.
- `tools/inkling2/`: conversion, provenance and validation.

Run commands from the repository root. Python scripts locate the source checkout from their own path. Model files default to `models/` inside the checkout; set `NINFER_RANK1_MODELS` to an absolute directory for existing artifacts. Local conversion inputs and logs remain under `inkling2-inputs/` and `atomicchat-adapter/`; copy the original manifests/fixtures there as needed. The historical build tree is `build-rank1-sm89/`.

For Windows, start in a Visual Studio developer shell with CUDA, CMake and Ninja available, or supply `NINFER_RANK1_VCVARS`. Set `NINFER_RANK1_EXTRA_PATH` for additional DLL/tool directories and `NINFER_RANK1_PYTHON` for the Python executable (default: python). The native build requires `NINFER_MEDIA_SOURCES_DIR` and `NINFER_VCPKG_TREE`. The source syntax checker accepts `NINFER_RANK1_NINJA`. The historical HTTP smoke/retrieval scripts require an external launcher via `NINFER_RANK1_LAUNCHER` if it is not present at the repository root; the launcher is not shipped with these experiment scripts.

These scripts retain their original historical benchmark protocols and artifact requirements. Do not execute generated code directly on the host: use the isolated HumanEval runner. No new GPU benchmark results are implied by this layout change.

See [historical experiment notes](inkling2-atomicchat-rank1-experiment.md) and [current model catalog](https://spk-c.github.io/ninfer-all-rtx4090/models.html).
