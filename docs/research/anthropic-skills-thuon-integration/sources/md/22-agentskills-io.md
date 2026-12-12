Agent Skills are a lightweight, open format for extending AI agent capabilities with specialized knowledge and workflows.
At its core, a skill is a folder containing a SKILL.md file. This file includes metadata (name and description, at minimum) and instructions that tell an agent how to perform a specific task. Skills can also bundle scripts, reference materials, templates, and other resources.
Agents are increasingly capable, but often don’t have the context they need to do real work reliably. Skills solve this by packaging procedural knowledge and company-, team-, and user-specific context into portable, version-controlled folders that agents load on demand. This gives agents:
- Domain expertise: Capture specialized knowledge — from legal review processes to data analysis pipelines to presentation formatting — as reusable instructions and resources.
- Repeatable workflows: Turn multi-step tasks into consistent, auditable procedures.
- Cross-product reuse: Build a skill once and use it across any skills-compatible agent.
Agents load skills through progressive disclosure, in three stages:
- Discovery: At startup, agents load only the name and description of each available skill, just enough to know when it might be relevant.
- 
Activation: When a task matches a skill’s description, the agent reads the full SKILL.mdinstructions into context.
- Execution: The agent follows the instructions, optionally executing bundled code or loading referenced files as needed.
Agent Skills are supported by a large number of AI tools and agentic clients — see the [Client Showcase](/clients)to explore some of them!
The Agent Skills format was originally developed by [Anthropic](https://www.anthropic.com/), released as an open standard, and has been adopted by a growing number of agent products. The standard is open to contributions from the broader ecosystem. Come join the discussion on
[GitHub](https://github.com/agentskills/agentskills)or
[Discord](https://discord.gg/MKPE9g8aUy)!
Quickstart
Create your first Agent Skill and see it in action.
Specification
The complete format specification for Agent Skills.