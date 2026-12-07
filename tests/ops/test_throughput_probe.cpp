// The read-only arithmetic-throughput probe (roadmap 1.1). It has one contract worth guarding: it
// checks every output against its closed form before timing, so a fast-but-wrong result can never
// become a classification. A usable device must also report a positive rate, a positive paired
// ratio, and -- without labelled reference bands -- the indeterminate verdict that keeps a stock
// card on the stock plan.
#include "calibration/throughput_probe.h"

#include "cuda_availability.h"

#include <cstdio>
#include <exception>

int main() {
    int device_count = 0;
    const cudaError_t status = cudaGetDeviceCount(&device_count);
    if (ninfer::test::cuda_unavailable(status)) {
        std::printf("SKIP: no usable CUDA device\n");
        return 77;
    }
    try {
        const ninfer::calibration::ThroughputProbe probe =
            ninfer::calibration::run_throughput_probe(0, 3);
        if (probe.sm_count <= 0 || probe.modes.size() != 4 || probe.ratios.size() != 2) {
            std::fprintf(stderr, "throughput probe: %d SMs, %zu modes, %zu ratios\n", probe.sm_count,
                         probe.modes.size(), probe.ratios.size());
            return 1;
        }
        for (const ninfer::calibration::ThroughputMode& mode : probe.modes) {
            if (!mode.checked) {
                std::fprintf(stderr, "throughput probe: %s outputs were not exact\n", mode.name);
                return 1;
            }
            if (!(mode.rate > 0.0) || !(mode.median_ms > 0.0)) {
                std::fprintf(stderr, "throughput probe: %s reported no usable rate\n", mode.name);
                return 1;
            }
        }
        for (const ninfer::calibration::ThroughputRatio& ratio : probe.ratios) {
            if (!(ratio.value > 0.0)) {
                std::fprintf(stderr, "throughput probe: ratio %s is not positive\n", ratio.name);
                return 1;
            }
        }
        if (probe.verdict != "indeterminate") {
            // Without reference bands nothing may be classified: a stock card must stay stock.
            std::fprintf(stderr, "throughput probe: verdict without labels was %s\n",
                         probe.verdict.c_str());
            return 1;
        }
        std::printf("%s", ninfer::calibration::format_throughput_probe(probe).c_str());
        std::printf("PASS throughput probe\n");
        return 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "throughput probe: %s\n", error.what());
        return 1;
    }
}
