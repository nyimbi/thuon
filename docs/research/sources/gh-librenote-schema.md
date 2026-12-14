# gh-librenote-schema

- title: LibreNote DB schema
- publisher: LibreNote AI
- url: https://raw.githubusercontent.com/devyanshyadav/librenote-ai/main/src/db/schema.ts
- raw_sha256: 30401c3688edd74efe92eefb129df2e1811bc9cf1035d4bfbd7fa2e5efa3cc42

## Passage 1
- locator: "body"

> export const artifactTypeEnum = pgEnum("artifact_type", [ "audio_overview", "slide_deck", "video_overview", "mind_map", "report", "flashcards", "quiz", "infographic", "data_table", "visual_flow", "note", ]);

## Passage 2
- locator: "body"

> // The vector embedding. 1024 is standard for Mistral's mistral-embed-2312. embedding: vector("embedding", { dimensions: 1024 }).notNull(), }, (table) => [ index("document_chunks_source_id_chunk_index_idx").on( table.sourceId, table.chunkIndex, ), // HNSW (Hierarchical Navigable Small World) index for fast vector similarity search in Supabase index("embedding_index").using( "hnsw", table.embedding.op("vector_cosine_ops"), // Cosine distance standard for OpenAI embeddings ), pgPolicy("Users can view document chunks if they have source access", { for: "select", to: "authenticated", using: sql`source_id IN ( select id from sources where notebook_id IN ( select id from notebooks where owner_id = (select auth.uid()) OR id IN (select notebook_id from notebook_collaborators where user_id = (select auth.uid())) ) )`, }), pgPolicy("Manage document chunks (write access)", { for: "all", to: "authenticated", using: sql`source_id IN ( select id from sources where notebook_id IN ( select id from notebooks where owner_id = (select auth.uid()) OR id IN (select notebook_id from notebook_collaborators where user_id = (select auth.uid()) and role = 'editor') ) )`, }), ], );

## Claim

LibreNote DB schema enumerates slide_deck and video_overview artifact types, and stores 1024-dim Mistral embeddings on document chunks.

## Stop

Covers only what the passages above state; anything beyond the quoted text is not established by this source.
