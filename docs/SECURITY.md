# Security and privacy

## Deployment controls

Production requires a long environment-supplied secret, PostgreSQL, HTTPS proxy configuration, secure session and CSRF cookies and `DEBUG=false`. Render's hostname is added to the allowed hosts and HTTPS CSRF origins. HSTS applies to the app host; subdomain/preload options should be set only for a domain whose full HTTPS scope the owner controls.

The database connection requests TLS. Use Neon direct and pooled connection strings from the dashboard, keep them in protected environment variables, and do not publish `.env`. The SQL backup, database files, private media and local configuration are ignored. `.env.example` contains placeholders only.

## Academic documents

Uploads validate file signature, extension, size, encryption and page count and calculate SHA-256. A unique generated storage key prevents filename collisions. New Cloudinary uploads use authenticated raw assets; signed delivery is fetched server-side with bounded streaming and no redirects. Local private files are outside the served media folder. Staff model permissions control restricted downloads and bulk uploads. The public user-facing API exposes only Django URLs.

Legacy Cloudinary keys are preserved to avoid breaking the existing catalogue. Previously public direct asset URLs remain externally reachable unless their Cloudinary delivery policy is changed. Review and migrate any restricted legacy assets and use a synthetic dataset for the public showcase. Cloudinary asset ownership/access was not verified against the live account in the initial local tests.

## AI and abuse controls

External AI is disabled by default locally. Each public paper must be separately approved and each browser request must opt in. Generation receives only authorized excerpts. Prompt instructions in documents are treated as data. Model outputs are rendered as escaped text and citations are validated against retrieved candidates. Database-backed daily global and session budgets limit expensive requests; providers enforce their own free quotas. Public content search is bounded and paginated.

## Identified historical exposure

An earlier `db.sqlite3` was committed in the history before this feature branch. Review whether those historical snapshots contain user records or credential material, and rotate affected credentials if necessary. No historical content was printed, and history has not been rewritten. The original PostgreSQL dump remains local and unchanged.

Review dependency advisories regularly with `pip-audit`, and assess remaining risks before a real university production rollout. The initial audit covered pinned Python packages; the deployment, real provider access and scanned OCR handling require further verification.
