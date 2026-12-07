// Register-resident warp-MMA throughput probe (roadmap 1.1). Read-only: ordinary CUDA on the
// process's own device, no firmware, register, clock, voltage or power-limit access.
#include "calibration/throughput_probe.h"

#include "core/device_launch.h"

#include <cuda_runtime.h>
#include <cuda_fp16.h>

#include <algorithm>
#include <bit>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace ninfer::calibration {
namespace {

constexpr int kThreads = 128; // four warps a block
constexpr int kWaves   = 12;  // blocks per SM: 1,536 threads, the SM's whole warp budget
constexpr int kChains  = 8;   // independent accumulators a warp keeps in flight

// m16n8k16 bf16 x bf16 -> f32. Operands are all ones, so every output equals rounds * 16 exactly.
__device__ __forceinline__ void mma_bf16(float (&d)[4], const unsigned (&a)[4],
                                         const unsigned (&b)[2]) {
    asm volatile(
        "mma.sync.aligned.m16n8k16.row.col.f32.bf16.bf16.f32 "
        "{%0,%1,%2,%3}, {%4,%5,%6,%7}, {%8,%9}, {%0,%1,%2,%3};"
        : "+f"(d[0]), "+f"(d[1]), "+f"(d[2]), "+f"(d[3])
        : "r"(a[0]), "r"(a[1]), "r"(a[2]), "r"(a[3]), "r"(b[0]), "r"(b[1]));
}

// m16n8k16 fp16 x fp16 -> f32, the same closed form.
__device__ __forceinline__ void mma_f16_f32(float (&d)[4], const unsigned (&a)[4],
                                            const unsigned (&b)[2]) {
    asm volatile(
        "mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32 "
        "{%0,%1,%2,%3}, {%4,%5,%6,%7}, {%8,%9}, {%0,%1,%2,%3};"
        : "+f"(d[0]), "+f"(d[1]), "+f"(d[2]), "+f"(d[3])
        : "r"(a[0]), "r"(a[1]), "r"(a[2]), "r"(a[3]), "r"(b[0]), "r"(b[1]));
}

// m16n8k16 fp16 x fp16 -> fp16 accumulation: the control that separates an FP16 accumulator's rate
// from the FP32-accumulating forms.
__device__ __forceinline__ void mma_f16_f16(unsigned (&d)[2], const unsigned (&a)[4],
                                            const unsigned (&b)[2]) {
    asm volatile(
        "mma.sync.aligned.m16n8k16.row.col.f16.f16.f16.f16 "
        "{%0,%1}, {%2,%3,%4,%5}, {%6,%7}, {%0,%1};"
        : "+r"(d[0]), "+r"(d[1])
        : "r"(a[0]), "r"(a[1]), "r"(a[2]), "r"(a[3]), "r"(b[0]), "r"(b[1]));
}

// m16n8k32 s8 x s8 -> s32; every byte is 1, so each output is rounds * 32 exactly.
__device__ __forceinline__ void mma_s8(int (&d)[4], unsigned a) {
    asm volatile(
        "mma.sync.aligned.m16n8k32.row.col.s32.s8.s8.s32 "
        "{%0,%1,%2,%3}, {%4,%4,%4,%4}, {%4,%4}, {%0,%1,%2,%3};"
        : "+r"(d[0]), "+r"(d[1]), "+r"(d[2]), "+r"(d[3])
        : "r"(a));
}

// Mode 0 bf16->f32, 1 fp16->f32, 2 fp16->fp16, 3 s8->s32. Each thread writes kChains * 4 words.
template <int Mode>
__global__ void probe_kernel(unsigned* out, int rounds) {
    unsigned a[4] = {0x3f803f80u, 0x3f803f80u, 0x3f803f80u, 0x3f803f80u}; // bf16 1.0 twice
    unsigned b[2] = {0x3f803f80u, 0x3f803f80u};
    if constexpr (Mode == 1 || Mode == 2) {
        a[0] = a[1] = a[2] = a[3] = 0x3c003c00u; // fp16 1.0 twice
        b[0] = b[1] = 0x3c003c00u;
    }
    float accf[kChains][4] = {};
    unsigned acch[kChains][2] = {};
    int acci[kChains][4] = {};
    for (int r = 0; r < rounds; ++r) {
#pragma unroll
        for (int j = 0; j < kChains; ++j) {
            if constexpr (Mode == 0) {
                mma_bf16(accf[j], a, b);
            } else if constexpr (Mode == 1) {
                mma_f16_f32(accf[j], a, b);
            } else if constexpr (Mode == 2) {
                mma_f16_f16(acch[j], a, b);
            } else {
                mma_s8(acci[j], 0x01010101u);
            }
        }
    }
    const std::size_t base =
        (static_cast<std::size_t>(blockIdx.x) * blockDim.x + threadIdx.x) * (kChains * 4);
#pragma unroll
    for (int j = 0; j < kChains; ++j) {
        if constexpr (Mode == 0 || Mode == 1) {
            for (int i = 0; i < 4; ++i) { out[base + j * 4 + i] = __float_as_uint(accf[j][i]); }
        } else if constexpr (Mode == 2) {
            out[base + j * 4 + 0] = acch[j][0];
            out[base + j * 4 + 1] = acch[j][1];
            out[base + j * 4 + 2] = acch[j][0];
            out[base + j * 4 + 3] = acch[j][1];
        } else {
            for (int i = 0; i < 4; ++i) {
                out[base + j * 4 + i] = static_cast<unsigned>(acci[j][i]);
            }
        }
    }
}

struct ModeSpec {
    const char* name;
    int k;         // K of the warp instruction
    int rounds;   // conservative for the FP16 accumulator's exact range
    bool integer;  // TOP/s instead of TFLOP/s
};

// bf16/fp16 f32-accumulate: 4,096 * 16 = 65,536 is exact in f32. fp16 accumulate: 1,024 * 16 =
// 16,384 is exact in fp16, and the longer per-sample window below absorbs the shorter kernel.
// s8: 4,096 * 32 is exact in s32.
constexpr ModeSpec kModes[4] = {
    {"bf16xf32", 16, 4096, false},
    {"fp16xf32", 16, 4096, false},
    {"fp16xf16", 16, 1024, false},
    {"s8xs32", 32, 4096, true},
};

std::string join(const std::vector<std::string>& items) {
    std::string out;
    for (const std::string& item : items) {
        if (!out.empty()) { out += ' '; }
        out += item;
    }
    return out;
}

template <int Mode>
void measure(const ModeSpec& spec, int device, int repeats, ThroughputMode& out) {
    int sm_count = 0;
    CUDA_CHECK(cudaDeviceGetAttribute(&sm_count, cudaDevAttrMultiProcessorCount, device));
    const int blocks        = sm_count * kWaves;
    const std::size_t count = static_cast<std::size_t>(blocks) * kThreads * (kChains * 4);
    unsigned* buffer        = nullptr;
    CUDA_CHECK(cudaMalloc(&buffer, count * sizeof(unsigned)));
    const auto launch = [&] {
        probe_kernel<Mode><<<blocks, kThreads>>>(buffer, spec.rounds);
        CUDA_CHECK(cudaGetLastError());
    };
    launch();
    CUDA_CHECK(cudaDeviceSynchronize());

    // Check every output against its closed form before any timing: a fast wrong result must never
    // become a classification.
    std::vector<unsigned> host(count);
    CUDA_CHECK(cudaMemcpy(host.data(), buffer, count * sizeof(unsigned), cudaMemcpyDeviceToHost));
    const double expected = static_cast<double>(spec.rounds) * static_cast<double>(spec.k);
    bool checked          = true;
    for (std::size_t i = 0; i < count && checked; ++i) {
        if constexpr (Mode == 0 || Mode == 1) {
            checked = static_cast<double>(std::bit_cast<float>(host[i])) == expected;
        } else if constexpr (Mode == 2) {
            const __half2 pair = *reinterpret_cast<const __half2*>(&host[i]);
            checked = static_cast<double>(__low2float(pair)) == expected &&
                      static_cast<double>(__high2float(pair)) == expected;
        } else {
            checked = static_cast<double>(static_cast<std::int32_t>(host[i])) == expected;
        }
    }
    if (!checked) {
        double first = 0.0, count_bad = 0.0;
        for (std::size_t i = 0; i < count; ++i) {
            double value = 0.0;
            if constexpr (Mode == 0 || Mode == 1) {
                value = static_cast<double>(std::bit_cast<float>(host[i]));
            } else if constexpr (Mode == 2) {
                const __half2 pair = *reinterpret_cast<const __half2*>(&host[i]);
                value = static_cast<double>(__high2float(pair));
            } else {
                value = static_cast<double>(static_cast<std::int32_t>(host[i]));
            }
            if (value != expected) {
                if (count_bad == 0.0) { first = value; }
                count_bad += 1.0;
            }
        }
        CUDA_CHECK(cudaFree(buffer));
        char message[160];
        std::snprintf(message, sizeof(message),
                      "throughput probe: output check failed (mode %s, expected %.0f, first %.0f, "
                      "%0.f of %zu words differ)",
                      spec.name, expected, first, count_bad, count);
        throw std::runtime_error(message);
    }

    cudaEvent_t start = nullptr, stop = nullptr;
    CUDA_CHECK(cudaEventCreate(&start));
    CUDA_CHECK(cudaEventCreate(&stop));
    std::vector<double> times;
    times.reserve(static_cast<std::size_t>(repeats));
    constexpr int kPerSample = 8; // a longer window per sample keeps the dispersion honest
    for (int r = 0; r < repeats; ++r) {
        CUDA_CHECK(cudaEventRecord(start));
        for (int j = 0; j < kPerSample; ++j) { launch(); }
        CUDA_CHECK(cudaEventRecord(stop));
        CUDA_CHECK(cudaEventSynchronize(stop));
        float ms = 0.0F;
        CUDA_CHECK(cudaEventElapsedTime(&ms, start, stop));
        times.push_back(ms / kPerSample);
    }
    CUDA_CHECK(cudaEventDestroy(start));
    CUDA_CHECK(cudaEventDestroy(stop));
    CUDA_CHECK(cudaFree(buffer)); // the timed launches write it too, so it outlives them
    std::sort(times.begin(), times.end());
    const double median = times[times.size() / 2];
    const double spread = median > 0.0 ? (times.back() - times.front()) / median : 0.0;
    const double flops  = 2.0 * 16 * 8 * spec.k * kChains * spec.rounds * (kThreads / 32) *
                         static_cast<double>(sm_count) * kWaves;
    out.name      = spec.name;
    out.rate      = flops / (median * 1e9);
    out.median_ms = median;
    out.spread    = spread;
    out.checked   = checked;
}

// An affected/control pair timed back to back inside one interval: the ratio inherits whatever
// clock the card is at, so it separates a rate regime from a boost ramp.
template <int Affected, int Control>
void measure_ratio(const ModeSpec& affected, const ModeSpec& control, int device, int repeats,
                   ThroughputRatio& out) {
    int sm_count = 0;
    CUDA_CHECK(cudaDeviceGetAttribute(&sm_count, cudaDevAttrMultiProcessorCount, device));
    const int blocks        = sm_count * kWaves;
    const std::size_t count = static_cast<std::size_t>(blocks) * kThreads * (kChains * 4);
    unsigned* a_buffer      = nullptr;
    unsigned* b_buffer      = nullptr;
    CUDA_CHECK(cudaMalloc(&a_buffer, count * sizeof(unsigned)));
    CUDA_CHECK(cudaMalloc(&b_buffer, count * sizeof(unsigned)));
    cudaEvent_t start = nullptr, stop = nullptr;
    CUDA_CHECK(cudaEventCreate(&start));
    CUDA_CHECK(cudaEventCreate(&stop));
    constexpr int kHalf = 4; // a longer half-interval, and the order alternates below
    std::vector<double> ratios;
    ratios.reserve(static_cast<std::size_t>(repeats));
    for (int r = 0; r < repeats; ++r) {
        // Alternating order: a clock step between the halves then averages out over the samples.
        const bool affected_first = (r % 2) == 0;
        float affected_ms = 0.0F, control_ms = 0.0F;
        const auto time_half = [&](bool affected_half, float& ms) {
            CUDA_CHECK(cudaEventRecord(start));
            for (int j = 0; j < kHalf; ++j) {
                if (affected_half) {
                    probe_kernel<Affected><<<blocks, kThreads>>>(a_buffer, affected.rounds);
                } else {
                    probe_kernel<Control><<<blocks, kThreads>>>(b_buffer, control.rounds);
                }
            }
            CUDA_CHECK(cudaEventRecord(stop));
            CUDA_CHECK(cudaEventSynchronize(stop));
            CUDA_CHECK(cudaEventElapsedTime(&ms, start, stop));
        };
        time_half(affected_first, affected_first ? affected_ms : control_ms);
        time_half(!affected_first, affected_first ? control_ms : affected_ms);
        if (control_ms <= 0.0F || affected_ms <= 0.0F) { continue; }
        const double affected_ops =
            2.0 * 16 * 8 * affected.k * kChains * affected.rounds * (kThreads / 32) *
            static_cast<double>(sm_count) * kWaves / (affected_ms * 1e6);
        const double control_ops =
            2.0 * 16 * 8 * control.k * kChains * control.rounds * (kThreads / 32) *
            static_cast<double>(sm_count) * kWaves / (control_ms * 1e6);
        ratios.push_back(affected_ops / control_ops);
    }
    CUDA_CHECK(cudaEventDestroy(start));
    CUDA_CHECK(cudaEventDestroy(stop));
    CUDA_CHECK(cudaFree(a_buffer));
    CUDA_CHECK(cudaFree(b_buffer));
    if (ratios.empty()) { return; }
    std::sort(ratios.begin(), ratios.end());
    out.value  = ratios[ratios.size() / 2];
    out.spread = out.value > 0.0 ? (ratios.back() - ratios.front()) / out.value : 0.0;
}

// "<mode> <ordinary> <high>" lines. A mode without one cannot be classified.
std::map<std::string, std::pair<double, double>> parse_reference(const std::string& text) {
    std::map<std::string, std::pair<double, double>> out;
    std::istringstream lines(text);
    std::string line;
    while (std::getline(lines, line)) {
        if (line.empty() || line[0] == '#') { continue; }
        std::istringstream fields(line);
        std::string name;
        double ordinary = 0.0, high = 0.0;
        if (!(fields >> name >> ordinary >> high)) { continue; }
        out[name] = {ordinary, high};
    }
    return out;
}

} // namespace

