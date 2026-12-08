# Qwen4 Heretic V2 GSQ-RCO IQ3_S — RTX 4090 comparison

December 8, 2026.

**[Qwen4 Heretic V2 GSQ-RCO IQ3_S](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Heretic-V2-GSQ-RCO-NInfer-v3) — our fastest measured Qwen4 model in the current matched DFlash2 comparison.** 606.0 tok/s mean decode (+26.6% vs UD-IQ4_XS), 617.9 tok/s at 200K input, 17.52 GB model artifact, BF16 vision and DFlash2 Q8_0; no MTP. Download the matching 21.76 GB Q8_0 Engram separately (39.28 GB total disk).

## Matched throughput

| Input tokens | IQ4_XS prefill | GSQ-RCO prefill | IQ4_XS decode | GSQ-RCO decode | Decode change |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 8,717.2 | 8,355.9 | 401.4 | 501.0 | +24.8% |
| 50,000 | 9,259.5 | 9,757.1 | 315.5 | 632.4 | +100.4% |
| 100,000 | 8,400.1 | 9,448.9 | 638.0 | 676.4 | +6.0% |
| 150,000 | 8,916.5 | 9,096.6 | 574.0 | 602.2 | +4.9% |
| 200,000 | 8,384.8 | 9,200.7 | 463.9 | 617.9 | +33.2% |
| Mean | 8,735.6 | 9,171.9 | 478.6 | 606.0 | +26.6% |

All rates in tok/s. Matched on an unlocked RTX 4090 at 450 W, Ryzen 9 9950X3D, 64 GB DDR5-6000, Windows CUDA 13.4.92, NInfer v0.1.20 (b0a2ab3), device experts, INT8 KV, DFlash2 K6/0.6 and Q8_0 Engram. Three cold runs per model and context, greedy 256-token generation, reasoning off, context lookup enabled. Rates are arithmetic means; different output sequences and draft acceptance influence throughput. Stock GPU and Linux results have not been independently measured for this model.

## Memory and quality

Peak sampled VRAM: 22,685 MiB vs 24,025 MiB. Engine startup free VRAM: 1,429–1,567 MiB vs approximately 170 MiB. Model sizes include different components; the reference contains MTP and GSQ-RCO does not.

In the targeted coding comparison, the combined 8K/32K retry suite passed 162/187 checks (16/18 fully solved tasks), versus 160/187 (15/18) for IQ4_XS. Both passed 27/29 Qwen Code project checks; GSQ-RCO took 83.72 s versus 109.67 s. Overall perplexity was 5.2664 versus 5.2305 over 391,000 scored tokens per model (+0.69%). At the original 8K budget, GSQ-RCO passed fewer checks (106/187 versus 131/187). These are limited tests of different upstream model variants, not proof of general quality superiority.

## Downloads and provenance

[Model card, complete benchmark methods and launch command](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Heretic-V2-GSQ-RCO-NInfer-v3) · [Model artifact](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Heretic-V2-GSQ-RCO-NInfer-v3/resolve/main/Qwen4-35B-A3B-OS-Software-Heretic-V2-GSQ-RCO-IQ3_S-DFlash2-Q8_0-Vision-NInfer-v3.ninfer?download=true) · [Q8_0 Engram](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Heretic-V2-GSQ-RCO-NInfer-v3/resolve/main/Qwen4-Engram-Q8_0.ninfer?download=true) · [Benchmark artifacts](https://huggingface.co/SPK1337/Qwen4-35B-A3B-Heretic-V2-GSQ-RCO-NInfer-v3/tree/main/benchmarks).
