// Reproducible CPU-side PLE row-gather microbenchmark; no GPU or model needed.
#include "models/qwen4_exp/ngram_table.h"
#include <algorithm>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string_view>
#include <random>
#include <vector>

using namespace ninfer;
using namespace ninfer::models::qwen4_exp;

int main(int argc, char** argv) {
    if (argc != 2 && argc != 3) {
        std::cerr << "usage: ngram_ram_gather TABLE_FILE [ROW_BYTES]\n";
        return 2;
    }
    const std::filesystem::path path(argv[1]);
    std::uint32_t rb = 72; // IQ4_NL, width 128
    if (argc == 3) {
        const std::string_view input(argv[2]);
        const auto result = std::from_chars(input.data(), input.data() + input.size(), rb);
        if (result.ec != std::errc{} || result.ptr != input.data() + input.size() || rb == 0) {
            std::cerr << "invalid ROW_BYTES\n";
            return 2;
        }
    }
    const auto bytes = std::filesystem::file_size(path);
    if (bytes == 0 || bytes % rb != 0) {
        std::cerr << "table size is not a positive multiple of ROW_BYTES\n";
        return 2;
    }
    const std::uint64_t rows = bytes / rb;
    std::cout << rows << " table rows, " << rb << " bytes/row\n";
    NgramTableReader reader({{{path, 0, rows * rb}}, rb, rows},
                            {.residency = NgramResidency::Ram, .depth = 8});
    std::mt19937_64 gen(42);
    for (const int width : {1, 8, 12, 13, 16, 32, 128, 256, 512, 1024, 4096, 16384}) {
        std::vector<std::uint64_t> ids(width * 64);
        for (auto& id : ids) id = gen() % rows;
        std::vector<std::uint8_t> out(width * rb);
        // Keep enough timed work for wide batches without excessive small-batch runtime.
        const int rounds = std::clamp(2'097'152 / width, 256, 50000);
        std::vector<double> trials;
        std::uint64_t checksum = 0;
        for (int pass = 0; pass < 6; ++pass) {
            const auto begin = std::chrono::steady_clock::now();
            for (int i = 0; i < rounds; ++i) {
                reader.read_rows(std::span(ids).subspan((i % 64) * width, width), out);
                checksum += out[0];
            }
            const auto end = std::chrono::steady_clock::now();
            if (pass) trials.push_back(std::chrono::duration<double, std::micro>(end - begin).count() / rounds);
        }
        std::sort(trials.begin(), trials.end());
        std::cout << width << " rows: " << trials[2] << " us/batch, checksum " << checksum << '\n';
    }
}
