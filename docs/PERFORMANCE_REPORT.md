# Performance report

## Catalogue benchmark

Measured December 21, 2026 in a Windows 10.0.26300 environment, Intel Core i5-12500H (16 logical processors), Python 3.12.6, PostgreSQL 17.4 and Django 5.2.20. Physical memory was not available from the sandbox hardware query. The restored staging data contained 199 papers and 107 offerings.

Method: 20 sequential requests to the unfiltered `/api/filter-papers/` endpoint through Django's in-process test client per implementation, after one warm-up request. Recorded median wall time, database query count and response size. No network, production service or concurrent load was involved.

| Measurement | Baseline | Improved |
|---|---:|---:|
| Median response time | 73.61 ms | 9.36 ms |
| Median SQL query count | 5 | 2 |
| Papers returned | 199 | 12 |
| Response bytes | 81,436 | 3,994 |

The improved endpoint paginates the result and removes unused pre-filter statistics. The different response payload sizes account for part of the measured latency improvement. This benchmark measures a catalogue first page workload, not equivalent full-corpus delivery or production internet latency.

## Retrieval evaluation

The reproducible showcase contains five synthetic documents, ten text pages, six positive queries with labelled expected paper/page pairs and one irrelevant negative query. `seed_showcase` was executed twice without duplicating records. The keyword evaluation was run against PostgreSQL full-text search.

| Metric | Measured result |
|---|---:|
| Mean recall at up to 6 results | 1.000 |
| Mean precision among returned pages (up to 6) | 1.000 |
| Mean reciprocal rank | 1.000 |
| Correct no-evidence cases | 1 of 1 |
| Mean retrieval latency, final local run | 68.57 ms |

This deliberately small corpus tests repeatability and page-level provenance. It cannot establish performance or relevance quality on real academic papers. External model answer quality, larger-corpus relevance, OCR, end-to-end latency and actual pgvector performance remain unmeasured.
