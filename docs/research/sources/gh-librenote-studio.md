# gh-librenote-studio

- title: LibreNote studio artifact registry
- publisher: LibreNote AI
- url: https://raw.githubusercontent.com/devyanshyadav/librenote-ai/main/src/lib/studio/artifact-registry.ts
- raw_sha256: 66eacaf1dce29e021d9a48575454fa2364e4f6ab8203ada1255418083db0d364

## Passage 1
- locator: "body"

> import { isStepCount, type StopCondition, type ToolSet } from "ai"; import type z from "zod"; import { buildAudioOverviewInstructionBlock } from "@/lib/studio/audio-overview-options"; import { buildDataTableInstructionBlock } from "@/lib/studio/data-table-options"; import { buildFlashcardInstructionBlock } from "@/lib/studio/flashcard-options"; import { buildMindMapInstructionBlock } from "@/lib/studio/mind-map-options"; import { buildBriefContext, buildSourceIdList, } from "@/lib/studio/notebook-brief-context"; import { buildQuizInstructionBlock } from "@/lib/studio/quiz-options"; import { buildReportInstructionBlock } from "@/lib/studio/report-options"; import { DEFAULT_VISUAL_FLOW_DIAGRAM_TYPE } from "@/lib/studio/visual-flow.constants"; // import { stepCountIs } from "ai"; import { getDiagramExampleTool } from "@/lib/studio/visual-flow-options"; // import { // createStudioTools, // pickStudioTools, // } from "@/lib/studio/studio-tool-registry"; import { audioOverviewScriptSchema, dataTableContentSchema, flashcardsContentSchema, mindMapContentSchema, type NotebookBrief, quizContentSchema, reportContentSchema, type StudioArtifactContext, type StudioGeneratedArtifactType, visualFlowContentSchema, } from "@/types";

## Passage 2
- locator: "body"

> Create a mind map from all selected sources. Root id must be "root". Every non-root node needs exactly one edge from its parent. Set data.sourceId on nodes grounded in a single source. Keep the structure clean and scannable: insightful labels, balanced branching, no redundant or overlapping branches.`, }, audio_overview: { title: "Audio Overview", schema: audioOverviewScriptSchema, schemaDescription: 'Audio script: title, optional description, optional hosts (podcast), lines[{ speaker: "narrator"|"host"|"cohost", text }]. No format or playback fields.', system: (ctx) => { const isPodcast = ctx?.options?.audioOverviewFormat === "podcast"; const base = isPodcast ? AUDIO_PODCAST_SYSTEM : AUDIO_NARRATOR_SYSTEM; const instructions = buildAudioOverviewInstructionBlock(ctx?.options);

## Passage 3
- locator: "body"

> Create flashcards from the full notebook brief above. Scale the deck to ${brief.sources.length} source(s) and the depth of their section notes. Give each source proportional coverage — no source should be skipped or underrepresented.`, }, quiz: { title: "Quiz", schema: quizContentSchema, schemaDescription: "Quiz: title plus questions array. Each question has question, exactly 4 options, correctIndex (0–3), explanation, optional sourceId/citationQuote.", system: (ctx) => { const base = `You create multiple-choice quiz questions from research notebook content. ${ARTIFACT_TITLE_RULE} ${SCHEMA_OUTPUT_RULE} Each question must have exactly 4 options and one correctly correct answer. Include a short explanation for the correct answer. Set sourceId when a question is primarily grounded in one source from the brief. Add citationQuote: a short verbatim excerpt (under 300 chars) from that source supporting the correct answer.

## Claim

LibreNote artifact registry enumerates studio artifact types including unimplemented slide_deck/video/infographic entries.

## Stop

Covers only what the passages above state; anything beyond the quoted text is not established by this source.
