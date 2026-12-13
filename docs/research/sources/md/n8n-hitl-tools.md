# Human-in-the-loop for tools

You can make an AI agent wait for human approval, in Slack, n8n Chat, or another channel, before it runs a specific tool.

You can require human approval before an AI Agent executes a specific tool. When a tool requires human review, the workflow pauses and waits for a person to take one of the following actions:

- **Approve**: The tool executes with the input specified by the AI.
- **Deny**: The action is canceled and doesn't run.

This feature allows for selective oversight of tool use within AI workflows, making it easier to apply additional review to tools with higher risk, such as sending messages, modifying records, or deleting data.

## When to use human review

Human-in-the-loop (HITL) review is useful when:

- **Tools perform irreversible actions**: Deleting data, sending external communications, or making purchases.
- **Compliance requirements exist**: Regulated industries may require human approval for certain automated actions.
- **High-value decisions are involved**: Actions that have significant business impact benefit from human oversight.
- **You're building trust in AI workflows**: Start with human review enabled, then reduce oversight as confidence grows.

HITL can be applied to all tools connected to an AI Agent node, or just selected individual tools, offering more precise control than general output gating.

## How it works

- The AI Agent determines it needs to use a tool that has human review enabled. 
- The workflow pauses and sends an approval request through your configured channel (such as Slack, Telegram, or the n8n Chat interface). 
- A human reviewer receives the request showing which tool the AI wants to use and with what parameters. 
- The reviewer either approves or denies the request. 
- If approved, the tool executes with the AI-specified input. If denied, the action is canceled and the AI is informed of the rejection. 

## Setting up human review for tools

### Step 1: Open the Tools Panel

In your workflow, click the **Tools** connector on an AI Agent node to open the Tools Panel.

### Step 2: Add a human review step

- In the Tools Panel, find the - **Human review**section.
- Select your preferred approval channel from the available options. 
- Configure the approval channel with the appropriate credentials and settings. 

### Step 3: Connect tools to the review step

- Add the tools that require approval to the human review step's tool connector. 
- Configure each tool as you normally would. 

## Available approval channels

You can use any of the following services as your human review channel:

## Using expressions in human review tools

### The $tool variable

When configuring the human review step, you can use the `$tool` variable to construct a message for the reviewer that provides context about what the AI is trying to do. This variable has two properties:

**Example message configuration:**

This helps reviewers understand exactly what action the AI is attempting before they approve or deny the request.

### Showing source context and policy version

When an AI agent acts on its interpretation of a rule or document, such as approving a payment or updating a record under a policy that changes over time, you can show the reviewer the source text and policy version alongside the proposed tool call:

`policyVersion`, `sourceClause`, and `reviewRequired` are example field names. n8n doesn't provide them. In a human review step, `$json` is the input item the AI Agent received, so these fields only contain values if an earlier node in the workflow passes them to the agent. If the agent gets the policy through one of its own tools, such as a vector store, these fields are empty.

When the reviewer approves, n8n runs the tool with the exact parameters shown in the message. Before approving, the reviewer should check that the parameters are consistent with the current policy version. If the policy has changed or a required review condition isn't met, the reviewer should deny the request.

To check the policy version automatically when the tool runs, put the check inside the gated tool. For example, use a Call n8n Workflow Tool whose sub-workflow checks the version before it performs the action.

### Using $fromAI() in human review tools

The `$fromAI()` function works with tools connected to human review steps. This means the AI can dynamically specify tool parameters, and those AI-determined values are what the human reviewer sees and approves.

## System prompt best practices

For the AI Agent to correctly interpret and handle denied tool call attempts, include information about the human review setup in your system prompt.

Consider including:

- Which tools require human approval 
- What happens when approval is denied 
- How the AI should respond to rejections (for example, inform the user, suggest alternatives, or ask for clarification) 

## Chaining and sub-agents

When using an AI Agent as a tool for another AI Agent, human review steps in the sub-agent work correctly.