ThroughputProbe run_throughput_probe(int device, int repeats, const std::string& reference) {
    ThroughputProbe probe;
    probe.device = device;
    cudaDeviceProp properties{};
    CUDA_CHECK(cudaGetDeviceProperties(&properties, device));
    probe.name          = properties.name;
    probe.sm_count      = properties.multiProcessorCount;
    int clock_khz = 0;
    if (cudaDeviceGetAttribute(&clock_khz, cudaDevAttrClockRate, device) == cudaSuccess) {
        probe.max_clock_mhz = clock_khz / 1000;
    }
    if (repeats < 3) { repeats = 3; }

    ThroughputMode bf16, fp16, fp16h, s8;
    measure<0>(kModes[0], device, repeats, bf16);
    measure<1>(kModes[1], device, repeats, fp16);
    measure<2>(kModes[2], device, repeats, fp16h);
    measure<3>(kModes[3], device, repeats, s8);
    probe.modes = {bf16, fp16, fp16h, s8};

    // Paired ratios: the same intervals, so the clock cancels.
    ThroughputRatio bf16_over_s8;
    bf16_over_s8.name = "bf16/s8";
    measure_ratio<0, 3>(kModes[0], kModes[3], device, repeats, bf16_over_s8);
    ThroughputRatio fp16_over_s8;
    fp16_over_s8.name = "fp16/s8";
    measure_ratio<1, 3>(kModes[1], kModes[3], device, repeats, fp16_over_s8);
    probe.ratios = {bf16_over_s8, fp16_over_s8};

    const auto bands = parse_reference(reference);
    std::vector<std::string> classified;
    std::vector<std::string> ambiguous;
    bool missing = false;
    for (const ThroughputMode& mode : probe.modes) {
        const auto found = bands.find(mode.name);
        if (found == bands.end()) {
            missing = true;
            continue;
        }
        // Confidence-rated: the measured dispersion widens the margin a mode must clear, so an
        // unstable sample cannot produce a classification that its own interval contradicts.
        const double low   = std::min(found->second.first, found->second.second);
        const double top   = std::max(found->second.first, found->second.second);
        const double gap   = top - low;
        const double slack = 2.0 * std::max(0.0, mode.spread);
        if (mode.rate >= top * (1.0 + slack) + 0.25 * gap) {
            classified.push_back(std::string(mode.name) + ":high");
        } else if (mode.rate <= low * (1.0 - slack) - 0.25 * gap) {
            classified.push_back(std::string(mode.name) + ":ordinary");
        } else {
            missing = true; // inside its bands, or inside the dispersion it measured
            ambiguous.push_back(std::string(mode.name) + ":inside");
        }
    }
    const bool all_high =
        !classified.empty() &&
        std::all_of(classified.begin(), classified.end(), [](const std::string& item) {
            return item.size() > 5 && item.compare(item.size() - 5, 5, ":high") == 0;
        });
    const bool all_ordinary =
        !classified.empty() &&
        std::all_of(classified.begin(), classified.end(), [](const std::string& item) {
            return item.size() > 9 && item.compare(item.size() - 9, 9, ":ordinary") == 0;
        });
    if (bands.empty()) {
        probe.verdict   = "indeterminate";
        probe.rationale = "no labelled reference bands: a stock card must stay on the stock plan";
    } else if (missing) {
        probe.verdict   = "indeterminate";
        probe.rationale =
            "a measured mode is inside its bands or inside its own dispersion, or has no band: " +
            join(ambiguous) + (ambiguous.empty() && !classified.empty() ? join(classified) : "");
    } else if (all_high) {
        probe.verdict   = "high";
        probe.rationale = "every classified mode is above its high-rate band";
    } else if (all_ordinary) {
        probe.verdict   = "ordinary";
        probe.rationale = "every classified mode is below its ordinary-rate band";
    } else {
        probe.verdict   = "indeterminate";
        probe.rationale = "the modes disagree: " + join(classified);
    }
    return probe;
}

