# Extract — 08-github-com-qwenlm-qwen3-discussions-1300.html

- source id: `github-com-qwenlm-qwen3-discussions-1300`
- raw sha256: `f334f009ab127db76e7a190d95af1b6150d7df3ac3bd83cb5194fa884a87f585`
- conversion: trafilatura
- provenance: generated mechanically during the 2026-12-12 protocol restructure; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "body"

> Repository navigation
how to set enable_thinking=False in vllm deploy cmd #1300
[DragonFive](/DragonFive)asked this question in
[Q&A](/QwenLM/Qwen3/discussions/categories/q-a)
Replies: 8 comments
| 
 curl http://localhost:8000/v1/chat/completions -H "Content-Type: application/json" -d '{
  "model": "Qwen/Qwen3-8B",
  "messages": [
    {"role": "user", "content": "Give me a short introduction to large language models."}
  ],
  "temperature": 0.7,
  "top_p": 0.8,
  "top_k": 20,
  "max_tokens": 8192,
  "presence_penalty": 1.5,
  "chat_template_kwargs": {"enable_thinking": false}
}' | 
| I wonder 

## Claim

Supports the claims in `../findings.yaml` that cite `github-com-qwenlm-qwen3-discussions-1300`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
