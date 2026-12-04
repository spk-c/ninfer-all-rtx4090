# NInfer RTX 4090 distribution

Native binaries remain unchanged. Models are downloaded separately. The npm and
Python wrappers pin a specific stable release, verify SHA-256 and size for every
download, and lazily install the native archive. They share a versioned cache
at ~/.cache/ninfer-rtx4090 (override NINFER_RTX4090_HOME).
Windows requires the VC++ 2022 runtime, Linux the system libraries listed in
the native package's packages/multi.txt. A compatible NVIDIA driver is required.
Set NINFER_CUDA_VARIANT to 12.9 or 13.4 to override driver-family selection.
The default falls back to CUDA 12.9 if nvidia-smi cannot identify a CUDA 13 driver.

See https://github.com/spk-c/ninfer-all-rtx4090/blob/master/docs/package-managers.md.