std::string format_throughput_probe(const ThroughputProbe& probe) {
    std::ostringstream out;
    out << "throughput probe | " << probe.name << " | SMs " << probe.sm_count << " | max clock "
        << probe.max_clock_mhz << " MHz\n";
    for (const ThroughputMode& mode : probe.modes) {
        const bool integer = std::strcmp(mode.name, "s8xs32") == 0;
        out << "  " << mode.name << ": " << mode.rate << (integer ? " TOP/s" : " TFLOP/s")
            << ", median " << mode.median_ms << " ms, spread " << (100.0 * mode.spread)
            << "%, outputs " << (mode.checked ? "exact" : "NOT checked") << "\n";
    }
    for (const ThroughputRatio& ratio : probe.ratios) {
        out << "  ratio " << ratio.name << ": " << ratio.value << ", spread "
            << (100.0 * ratio.spread) << "%\n";
    }
    out << "  verdict: " << probe.verdict << " (" << probe.rationale << ")\n";
    return out.str();
}

std::string format_throughput_probe_json(const ThroughputProbe& probe) {
    std::ostringstream out;
    out << "{";
    out << "\"device\":\"" << probe.name << "\",";
    out << "\"multiprocessors\":" << probe.sm_count << ",";
    out << "\"max_clock_mhz\":" << probe.max_clock_mhz << ",";
    out << "\"modes\":[";
    for (std::size_t i = 0; i < probe.modes.size(); ++i) {
        const ThroughputMode& mode = probe.modes[i];
        if (i != 0) { out << ","; }
        out << "{\"name\":\"" << mode.name << "\",\"rate\":" << mode.rate
            << ",\"median_ms\":" << mode.median_ms << ",\"spread\":" << mode.spread
            << ",\"checked\":" << (mode.checked ? "true" : "false") << "}";
    }
    out << "],\"ratios\":[";
    for (std::size_t i = 0; i < probe.ratios.size(); ++i) {
        const ThroughputRatio& ratio = probe.ratios[i];
        if (i != 0) { out << ","; }
        out << "{\"name\":\"" << ratio.name << "\",\"value\":" << ratio.value
            << ",\"spread\":" << ratio.spread << "}";
    }
    out << "],\"verdict\":\"" << probe.verdict << "\",\"rationale\":\""
        << probe.rationale << "\"}\n";
    return out.str();
}

