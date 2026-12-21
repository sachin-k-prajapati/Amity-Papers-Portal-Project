# Database design

The existing academic tables and their primary keys are preserved. The new migrations add visibility, indexing and usage metadata without replacing the original schema.

```mermaid
erDiagram
    INSTITUTE ||--o{ PROGRAM : has
    PROGRAM ||--o{ SEMESTER : offers
    SEMESTER ||--o{ SUBJECT_OFFERING : contains
    SUBJECT ||--o{ SUBJECT_OFFERING : taught_as
    SUBJECT_OFFERING ||--o{ EXAM_PAPER : has
    EXAM_PAPER ||--o| DOCUMENT_INDEX : tracks
    EXAM_PAPER ||--o{ DOCUMENT_CHUNK : contains
    EXAM_PAPER o|--o{ DOCUMENT_INDEX : duplicate_of
```

`SubjectOffering` is the many-to-many association between subjects and semesters. Programme and institute are reached through the offering; the original paper-list implementation traversed an incorrect subject relationship. New unique constraints prevent duplicate programmes in the same institute and duplicate subject-semester offerings. The original unique constraints on subjects and semester numbers are kept. Positive semester numbers, valid examination years/types and external-AI authorization are enforced at the database layer.

`ExamPaper` has nullable, unique SHA-256 content hashes for validated uploads, page count and file size. Existing references are migrated without modifying stored file keys. New file uploads use random authenticated storage keys. Legacy duplicate resources retain their academic relationships and duplicate indexes point to the canonical paper when detected during ingestion.

`DocumentIndex` records processing state and the indexed file/hash, attempts, failure reason and duplicate pointer. `DocumentChunk` stores the paper ID, one-based page number, ordinal, original text, optional 384-dimensional vector and embedding model. Embeddings use a portable JSON representation; PostgreSQL casts validated vectors to pgvector at retrieval. `AIUsage` atomically counts request scopes per date.

The application filters and renders through normalized relationships. Existing denormalized paper strings are retained for backward compatibility and admin display; a catalogue metadata rename can make those display copies stale. The public catalogue does not depend on them for filtering.

## Verified migration

On PostgreSQL 17.4, migration from the restored 16.9 dump retained 199 paper rows and 107 subject offerings. All legacy papers kept their previous catalogue visibility and none received external AI authorization. The local PostgreSQL installation lacks pgvector; CI is configured with a PostgreSQL 17 pgvector image to exercise the extension path.
