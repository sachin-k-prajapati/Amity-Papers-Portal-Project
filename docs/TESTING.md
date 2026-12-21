# Testing and verification

Run `python manage.py check`, `python manage.py makemigrations --check --dry-run`, `python manage.py test`, `npm run build-css-prod`, `python manage.py collectstatic --noinput` and the CI workflow. The CI configuration uses a PostgreSQL 17 pgvector service, dependency audit and lint checks.

Twenty tests passed locally on SQLite and PostgreSQL using Django 5.2.20. Coverage includes legacy catalogue routes, multi-parameter filtering, pagination, same-code distinct subjects, relational uniqueness, CSRF, role permissions, PDF validation/hash duplicates, protected downloads, repeatable ingestion and page provenance, scanned PDF state, authorized/mock generation, hallucinated citation rejection, AI failures and budgets, mock semantic retrieval, analytics and invalid API input.

The original SQL backup was restored successfully into an isolated PostgreSQL database, migrated and validated by aggregate counts. The local PostgreSQL server does not have pgvector installed, so its semantic test used the exact cosine fallback. The configured CI container has the extension and exercises the actual vector path when executed.

The test PDFs and evaluation corpus are synthetic. Provider calls are mocked and no real academic material is sent to external AI during tests. Live Cloudflare inference and authenticated Cloudinary PDF delivery require account access. Browser automation, deployment health and full production workflow verification remain pending public deployment.

The production Django deploy check reported two HSTS warnings regarding inclusion of subdomains and preload. These are configurable for domains whose full SSL configuration is controlled. The Python dependency audit of pinned requirements reported no known vulnerabilities at the time of the final scan. Tailwind built successfully and WhiteNoise manifest post-processing succeeded after correcting a broken pre-existing CSS asset reference.
