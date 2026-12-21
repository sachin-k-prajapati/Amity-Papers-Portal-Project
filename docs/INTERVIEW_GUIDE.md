# Interview guide

## Project explanation

AmiSangrah Intelligence helps university students locate relevant past exam papers and questions. The original Django portal already had an academic filtering hierarchy; the feature branch introduces a persistent document intelligence layer, safer document management and a low-cost deployment configuration. The Django monolith combines the admin, templates, data model and application services while PostgreSQL handles relational integrity and searchable evidence. Cloudinary holds PDF assets, and optional external AI handles generation and embeddings.

## Demonstration sequence

1. Start the local app with the synthetic showcase dataset, open the paper catalogue and select a programme, semester, subject and year.
2. Search by a subject code, preview a PDF, then search “SQL normalization” in Intelligent Search and open the cited page.
3. Show coverage and repeated questions in the analytics dashboard. Explain that these are observed occurrences rather than predictions.
4. In admin, upload a valid synthetic PDF, demonstrate rejection of duplicate content and inspect indexing status. Run the ingestion management command to index the pending paper.
5. Show the AI opt-in workflow and explain the evidence fallback when provider access is disabled or unavailable.
6. Explain deployment limits, authorization checks, recovery verification and the actual test/benchmark reports.

## Technical questions and answers

**Why Django and PostgreSQL?** Django already supports the project's templates, authentication, permissions and ORM. PostgreSQL lets relations and constraints coexist with text retrieval and optional pgvector, minimizing new infrastructure.

**How are duplicate documents detected?** PDF signature, size and page count are checked, and SHA-256 is calculated over the original bytes. A unique nullable hash prevents conflicting new uploads. Historical duplicate objects retain their paper relationships and point to the canonical duplicate in indexing metadata.

**How does ingestion handle retries?** It briefly claims a paper in a transaction, extracts outside the lock, then replaces chunks atomically after verifying the file and claim are current. Ready files are skipped; failed or stale jobs can be claimed again.

**How do citations work?** Chunk rows preserve one-based original page numbers. The server creates numbered source references from those rows and builds PDF URLs with a page fragment. Model citation IDs must match the supplied evidence before the answer is displayed.

**What is hybrid retrieval?** The system ranks text matches and optionally ranks same-model embeddings by cosine similarity, merges ranked lists via reciprocal rank fusion, and deduplicates pages. PostgreSQL supports text indexes and pgvector; local development can fall back to exact bounded cosine similarity.

**What prevents private data entering AI prompts?** All retrieval applies the public catalogue policy, and external generation additionally re-filters candidate chunks by document authorization immediately before dispatch. The request must opt in. Credentials remain server-side and a persistent budget restricts provider calls.

**How is the system reliable on free hosting?** It uses a persistent external PostgreSQL database, external document storage, startup migrations and process/readiness endpoints. Bulk ingestion remains a management command. The application can return evidence without external inference.

**What have you measured?** The first-page filter benchmark on restored data returned 12 papers instead of all 199, reduced median observed queries from five to two, and measured 9.36 ms versus 73.61 ms locally. The tiny synthetic retrieval set achieved full expected-page recall; real-corpus and live provider evaluation are still future validation steps.

## Recruiter-ready descriptions

**Resume:** Extended a Django/PostgreSQL academic resource platform with permission-aware PDF ingestion, SHA-256 duplicate detection, page-level full-text and optional vector retrieval, citation-validated RAG with provider fallback, analytics and CI-ready deployment. Verified 20 local automated tests and restored/migrated 199 existing paper records in an isolated PostgreSQL database.

**LinkedIn / portfolio:** AmiSangrah Intelligence is an academic resource discovery and document intelligence platform that helps users search source passages in past papers, inspect original pages and explore historical question coverage. It emphasizes reproducible deployment, data integrity, authorization and evidence-grounded AI.

Be clear in interviews that the current external AI integration has mocked test coverage and live provider verification is pending account access. Do not claim live user counts, production throughput or broad retrieval accuracy.
