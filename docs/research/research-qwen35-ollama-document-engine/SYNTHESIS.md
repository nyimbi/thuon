# Synthesis: Qwen3.5 + Ollama for Thuon's Document Engine

**Date range:** original June 2026; reviewed 2026-12-12 ·
**Audit trail:** [`../research-qwen35-ollama-document-engine.md`](../research-qwen35-ollama-document-engine.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md) · **Claims:** `F-QWEN-*` in `../findings.yaml`

## Executive synthesis

Qwen3.5 is a distinct Gated DeltaNet hybrid family (Feb–Mar 2026), not a
rescaled Qwen3, and its small sizes make it the right default for a local
document engine. Thuon's config runs `qwen3.5:4b` for generation and chat and
`minicpm-v:4.5` for vision — the low-resource tier this research recommended.
Confidence: medium (model tags and sizes are volatile; re-verify before use).

## Problem framing

Question: which local model serves long-form document generation on a laptop?
Chosen framing: maximise quality per GB of VRAM at 12k+ context, not raw
benchmark rank.

## Historical context and evolution

| Date | Development | Why it mattered |
|---|---|---|
| 2025 | Qwen3 dense/MoE families | Strong open weights, Ollama availability |
| Feb–Mar 2026 | Qwen3.5 GDN hybrid release | Throughput at long context improves markedly |
| 2026-06 | This research | Sized the recommendation to Thuon's hardware |

## Theoretical underpinnings

Hybrid attention trades exact recall for linear-time recurrence: most layers
are GDN (linear), a quarter are softmax attention (quadratic in context but
precise). Effective cost at context `C` is dominated by the attention fraction,
so usable context grows roughly 4× versus a pure-transformer of equal size —
the property the document engine exploits.

## SOTA synthesis

| Practice | Evidence | Thuon today |
|---|---|---|
| Small GDN hybrids for long context | Ollama library page (archived) | `qwen3.5:4b` default |
| Vision model for OCR/charts | minicpm-v sizing | `minicpm-v:4.5` configured |
| Context-window headroom matters more than params | this research | 4b at large `num_ctx` preferred |

## Contested and open questions

- Which 9b/27b tier to link via LiteLLM for final polish — open; the routing
  (`model_tier`) exists, the frontier endpoint does not.

## Implications for design

From F-QWEN-01: pin model tags in config, not code. Re-verify tags before any
release; treat sizes in the original tables as stale.

## Gaps and next research

- Re-verify Ollama tags/sizes; the morphllm comparison source is bot-walled
  (archive exception `js_only`). Re-review trigger: next model bump.
