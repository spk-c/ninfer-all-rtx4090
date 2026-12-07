// ninfer-calibrate: measures this GPU's device route profile and stores it where ninfer-serve and
// ninfer look for it (EngineOptions::device_profile). The engine calibrates an unknown device on
// its own at first start; this tool refreshes a profile, writes it elsewhere, or prints it for the
// compiled table.

#include "calibration/device_calibration.h"
#include "calibration/throughput_probe.h"
#include "calibration/route_catalog.h"
#include "core/device_launch.h"
#include "core/io_priority.h"
#include "product/launch_config/launch_config.h"
#include "product/option_layers.h"
#include "runtime/engine/context_cache/context_cost.h"
#include "runtime/engine/device_profile.h"

#include <cuda_runtime.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <filesystem>
#include <string>
#include <string_view>
#include <vector>

namespace {

[[noreturn]] void usage(const char* program, int code) {
    std::fprintf(
        code == 0 ? stdout : stderr,
        "usage: %s [--config FILE] [--device N] [--out PATH] [--print] [--repeat N]\n"
        "          [--margin F] [--no-ternary] [--no-groupwise] [--no-nvfp4] [--no-attention]\n"
        "          [--no-linear-attention] [--only PREFIX] [--detail] [--quiet]\n"
        "          [--probe] [--probe-reference PATH] [--probe-out PATH]\n"
        "          [--probe-baseline PATH] [--probe-repeat N]\n"
        "  Times every route a device profile can steer on this GPU and stores the profile\n"
        "  at PATH (default: $NINFER_DEVICE_PROFILES, else the user cache), stamped with\n"
        "  this build's route catalog. --only limits it to the route keys starting with\n"
        "  PREFIX (the stored entry keeps the other keys it measured before); --detail logs\n"
        "  every candidate; --print writes the stored entry to stdout. --config FILE reads\n"
        "  options from a launch configuration (docs/cli.md#launch-configuration-files);\n"
        "  every switch also takes its --no- form.\n",
        program);
    std::exit(code);
}

struct Arguments {
    int device = 0;
    std::filesystem::path out;
    bool print = false;
    bool quiet = false;
    bool probe = false;                  // rate the arithmetic regime and exit
    std::string probe_reference;         // "<mode> <ordinary> <high>" lines, optional
    std::string probe_out;               // writes the measurement as JSON, optional
    std::string probe_baseline;          // a previous --probe-out file to compare against
    int probe_repeat = 7;
    ninfer::calibration::CalibrationOptions options;
};

// The arguments as one list. With `spans` it only splits them into options
// (ninfer::product::parse_layered).
Arguments parse_arguments(const std::vector<std::string>& arguments,
                          std::vector<ninfer::product::OptionSpan>* spans) {
    Arguments out;
    ninfer::product::OptionSpanRecorder recorder(spans);
    for (std::size_t index = 0; index < arguments.size(); ++index) {
        recorder.begin(index);
        const std::string_view arg(arguments[index]);
        const auto value = [&]() -> const char* {
            if (index + 1 >= arguments.size()) {
                throw std::invalid_argument(std::string(arg) + " needs a value");
            }
            return arguments[++index].c_str();
        };
        const auto flag = [&](std::string_view name, bool& field) {
            return ninfer::product::switch_option(arg, name, [&](bool on) { field = on; });
        };
        if (arg == "--device") {
            out.device = std::atoi(value());
        } else if (arg == "--out") {
            out.out = value();
        } else if (flag("print", out.print) || flag("ternary", out.options.ternary) ||
                   flag("groupwise", out.options.groupwise) || flag("nvfp4", out.options.nvfp4) ||
                   flag("attention", out.options.attention) ||
                   flag("linear-attention", out.options.linear_attention) ||
                   flag("detail", out.options.detail) || flag("quiet", out.quiet)) {
        } else if (arg == "--repeat") {
            out.options.repeat = std::max(3, std::atoi(value()));
        } else if (arg == "--margin") {
            out.options.margin = std::atof(value());
        } else if (arg == "--probe") {
            out.probe = true;
        } else if (arg == "--probe-reference") {
            out.probe_reference = value();
        } else if (arg == "--probe-out") {
            out.probe_out = value();
        } else if (arg == "--probe-baseline") {
            out.probe_baseline = value();
        } else if (arg == "--probe-repeat") {
            out.probe_repeat = std::max(3, std::atoi(value()));
        } else if (arg == "--only") {
            out.options.only = value();
        } else {
            throw std::invalid_argument("unknown argument: " + std::string(arg));
        }
    }
    recorder.finish(arguments.size());
    return out;
}

} // namespace

