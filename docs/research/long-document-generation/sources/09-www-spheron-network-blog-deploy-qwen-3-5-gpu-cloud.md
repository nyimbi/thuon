# Extract — 09-www-spheron-network-blog-deploy-qwen-3-5-gpu-cloud.html

- source id: `www-spheron-network-blog-deploy-qwen-3-5-gpu-cloud`
- raw sha256: `6d61072d5967e23dfa3d8456cd2074044df064702ec68484a198f92628620fac`
- conversion: trafilatura
- provenance: generated mechanically during the 2026-12-12 protocol restructure; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "body"

> Qwen 3.5 is Alibaba's latest open-source model family, featuring a flagship 397B MoE architecture with support for 201 languages and an Apache 2.0 license. Released in early 2026, it introduces a new hybrid architecture with Gated DeltaNet (GDN) replacing the primary attention mechanism in 75% of layers, combined with sparse MoE. All Qwen 3.5 variants are natively multimodal, supporting text, images, and video input. The 397B-A17B is the flagship; the 9B and 27B dense variants are smaller but still natively multimodal, supporting text, images, and video input. The 9B and 27B dense variants fit

## Passage 2
- locator: "Verify installation"

> python -c "import vllm; print(vllm.__version__)"vLLM 0.17 added native support for Qwen 3.5's hybrid architecture, which uses Gated DeltaNet (GDN) as the primary attention mechanism in 75% of layers, with sparse MoE. This is a distinct code path from Qwen 3; vLLM 0.17 specifically added GDN kernel support for this model family. If you encounter a model class not found error, add --trust-remote-code as a fallback and check [vLLM's supported models list](https://docs.vllm.ai/en/latest/models/supported_models.html) for the latest Qwen 3.5 status.
Download Model Weights
Important: Alibaba naming c

## Claim

Supports the claims in `../findings.yaml` that cite `www-spheron-network-blog-deploy-qwen-3-5-gpu-cloud`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
