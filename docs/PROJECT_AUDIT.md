# AmiSangrah Intelligence — Initial project audit

Audit date: 2026-12-21. Baseline: `f5311a1` on `main`, remote `sachin-k-prajapati/Amity-Papers-Portal-Project`.

## Repository and data protection

- The original checkout has a staged `.gitignore` change and an unstaged `config/settings.py` change. The feature branch was created in a separate Git worktree at the baseline commit, preserving those changes.
- The backup `bos_backup.sql` is a 134,868-byte plain SQL dump from PostgreSQL 16.9 (pg_dump 17.4). The original is ignored and untracked, as are `.env` and `db.sqlite3`.
- Restored a separate copy into an isolated PostgreSQL 17.4 cluster on loopback. Provider-specific ownership, grants, and default privileges were stripped from the temporary copy. No original or production database was modified.
- Restored database size: 9,456,787 bytes (including database catalog overhead). Restored counts: 1 institute, 2 programs, 16 semesters, 110 subjects, 107 offerings, 199 papers. No duplicate program/name or subject/semester combinations and no orphaned paper-to-offering references were detected. The local server lacks the vector extension; Neon supports it.
- Existing Cloudinary asset identifiers are preserved. Actual cloud asset availability, access rights and publication permission require verification with the authorized account.
- Git history contains earlier revisions of `db.sqlite3` (commits `e185734`, `d460c47`, `2429a21`, `92c0733`). No historical database contents were printed or exported. Review historical exposure and rotate any credentials or accounts affected. History was preserved.

## Baseline and findings

`manage.py check` succeeded with isolated placeholder settings; `manage.py test` discovered zero tests. No production credentials were required for this check.

| Area | Finding | Priority |
|---|---|---|
| Catalogue | Paper list traverses the wrong relationship (`subject__semester`); invalid integers can cause server errors. Offerings can be duplicated. | High |
| Search | Exact code regex discards useful partial results. Filtering logic is duplicated, and the AJAX filter returns the entire catalogue without pagination. Subject-code grouping collapses distinct subjects. | High |
| Documents | Uploads are unvalidated and renamed from untrusted metadata. Bulk upload lacks object-model permission checks, guesses missing years and returns internal errors. Cloud downloads are unbounded and use direct URLs. | High |
| Security | Report generation bypasses CSRF. Several JavaScript renderers interpolate database strings into HTML. Settings use obsolete Django storage variables. Public database results and files have no visibility boundary. | High |
| Data | Denormalized fields exist and may become stale on metadata edits. Existing file references and academic relationships need preservation. | High |
| Operations | No committed deployment manifest, migration verification, health endpoint or CI tests. Free Render PostgreSQL expires. | High |
| AI | No extraction pipeline, chunk storage, retrieval, provider abstraction, evaluation or citation validation. | High |
| UI | Existing template structure can support the expanded platform; paper filtering and accessible loading/empty states require repair. | Medium |
| Dependencies | Django 5.2.4 and dependencies are pinned to 2025 versions; dependency audit and compatible updates are required. | High |

## Roadmap and acceptance

1. **Foundation:** preserve source data, fix configuration, validate migrations and catalogue workflows against isolated fixtures and restored staging data. Enforce permission and input validation. Acceptance: core page and API regression tests pass.
2. **Documents:** validate PDF size/content, compute SHA-256, preserve existing asset keys, distinguish public and restricted records and provide bounded downloads. Acceptance: invalid, duplicate and unauthorized operations tested.
3. **Deployment:** deploy Django on Render, Neon PostgreSQL in AWS Singapore, Cloudinary storage, CI and health endpoint. Acceptance: deploy config, checks, migration and backup instructions; public deployment requires account access and approved showcase data.
4. **Intelligence:** build reliable page-level extraction, retryable indexing, keyword and pgvector retrieval, citation-bearing assistant and API quotas. External processing is opt-in for specifically authorized documents. Acceptance: representative synthetic retrieval tests, deterministic fallback and mocked AI tests.
5. **Analytics and administration:** paper coverage, extraction status, repeated-question/topic evidence, reviewed metadata suggestions and retry workflow. Acceptance: aggregate counts correspond to source records.
6. **Verification and publication:** compile assets, execute unit/integration checks, review dependencies, document trade-offs and measured results, publish feature branch and deploy approved content when credentials and data authorization are available.
