# Extract - 47-owasp-llm-prompt-injection.md

- source id: `raw-githubusercontent-com-owasp-cheatsheetseries-master-llm-prompt-injection-md`
- raw sha256: `62b05b77e83daf4ba78718732f02025adf1d0d54edbdfe715670a9ea60a8376c`
- conversion: verbatim (already markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "Remote/Indirect Prompt Injection"

> ### Remote/Indirect Prompt Injection

For an original case study, see [the GitLab Duo prompt injection research](https://www.legitsecurity.com/blog/remote-prompt-injection-in-gitlab-duo).

**Attack Pattern:** Malicious instructions hidden in external content that the LLM processes.

- Code comments and documentation that AI coding assistants analyze
- Commit messages and merge request descriptions in version control systems
- Issue descriptions and user reviews in project management tools
- Web pages and documents that LLMs fetch and analyze
- Email content and attachments processed by AI assistants
- Hidden text in web pages, documents, or emails
- Instructions embedded in seemingly legitimate content

## Passage 2
- locator: "Input Validation and Sanitization"

> Screening does not stop an injection that it fails to detect, and it does not cover content that arrives through other channels. Enforce permissions and parameter validation at the [tool boundary](#agent-specific-defenses), apply [least privilege](#least-privilege), screen [remote content](#remote-content-sanitization) as untrusted input, and treat model output as untrusted (see [Secure Implementation Pipeline](#secure-implementation-pipeline)).

### Structured Prompts with Clear Separation

Keep trusted instructions separate from untrusted data, but do not treat text labels or prompt wording as an enforcement boundary. [StruQ's design](https://arxiv.org/html/2402.06363v2#S4) combines reserved delimiter tokens, front-end filtering, and a specially trained model; the string templates below do not implement it.

## Claim

Supports the claims in `../findings.yaml` that cite `raw-githubusercontent-com-owasp-cheatsheetseries-master-llm-prompt-injection-md`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
