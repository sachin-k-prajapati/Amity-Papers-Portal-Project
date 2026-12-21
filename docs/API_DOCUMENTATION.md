# API documentation

Browser-oriented JSON endpoints use Django's normal session and CSRF middleware. All public data is visibility-scoped. POST requests require a valid CSRF token and `Content-Type: application/json` when sending JSON.

| Method | Endpoint | Parameters and return |
|---|---|---|
| GET | `/api/programs/` | `institute` slug; array of `id`, `name` |
| GET | `/api/semesters/` | `program` ID; array of `id`, `number` |
| GET | `/api/subjects/` | `semester` ID; `{subjects: [...], years: [...]}` |
| GET | `/api/search/` | `q` subject name/code; up to 10 paper objects |
| GET | `/api/filter-papers/` | `institute`, `program`, `semester`, repeated `year` and `subject`, `q`, `sort`, `page`; paginated papers |
| POST | `/api/generate-report/` | `institute` plus optional `program`, `semester`, arrays `years`, `subjects`; up to 500 papers |
| GET | `/api/intelligence/search/` | `q` plus academic filters; local evidence retrieval |
| POST | `/api/intelligence/ask/` | `q`, `filters` object, `external` boolean for cited generation; optional `semantic` boolean for concept retrieval only |
| GET | `/api/analytics/` | Academic filters; aggregate paper coverage, processing, semantic passage coverage and question statistics |
| GET | `/papers/preview/<id>/` | Authorized PDF stream |
| GET | `/papers/download/<id>/` | Authorized PDF attachment |
| GET | `/papers/<id>/` | Document metadata, index status, preview and download |
| GET | `/health/` | Liveness; 200 |
| GET | `/health/ready/` | Database connectivity; 200 or 503 |

Example query `GET /api/filter-papers/?semester=5&year=2023&year=2024&page=1` returns a JSON object with `papers`, `page`, `pages` and `total`. Each paper includes metadata, `detail_url`, `preview_url`, `download_url`, and `url` (compatibility link to the preview route). No direct Cloudinary delivery URL is serialized.

Example assistant request:

```json
{"q":"Explain deadlocks", "filters":{"years":[2024]}, "external":true}
```

Assistant response contains `mode` (`generated`, `evidence`, or `insufficient_evidence`), `retrieval` (`keyword`, `semantic` or `hybrid`), `requested_mode` and `notice`, `answer`, `citations` (source IDs), and `sources`. Each source contains paper ID, source title, subject code, examination year, page number, excerpt and navigable URL. Generated output is plain text rendered with template escaping.

Invalid filters/JSON return HTTP 400; missing CSRF token or permission returns 403; unavailable/restricted PDFs return 404. Model service failure returns usable evidence with 200. Unexpected errors are handled by Django with production debug disabled.
