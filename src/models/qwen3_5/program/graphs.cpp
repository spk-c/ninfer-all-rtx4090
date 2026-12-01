#include "models/qwen3_5/program/program_impl.h"
#include "models/qwen3_5/program/context_work.h"
#include "models/qwen3_5/program/draft_attention_buckets.h"
#include "models/qwen3_5/program/context.h"
#include "models/qwen3_5/program/planning/graph_profiles.h"
#include "models/qwen3_5/program/startup_speculative_calibration.h"
#include "core/nvtx.h"
#include "core/device.h"
#include "runtime/contract/draft_sampling.h"

#include <algorithm>
#include <array>
#include <cstddef>
#include <chrono>
#include <cstdlib>
#include <cstdio>
#include <string_view>
#include <cstdint>
#include <optional>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace ninfer::models::qwen3_5::detail {

namespace {

void validate_graph_profiles(const std::vector<GraphExecutionProfile>& profiles,
                             std::uint32_t max_frontier, const char* label);

template <class Prepare>
void instantiate_graph_family(DecodeGraphFamily& family, const char* label, DeviceContext& device,
                              Prepare&& prepare);

void validate_graph_profiles(const std::vector<GraphExecutionProfile>& profiles,
                             std::uint32_t max_frontier, const char* label) {
    if (profiles.empty() || profiles.front().min != 0 || profiles.back().max != max_frontier) {
        throw std::logic_error(std::string(label) + " CUDA Graph coverage has invalid endpoints");
    }
    for (std::size_t i = 0; i < profiles.size(); ++i) {
        if (profiles[i].min > profiles[i].max ||
            (i != 0 && profiles[i].min != profiles[i - 1].max + 1)) {
            throw std::logic_error(std::string(label) + " CUDA Graph coverage has a gap");
        }
    }
}

template <class Prepare>
void instantiate_graph_family(DecodeGraphFamily& family, const char* label, DeviceContext& device,
                              Prepare&& prepare) {
    if (family.profiles.empty()) {
        throw std::logic_error(std::string(label) + " CUDA Graph family has no profiles");
    }

    for (std::size_t i = 0; i < family.profiles.size(); ++i) {
        DecodeGraphProfile& profile = family.profiles[i];
        if (!profile.definition.ready()) {
            throw std::logic_error(std::string(label) + " CUDA Graph definition is empty");
        }
        const auto existing =
            std::find_if(family.topologies.begin(), family.topologies.end(),
                         [&](const DecodeGraphTopology& topology) {
                             return topology.topology_class == profile.topology_class;
                         });
        if (existing != family.topologies.end()) { continue; }

        family.topologies.emplace_back();
        DecodeGraphTopology& topology = family.topologies.back();
        topology.topology_class       = profile.topology_class;
        install_decode_profile(topology, profile, i);
    }

    const auto install_and_upload = [&](DecodeGraphTopology& topology, std::size_t profile_index) {
        DecodeGraphProfile& profile = family.profiles[profile_index];
        install_decode_profile(topology, profile, profile_index);
        topology.executable.upload(device.stream);
        device.synchronize();
    };

    std::size_t flat_profiles = 0, flat_sites = 0, flat_replays = 0, flat_fallbacks = 0;
    const auto warm_flat = [&](DecodeGraphTopology& topology, DecodeGraphProfile& profile) {
        if (!profile.flat_draft) return;
        auto& flat = *profile.flat_draft;
        ++flat_profiles;
        flat_sites += flat.sites();
        const auto range = flat.range();
        range.for_each([&](auto bucket) {
            if (flat.disabled()) return;
            const auto index = static_cast<std::size_t>(bucket);
            const auto first = index == 0 ? 0U : ops::kContextBucketTokens[index - 1] + 1U;
            const auto frontier = std::max(first, profile.min_execution_frontier);
            if (frontier > profile.max_execution_frontier ||
                frontier > ops::context_bucket_tokens(bucket))
                throw std::logic_error("flat draft warmup frontier outside profile");
            flat.select(topology.executable, profile.definition, bucket);
            if (flat.disabled()) return;
            topology.executable.upload(device.stream);
            device.synchronize();
            prepare(profile, frontier);
            device.synchronize();
            topology.executable.launch(device.stream);
            device.synchronize();
            ++flat_replays;
        });
        flat.select(topology.executable, profile.definition, range.last);
        topology.executable.upload(device.stream);
        device.synchronize();
        if (flat.disabled()) ++flat_fallbacks;
    };

    for (DecodeGraphTopology& topology : family.topologies) {
        std::optional<std::size_t> first_profile;
        for (std::size_t i = 0; i < family.profiles.size(); ++i) {
            if (family.profiles[i].topology_class == topology.topology_class) {
                if (!first_profile) {
                    first_profile = i;
                    install_and_upload(topology, i);

                    auto& profile = family.profiles[i];
                    if (profile.flat_draft) {
                        warm_flat(topology, profile);
                    } else {
                        prepare(profile, profile.min_execution_frontier);
                        device.synchronize();
                        topology.executable.launch(device.stream);
                        device.synchronize();
                    }
                    continue;
                }
                install_and_upload(topology, i);
                warm_flat(topology, family.profiles[i]);
            }
        }
        if (!first_profile) {
            throw std::logic_error(std::string(label) + " CUDA Graph topology has no definitions");
        }
        if (topology.installed_profile != *first_profile) {
            install_and_upload(topology, *first_profile);
        }
    }
    if (flat_profiles)
        std::fprintf(stderr, "SM89 flat draft graph %s: %zu profiles, %zu sites, %zu startup replays, %zu fallbacks\n",
                     label, flat_profiles, flat_sites, flat_replays, flat_fallbacks);
}

} // namespace

