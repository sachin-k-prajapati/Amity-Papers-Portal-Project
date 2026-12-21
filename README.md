# AmiSangrah Intelligence

**Academic Resource Discovery & Document Intelligence Platform**

A Django and PostgreSQL platform for finding academic examination resources, viewing original papers and searching page-level document evidence. The project builds on the original Amity University Exam Repository. Authorship history is recorded in the repository commits.

## Capabilities

- Academic catalogue with institute, programme, semester, subject, year and examination-type relationships.
- Case-insensitive subject-code and subject-name search, multi-select filters, pagination, PDF preview and download.
- Staff administration, validated PDF uploads, SHA-256 duplicate checks and public/private visibility controls.
- Retryable text extraction, page-level chunks, PostgreSQL full-text search and optional pgvector semantic retrieval.
- Configurable Cloudflare Workers AI and Groq generation with citations validated against retrieved sources and a keyword/evidence fallback.
- Historical paper coverage and repeated-question analytics grounded in indexed documents.
- Document detail pages and review-only metadata candidates from the first extracted page.

**[Open the live application](https://amisangrah-intelligence.onrender.com/)** · [Intelligence](https://amisangrah-intelligence.onrender.com/intelligence/) · [Analytics](https://amisangrah-intelligence.onrender.com/analytics/)

The live catalogue uses 199 authorized examination papers, 426 OCR-derived, semantically indexed page-level passages, persistent Neon PostgreSQL and Cloudinary PDF delivery. Search supports keyword matching, concept retrieval and optional AI answers with page citations. The project includes GitHub Actions tests with PostgreSQL/pgvector and a local synthetic dataset.

## Architecture

```mermaid
flowchart LR
    U[Student / administrator] --> W[Django + Gunicorn]
    W --> P[(PostgreSQL / Neon)]
    W --> C[Cloudinary authenticated PDF storage]
    W --> R[Hybrid retrieval]
    R --> P
    R --> A[Cloudflare Workers AI / Groq]
    I[Ingestion management command] --> C
    I --> P
```

The live app uses Render Free, Neon Free in Singapore, Cloudinary Free and Cloudflare Workers AI Free. The application enforces daily and per-session AI request budgets; keyword search and catalogue browsing do not use AI quota. Free-tier quotas and service sleep behavior apply. No provider secrets or production backups are stored in Git.

## Local quick start

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
npm ci
npm run build-css-prod
python manage.py migrate
python manage.py seed_showcase
python manage.py createsuperuser
python manage.py runserver
```

Visit `http://127.0.0.1:8000/`, `/papers/`, `/intelligence/`, `/analytics/` and `/admin-aump/`. The default local configuration uses SQLite and private filesystem storage for synthetic development. To use PostgreSQL with pgvector locally, run `docker compose up --build` and `docker compose exec web python manage.py seed_showcase`.

The showcase generator creates five original synthetic PDFs and never imports the university's existing backup. AI generation is disabled by default. Configure approved provider credentials using `.env.example`, then authorize only the intended documents. The staff semantic indexing page processes up to eight missing passages per request and resumes without repeating completed work.

## Verify

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
python manage.py evaluate_retrieval
```

## Engineering documentation

- [Project audit](docs/PROJECT_AUDIT.md) and [architecture](docs/ARCHITECTURE.md)
- [Database design](docs/DATABASE_DESIGN.md) and [backup/restore](docs/DATABASE_BACKUP_RESTORE.md)
- [AI architecture](docs/AI_ARCHITECTURE.md) and [API documentation](docs/API_DOCUMENTATION.md)
- [Deployment](docs/DEPLOYMENT.md), [security](docs/SECURITY.md) and [tests](docs/TESTING.md)
- [Measured performance](docs/PERFORMANCE_REPORT.md), [interview guide](docs/INTERVIEW_GUIDE.md) and [changelog](docs/CHANGELOG.md)

## License and ownership

The original README referenced the MIT License, but the baseline repository had no license file. Licensing should be confirmed with the project owners before a license is added. Academic PDFs are subject to their owners' permissions; the included synthetic questions are clearly labelled demonstration content.
