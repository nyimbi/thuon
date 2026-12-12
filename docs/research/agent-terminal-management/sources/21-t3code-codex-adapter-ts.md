# Extract - 21-t3code-codex-adapter-ts.ts

- source id: `raw-githubusercontent-com-pingdotgg-t3code-main-apps-server-src-orchestration-v2-adapters-codexadapterv2-ts`
- raw sha256: `9724aeb2dbb4ddadcb52f1b811a58a5ca0596192040c75403de46f65cccec35f`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "https://raw.githubusercontent.com/pingdotgg/t3code/main/apps/server/src/orchestration-v2/Adapters/CodexAdapterV2.ts"

> import * as CodexClient from "effect-codex-app-server/client";
import * as CodexErrors from "effect-codex-app-server/errors";
import * as CodexSchema from "effect-codex-app-server/schema";
import * as Cause from "effect/Cause";
import * as Context from "effect/Context";
import * as Digest from "effect/crypto/Digest";
import * as DateTime from "effect/DateTime";
import * as Deferred from "effect/Deferred";
import * as Effect from "effect/Effect";
import * as Exit from "effect/Exit";
import * as Fiber from "effect/Fiber";
import * as FileSystem from "effect/FileSystem";
import * as Function from "effect/Function";
import * as Layer from "effect/Layer";

## Passage 2
- locator: "document body"

> withAppServerDeadline("thread/start"),
              Effect.mapError(
                (cause) =>
                  new ProviderAdapter.ProviderAdapterEnsureThreadError({
                    driver: CODEX_PROVIDER,
                    threadId: threadInput.threadId,
                    cause,
                  }),
              ),
            ),
          resumeThread: Effect.fn("CodexAdapterV2.resumeThread")(
            function* (threadInput) {
              yield* rejectIfRetired;
              const nativeThreadId = yield* getNativeThreadId(threadInput.providerThread);

## Claim

Supports the claims in `../findings.yaml` that cite `raw-githubusercontent-com-pingdotgg-t3code-main-apps-server-src-orchestration-v2-adapters-codexadapterv2-ts`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
