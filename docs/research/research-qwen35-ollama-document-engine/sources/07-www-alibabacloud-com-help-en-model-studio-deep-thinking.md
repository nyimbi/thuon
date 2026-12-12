# Extract — 07-www-alibabacloud-com-help-en-model-studio-deep-thinking.html

- source id: `www-alibabacloud-com-help-en-model-studio-deep-thinking`
- raw sha256: `5e47f51f76cbb90952c4d1313d99ac59761bdf9fc21db988b572562a44e3479a`
- conversion: trafilatura
- provenance: generated mechanically during the 2026-12-12 protocol restructure; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "body"

> Deep thinking models reason before responding, improving accuracy on complex tasks like logical reasoning and math.
This article describes how to call the Deep Think model via the OpenAI-compatible Chat Completion interface or the DashScope interface. For Responses API usage, see:
[Deep Think](/help/en/model-studio/compatibility-with-openai-responses-api#example-deep-thinking-title).
Demo
The following is a conversation example of the Deep Think model, showing how the model first performs reasoning and then gives an answer.
| User Question 9.9 and 9.11, which is larger? Thinking Process (reaso

## Passage 2
- locator: "Initialize the OpenAI client"

> client = OpenAI(
    # API keys differ by region. Get an API key: https://www.alibabacloud.com/help/model-studio/get-api-key
    # If the environment variable is unset, insert your Model Studio API key: api_key="sk-xxx"
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    # Singapore configuration. Replace {WorkspaceId} with your actual workspace ID. Configurations differ by region.
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)
messages = [{"role": "user", "content": "Who are you"}]
completion = client.chat.completions.create(
    model="qwen4-max",  # 

## Claim

Supports the claims in `../findings.yaml` that cite `www-alibabacloud-com-help-en-model-studio-deep-thinking`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
