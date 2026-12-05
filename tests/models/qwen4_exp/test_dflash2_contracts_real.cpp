// The contracts the DFlash2 round must keep at the public Engine boundary, ported from upstream's
// tests/models/qwen4/test_dflash2_real.cpp to this artifact and extended with the invariants this
// fork measured: an exact output limit with real speculation counters, a constrained stochastic
// request that still verifies proposals, an exact checkpoint-backed continuation, and an adaptive
// round that publishes exactly the tokens a fixed round does.
//
//   NINFER_QWEN4_EXP_ARTIFACT      the model's .ninfer (required; skips without it)
//   NINFER_QWEN4_EXP_NGRAM_TABLE   its n-gram table artifact, when the model stores none
//   NINFER_QWEN4_EXP_EXPERTS       device | host | disk (default device)
//   NINFER_QWEN4_EXP_EXPERT_CACHE_MIB  host or disk experts: the device expert cache in MiB
//   NINFER_QWEN4_EXP_DEVICE        CUDA device ordinal (default 0)
//   NINFER_QWEN4_DFLASH2_TEST_K    proposal width (default 7)
//   NINFER_QWEN4_DFLASH2_TEST_EAGER  disable CUDA Graphs for the contract run

#include "ninfer/engine.h"

#include <cstdlib>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

// Cross the artifact's 2048-position draft ring before testing continuation and adaptive batches.
constexpr std::size_t kPromptTokens = 2304;

void require(bool condition, const char* message) {
    if (!condition) { throw std::runtime_error(message); }
}

std::uint64_t env_u64(const char* name, std::uint64_t fallback) {
    const char* text = std::getenv(name);
    return text != nullptr && *text != '\0' ? std::stoull(text) : fallback;
}

// The same draft width and floor the release recommends for this artifact at short and medium
// contexts; the adaptive engine below differs only in the length policy.
ninfer::EngineOptions options(const char* artifact, ninfer::MtpDraftPolicy policy,
                              std::uint32_t concurrency = 1) {
    ninfer::EngineOptions o;
    o.artifact_path = artifact;
    if (const char* table = std::getenv("NINFER_QWEN4_EXP_NGRAM_TABLE");
        table != nullptr && *table != '\0') {
        o.ngram_table.path = table;
    }
    o.devices               = {static_cast<int>(env_u64("NINFER_QWEN4_EXP_DEVICE", 0))};
    o.max_context           = 4096;
    o.kv_capacity           = ninfer::KvCapacityPolicy::explicit_capacity(8192);
    o.kv_cache              = ninfer::KvCacheStorage::Int8Group64;
    o.prefill_chunk         = 512;
    o.max_concurrency       = concurrency;
    o.max_pending_requests  = concurrency;
    o.structured_output     = true;
    // The continuation check below needs a Device checkpoint to be published; the Host tier stays
    // off so the test pins no host memory.
    o.context_cache.enabled               = true;
    o.context_cache.device_state_slots    = 3;
    o.context_cache.host_state_slots      = 0;
    o.context_cache.host_kv_capacity_bytes = 0;
    const std::string experts = std::getenv("NINFER_QWEN4_EXP_EXPERTS")
                                    ? std::getenv("NINFER_QWEN4_EXP_EXPERTS")
                                    : "device";
    o.expert_residency = experts == "host"   ? ninfer::ExpertResidency::Host
                         : experts == "disk" ? ninfer::ExpertResidency::Disk
                                             : ninfer::ExpertResidency::Device;
    if (o.expert_residency != ninfer::ExpertResidency::Device) {
        o.expert_cache_bytes = env_u64("NINFER_QWEN4_EXP_EXPERT_CACHE_MIB", 14000) << 20;
    }
    o.speculative.backend      = ninfer::SpeculativeBackend::DFlash2;
    o.speculative.draft_tokens = static_cast<std::uint32_t>(
        env_u64("NINFER_QWEN4_DFLASH2_TEST_K", 7));
    o.speculative.draft_min_p  = 0.6F;
    o.speculative.mtp_policy   = policy;
    if (std::getenv("NINFER_QWEN4_DFLASH2_TEST_EAGER")) {
        o.cuda_graph_mode = ninfer::CudaGraphMode::Off;
    }
    return o;
}

ninfer::PromptInput chat(std::string text, bool thinking = false) {
    ninfer::PromptInput input;
    input.messages.push_back(ninfer::ChatMessage{
        .role  = ninfer::ChatRole::User,
        .parts = {ninfer::MessagePart{.kind = ninfer::MessagePartKind::Text, .text = std::move(text)}}});
    input.options.enable_thinking = thinking;
    return input;
}

ninfer::RequestOptions request(std::uint32_t tokens, bool reuse = false) {
    ninfer::RequestOptions r;
    r.execution.requested_output_tokens = tokens;
    r.execution.sampling.temperature    = 0.0F;
    r.execution.allow_prefix_reuse      = reuse;
    r.stop.include_model_defaults       = false;
    return r;
}

