// Focused native entry point; no need to build every unrelated benchmark.
int ninfer_bundle_entry_ninfer_causal_softmax_attention_bench(int, char**);
int main(int argc, char** argv) {
    return ninfer_bundle_entry_ninfer_causal_softmax_attention_bench(argc, argv);
}