int main(int argc, char** argv) {
    (void)ninfer::disable_power_throttling();
    Arguments arguments;
    try {
        const ninfer::product::CommandLine command_line = ninfer::product::read_command_line(
            argc, argv, ninfer::product::PositionalArtifact::None);
        if (command_line.help) { usage(argv[0], 0); }
        arguments = ninfer::product::parse_layered(command_line.layer_arguments(), {},
                                                   parse_arguments);
    } catch (const std::exception& error) {
        std::fprintf(stderr, "ninfer-calibrate: %s\n", error.what());
        usage(argv[0], 2);
    }
    const int device                                = arguments.device;
    const std::filesystem::path& out                = arguments.out;
    const bool print                                = arguments.print;
    ninfer::calibration::CalibrationOptions& options = arguments.options;
    try {
        CUDA_CHECK(cudaSetDevice(device));
        if (arguments.probe) {
            // Read-only: rate the arithmetic regime, print it and stop before any profile work.
            // The reference file holds the labelled bands, one "<mode> <ordinary> <high>" a line;
            // without it the probe measures and refuses to classify.
            std::string bands;
            if (!arguments.probe_reference.empty()) {
                std::ifstream file(arguments.probe_reference);
                if (!file) {
                    throw std::runtime_error("cannot read the probe reference: " +
                                             arguments.probe_reference);
                }
                bands.assign(std::istreambuf_iterator<char>(file),
                             std::istreambuf_iterator<char>());
            }
            const ninfer::calibration::ThroughputProbe probe =
                ninfer::calibration::run_throughput_probe(device, arguments.probe_repeat,
                                                          bands);
            std::fputs(ninfer::calibration::format_throughput_probe(probe).c_str(), stdout);
            // Roadmap 1.2: cache the measurement so a later run on the same card can be compared
            // with it, and so a labelled board's numbers can be kept beside the probe that made
            // them. Plain JSON, no schema of its own.
            if (!arguments.probe_out.empty()) {
                std::string json = "{";
                const auto add = [&json](const char* key, const std::string& value, bool comma) {
                    json += std::string("\"") + key + "\":" + value + (comma ? "," : "");
                };
                add("device", "\"" + probe.name + "\"", true);
                add("multiprocessors", std::to_string(probe.sm_count), true);
                add("max_clock_mhz", std::to_string(probe.max_clock_mhz), true);
                std::string modes;
                for (const auto& mode : probe.modes) {
                    if (!modes.empty()) { modes += ","; }
                    char buffer[256];
                    std::snprintf(buffer, sizeof(buffer),
                                  "{\"name\":\"%s\",\"rate\":%.6g,\"median_ms\":%.6g,"
                                  "\"spread\":%.6g,\"checked\":%s}",
                                  mode.name, mode.rate, mode.median_ms, mode.spread,
                                  mode.checked ? "true" : "false");
                    modes += buffer;
                }
                add("modes", "[" + modes + "]", true);
                std::string ratios;
                for (const auto& ratio : probe.ratios) {
                    if (!ratios.empty()) { ratios += ","; }
                    char buffer[192];
                    std::snprintf(buffer, sizeof(buffer),
                                  "{\"name\":\"%s\",\"value\":%.6g,\"spread\":%.6g}",
                                  ratio.name, ratio.value, ratio.spread);
                    ratios += buffer;
                }
                add("ratios", "[" + ratios + "]", true);
                add("verdict", "\"" + probe.verdict + "\"", true);
                add("rationale", "\"" + probe.rationale + "\"", false);
                json += "}\n";
                std::ofstream file(arguments.probe_out);
                if (!file) {
                    throw std::runtime_error("cannot write the probe measurement: " +
                                             arguments.probe_out);
                }
                file << json;
            }
            // Roadmap 1.2: compare against a baseline this probe wrote earlier. A same-card
            // comparison is the one classification this probe can make without labelled boards:
            // a mode whose rate has moved outside the baseline's own spread has changed, and
            // nothing is concluded about which state the card is in.
            if (!arguments.probe_baseline.empty()) {
                std::ifstream file(arguments.probe_baseline);
                if (!file) {
                    throw std::runtime_error("cannot read the probe baseline: " +
                                             arguments.probe_baseline);
                }
                const std::string text{std::istreambuf_iterator<char>(file),
                                       std::istreambuf_iterator<char>()};
                // The file is this program's own output, so a scan for each mode's record is
                // enough and keeps the tool free of a JSON dependency.
                const auto number_after = [&text](const std::string& key,
                                                  std::size_t from) -> std::pair<double, std::size_t> {
                    const std::size_t at = text.find("\"" + key + "\":", from);
                    if (at == std::string::npos) { return {0.0, std::string::npos}; }
                    return {std::atof(text.c_str() + at + key.size() + 3), at};
                };
                std::printf("baseline %s\n", arguments.probe_baseline.c_str());
                bool changed = false;
                for (const auto& mode : probe.modes) {
                    const std::size_t at = text.find(std::string("\"name\":\"") + mode.name + "\"");
                    if (at == std::string::npos) {
                        std::printf("  %s: no record in the baseline\n", mode.name);
                        continue;
                    }
                    const auto rate     = number_after("rate", at);
                    const auto spread   = number_after("spread", at);
                    if (rate.first <= 0.0) {
                        std::printf("  %s: the baseline record has no rate\n", mode.name);
                        continue;
                    }
                    const double delta = 100.0 * (mode.rate - rate.first) / rate.first;
                    const double band  = 100.0 * std::max(spread.first, mode.spread);
                    const bool inside  = std::fabs(delta) <= band;
                    if (!inside) { changed = true; }
                    std::printf("  %s: %.1f against %.1f (%+.1f%%, %s the %.1f%% band)\n",
                                mode.name, mode.rate, rate.first, delta,
                                inside ? "inside" : "outside", band);
                }
                std::printf("  same-card verdict: %s\n",
                            changed ? "changed since the baseline"
                                    : "unchanged within the measured spreads");
            }
            return 0;
        }
        cudaDeviceProp properties{};
        CUDA_CHECK(cudaGetDeviceProperties(&properties, device));
        if (!arguments.quiet) {
            options.log = [](const std::string& line) { std::fprintf(stderr, "%s\n", line.c_str()); };
        }
        ninfer::runtime::DeviceProfileEntry entry =
            ninfer::runtime::calibrated_device_profile_entry(
                ninfer::calibration::calibrate_device_routes(options),
                ninfer::calibration::calibration_route_catalog_digest(
                    ninfer::ops::device_tier(device)));
        entry.profile.hardware_class = ninfer::runtime::context_cost_hardware_class(
            properties.name, properties.major, properties.minor);
        entry.profile.origin = std::string("ninfer-calibrate on ") + properties.name;
        const std::filesystem::path path =
            out.empty() ? ninfer::runtime::default_device_profile_path() : out;
        const ninfer::runtime::DeviceProfileEntry stored =
            ninfer::runtime::upsert_device_route_profile_atomic(path, entry);
        std::fprintf(stderr, "stored %zu measured keys for %s (%d SMs, route catalog %s) in %s\n",
                     stored.profile.routes.size(), stored.profile.hardware_class.c_str(),
                     stored.profile.multiprocessors, stored.calibration->route_catalog.c_str(),
                     path.string().c_str());
        if (print) {
            std::fputs(ninfer::runtime::serialize_device_route_profiles({stored}).c_str(), stdout);
        }
    } catch (const std::exception& error) {
        std::fprintf(stderr, "ninfer-calibrate: %s\n", error.what());
        return 1;
    }
    return 0;
}
