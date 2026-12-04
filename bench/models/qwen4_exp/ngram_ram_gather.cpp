// Reproducible CPU-side PLE row-gather microbenchmark; no GPU or model needed.
#include "models/qwen4_exp/ngram_table.h"
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <random>
#include <vector>

using namespace ninfer;
using namespace ninfer::models::qwen4_exp;

int main(int argc, char** argv) {
    if (argc != 2) { std::cerr << "usage: ngram_ram_gather TABLE_FILE\n"; return 2; }
    const std::filesystem::path path(argv[1]);
    constexpr std::uint32_t rb = 72; // IQ4_NL, width 128
    constexpr std::uint64_t rows = 1u << 20;
    if (std::filesystem::file_size(path) != rows * rb) return 2;
    NgramTableReader reader({{{path, 0, rows * rb}}, rb, rows},
                            {.residency = NgramResidency::Ram, .depth = 8});
    std::mt19937 gen(42);
    for (const int width : {16, 32, 128, 16384}) {
        std::vector<std::uint64_t> ids(width * 64);
        for (auto& id : ids) id = gen() % rows;
        std::vector<std::uint8_t> out(width * rb);
        const int rounds = width < 1000 ? 50000 : 256;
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
