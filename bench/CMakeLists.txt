include(cmake/NinferBenchmarks.cmake)
include(ops/benchmarks.cmake)
include(inference/benchmarks.cmake)
include(context_cost/benchmarks.cmake)
include(models/qwen3_5/benchmarks.cmake)

ninfer_finalize_bundle(ninfer_benches)

# Keep this public Engine diagnostic individually buildable for a real-artifact run.
add_executable(ninfer_qwen_logprob_probe agentic_ab/qwen_logprob_probe.cpp)
target_link_libraries(ninfer_qwen_logprob_probe PRIVATE ninfer_engine)
ninfer_stage_runtime_dlls(ninfer_qwen_logprob_probe)

# Explicitly requested diagnostic only: reuse the existing benchmark object and
# avoid compiling every unrelated benchmark for a focused ReplaySSM experiment.
add_executable(ninfer_gdn_replay_probe EXCLUDE_FROM_ALL ops/gdn_replay_probe_main.cpp)
target_link_libraries(ninfer_gdn_replay_probe PRIVATE ninfer_gdn_replay_bench ninfer_ops)
ninfer_stage_runtime_dlls(ninfer_gdn_replay_probe)


# Focused causal attention envelope screen, independently buildable.
add_executable(ninfer_causal_attention_probe EXCLUDE_FROM_ALL ops/causal_attention_probe_main.cpp)
target_link_libraries(ninfer_causal_attention_probe PRIVATE ninfer_causal_softmax_attention_bench ninfer_ops)
ninfer_stage_runtime_dlls(ninfer_causal_attention_probe)