// A round ran and the budget was honoured exactly: the two facts every DFlash2 route must keep.
void check_speculation(const ninfer::GenerationResult& result, std::size_t tokens) {
    const auto& s = result.speculative;
    std::cout << "  speculative: tokens=" << result.generated_token_ids.size()
              << " finish=" << static_cast<int>(result.finish_reason) << " enabled=" << s.enabled
              << " backend=" << static_cast<int>(s.backend) << " window=" << s.draft_window
              << " rounds=" << s.rounds << " drafted=" << s.drafted_tokens
              << " accepted=" << s.accepted_tokens << " fallback=" << s.fallback_steps << '\n';
    require(result.generated_token_ids.size() == tokens &&
                result.finish_reason == ninfer::FinishReason::OutputLimit,
            "DFlash2 did not generate exactly the requested number of tokens");
    require(s.enabled && s.backend == ninfer::SpeculativeBackend::DFlash2 && s.rounds > 0 &&
                s.drafted_tokens > 0 && s.accepted_tokens <= s.drafted_tokens,
            "DFlash2 did not verify a proposal");
    // The masked drafter measures its own device time; a proposal reads the drafter's weights and
    // the head whatever its width, so a round's share must be positive and well under the round.
    require(s.draft_seconds > 0.0 &&
                1000.0 * s.draft_seconds / static_cast<double>(s.rounds) < 20.0,
            "the drafter reported no plausible proposal time");
    std::cout << "  draft ms/round "
              << (1000.0 * s.draft_seconds / static_cast<double>(s.rounds)) << '\n';
}

// A grammar of one sentence with sampling on: the masks must hold it and the round must still draft.
void constrained(ninfer::Engine& engine) {
    constexpr std::string_view answer = "One red kite crossed the green field.";
    auto r                                = request(32);
    r.stop.include_model_defaults         = true;
    r.execution.structured_output.kind    = ninfer::StructuredOutputKind::Grammar;
    r.execution.structured_output.grammar = "root ::= \"" + std::string(answer) + "\"";
    r.execution.sampling.temperature      = 0.8F;
    r.execution.sampling.presence_penalty = 0.5F;
    r.execution.sampling.seed             = 42;
    const auto result = engine.generate(engine.prepare(chat("Describe what happened.")), std::move(r));
    require(result.content == answer && result.finish_reason == ninfer::FinishReason::StopToken,
            "constrained DFlash2 generation left the grammar");
    require(result.speculative.rounds > 0 && result.speculative.drafted_tokens > 0,
            "constrained DFlash2 generation ran without proposals");
}

void seeded_repeat(ninfer::Engine& engine) {
    auto options = request(32);
    options.execution.sampling.temperature = 0.8F;
    options.execution.sampling.top_p = 0.95F;
    options.execution.sampling.seed = 42;
    const auto generate = [&] {
        return engine.generate(engine.prepare(chat("Tell a short story about a kite.")), options);
    };
    const auto first = generate();
    const auto repeat = generate();
    check_speculation(first, 32);
    check_speculation(repeat, 32);
    require(first.generated_token_ids == repeat.generated_token_ids &&
                first.content == repeat.content && first.finish_reason == repeat.finish_reason,
            "DFlash2 changed the result for a repeated seeded sampling request");
}

// Continuing a finished answer must reuse its checkpoint rather than recompute the prompt.
void continuation(ninfer::Engine& engine, const std::vector<ninfer::TokenId>& prompt,
                  std::vector<ninfer::TokenId>& fixed) {
    const auto first = engine.generate(engine.prepare_tokens(prompt), request(24, true));
    check_speculation(first, 24);

    auto continued = prompt;
    const auto& generated = first.generated_token_ids;
    continued.insert(continued.end(), generated.begin(), generated.end() - 1);
    const auto frontier = continued.size();
    const auto again = engine.generate(engine.prepare_tokens(continued), request(24, true));
    std::cout << "  continuation: frontier=" << frontier
              << " reused=" << again.reused_prompt_tokens
              << " path=" << static_cast<int>(again.prefix_reuse_path) << '\n';
    // The catalog publishes a checkpoint at the previous prompt's end and at its turn's end; a
    // continuation one token short of that end therefore reuses the prompt-end checkpoint. What the
    // contract needs is that the previous prompt came from the cache and not from a re-prefill.
    require(again.reused_prompt_tokens >= kPromptTokens &&
                again.prefix_reuse_path != ninfer::PrefixReusePath::Root,
            "a DFlash2 continuation did not reuse the previous prompt's checkpoint");
    check_speculation(again, 24);

    fixed = engine.generate(engine.prepare_tokens(prompt), request(32)).generated_token_ids;
}

} // namespace

