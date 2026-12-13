# n8n-hitl-tools

- title: n8n Human-in-the-loop for tools
- publisher: n8n
- url: https://docs.n8n.io/build/integrate-ai/ai-examples/human-in-the-loop-for-tools
- raw_sha256: 3ed07c15d74cdad514b95f6e388f085bbfd7167aec13d90aeff4a89f4acc8c26

## Passage 1
- locator: "How it works"

> - The AI Agent determines it needs to use a tool that has human review enabled. - The workflow pauses and sends an approval request through your configured channel (such as Slack, Telegram, or the n8n Chat interface). - A human reviewer receives the request showing which tool the AI wants to use and with what parameters. - The reviewer either approves or denies the request. - If approved, the tool executes with the AI-specified input. If denied, the action is canceled and the AI is informed of the rejection.

## Passage 2
- locator: "Human-in-the-loop for tools"

> You can require human approval before an AI Agent executes a specific tool. When a tool requires human review, the workflow pauses and waits for a person to take one of the following actions:

## Passage 3
- locator: "Step 2: Add a human review step"

> - In the Tools Panel, find the - **Human review**section. - Select your preferred approval channel from the available options. - Configure the approval channel with the appropriate credentials and settings.

## Claim

n8n pauses tool execution for human approve/deny before the action runs.

## Stop

Covers only what the passages above state; pricing, current limits and anything beyond the quoted text are not established by this source.