void ProgramImpl::prepare_graphs() {
    if (!use_cuda_graph) { return; }
    nvtx::ScopedRange prepare_range(nvtx::Name::CudaGraphPrepare, nvtx::Category::Graph);
    // Captures cover the rounds of at most kMaximumGraphRows rows; a speculative backend never runs
    // more (kMaximumSpeculativeRows).
    const std::uint32_t capture_rows = graph_rows(max_concurrency);

    std::array<StateImageHandle, kMaximumConcurrency> capture_states{};
    for (std::uint32_t row = 0; row < capture_rows; ++row) {
        std::optional<StateImageHandle> state = state_store->reserve_reset(compute_streams);
        if (!state) {
            throw ninfer::ContextCacheExhausted(
                "Device StateImage store cannot provide a CUDA Graph capture state");
        }
        capture_states[row] = *state;
    }
    const auto capture_state_slot = [&](std::uint32_t row) {
        return state_store->physical_slot(capture_states.at(row));
    };

    std::vector<KVAddressSpaceHandle> text_capture_allocations;
    std::vector<KVAddressSpaceHandle> mtp_capture_allocations;
    std::vector<KVAddressSpaceHandle> dflash_capture_allocations;
    const auto reserve_capture_rows = [&](qwen3_5::PagedKVCache& cache,
                                          KVAddressSpaceStore& addresses,
                                          std::vector<KVAddressSpaceHandle>& allocations,
                                          const char* label) {
        DeviceKVPagePool& pool       = cache.page_pool();
        KVExecutionTablePool& tables = cache.execution_tables();
        if (pool.capacity_pages() < capture_rows) {
            throw std::invalid_argument(std::string(label) +
                                        " cannot provide one Paged KV page per concurrent request");
        }
        allocations.reserve(capture_rows);
        for (std::uint32_t row = 0; row < capture_rows; ++row) {
            std::optional<KVAddressSpaceHandle> allocation =
                addresses.create_active(1, static_cast<std::int32_t>(row), compute_streams);
            if (!allocation) {
                throw ninfer::ContextCacheExhausted(
                    "KV address space cannot provide a CUDA Graph capture entry");
            }
            allocations.push_back(*allocation);
            addresses.ensure_mapped_to_tokens(*allocation, 1, compute_streams);

            // Capture profiles exercise arbitrary context envelopes. Repeating each row's private
            // page across its temporary table keeps every dummy read/write address valid without
            // reserving C full contexts solely for graph construction.
            tables.publish_repeated(addresses.execution_row(*allocation).handle(),
                                    addresses.physical_page(*allocation, 0),
                                    tables.logical_page_capacity(), compute_streams);
        }
    };
    reserve_capture_rows(decoder->text_kv, *text_kv_addresses, text_capture_allocations,
                         "target KV cache");
    if (speculative_backend == SpeculativeBackend::Mtp) {
        reserve_capture_rows(*decoder->mtp_cache(), *backend_kv_addresses, mtp_capture_allocations,
                             "MTP KV cache");
    } else if (dflash && dflash->full) {
        reserve_capture_rows(*dflash->full, *backend_kv_addresses, dflash_capture_allocations,
                             "DFlash Full KV cache");
    }
    device.synchronize();

    const auto clear_stable_controls = [&] {
        std::vector<Tensor> controls{
            io.token,
            io.pos,
            io.rope_pos,
            io.rope_delta,
        };
        if (io.mtp) {
            controls.push_back(io.mtp->position);
            controls.push_back(io.mtp->draft_tokens);
            controls.push_back(io.mtp->target_input_ids);
            controls.push_back(io.mtp->target_positions);
        }
        if (io.dflash_prefill) { controls.push_back(io.dflash_prefill->produced_count); }
        for (const Tensor& tensor : controls) {
            CUDA_CHECK(cudaMemsetAsync(tensor.data, 0, tensor.bytes(), device.stream));
        }
    };
    const auto zero_capture_pages =
        [&](qwen3_5::PagedKVCache& cache, const KVAddressSpaceStore& addresses,
            const std::vector<KVAddressSpaceHandle>& allocations, std::uint32_t batch_size) {
            std::vector<DeviceKVPageHandle> pages;
            pages.reserve(batch_size);
            for (std::uint32_t row = 0; row < batch_size; ++row) {
                const auto allocation = allocations.at(row);
                for (std::uint32_t page = 0; page < addresses.mapped_pages(allocation); ++page)
                    pages.push_back(addresses.physical_page(allocation, page));
            }
            cache.page_pool().zero_pages(pages, compute_streams);
        };
    const auto prepare_representative = [&](std::uint32_t frontier, std::uint32_t batch_size,
                                            std::uint32_t verify_window) {
        if (batch_size == 0 || batch_size > capture_rows) {
            throw std::logic_error("CUDA Graph representative batch is invalid");
        }
        work.reset();
        clear_stable_controls();
        zero_capture_pages(decoder->text_kv, *text_kv_addresses, text_capture_allocations,
                           batch_size);
        if (decoder->mtp_cache() != nullptr) {
            zero_capture_pages(*decoder->mtp_cache(), *backend_kv_addresses,
                               mtp_capture_allocations, batch_size);
        }
        if (dflash && dflash->full) {
            zero_capture_pages(*dflash->full, *backend_kv_addresses, dflash_capture_allocations,
                               batch_size);
        }
        for (std::uint32_t row = 0; row < batch_size; ++row) {
            state_images->zero_slot(capture_state_slot(row), compute_streams);
            if (dflash) {
                const Tensor pending =
                    dflash->pending_features.slice(2, static_cast<std::int32_t>(row), 1);
                CUDA_CHECK(cudaMemsetAsync(pending.data, 0, pending.bytes(), device.stream));
            }
        }
        set_device_i32(io.pos, checked_i32(frontier, "graph representative position"));
        set_device_i32(io.rope_pos, checked_i32(frontier, "graph representative rope position"));
        if (io.mtp) {
            set_device_i32(io.mtp->position,
                           checked_i32(frontier, "graph representative MTP position"));
        }
        if (io.dflash_decode) {
            *dflash_host_ingress         = {};
            *dflash_host_egress          = {};
            const std::uint32_t verified = verify_window != 0 ? verify_window : draft_window;
            const std::uint32_t extent   = std::min(verified, capacity - frontier - 1U);
            const std::uint32_t width    = verified + 1U;
            // A copy family reads a one-hot copy payload for every row; the neural drafter still
            // proposes at the draft window.
            for (std::uint32_t row = 0; row < batch_size; ++row) {
                dflash_host_ingress->copy_rows[row] = 1;
                for (std::uint32_t step = 0; step < verified; ++step) {
                    const auto base = row * verified * ops::kSparseSpeculativeCandidates +
                                      step * ops::kSparseSpeculativeCandidates;
                    dflash_host_ingress->ngram_q[base] = 1.0F;
                    for (std::uint32_t slot = 0; slot < ops::kSparseSpeculativeCandidates; ++slot) {
                        dflash_host_ingress->ngram_candidates[base + slot] =
                            static_cast<TokenId>(slot);
                    }
                }
            }
            for (std::uint32_t row = 0; row < batch_size; ++row) {
                dflash_host_ingress->anchors[row] = 0;
                dflash_host_ingress->execution_frontiers[row] =
                    checked_i32(frontier, "graph representative DFlash frontier");
                dflash_host_ingress->context_frontiers[row] =
                    checked_i32(frontier, "graph representative DFlash context frontier");
                // A narrower neural width drafts only its own columns.
                dflash_host_ingress->proposal_valid_columns[row] =
                    static_cast<std::int32_t>(std::min(verified, draft_window) + 1U);
                dflash_host_ingress->proposal_extents[row] = static_cast<std::int32_t>(extent);
                dflash_host_ingress->target_valid_columns[row] =
                    static_cast<std::int32_t>(extent + 1U);
                for (std::uint32_t column = 0; column < width; ++column) {
                    dflash_host_ingress->target_rope_positions[row * width + column] =
                        checked_i32(frontier + std::min(column, extent),
                                    "graph representative DFlash target RoPE position");
                }
                dflash_host_ingress->text_kv_table_rows[row]      = static_cast<std::int32_t>(row);
                dflash_host_ingress->dflash_kv_table_rows[row]    = static_cast<std::int32_t>(row);
                dflash_host_ingress->active_lanes[row]            = static_cast<std::int32_t>(row);
                dflash_host_ingress->state_source_slots[row]      = capture_state_slot(row);
                dflash_host_ingress->state_destination_slots[row] = capture_state_slot(row);
                dflash_host_ingress->sampling[row]                = {};
            }
        }
        if (io.mtp_decode) {
            *mtp_host_ingress            = {};
            *mtp_host_egress             = {};
            const std::uint32_t verified = verify_window != 0 ? verify_window : draft_window;
            const std::uint32_t extent   = std::min(verified, capacity - frontier - 1U);
            const std::uint32_t width    = verified + 1U;
            for (std::uint32_t row = 0; row < batch_size; ++row) {
                mtp_host_ingress->anchors[row] = 0;
                mtp_host_ingress->base_frontiers[row] =
                    checked_i32(frontier, "graph representative MTP frontier");
                mtp_host_ingress->remaining_budgets[row] =
                    checked_i32(capacity, "graph representative MTP budget");
                mtp_host_ingress->current_extents[row] = static_cast<std::int32_t>(extent);
                mtp_host_ingress->target_valid_columns[row] =
                    static_cast<std::int32_t>(extent + 1U);
                for (std::uint32_t step = 0; step < verified; ++step) {
                    mtp_host_ingress->current_drafts[row * verified + step] = 0;
                }
                for (std::uint32_t column = 0; column < width; ++column) {
                    mtp_host_ingress->target_rope_positions[row * width + column] =
                        checked_i32(frontier + std::min(column, extent),
                                    "graph representative MTP RoPE position");
                }
                mtp_host_ingress->text_kv_table_rows[row]      = static_cast<std::int32_t>(row);
                mtp_host_ingress->mtp_kv_table_rows[row]       = static_cast<std::int32_t>(row);
                mtp_host_ingress->state_source_slots[row]      = capture_state_slot(row);
                mtp_host_ingress->state_destination_slots[row] = capture_state_slot(row);
                mtp_host_ingress->rope_deltas[row]             = 0;
                mtp_host_ingress->sampling[row]                = {};
                mtp_host_ingress->draft_sampling[row] =
                    runtime::draft_sampling(ops::SamplingConfig{});
            }
        }
        if (io.ordinary) {
            *ordinary_host_ingress = {};
            *ordinary_host_egress  = {};
            for (std::uint32_t row = 0; row < batch_size; ++row) {
                ordinary_host_ingress->tokens[row] = 0;
                ordinary_host_ingress->cache_positions[row] =
                    checked_i32(frontier, "graph representative ordinary position");
                ordinary_host_ingress->sample_positions[row] =
                    checked_i32(frontier + 1U, "graph representative ordinary sample position");
                ordinary_host_ingress->rope_positions[row] =
                    checked_i32(frontier, "graph representative ordinary RoPE position");
                ordinary_host_ingress->text_kv_table_rows[row] = static_cast<std::int32_t>(row);
                ordinary_host_ingress->state_source_slots[row] = capture_state_slot(row);
                ordinary_host_ingress->state_destination_slots[row] = capture_state_slot(row);
                ordinary_host_ingress->sampling[row]                = {};
            }
        }
    };
    const auto execution_core = [&] {
        return execution::ExecutionCore{device,
                                        parameters,
                                        work,
                                        state_images->linear(0),
                                        replay_records ? &*replay_records : nullptr,
                                        io,
                                        prefill_hidden,
                                        prefill_chunk,
                                        proposal_head,
                                        stage_runtime.get(),
                                        rope_yarn,
                                        fast_prefill_kernel,
                                        mtp_attention_window, experts.get(), steering.get(),
                                        read_ahead.get()};
    };

    const auto& text_attention = *parameters.model.config().text.attention;
    const ops::AttentionHeadGeometry attention_geometry{
        static_cast<std::int32_t>(text_attention.head_dim),
        static_cast<std::int32_t>(text_attention.num_attention_heads),
        static_cast<std::int32_t>(text_attention.num_key_value_heads)};

    if (speculative_backend == SpeculativeBackend::None) {
        const auto ordinary_profiles =
            ordinary_graph_profiles(capacity, attention_geometry, kv_storage);
        validate_graph_profiles(ordinary_profiles, capacity - 1, "ordinary");
        const std::uint32_t ordinary_batch_limit = capture_rows;
        execution::OrdinaryBatchContext ordinary_state{
            execution_core(),      decoder->text_kv,
            *io.ordinary,          *ordinary_host_ingress,
            *ordinary_host_egress, state_images->continuation_hidden_store()};
        const GraphExecutionProfile code_warm = ordinary_profiles.front();
        prepare_representative(code_warm.min, 1, 0);
        device.synchronize();
        execution::ordinary_decode_batch(ordinary_state, 1, {code_warm.min + 1, code_warm.max + 1},
                                         nullptr);
        device.synchronize();

        ordinary_graphs.profiles.reserve(ordinary_profiles.size() * ordinary_batch_limit);
        for (std::uint32_t batch_size = 1; batch_size <= ordinary_batch_limit; ++batch_size) {
            for (const GraphExecutionProfile planned : ordinary_profiles) {
                ordinary_graphs.profiles.emplace_back();
                DecodeGraphProfile& profile    = ordinary_graphs.profiles.back();
                profile.batch_size             = batch_size;
                profile.min_execution_frontier = planned.min;
                profile.max_execution_frontier = planned.max;
                profile.topology_class =
                    planned.topology_class * ordinary_batch_limit + (batch_size - 1U);
                const ops::CausalAttentionExecutionEnvelope envelope{planned.min + 1,
                                                                     planned.max + 1};
                execution::capture_ordinary_decode_batch(ordinary_state,
                                                         static_cast<std::int32_t>(batch_size),
                                                         envelope, profile.definition);
            }
        }
    }

    if (speculative_backend == SpeculativeBackend::Mtp) {
        // Adaptive MTP selects among the widths from mtp_minimum_adaptive_window up, so each gets
        // its own graphs; a width is its own topology, since its kernels have other shapes.
        const std::uint32_t first_window = mtp_policy == MtpDraftPolicy::Adaptive
                                               ? mtp_minimum_adaptive_window(draft_window)
                                               : draft_window;
        // A width's planned classes stay below this stride, so no two widths share a class.
        constexpr std::uint32_t kMtpClassesPerWidth = 64;
        for (std::uint32_t verify_window = first_window; verify_window <= draft_window;
             ++verify_window) {
            const auto planned_profiles = mtp_graph_profiles(capacity, verify_window, draft_window,
                                                             attention_geometry, kv_storage);
            validate_graph_profiles(planned_profiles, capacity - 1, "MTP");
            for (const GraphExecutionProfile& planned : planned_profiles) {
                if (planned.topology_class >= kMtpClassesPerWidth) {
                    throw std::logic_error("MTP graph profiles exceed the classes of one width");
                }
            }
            qwen3_5::MtpDecodeState frame = io.mtp_decode->verification_view(verify_window);
            execution::MtpBatchContext mtp_state{execution_core(),
                                                 decoder->text_kv,
                                                 *decoder->mtp_cache(),
                                                 frame,
                                                 *mtp_host_ingress,
                                                 *mtp_host_egress,
                                                 state_images->continuation_hidden_store()};
            mtp_state.sampled_drafts              = gumbel_sampling;
            const GraphExecutionProfile code_warm = planned_profiles.front();
            prepare_representative(code_warm.min, 1, verify_window);
            device.synchronize();
            execution::mtp_decode_batch(mtp_state, 1, verify_window, draft_window,
                                        mtp_causal_attention_envelopes(code_warm.max, verify_window,
                                                                       draft_window, capacity),
                                        nullptr);
            device.synchronize();

            mtp_graphs.profiles.reserve(mtp_graphs.profiles.size() +
                                        planned_profiles.size() * capture_rows);
            for (std::uint32_t batch_size = 1; batch_size <= capture_rows; ++batch_size) {
                for (const GraphExecutionProfile planned : planned_profiles) {
                    mtp_graphs.profiles.emplace_back();
                    DecodeGraphProfile& profile    = mtp_graphs.profiles.back();
                    profile.batch_size             = batch_size;
                    profile.min_execution_frontier = planned.min;
                    profile.max_execution_frontier = planned.max;
                    profile.verify_window          = verify_window;
                    profile.topology_class =
                        (verify_window * kMtpClassesPerWidth + planned.topology_class) *
                            capture_rows +
                        (batch_size - 1U);
                    execution::capture_mtp_decode_batch(
                        mtp_state, static_cast<std::int32_t>(batch_size), verify_window,
                        draft_window,
                        mtp_causal_attention_envelopes(planned.max, verify_window, draft_window,
                                                       capacity),
                        profile.definition);
                }
            }
        }
        if (ngram_draft_window != 0) {
            // Copy rounds verify at the ngram window and propose the draft window, on the same
            // frame viewed at that width. Above 15 drafts only one request may be active.
            const std::uint32_t verify_window = ngram_draft_window;
            const std::uint32_t batch_limit   = verify_window > 15U ? 1U : capture_rows;
            const auto planned_profiles = mtp_graph_profiles(capacity, verify_window, draft_window,
                                                             attention_geometry, kv_storage);
            validate_graph_profiles(planned_profiles, capacity - 1, "ngram MTP");
            qwen3_5::MtpDecodeState frame = io.mtp_decode->verification_view(verify_window);
            execution::MtpBatchContext mtp_state{execution_core(),
                                                 decoder->text_kv,
                                                 *decoder->mtp_cache(),
                                                 frame,
                                                 *mtp_host_ingress,
                                                 *mtp_host_egress,
                                                 state_images->continuation_hidden_store()};
            mtp_state.sampled_drafts              = gumbel_sampling;
            const GraphExecutionProfile code_warm = planned_profiles.front();
            prepare_representative(code_warm.min, 1, verify_window);
            device.synchronize();
            execution::mtp_decode_batch(mtp_state, 1, verify_window, draft_window,
                                        mtp_causal_attention_envelopes(code_warm.max, verify_window,
                                                                       draft_window, capacity),
                                        nullptr);
            device.synchronize();

            ngram_graphs.profiles.reserve(planned_profiles.size() * batch_limit);
            for (std::uint32_t batch_size = 1; batch_size <= batch_limit; ++batch_size) {
                for (const GraphExecutionProfile planned : planned_profiles) {
                    ngram_graphs.profiles.emplace_back();
                    DecodeGraphProfile& profile    = ngram_graphs.profiles.back();
                    profile.batch_size             = batch_size;
                    profile.min_execution_frontier = planned.min;
                    profile.max_execution_frontier = planned.max;
                    profile.verify_window          = verify_window;
                    profile.topology_class =
                        planned.topology_class * capture_rows + (batch_size - 1U);
                    execution::capture_mtp_decode_batch(
                        mtp_state, static_cast<std::int32_t>(batch_size), verify_window,
                        draft_window,
                        mtp_causal_attention_envelopes(planned.max, verify_window, draft_window,
                                                       capacity),
                        profile.definition);
                }
            }
        }
    }
    if (is_masked_draft_backend(speculative_backend)) {
        // Neural rounds verify at each width they may select (the draft window, and its half under
        // --adaptive-mtp), copy rounds at the ngram window. A width is its own topology, since its
        // kernels have other shapes.
        std::vector<std::pair<bool, std::uint32_t>> windows;
        for (const std::uint32_t window :
             masked_neural_windows(draft_window, mtp_policy == MtpDraftPolicy::Adaptive)) {
            windows.emplace_back(false, window);
        }
        if (ngram_draft_window != 0) { windows.emplace_back(true, ngram_draft_window); }
        // A width's planned classes stay below this stride, so no two widths share a class.
        constexpr std::uint32_t kMaskedClassesPerWidth = 64;
        for (const auto& [copy, family_window] : windows) {
            // Each family verifies at its own window, on the one frame viewed at that width. A
            // batch>1 copy round also runs the drafter so rows without a copy keep their neural
            // proposal.
            DecodeGraphFamily& family         = copy ? ngram_graphs : dflash_graphs;
            const std::uint32_t batch_limit   = copy && family_window > 15U ? 1U : capture_rows;
            const auto batch_one_profiles =
                dflash_graph_profiles(speculative_backend, capacity, family_window, 1);
            validate_graph_profiles(batch_one_profiles, capacity - 1, "DFlash");
            execution::DFlashBatchContext dflash_state{execution_core(),
                                                       decoder->text_kv,
                                                       *dflash,
                                                       *io.dflash_decode,
                                                       *dflash_host_ingress,
                                                       *dflash_host_egress,
                                                       state_images->continuation_hidden_store()};
            dflash_state.ngram = copy;
            // A neural round drafts at its own width; a copy round's drafter at the draft window.
            dflash_state.neural_proposal_drafts   = copy ? draft_window : family_window;
            const GraphExecutionProfile code_warm = batch_one_profiles.front();
            const ops::CausalAttentionExecutionEnvelope code_warm_target{
                1,
                static_cast<std::uint32_t>(std::min<std::uint64_t>(
                    capacity, static_cast<std::uint64_t>(code_warm.max) + family_window + 1ULL))};
            prepare_representative(code_warm.min, 1, family_window);
            device.synchronize();
            execution::dflash_decode_batch(dflash_state, 1, family_window,
                                           dflash_envelopes(code_warm.min, code_warm.max, capacity),
                                           code_warm_target, nullptr);
            device.synchronize();

            family.profiles.reserve(family.profiles.size() +
                                    batch_one_profiles.size() * batch_limit);
            for (std::uint32_t batch_size = 1; batch_size <= batch_limit; ++batch_size) {
                const auto planned_profiles =
                    batch_size == 1 ? batch_one_profiles
                                    : dflash_graph_profiles(speculative_backend, capacity,
                                                            family_window, batch_size);
                validate_graph_profiles(planned_profiles, capacity - 1, "DFlash");
                for (const GraphExecutionProfile planned : planned_profiles) {
                    if (planned.topology_class >= kMaskedClassesPerWidth) {
                        throw std::logic_error(
                            "DFlash graph profiles exceed the classes of one width");
                    }
                    family.profiles.emplace_back();
                    DecodeGraphProfile& profile    = family.profiles.back();
                    profile.batch_size             = batch_size;
                    profile.min_execution_frontier = planned.min;
                    profile.max_execution_frontier = planned.max;
                    profile.verify_window          = family_window;
                    profile.topology_class =
                        (family_window * kMaskedClassesPerWidth + planned.topology_class) *
                            capture_rows +
                        (batch_size - 1U);
                    const ops::CausalAttentionExecutionEnvelope target_envelope{
                        1, static_cast<std::uint32_t>(std::min<std::uint64_t>(
                               capacity,
                               static_cast<std::uint64_t>(planned.max) + family_window + 1ULL))};

                    // Do not disturb measured target-attention routes. Start with
                    // neural, single-rank proposal readouts inside a target profile.
                    const char* flat_flag = std::getenv("NINFER_SM89_FLAT_DRAFT_GRAPHS");
                    if (!copy && !dflash->dspine && work.rank_count() == 1 &&
                        draft_attention_buckets_enabled() && flat_flag &&
                        std::string_view(flat_flag) == "1" &&
                        planned.max <= ops::kContextBucketTokens.back()) {
                        const ops::ContextBucketRange range{
                            ops::select_context_bucket(planned.min),
                            ops::select_context_bucket(planned.max)};
                        if (range.first != range.last)
                            profile.flat_draft = std::make_unique<FlatDraftGraph>(range);
                    }
                    execution::capture_dflash_decode_batch(
                        dflash_state, static_cast<std::int32_t>(batch_size), family_window,
                        dflash_envelopes(planned.min, planned.max, capacity), target_envelope,
                        profile.definition, profile.flat_draft.get());
                    if (profile.flat_draft && !profile.flat_draft->ready())
                        profile.flat_draft.reset();
                }
            }
        }
    }

    // Freeze the exact captured envelopes before the first decode. All four
    // families use the same validated lookup contract.
    for (auto* family : {&ordinary_graphs, &mtp_graphs, &dflash_graphs, &ngram_graphs}) {
        std::vector<GraphProfileIndex::Entry> entries;
        entries.reserve(family->profiles.size());
        for (std::size_t i = 0; i < family->profiles.size(); ++i) {
            const auto& p = family->profiles[i];
            entries.push_back({p.batch_size, p.verify_window, p.min_execution_frontier,
                               p.max_execution_frontier, p.topology_class, i});
        }
        family->index.build(std::move(entries), capacity - 1);
    }
    const auto prepare_profile = [&](const DecodeGraphProfile& profile, std::uint32_t frontier) {
        prepare_representative(frontier, profile.batch_size, profile.verify_window);
    };
    if (!ordinary_graphs.profiles.empty()) {
        instantiate_graph_family(ordinary_graphs, "ordinary", device, prepare_profile);
    }
    if (speculative_backend == SpeculativeBackend::Mtp) {
        instantiate_graph_family(mtp_graphs, "MTP", device, prepare_profile);
    }
    if (is_masked_draft_backend(speculative_backend)) {
        instantiate_graph_family(dflash_graphs, "DFlash", device, prepare_profile);
    }
    if (!ngram_graphs.profiles.empty()) {
        instantiate_graph_family(ngram_graphs, "ngram", device, prepare_profile);
    }

    // Opt-in until qualified on real-model workloads. By default these are
    // short-context repeated-page priors. A second, independent opt-in uses
    // distinct preallocated pages for bounded physical latency probes.
    // Neither path infers acceptance from synthetic tokens.
    const char* calibration = std::getenv("NINFER_SM89_STARTUP_CALIBRATION");
    if ((mtp_controller || masked_controller) && calibration &&
        std::string_view(calibration) == "1") {
        auto& family = mtp_controller ? mtp_graphs : dflash_graphs;
        std::vector<GraphProfileIndex::Entry> entries;
        for (std::size_t i = 0; i < family.profiles.size(); ++i) {
            const auto& p = family.profiles[i];
            entries.push_back({p.batch_size, p.verify_window, p.min_execution_frontier,
                               p.max_execution_frontier, p.topology_class, i});
        }
        const char* physical_flag = std::getenv("NINFER_SM89_PHYSICAL_STARTUP_CALIBRATION");
        const bool physical = physical_flag && std::string_view(physical_flag) == "1";
        const auto schedule = startup_speculative_probes(entries, capacity, max_concurrency, physical);
        const auto can_back = [&](qwen3_5::PagedKVCache& cache, KVAddressSpaceStore& addresses,
                                  const std::vector<KVAddressSpaceHandle>& allocations,
                                  const SpeculativeProbe& probe, std::uint32_t pages) {
            std::vector<std::uint32_t> mapped;
            for (auto allocation : allocations) mapped.push_back(addresses.mapped_pages(allocation));
            if (!startup_physical_backing_fits(mapped, probe.batch, pages,
                                               cache.page_pool().unpromised_free_pages(),
                                               addresses.page_capacity()))
                return false;
            for (std::uint32_t row = 0; row < probe.batch; ++row)
                if (mapped[row] < pages &&
                    !addresses.can_resize_entitlement(allocations[row], pages)) return false;
            return true;
        };
        const auto back = [&](KVAddressSpaceStore& addresses,
                              const std::vector<KVAddressSpaceHandle>& allocations,
                              const SpeculativeProbe& probe, std::uint32_t tokens,
                              std::uint32_t pages) {
            for (std::uint32_t row = 0; row < probe.batch; ++row) {
                const auto allocation = allocations.at(row);
                if (addresses.mapped_pages(allocation) >= pages) continue;
                addresses.resize_entitlement(allocation, pages);
                addresses.ensure_mapped_to_tokens(allocation, tokens, compute_streams);
            }
        };
        const auto started = std::chrono::steady_clock::now();
        std::size_t measured = 0, resource_skipped = 0;
        for (const auto& probe : schedule) {
            if (std::chrono::steady_clock::now() - started >
                std::chrono::seconds(physical ? 5 : 3)) break;
            if (physical) {
                const auto tokens = probe.frontier + probe.window + 1U;
                const auto page_size = static_cast<std::uint32_t>(kPagedKVPageSize);
                const auto pages = (tokens + page_size - 1U) / page_size;
                auto* backend = decoder->mtp_cache() != nullptr ? decoder->mtp_cache()
                               : (dflash && dflash->full ? &*dflash->full : nullptr);
                const auto& backend_allocations = decoder->mtp_cache() != nullptr
                                               ? mtp_capture_allocations : dflash_capture_allocations;
                if (!can_back(decoder->text_kv, *text_kv_addresses, text_capture_allocations,
                              probe, pages) ||
                    (backend && !can_back(*backend, *backend_kv_addresses, backend_allocations,
                                          probe, pages))) {
                    ++resource_skipped;
                    continue;
                }
                back(*text_kv_addresses, text_capture_allocations, probe, tokens, pages);
                if (backend) back(*backend_kv_addresses, backend_allocations, probe, tokens, pages);
                device.synchronize();
            }
            const auto& entry = family.index.select(probe.batch, probe.window, probe.frontier);
            auto& profile = family.profiles.at(entry.profile);
            auto topology = std::ranges::find(family.topologies, entry.topology,
                                               &DecodeGraphTopology::topology_class);
            if (topology == family.topologies.end())
                throw std::logic_error("calibration topology unavailable");
            install_decode_profile(*topology, profile, entry.profile);
            if (profile.flat_draft)
                profile.flat_draft->select(topology->executable, profile.definition,
                                           ops::select_context_bucket(probe.frontier));
            topology->executable.upload(device.stream);
            device.synchronize();
            std::array<double, 3> samples{};
            for (unsigned rep = 0; rep <= samples.size(); ++rep) {
                prepare_representative(probe.frontier, probe.batch, probe.window);
                // Unlike copy graph warmup, these probes represent neural rounds.
                if (io.dflash_decode) {
                    for (std::uint32_t row = 0; row < probe.batch; ++row)
                        dflash_host_ingress->copy_rows[row] = 0;
                }
                device.synchronize();
                const auto begin = std::chrono::steady_clock::now();
                topology->executable.launch(device.stream);
                device.synchronize();
                if (rep) samples[rep-1] = std::chrono::duration<double>(
                    std::chrono::steady_clock::now() - begin).count();
            }
            std::ranges::sort(samples);
            if (mtp_controller)
                mtp_controller->seed_cost(probe.batch, probe.window, samples[1], probe.frontier);
            else
                masked_controller->seed_cost(probe.batch, probe.window, samples[1], probe.frontier);
            ++measured;
        }
        std::fprintf(stderr, "SM89 startup speculative calibration: %zu/%zu probes (%s; %zu resource skips)\n",
                     measured, schedule.size(),
                     physical ? "distinct physical KV pages, synthetic token latency priors"
                              : "synthetic short-context latency priors",
                     resource_skipped);
    }

    clear_stable_controls();
    state_images->zero_all(compute_streams);
    if (dflash) {
        CUDA_CHECK(cudaMemsetAsync(dflash->prefill_features.data, 0,
                                   dflash->prefill_features.bytes(), device.stream));
        CUDA_CHECK(cudaMemsetAsync(dflash->prefill_positions.data, 0,
                                   dflash->prefill_positions.bytes(), device.stream));
        CUDA_CHECK(cudaMemsetAsync(dflash->pending_features.data, 0,
                                   dflash->pending_features.bytes(), device.stream));
    }
    CUDA_CHECK(cudaMemsetAsync(token_counts.data, 0, token_counts.bytes(), device.stream));
    device.synchronize();
    for (std::uint32_t row = 0; row < capture_rows; ++row) {
        if (!state_store->release(capture_states[row])) {
            throw std::logic_error("CUDA Graph capture StateImage could not be released");
        }
    }

    const auto release_capture_rows = [](KVAddressSpaceStore& addresses,
                                         std::vector<KVAddressSpaceHandle>& allocations) {
        for (const KVAddressSpaceHandle allocation : allocations) {
            addresses.deactivate(allocation);
            if (!addresses.release(allocation)) {
                throw std::logic_error("CUDA Graph capture KV address space could not be released");
            }
        }
        allocations.clear();
    };
    if (!dflash_capture_allocations.empty()) {
        release_capture_rows(*backend_kv_addresses, dflash_capture_allocations);
    }
    if (!mtp_capture_allocations.empty()) {
        release_capture_rows(*backend_kv_addresses, mtp_capture_allocations);
    }
    release_capture_rows(*text_kv_addresses, text_capture_allocations);
}


} // namespace ninfer::models::qwen3_5::detail
