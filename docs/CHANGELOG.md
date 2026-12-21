# Changelog

## 2026-12-21 — Initial AmiSangrah Intelligence implementation

- Phase 0: Audited the clean baseline and preserved the original dirty main checkout, restored the plain PostgreSQL dump into separate staging, checked counts and documented known issues.
- Phases 1–2: Repaired normalized catalogue filters, paginated results, search ordering, CSRF, PDF validation/hash and storage authorization; added academic uniqueness and legacy-compatible migrations.
- Phase 3: Added the free Render/Neon/Cloudinary/Workers AI configuration, Docker and Compose, environment template, health endpoints and CI pipeline. Public deployment requires provider account access.
- Phases 4–5: Added retryable PDF text ingestion, page-level chunks, full-text and optional vector retrieval, configurable generation providers, persistent AI budgets, citation validation, evidence fallback, synthetic showcase data and analytics.
- Phase 6: Upgraded pinned dependencies, executed twenty tests on PostgreSQL and SQLite, measured the initial filter workload and synthetic keyword retrieval, verified Tailwind/WhiteNoise assets and documented results.

Pending work includes live service provisioning, actual Cloudinary asset verification and production inference, pgvector integration verification in the configured CI environment, scanned-document OCR, larger real-corpus evaluation, semantic repeated-question clustering, AI metadata review suggestions, comprehensive browser QA and public demo screenshots. Existing data and Git history have been preserved.
