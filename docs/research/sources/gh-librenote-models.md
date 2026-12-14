# gh-librenote-models

- title: LibreNote chat route (OpenRouter import)
- publisher: LibreNote AI
- url: https://raw.githubusercontent.com/devyanshyadav/librenote-ai/main/src/app/api/chat/route.ts
- raw_sha256: 6c34fbc176d362154715fc79f4ad52582e8be188aaccda6750aa25485825069e

## Passage 1
- locator: "body"

> import { convertToModelMessages, createUIMessageStream, createUIMessageStreamResponse, smoothStream, stepCountIs, ToolLoopAgent, toUIMessageStream, } from "ai"; import { getChatModel } from "@/lib/ai/openrouter"; import { getErrorMessage, isAppError } from "@/lib/app-error"; import { saveAssistantMessage, saveUserMessage, } from "@/lib/chat/message-store.service"; import { getLastUserMessageText, sanitizeChatMessagesForModel, } from "@/lib/chat/message-utils"; import { buildNotebookChatInstructions, getNotebookSourceCatalog, } from "@/lib/chat/notebook-source-catalog.service"; import { RagSearchLog } from "@/lib/chunks/rag-search-log"; import { createSearchContextTool } from "@/lib/chunks/search-context.tool"; import { NOTEBOOK_CHAT_MAX_AGENT_STEPS, NOTEBOOK_CHAT_MAX_OUTPUT_TOKENS, } from "@/lib/constants/chat.constants"; import { assertNotebookOwner } from "@/lib/notebooks/notebook.service"; import { getSelectedNotebookSourceIds } from "@/lib/sources/source.service"; import { generateUUID } from "@/lib/utils"; import { type NotebookChatRequest, type NotebookChatUIMessage, notebookChatRequestIdSchema, } from "@/types"; import { getAuthenticatedUserOrThrow } from "@/utils/auth-helpers";

## Passage 2
- locator: "body"

> const stream = createUIMessageStream<NotebookChatUIMessage>({ originalMessages: messages, onError: getErrorMessage, execute: async ({ writer }) => { const catalog = await getNotebookSourceCatalog(notebookId, sourceIds); const agent = new ToolLoopAgent({ model: getChatModel(), instructions: buildNotebookChatInstructions(catalog), maxOutputTokens: NOTEBOOK_CHAT_MAX_OUTPUT_TOKENS, stopWhen: stepCountIs(NOTEBOOK_CHAT_MAX_AGENT_STEPS), tools: { searchContext: createSearchContextTool({ sourceIds, writer }), }, });

## Claim

LibreNote chat routes through an OpenRouter-backed getChatModel and retrieves context via a search-context tool over notebook sources.

## Stop

Covers only what the passages above state; anything beyond the quoted text is not established by this source.
