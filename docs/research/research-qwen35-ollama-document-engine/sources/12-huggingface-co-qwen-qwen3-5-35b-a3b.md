# Extract — 12-huggingface-co-qwen-qwen3-5-35b-a3b.html

- source id: `huggingface-co-qwen-qwen3-5-35b-a3b`
- raw sha256: `badcb31bc093dd0b74615462803093c4b24aa09be8a45a5197e67414b2b32cca`
- conversion: trafilatura
- provenance: generated mechanically during the 2026-12-12 protocol restructure; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "body"

> Collection   21 items • Updated  •  1.84k
Run this model with HF Jobs
Run Qwen/Qwen3.5-35B-A3B on Hugging Face's managed compute, monitor its progress, and retrieve the results when it's done.
Paste one of these prompts into your coding agent:
Fine-tune on my dataset
Use HF Jobs and TRL to fine-tune https://huggingface.co/Qwen/Qwen3.5-35B-A3B. Ask me which dataset to train on, then push the fine-tuned model to a new model repo. Run `hf jobs --help` first to learn the CLI.
Run batch inference
Use HF Jobs to run batch inference with https://huggingface.co/Qwen/Qwen3.5-35B-A3B on the inputs in a 

## Passage 2
- locator: "Set the following accordingly"

> export OPENAI_BASE_URL="http://localhost:8000/v1"
export OPENAI_API_KEY="EMPTY"
We recommend using the following set of sampling parameters for generation
- Thinking mode for general tasks:
temperature=1.0, top_p=0.95, top_k=20, min_p=0.0, presence_penalty=1.5, repetition_penalty=1.0- Thinking mode for precise coding tasks (e.g. WebDev):
temperature=0.6, top_p=0.95, top_k=20, min_p=0.0, presence_penalty=0.0, repetition_penalty=1.0- Instruct (or non-thinking) mode for general tasks:
temperature=0.7, top_p=0.8, top_k=20, min_p=0.0, presence_penalty=1.5, repetition_penalty=1.0- Instruct (or non-t

## Claim

Supports the claims in `../findings.yaml` that cite `huggingface-co-qwen-qwen3-5-35b-a3b`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
