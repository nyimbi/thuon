A skill is a directory containing, at minimum, a SKILL.md file:
SKILL.md format
The SKILL.md file must contain YAML frontmatter followed by Markdown content.
Minimal example:Example with optional fields:
SKILL.md
SKILL.md
name field
The required name field:
- Must be 1-64 characters
- May only contain unicode lowercase alphanumeric characters (a-z,0-9) and hyphens (-)
- Must not start or end with a hyphen (-)
- Must not contain consecutive hyphens (--)
- Must match the parent directory name
Valid examples:Invalid examples:
description field
The required description field:
- Must be 1-1024 characters
- Should describe both what the skill does and when to use it
- Should include specific keywords that help agents identify relevant tasks
Good example:Poor example:
license field
The optional license field:
- Specifies the license applied to the skill
- We recommend keeping it short (either the name of a license or the name of a bundled license file)
Example:
compatibility field
The optional compatibility field:
- Must be 1-500 characters if provided
- Should only be included if your skill has specific environment requirements
- Can indicate intended product, required system packages, network access needs, etc.
Examples:
Most skills do not need the 
compatibility field.metadata field
The optional metadata field:
- A map from string keys to string values
- Clients can use this to store additional properties not defined by the Agent Skills spec
- We recommend making your key names reasonably unique to avoid accidental conflicts
Example:
allowed-tools field
The optional allowed-tools field:
- A space-separated string of tools that are pre-approved to run
- Experimental. Support for this field may vary between agent implementations
Example:
The Markdown body after the frontmatter contains the skill instructions. There are no format restrictions. Write whatever helps agents perform the task effectively.
Recommended sections:
- Step-by-step instructions
- Examples of inputs and outputs
- Common edge cases
SKILL.md content into referenced files.
A skill directory may contain any files and directories beyond the required SKILL.md. The conventions below are recommendations for organizing common types of content.
scripts/
Contains executable code that agents can run. Scripts should:
- Be self-contained or clearly document dependencies
- Include helpful error messages
- Handle edge cases gracefully
references/
Contains additional documentation that agents can read when needed:
- REFERENCE.md- Detailed technical reference
- FORMS.md- Form templates or structured data formats
- Domain-specific files (finance.md,legal.md, etc.)
[reference files](#file-references)focused. Agents load these on demand, so smaller files mean less use of context.
assets/
Contains static resources:
- Templates (document templates, configuration templates)
- Images (diagrams, examples)
- Data files (lookup tables, schemas)
Agents load skills progressively, pulling in more detail only as a task calls for it. Skills should be structured to take advantage of this:
- Metadata (~100 tokens): The nameanddescriptionfields are loaded at startup for all skills
- Instructions (< 5000 tokens recommended): The full SKILL.mdbody is loaded when the skill is activated
- Resources (as needed): Files (e.g. those in scripts/,references/, orassets/) are loaded only when required
SKILL.md under 500 lines. Move detailed reference material to separate files.
When referencing other files in your skill, use relative paths from the skill root:
SKILL.md
SKILL.md. Avoid deeply nested reference chains.
Use the [skills-ref](https://github.com/agentskills/agentskills/tree/main/skills-ref)reference library to validate your skills:
SKILL.md frontmatter is valid and follows all naming conventions.