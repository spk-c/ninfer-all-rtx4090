// The read-only arithmetic-throughput probe (roadmap 1.1). It has one contract worth guarding: it
// checks every output against its closed form before timing, so a fast-but-wrong result can never
// become a classification. A usable device must also report a positive rate, a positive paired
// ratio, and -- without labelled reference bands -- the indeterminate verdict that keeps a stock
// card on the stock plan.
#include "calibration/throughput_probe.h"

#include "cuda_availability.h"

#include <cstdio>
#include <exception>
#include <sstream>
#include <string>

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

        // The classification path itself: bands every mode sits far below must read "ordinary", and
        // bands that straddle a measurement must refuse. This is what keeps a stock card off an
        // unlocked schedule when the labels and the sample disagree.
        std::string below;
        for (const ninfer::calibration::ThroughputMode& mode : probe.modes) {
            below += std::string(mode.name) + " " + std::to_string(mode.rate * 20.0) + " " +
                     std::to_string(mode.rate * 40.0) + "\n";
        }
        // The probe refuses a measurement whose dispersion it cannot trust, and under the parallel
        // load of the full suite it occasionally does; the classification path under test is what
        // matters here, so a measurement that refuses is retried rather than failing the test.
        const auto measure = [](const std::string& bands) {
            for (int attempt = 0; attempt < 3; ++attempt) {
                try {
                    return ninfer::calibration::run_throughput_probe(0, 3, bands);
                } catch (const std::exception&) {
                    if (attempt == 2) { throw; }
                }
            }
            return ninfer::calibration::run_throughput_probe(0, 3, bands);
        };
        const ninfer::calibration::ThroughputProbe ordinary = measure(below);
        if (ordinary.verdict != "ordinary") {
            std::fprintf(stderr, "throughput probe: bands far above the measurement read %s\n",
                         ordinary.verdict.c_str());
            return 1;
        }
        std::string straddling;
        for (const ninfer::calibration::ThroughputMode& mode : probe.modes) {
            straddling += std::string(mode.name) + " " + std::to_string(mode.rate * 0.9) + " " +
                          std::to_string(mode.rate * 1.1) + "\n";
        }
        const ninfer::calibration::ThroughputProbe inside = measure(straddling);
        if (inside.verdict != "indeterminate") {
            std::fprintf(stderr, "throughput probe: straddling bands read %s\n",
                         inside.verdict.c_str());
            return 1;
        }
        // Roadmap 1.2: the cached measurement and the comparison against it, inside the module so
        // they can be held to a contract here.
        const std::string document = ninfer::calibration::format_throughput_probe_json(probe);
        for (const ninfer::calibration::ThroughputMode& mode : probe.modes) {
            if (document.find(std::string("\"name\":\"") + mode.name + "\"") ==
                std::string::npos) {
                std::fprintf(stderr, "throughput probe: %s is missing from the JSON\n", mode.name);
                return 1;
            }
        }
        const std::string same = ninfer::calibration::compare_throughput_probe_json(probe, document);
        if (same.find("unchanged") == std::string::npos) {
            std::fprintf(stderr, "throughput probe: its own document did not compare as unchanged\n");
            return 1;
        }
        // A document whose rates are four times the measurement must read as changed. The document is
        // built here rather than edited out of the probe's own, so the comparison does not depend on
        // how a measured rate happened to print: an earlier version searched the output for the first
        // six digits of the rate, which failed when a slower machine printed the same number with
        // different precision.
        std::ostringstream quadrupled;
        quadrupled << "{\"device\":\"test\",\"multiprocessors\":1,\"max_clock_mhz\":1,\"modes\":[";
        for (std::size_t i = 0; i < probe.modes.size(); ++i) {
            const ninfer::calibration::ThroughputMode& mode = probe.modes[i];
            if (i != 0) { quadrupled << ","; }
            quadrupled << "{\"name\":\"" << mode.name << "\",\"rate\":" << mode.rate * 4.0
                       << ",\"median_ms\":1,\"spread\":0,\"checked\":true}";
        }
        quadrupled << "],\"ratios\":[],\"verdict\":\"indeterminate\",\"rationale\":\"\"}";
        const std::string moved = ninfer::calibration::compare_throughput_probe_json(
            probe, quadrupled.str());
        if (moved.find("changed since the baseline") == std::string::npos) {
            std::fprintf(stderr, "throughput probe: a fourfold baseline read as %s\n",
                         moved.c_str());
            return 1;
        }
        std::printf("PASS throughput probe\n");
        return 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "throughput probe: %s\n", error.what());
        return 1;
    }
}
