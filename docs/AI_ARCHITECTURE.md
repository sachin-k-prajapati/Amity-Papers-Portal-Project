# AI document intelligence

```mermaid
flowchart LR
    A[Authorized PDF] --> B[Size, format, hash]
    B --> C[Extract text per page]
    C --> D[Bounded overlapping chunks]
    D --> E[(PostgreSQL text and metadata)]
    D -->|Approved public only| F[Optional embeddings]
    F --> E
    Q[Question + filters] --> R[Text and semantic retrieval]
    E --> R
    R --> S[Source pages and excerpts]
    S -->|User opts in; authorized source only| G[Cloudflare / Groq]
    G --> V[Validate citation IDs]
    V --> H[AI answer + citations or evidence fallback]
```

`ingest_papers` claims a document, validates PDF signature and page count, computes SHA-256 and extracts page text with pypdf. Each chunk carries the original page number. Text is capped and split into overlapping approximately 1,200-character pieces. Re-running skips an unchanged ready document. Failed/stale processing is retryable; blank text sets a needs-OCR state. Scanned-page OCR is outside the first implementation.

The retrieval layer combines PostgreSQL full-text rank (or a SQLite keyword fallback) with optional cosine vector similarity. It limits candidates from each method, merges ranks by reciprocal rank fusion, and selects up to six page-level evidence excerpts. Vector retrieval requires a functioning embedding provider and matching stored model. The pgvector extension is enabled where available; a bounded exact cosine fallback is used on development databases without it.

Cloudflare Workers AI defaults are `@cf/google/gemma-4-26b-a4b-it` for generation and `@cf/baai/bge-small-en-v1.5` for embeddings. Groq can supply generation fallback. Credentials remain in environment variables. Before each external call, the service reserves a persistent global budget of 100 requests per day and, for user calls, a session budget of 20 by default. Successful query vectors and validated answers are reused within the session for 30 minutes. Keyword results require no AI calls, while answer mode uses available keyword evidence to avoid unnecessary embeddings. Generation can receive only public, explicitly approved papers after user opt-in. Embedded document instructions are treated as untrusted evidence; the provider does not receive tools or application permissions.

The prompt asks for structured JSON with a concise answer, numbered source references and citation IDs. The parser rejects unknown or missing citation IDs, malformed responses and inconsistent inline markers. This validates citation provenance; determining whether all generated claims are semantically entailed still requires human review or a future evaluation layer. Fallback returns original excerpts and citation links when model calls fail, are disabled or reach their limits.

## Analytics

Coverage counts come from actual public papers and index statuses. Repeated-question analysis normalizes extracted lines containing a question mark and counts distinct papers. Keyword counts use terms within those question lines; they are a frequency heuristic rather than a topic classifier. Staff can review locally extracted subject-code, year and examination-type candidates from the first indexed page in the paper admin; suggestions never modify the verified metadata. Semantic repeated-question clustering and model-generated metadata suggestions remain future work.
