// Native Qwen greedy trace using the public Engine API; diagnostic only.
#include "ninfer/engine.h"
#include <charconv>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <iterator>
#include <limits>
#include <stdexcept>
#include <string>
#include <string_view>

namespace {

std::uint64_t unsigned_argument(std::string_view text, const char* message) {
    std::uint64_t value = 0;
    const char* end     = text.data() + text.size();
    const auto parsed   = std::from_chars(text.data(), end, value);
    if (parsed.ec != std::errc{} || parsed.ptr != end) throw std::runtime_error(message);
    return value;
}

} // namespace

int main(int argc, char** argv) {
    using namespace ninfer;
    if (argc != 5 && argc != 6) {
        std::cerr << "usage: ninfer_qwen_logprob_probe ARTIFACT K PROMPT OUT [HOST_CACHE_MIB]\n";
        return 2;
    }
    try {
        const auto k = unsigned_argument(argv[2], "K must be an unsigned integer");
        if (k > 15) throw std::runtime_error("K must be between 0 and 15");
        const auto host_cache_mib =
            argc == 6 ? unsigned_argument(argv[5], "HOST_CACHE_MIB must be an unsigned integer")
                      : 24576;
        if (host_cache_mib > (std::numeric_limits<std::size_t>::max() >> 20))
            throw std::runtime_error("HOST_CACHE_MIB is out of range");
        EngineOptions o;
        o.artifact_path                         = argv[1];
        o.max_context                           = 196608;
        o.kv_capacity                           = KvCapacityPolicy::explicit_capacity(227008);
        o.prefill_chunk                         = 4096;
        o.max_concurrency                       = 1;
        o.kv_cache                              = KvCacheStorage::RotatedInt8KeyInt4ValueGroup64;
        o.gdn_state_fp16                        = std::getenv("ROADMAP_GDN_FP32") == nullptr;
        o.enable_vision                         = true;
        o.vision_residency                      = VisionResidency::Overlay;
        o.context_cache.mode                    = ContextCacheMode::Hybrid;
        o.context_cache.host_cache_budget_bytes = static_cast<std::size_t>(host_cache_mib) << 20;
        o.context_cache.kv_lease_growth         = true;
        o.structured_output                     = true;
        if (std::getenv("ROADMAP_GRAPH_OFF")) o.cuda_graph_mode = CudaGraphMode::Off;
        o.speculative.backend      = k ? SpeculativeBackend::DFlash2 : SpeculativeBackend::None;
        o.speculative.draft_tokens = static_cast<unsigned>(k);
        o.speculative.ngram_draft_tokens = 0;
        Engine engine(o);
        std::ifstream in(argv[3], std::ios::binary);
        if (!in) throw std::runtime_error("prompt open failed");
        const std::string prompt((std::istreambuf_iterator<char>(in)), {});
        auto ids = engine.tokenize_text(prompt, false);
        std::ofstream out(argv[4]);
        if (!out) throw std::runtime_error("output open failed");
        out << std::setprecision(9) << "prompt " << ids.size() << "\n";
        RequestOptions r;
        r.execution.requested_output_tokens = 256;
        r.execution.sampling.temperature    = 0.0F;
        r.execution.sampling.seed           = 42;
        r.execution.allow_prefix_reuse      = false;
        r.stop.include_model_defaults       = false;
        // This is a token-level arithmetic diagnostic, not rendered chat content.
        // Keep special tokens in the output channel so their logprobs remain aligned.
        r.output.raw = true;
        for (bool logprobs : {false, true}) {
            r.execution.logprobs = logprobs;
            auto g               = engine.generate(engine.prepare_tokens(ids), r);
            if (g.generated_token_ids.size() != 256)
                throw std::runtime_error("output budget not met");
            out << "run " << logprobs << " " << g.content_logprobs.size() << "\n";
            for (auto id : g.generated_token_ids) out << id << " ";
            out << "\n";
            for (const auto& row : g.content_logprobs) {
                out << "lp " << row.id << " " << row.logprob;
                for (size_t j = 0; j < row.top_ids.size() && row.top_ids[j] >= 0; ++j)
                    out << " " << row.top_ids[j] << ":" << row.top_values[j];
                out << "\n";
            }
            out.flush();
            if (!out) throw std::runtime_error("output write failed");
        }
        std::cout << "OK prompt " << ids.size() << "\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << "\n";
        return 1;
    }
}
