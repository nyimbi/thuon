<div class="fn-main" role="main"
data-original-url="https://learn.chatgpt.com/docs/open-source"
tabindex="0" aria-labelledby="main" data-template="choice">

<div class="header fn-intro">

<div class="fn-path">

[Getting started](#topic-start)<span aria-hidden="true">/</span>[Open
source](#section-start--project)

</div>

# Codex open-source repositories

To investigate CLI behavior, start with the component’s repository and
the revision you actually run. Implementation, releases, and issue
reports answer different questions.

</div>

<div class="fn-content">

<div class="fn-prose" data-heading-label="Copy section link"
data-heading-fallback="Section opened. Copy its link from the address bar."
data-copied-label="Copied">

## Inspect the repository for the material you plan to reuse

<div class="doc-table-wrap doc-prose-table doc-prose-table--three">

<div class="fn-table" role="region" tabindex="0"
aria-label="Data table 1">

| Intended use | File to locate | Evidence to retain |
|----|----|----|
| Run or modify the CLI | Repository overview, release tag and source for that version | Record the tag or commit and match the installed version to its release |
| Reuse implementation or documentation | The specific file, applicable license, notices and third-party markings | Retain its path, revision and required notices, and record modifications |
| Use an image or article from another site | The work's own publisher and use terms | When the repository supplies no matching file or permission, document the gap and use your own example or illustration |

</div>

</div>

## <span id="open-source-components" class="fn-legacy-anchor" data-original-fragment="open-source-components" aria-hidden="true"></span>Find the component’s repository

1.  **Locate the component repository.**

    The CLI lives in [openai/codex](https://github.com/openai/codex).
    Its `sdk/` directory contains the SDK and `codex-rs/app-server/`
    contains the app server. Reusable skills also have a separate
    [openai/skills](https://github.com/openai/skills) repository.

2.  **Check the installed version.**

    If your installation behaves differently from the main branch, check
    its version.

    <figure class="fn-code" data-command="">
    <pre class="shiki shiki-themes github-light github-dark" tabindex="0"
    style="background-color:#fff;--shiki-dark-bg:#24292e;color:#24292e;--shiki-dark:#e1e4e8"
    data-language="sh"><code>codex --version</code></pre>
    <figcaption>Terminal</figcaption>
    </figure>

3.  **Open the file at the matching release.**

    Open the matching release tag before inspecting its files.

For a reusable ChatGPT or Codex plugin, look in
[openai/plugins](https://github.com/openai/plugins). When an upgrade
depends on a particular feature or fix, compare the relevant file at
your installed tag with the same file at the proposed release tag. An
issue can explain the change, but the target tag shows which
implementation your team would run.

## Reference an implementation or file an issue

For an implementation reference, copy the file’s commit permalink and
note its path and version. To report behavior, search existing issues
and provide the operating system, component version, minimal input, and
observed output, removing credentials from logs. For file reuse, inspect
the license at that revision and any notices in the file.

## <span id="where-to-report-issues-and-request-features" class="fn-legacy-anchor" data-original-fragment="where-to-report-issues-and-request-features" aria-hidden="true"></span>Send a report to the component's maintainers

Use the Codex repository for the CLI and general SDK. Issues in the
Codex Security CLI and its TypeScript SDK belong in the separate [Codex
Security repository](https://github.com/openai/codex-security). The
cloud base image has its own [codex-universal
repository](https://github.com/openai/codex-universal). Include the
image version for a dependency issue. The hosted service and the IDE
extension do not publish their complete source there.

1.  **Read the repository’s contribution guide.**

    Read the contribution guide of the target repository. The Codex
    repository accepts reproductions and cause analyses through issues.
    Its current contribution instructions do not accept external code
    PRs.

2.  **Submit a reproducible report.**

    Include the component and release so maintainers can place the fix.

File a specific feature request in the component’s issue tracker. For an
open question about how to use or improve Codex, start a thread in
[Codex Discussions](https://github.com/openai/codex/discussions).

Maintainers of widely used open-source projects can apply for support,
and community members can nominate maintainers through [Codex for
OSS](https://developers.openai.com/community/codex-for-oss). The program
offers API credits and ChatGPT Pro with Codex. It grants Codex Security
access selectively.

</div>

Read the original section ↗

<span class="fn-heading-link"><img
src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIyNCIgaGVpZ2h0PSIyNCIgdmlld2JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiBzdHJva2U9ImN1cnJlbnRDb2xvciIgc3Ryb2tlLXdpZHRoPSIyIiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiIGFyaWEtaGlkZGVuPSJ0cnVlIiBjbGFzcz0ibHVjaWRlIGx1Y2lkZS1saW5rIj48cGF0aCBkPSJNMTAgMTNhNSA1IDAgMCAwIDcuNTQuNTRsMy0zYTUgNSAwIDAgMC03LjA3LTcuMDdsLTEuNzIgMS43MSIgLz48cGF0aCBkPSJNMTQgMTFhNSA1IDAgMCAwLTcuNTQtLjU0bC0zIDNhNSA1IDAgMCAwIDcuMDcgNy4wN2wxLjcxLTEuNzEiIC8+PC9zdmc+"
class="lucide lucide-link" /></span>

<span class="fn-code-feedback" role="status" data-copy-status=""></span>

<img
src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxNCIgaGVpZ2h0PSIxNCIgdmlld2JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiBzdHJva2U9ImN1cnJlbnRDb2xvciIgc3Ryb2tlLXdpZHRoPSIyIiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiIGFyaWEtaGlkZGVuPSJ0cnVlIiBjbGFzcz0ibHVjaWRlIGx1Y2lkZS1jb3B5Ij48cmVjdCB3aWR0aD0iMTQiIGhlaWdodD0iMTQiIHg9IjgiIHk9IjgiIHJ4PSIyIiByeT0iMiIgLz48cGF0aCBkPSJNNCAxNmMtMS4xIDAtMi0uOS0yLTJWNGMwLTEuMS45LTIgMi0yaDEwYzEuMSAwIDIgLjkgMiAyIiAvPjwvc3ZnPg=="
class="lucide lucide-copy" />Copy

<div class="fn-article-links">

## Related tasks

- <a href="/en/docs/codex/cli" class="fn-related-link"
  aria-labelledby="task-title-0" aria-describedby="task-note-0"></a>

  ### Install and start Codex CLI

  Start Codex in the shell where the project’s tools already work.

  <img
  src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxNiIgaGVpZ2h0PSIxNiIgdmlld2JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiBzdHJva2U9ImN1cnJlbnRDb2xvciIgc3Ryb2tlLXdpZHRoPSIyIiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiIGFyaWEtaGlkZGVuPSJ0cnVlIiBjbGFzcz0ibHVjaWRlIGx1Y2lkZS1hcnJvdy1yaWdodCI+PHBhdGggZD0iTTUgMTJoMTQiIC8+PHBhdGggZD0ibTEyIDUgNyA3LTcgNyIgLz48L3N2Zz4="
  class="lucide lucide-arrow-right" />

## Sources

- <a href="https://learn.chatgpt.com/docs/open-source"
  aria-describedby="source-note-0">Open Source<img
  src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxMyIgaGVpZ2h0PSIxMyIgdmlld2JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiBzdHJva2U9ImN1cnJlbnRDb2xvciIgc3Ryb2tlLXdpZHRoPSIyIiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiIGFyaWEtaGlkZGVuPSJ0cnVlIiBjbGFzcz0ibHVjaWRlIGx1Y2lkZS1hcnJvdy11cC1yaWdodCI+PHBhdGggZD0iTTcgN2gxMHYxMCIgLz48cGF0aCBkPSJNNyAxNyAxNyA3IiAvPjwvc3ZnPg=="
  class="lucide lucide-arrow-up-right" /></a><span id="source-note-0">Locate
  each component's repository and open its files and release history at
  the relevant revision.</span>
- <a href="https://github.com/openai/codex/tree/main/codex-rs/app-server"
  aria-describedby="source-note-1">App Server source directory<img
  src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxMyIgaGVpZ2h0PSIxMyIgdmlld2JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiBzdHJva2U9ImN1cnJlbnRDb2xvciIgc3Ryb2tlLXdpZHRoPSIyIiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiIGFyaWEtaGlkZGVuPSJ0cnVlIiBjbGFzcz0ibHVjaWRlIGx1Y2lkZS1hcnJvdy11cC1yaWdodCI+PHBhdGggZD0iTTcgN2gxMHYxMCIgLz48cGF0aCBkPSJNNyAxNyAxNyA3IiAvPjwvc3ZnPg=="
  class="lucide lucide-arrow-up-right" /></a><span id="source-note-1">Inspect
  the implementation, then select a release tag or commit that matches
  your client.</span>
- <a href="https://github.com/openai/codex/issues"
  aria-describedby="source-note-2">Codex issue tracker<img
  src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxMyIgaGVpZ2h0PSIxMyIgdmlld2JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiBzdHJva2U9ImN1cnJlbnRDb2xvciIgc3Ryb2tlLXdpZHRoPSIyIiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiIGFyaWEtaGlkZGVuPSJ0cnVlIiBjbGFzcz0ibHVjaWRlIGx1Y2lkZS1hcnJvdy11cC1yaWdodCI+PHBhdGggZD0iTTcgN2gxMHYxMCIgLz48cGF0aCBkPSJNNyAxNyAxNyA3IiAvPjwvc3ZnPg=="
  class="lucide lucide-arrow-up-right" /></a><span id="source-note-2">Look
  for an existing report about the same component and version.</span>
- <a href="https://github.com/openai/codex/blob/main/docs/contributing.md"
  aria-describedby="source-note-3">Codex contribution guidelines<img
  src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxMyIgaGVpZ2h0PSIxMyIgdmlld2JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiBzdHJva2U9ImN1cnJlbnRDb2xvciIgc3Ryb2tlLXdpZHRoPSIyIiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiIGFyaWEtaGlkZGVuPSJ0cnVlIiBjbGFzcz0ibHVjaWRlIGx1Y2lkZS1hcnJvdy11cC1yaWdodCI+PHBhdGggZD0iTTcgN2gxMHYxMCIgLz48cGF0aCBkPSJNNyAxNyAxNyA3IiAvPjwvc3ZnPg=="
  class="lucide lucide-arrow-up-right" /></a><span id="source-note-3">Check
  the repository’s current contribution process before preparing a
  change.</span>

</div>

</div>

</div>
