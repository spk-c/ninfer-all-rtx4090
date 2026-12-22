#pragma once

#include "models/qwen3_5/frontend/digest.h"
#include "models/qwen3_5/program/vision_control.h"
#include "runtime/contract/vision_embedding_cache.h"

#include "models/qwen3_5/frontend/prepared_prompt.h"
#include "ninfer/engine_options.h"
#include <atomic>
#include <algorithm>
#include <array>
#include <bit>
#include <limits>
#include <span>

namespace ninfer::models::qwen3_5 {

// The common Qwen Vision tower consumes patches and these three position
// arrays, with attention segmented by segment_length. Prompt scatter and
// patch offsets are placement, not encoder input. Hash each tensor separately
// so concatenation and tensor boundaries cannot be confused.
[[nodiscard]] inline runtime::VisionEmbeddingKey
vision_embedding_key(const runtime::VisionDigest& encoder, std::span<const std::uint16_t> patches,
                     const VisionItemControl& control, std::uint64_t width) noexcept {
    try {
        static_assert(std::endian::native == std::endian::little);
        static_assert(sizeof(float) == 4 && std::numeric_limits<float>::is_iec559);
        if (patches.empty() || !control.patch_count || !control.merged_count ||
            control.patch_count > std::numeric_limits<std::size_t>::max() / 4 ||
            control.segment_length <= 0 || control.segment_count <= 0 ||
            control.position_ids.size() != 2 * control.patch_count ||
            control.position_table_indices.size() != 4 * control.patch_count ||
            control.position_table_weights.size() != 4 * control.patch_count ||
            control.scatter_indices.size() != control.merged_count ||
            (control.modality != PromptModality::Image &&
             control.modality != PromptModality::Video)) {
            return {};
        }
        const auto digest = [](auto values) {
            const auto bytes = std::as_bytes(std::span(values));
            return frontend::sha256(std::span<const std::uint8_t>(
                reinterpret_cast<const std::uint8_t*>(bytes.data()), bytes.size()));
        };
        // Include geometry and counts even when the tensor bytes happen to match.
        const std::array<std::uint64_t, 9> geometry{
            static_cast<std::uint64_t>(control.grid.temporal),
            static_cast<std::uint64_t>(control.grid.height),
            static_cast<std::uint64_t>(control.grid.width),
            control.patch_count,
            control.merged_count,
            static_cast<std::uint64_t>(control.segment_length),
            static_cast<std::uint64_t>(control.segment_count),
            patches.size(),
            width};
        const std::array<runtime::VisionDigest, 5> fields{
            digest(std::span(geometry)), digest(patches), digest(std::span(control.position_ids)),
            digest(std::span(control.position_table_indices)),
            digest(std::span(control.position_table_weights))};
        return {.encoder  = encoder,
                .input    = digest(std::span(fields)),
                .modality = control.modality == PromptModality::Image
                                ? runtime::VisionEmbeddingModality::Image
                                : runtime::VisionEmbeddingModality::Video,
                .rows     = control.merged_count,
                .width    = width};
    } catch (...) { return {}; }
}

// Muse uses one image or frame-pair at a time. Bind exact BF16 input and geometry,
// without changing the existing Qwen vision key or requiring shared payload slices.
struct VisionEmbeddings {
    runtime::VisionEmbeddingCache* cache = nullptr;
    runtime::VisionDigest encoder{};

    VisionEmbeddings() = default;
    VisionEmbeddings(runtime::VisionEmbeddingCache* frontend_cache, const EngineOptions& options)
        : cache(options.enable_vision && options.vision_embedding_cache &&
                        options.media_cache_bytes != 0 ? frontend_cache : nullptr) {
        static std::atomic<std::uint64_t> next{1};
        const auto id = next.fetch_add(1, std::memory_order_relaxed);
        for (std::size_t i = 0; i < sizeof(id); ++i) {
            encoder[i] = static_cast<std::uint8_t>(id >> (8 * i));
        }
    }

    [[nodiscard]] runtime::VisionEmbeddingKey key(
        const VisionItem& item, const PreparedMediaPayload& payload,
        std::uint64_t first, std::uint64_t rows, std::uint64_t width) const noexcept {
        if (!cache || !rows || !width || item.grid.height <= 0 ||
            item.grid.width <= 0 || item.grid.temporal <= 0) { return {}; }
        const auto units = item.modality == PromptModality::Video
                               ? std::uint64_t(item.grid.temporal) : 1;
        const auto data = payload.span();
        if (data.empty() || data.size() % units != 0) { return {}; }
        const auto count = data.size() / units;
        if (first > data.size() || count > data.size() - first || first % count != 0) { return {}; }
        try {
            const auto bytes = std::as_bytes(data.subspan(static_cast<std::size_t>(first), count));
            const auto patches = frontend::sha256(std::span<const std::uint8_t>(
                reinterpret_cast<const std::uint8_t*>(bytes.data()), bytes.size()));
            const std::array<std::uint64_t, 6> geometry{
                static_cast<std::uint64_t>(item.modality),
                static_cast<std::uint64_t>(item.grid.height),
                static_cast<std::uint64_t>(item.grid.width), count, rows, width};
            const auto control_bytes = std::as_bytes(std::span(geometry));
            const auto controls = frontend::sha256(std::span<const std::uint8_t>(
                reinterpret_cast<const std::uint8_t*>(control_bytes.data()), control_bytes.size()));
            const std::array<runtime::VisionDigest, 2> hashes{patches, controls};
            const auto key_bytes = std::as_bytes(std::span(hashes));
            return {.encoder = encoder,
                    .input = frontend::sha256(std::span<const std::uint8_t>(
                        reinterpret_cast<const std::uint8_t*>(key_bytes.data()), key_bytes.size())),
                    .modality = item.modality == PromptModality::Image
                        ? runtime::VisionEmbeddingModality::Image : runtime::VisionEmbeddingModality::Video,
                    .rows = rows, .width = width};
        } catch (...) { return {}; }
    }
};
} // namespace ninfer::models::qwen3_5
