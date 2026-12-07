#pragma once

// Read-only arithmetic-throughput probe (roadmap 1.1). It issues dense, register-resident warp
// MMA instructions with several independent accumulator chains, checks the results exactly, and
// reports each affected/control pair's rate with its dispersion. Nothing here writes firmware,
// VBIOS, registers, clocks, voltages or power limits: it is ordinary CUDA, and it runs on whatever
// card the process is on.
//
// A classification needs labelled reference boards. Without them the probe reports "indeterminate"
// and the caller keeps the stock plan, which is the only safe answer: SM89 PCI identity, SM count
// and the driver version cannot separate two states of the same card, and a probe that guesses
// would route a stock card onto an unlocked schedule.

#include <string>
#include <vector>

namespace ninfer::calibration {

struct ThroughputMode {
    const char* name = "";   // "bf16xf32", "fp16xf32", "fp16xf16", "s8xs32"
    double rate      = 0.0;  // TFLOP/s for the float modes, TOP/s for the integer one
    double median_ms = 0.0;  // one launch's median over the repeats
    double spread    = 0.0;  // (max - min) / median over the repeats
    bool checked     = false; // every output element equalled its closed form
};

// An affected/control pair measured inside the same interval: a ratio is robust to the clock ramp
// that moves the absolute rates between samples, so it is the quantity a band should be fitted on.
struct ThroughputRatio {
    const char* name = ""; // "bf16/s8", "fp16/s8"
    double value     = 0.0;
    double spread    = 0.0; // (max - min) / median over the paired samples
};

struct ThroughputProbe {
    int device           = 0;
    std::string name;         // the device's reported name
    int sm_count         = 0;
    int max_clock_mhz    = 0;
    std::vector<ThroughputMode> modes;
    std::vector<ThroughputRatio> ratios;
    std::string verdict;      // "ordinary" | "high" | "indeterminate"
    std::string rationale;
};

// Runs the probe on `device`. `repeats` independent short intervals per mode. `reference` may hold
// labelled bands, one per line: "<mode> <ordinary-rate> <high-rate>"; with none, the verdict is
// "indeterminate". Throws std::runtime_error when the device is unusable or a result check fails.
[[nodiscard]] ThroughputProbe run_throughput_probe(int device, int repeats = 7,
                                                  const std::string& reference = std::string());

// The probe as printable lines: one per mode plus the verdict and its provenance.
[[nodiscard]] std::string format_throughput_probe(const ThroughputProbe& probe);

// The measurement as plain JSON (roadmap 1.2): device, SMs, clock, every mode with its rate,
// median, spread and result check, the paired ratios, and the verdict with its rationale. A later
// run on the same card can be compared with it, and a labelled board's numbers can be kept beside
// the probe that made them.
[[nodiscard]] std::string format_throughput_probe_json(const ThroughputProbe& probe);

// Compares the probe against a document format_throughput_probe_json produced earlier and returns
// the printable comparison: per mode, how far the rate moved against the larger of the two measured
// spreads, and whether anything moved outside it. This is the one classification the probe can make
// without labelled boards - whether the arithmetic regime changed since a measurement it took
// itself - and it says nothing about which regime the card is in. A mode the document lacks is
// reported as such rather than treated as agreement.
[[nodiscard]] std::string compare_throughput_probe_json(const ThroughputProbe& probe,
                                                       const std::string& document);

} // namespace ninfer::calibration
