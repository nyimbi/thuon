# Extract - 20-t3code-claude-adapter-ts.ts

- source id: `raw-githubusercontent-com-pingdotgg-t3code-main-apps-server-src-orchestration-v2-adapters-claudeadapterv2-ts`
- raw sha256: `31f1ddbaccda790bc638d75eded4842fb36ab36e106f272ad8c3e344ce85a857`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "https://raw.githubusercontent.com/pingdotgg/t3code/main/apps/server/src/orchestration-v2/Adapters/ClaudeAdapterV2.ts"

> } from "@anthropic-ai/claude-agent-sdk";
import type {
  AskUserQuestionInput,
  WebSearchOutput,
} from "@anthropic-ai/claude-agent-sdk/sdk-tools";
// oxlint-disable-next-line effecttsgo/node-builtin-import -- the SDK takes a Node ChildProcess for the CLI.
import * as NodeChildProcess from "node:child_process";
import * as NodeUtil from "node:util";
import { parseCliArgs } from "@t3tools/shared/cliArgs";
import { fromLenientJson } from "@t3tools/shared/schemaJson";
import {
  claudeMcpToolName,
  claudeMcpToolNamePart,
  claudeMcpToolPrefix,

## Passage 2
- locator: "document body"

> stdio: ["pipe", "pipe", "pipe", "pipe", "pipe"],
      detached: true,
    },
  );
  let forget: (() => void) | undefined;
  // Always drained, so a chatty CLI never blocks on a full stderr pipe.
  child.stderr?.setEncoding("utf8").on("data", onStderr).once("close", onStderrClose);
  child.once("exit", () => {
    try {
      signalProcessGroup(child.pid ?? 0, "SIGKILL");
    } catch {}
    try {
      forget?.();
    } catch {}

## Claim

Supports the claims in `../findings.yaml` that cite `raw-githubusercontent-com-pingdotgg-t3code-main-apps-server-src-orchestration-v2-adapters-claudeadapterv2-ts`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
