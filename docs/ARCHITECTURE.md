# Architecture

AmiSangrah Intelligence is a modular Django monolith. This retains the existing academic relationships, templates and Django admin while adding document extraction and retrieval as application services. No dedicated worker, Redis instance or separate vector database is required for the initial workload.

```mermaid
flowchart TD
    B[Browser] --> U[core.urls]
    U --> C[Catalogue pages and JSON APIs]
    U --> J[Intelligence and analytics]
    U --> F[Authorized PDF delivery]
    C --> DB[(PostgreSQL)]
    J --> R[Retrieval and citation services]
    R --> DB
    R --> A[Optional AI provider]
    F --> S[PaperStorage]
    S --> CD[Cloudinary / local private storage]
    M[Management command] --> S
    M --> P[PDF extraction and indexing]
    P --> DB
```

| Responsibility | Implementation |
|---|---|
| Academic catalogue and access | `core/models.py`, `core/catalogue.py` |
| Public application and legacy API | `core/views.py`, `core/serializers.py` |
| Storage and upload inspection | `core/storage.py`, `core/pdf.py` |
| Document ingestion | `core/ingestion.py`, `ingest_papers` command |
| AI providers and budgets | `core/ai.py` |
| Search and RAG | `core/retrieval.py` |
| Intelligence and analytics | `core/intelligence_views.py` |
| Operations | `config/settings.py`, `render.yaml`, `Dockerfile`, `compose.yaml` |

The application renders server-side templates so every basic catalogue operation remains available with minimal browser JavaScript. JSON operations expose structured data and the dynamic selection waterfall. Browser strings are escaped, while new intelligence pages use Django template escaping. Uploaded documents are kept outside the Render filesystem; bulk extraction runs as an explicit retryable management command to fit a small web instance.

The public site uses a publication flag and active institute predicate consistently for catalogue, download and retrieval. Staff with the Django paper viewing permission can access restricted papers. The separate external-AI flag is checked again before provider calls. The application shares evidence excerpts and citation identifiers with authorized providers, and builds source links from actual database records.

## Trade-offs and evolution

- PostgreSQL text search provides useful low-cost baseline retrieval. A GIN expression index is created on PostgreSQL; exact pgvector distance supports a small vector corpus without maintaining a second database. Larger corpora may need a measured HNSW index and embedding backfill strategy.
- A persisted index record records status, attempts and duplicate references. Extraction happens outside the short database claim transaction; results are committed atomically only if the file is still current.
- Django's database-backed request budget bounds paid-equivalent AI calls across app restarts. Session limits and global limits provide coarse abuse resistance; a larger deployment should add edge rate enforcement and authenticated quotas.
- Free Render and Neon can cold-start. The `/health/` liveness check stays independent of the database; `/health/ready/` tests connectivity on demand.
