# Extract — 01-github-com-nousresearch-hermes-agent.html

- source id: `github-com-nousresearch-hermes-agent`
- raw sha256: `fd43207a3e03b8d591e3855c2cd7a961aac1727b2b14585fbdac01b07b4a3b3d`
- conversion: trafilatura
- provenance: generated mechanically during the 2026-12-12 protocol restructure; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "body"

> The self-improving AI agent built by [Nous Research](https://nousresearch.com). It's the only agent with a built-in learning loop — it creates skills from experience, improves them during use, nudges itself to persist knowledge, searches its own past conversations, and builds a deepening model of who you are across sessions. Run it on a $5 VPS, a GPU cluster, or serverless infrastructure that costs nearly nothing when idle. It's not tied to your laptop — talk to it from Telegram while it works on a cloud VM.
Use any model you want — [Nous Portal](https://portal.nousresearch.com), OpenRouter, O

## Passage 2
- locator: "Run verification"

> $uv = "$env:LOCALAPPDATA\hermes\bin\uv.exe"
$ver = (& $uv --version).Split(' ')[1]
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$zip = "$env:TEMP\uv.zip"
Invoke-WebRequest "https://github.com/astral-sh/uv/releases/download/$ver/uv-x86_64-pc-windows-msvc.zip" -OutFile $zip -UseBasicParsing
gh attestation verify $zip --repo astral-sh/uv
Expand-Archive $zip "$env:TEMP\uv_x" -Force
(Get-FileHash "$env:TEMP\uv_x\uv.exe").Hash -eq (Get-FileHash $uv).HashIf attestation says "Verification succeeded" and the last line prints True, you're good.
To whitelist Hermes:
- W

## Claim

Supports the claims in `../findings.yaml` that cite `github-com-nousresearch-hermes-agent`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