int main() {
    const char* artifact = std::getenv("NINFER_QWEN4_EXP_ARTIFACT");
    if (artifact == nullptr || *artifact == '\0') {
        std::cout << "skip: NINFER_QWEN4_EXP_ARTIFACT is not set\n";
        return 77;
    }
    try {
        // A storage trade this family does not implement must be refused, not silently ignored.
        bool refused = false;
        try {
            auto traded      = options(artifact, ninfer::MtpDraftPolicy::Fixed);
            traded.lm_head_q4 = true;
            ninfer::Engine engine(traded);
        } catch (const std::invalid_argument&) {
            refused = true;
        }
        require(refused, "--lm-head-q4 was accepted by a family that loads its head as stored");

        const auto prose = std::string(
            "When the sun rose, the road was still quiet. A cyclist passed the orchard, and the "
            "river carried the morning's mist downstream. The station clock had stopped again. ");
        std::string passage;
        for (int i = 0; i < 128; ++i) { passage += prose; }
        std::vector<ninfer::TokenId> fixed;
        {
            const auto fixed_options = options(artifact, ninfer::MtpDraftPolicy::Fixed);
            ninfer::Engine engine(fixed_options);
            require(engine.options().speculative.backend == ninfer::SpeculativeBackend::DFlash2 &&
                        engine.options().speculative.draft_tokens == fixed_options.speculative.draft_tokens,
                    "the Engine did not resolve the DFlash2 drafter this test configures");
            const auto plain = engine.generate(engine.prepare(chat("Name three primary colours.")),
                                               request(24));
            check_speculation(plain, 24);
            constrained(engine);
            seeded_repeat(engine);

            std::vector<ninfer::TokenId> prompt;
            const auto tokens = engine.tokenize_text(passage);
            require(tokens.size() > kPromptTokens + 20, "tokenizer produced too few tokens");
            prompt.assign(tokens.begin(), tokens.begin() + kPromptTokens);
            continuation(engine, prompt, fixed);
            std::cout << "fixed 32-token answer: ";
            for (auto id : fixed) { std::cout << id << ' '; }
            std::cout << '\n';
        }
        {
            ninfer::Engine engine(options(artifact, ninfer::MtpDraftPolicy::Adaptive, 2));
            std::vector<ninfer::TokenId> prompt;
            const auto tokens = engine.tokenize_text(passage);
            prompt.assign(tokens.begin(), tokens.begin() + kPromptTokens);
            const auto result = engine.generate(engine.prepare_tokens(prompt), request(32));
            check_speculation(result, 32);
            require(result.speculative.adaptive && !result.speculative.rounds_per_window.empty(),
                    "the adaptive round did not record its widths");
            require(result.generated_token_ids == fixed,
                    "an adaptive round published different tokens than the fixed round");
            std::cout << "adaptive widths:";
            for (auto count : result.speculative.rounds_per_window) { std::cout << ' ' << count; }
            std::cout << " transitions=" << result.speculative.window_transitions << '\n';

            // Two requests at once: the controller's multi-row branch, which drafts a batch at the
            // automatic width and lets every row verify its own extents. Greedy verification is
            // exact, so each answer must be the one it got alone.
            const auto short_solo =
                engine.generate(engine.prepare(chat("Name three primary colours.")), request(24));
            check_speculation(short_solo, 24);
            std::vector<ninfer::GenerationSubmission> group;
            group.push_back({.prompt         = engine.prepare_tokens(prompt),
                             .options        = request(32),
                             .consumer_mode  = ninfer::OutputConsumerMode::Aggregate,
                             .observation    = {},
                             .pending_deadline = {}});
            group.push_back({.prompt         = engine.prepare(chat("Name three primary colours.")),
                             .options        = request(24),
                             .consumer_mode  = ninfer::OutputConsumerMode::Aggregate,
                             .observation    = {},
                             .pending_deadline = {}});
            auto handles         = engine.submit_group(std::move(group));
            const auto long_row  = handles[0].wait();
            const auto short_row = handles[1].wait();
            check_speculation(long_row, 32);
            check_speculation(short_row, 24);
            require(long_row.generated_token_ids == fixed,
                    "a two-request adaptive batch changed the long answer");
            require(short_row.generated_token_ids == short_solo.generated_token_ids,
                    "a two-request adaptive batch changed the short answer");
            std::cout << "two-request adaptive batch: accepted " << long_row.speculative.accepted_tokens
                      << " and " << short_row.speculative.accepted_tokens << " tokens\n";
        }
    } catch (const std::exception& error) {
        std::cerr << "FAIL DFlash2 contracts: " << error.what() << '\n';
        return 1;
    }
    std::cout << "PASS DFlash2 contracts: output limit, counters, seeded and constrained stochastic, "
                 "checkpoint reuse and adaptive width\n";
    return 0;
}