std::string compare_throughput_probe_json(const ThroughputProbe& probe,
                                         const std::string& document) {
    // The document is this program's own output, so a scan for each mode's record is enough and
    // keeps the tool free of a JSON dependency. A missing record is reported, never assumed equal.
    const auto number_after = [&document](const std::string& key,
                                          std::size_t from) -> double {
        const std::size_t at = document.find("\"" + key + "\":", from);
        if (at == std::string::npos) { return 0.0; }
        return std::atof(document.c_str() + at + key.size() + 3);
    };
    std::ostringstream out;
    bool changed = false;
    for (const ThroughputMode& mode : probe.modes) {
        const std::size_t at = document.find(std::string("\"name\":\"") + mode.name + "\"");
        if (at == std::string::npos) {
            out << "  " << mode.name << ": no record in the baseline\n";
            continue;
        }
        const double rate   = number_after("rate", at);
        const double spread = number_after("spread", at);
        if (!(rate > 0.0)) {
            out << "  " << mode.name << ": the baseline record has no rate\n";
            continue;
        }
        const double delta = 100.0 * (mode.rate - rate) / rate;
        const double band  = 100.0 * std::max(spread, mode.spread);
        const bool inside  = std::fabs(delta) <= band;
        if (!inside) { changed = true; }
        out << "  " << mode.name << ": " << mode.rate << " against " << rate << " ("
            << (delta >= 0.0 ? "+" : "") << delta << "%, " << (inside ? "inside" : "outside")
            << " the " << band << "% band)\n";
    }
    out << "  same-card verdict: "
        << (changed ? "changed since the baseline"
                   : "unchanged within the measured spreads")
        << "\n";
    return out.str();
}

} // namespace ninfer::calibration
