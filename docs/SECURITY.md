# Security and privacy

## Deployment controls

Production requires a long environment-supplied secret, PostgreSQL, HTTPS proxy configuration, secure session and CSRF cookies and `DEBUG=false`. Render's hostname is added to the allowed hosts and HTTPS CSRF origins. HSTS applies to the app host; subdomain/preload options should be set only for a domain whose full HTTPS scope the owner controls.

The database connection requests TLS. Use Neon direct and pooled connection strings from the dashboard, keep them in protected environment variables, and do not publish `.env`. The SQL backup, database files, private media and local configuration are ignored. `.env.example` contains placeholders only.

## Academic documents

Uploads validate file signature, extension, size, encryption and page count and calculate SHA-256. A unique generated storage key prevents filename collisions. New Cloudinary uploads use authenticated raw assets; signed delivery is fetched server-side with bounded streaming and no redirects. Local private files are outside the served media folder. Staff model permissions control restricted downloads and bulk uploads. The public user-facing API exposes only Django URLs.

Legacy Cloudinary keys preserve catalogue compatibility. Review each asset’s access policy when document visibility changes. The public catalogue uses authorized academic resources; local development can use the synthetic dataset.

## AI and abuse controls

External AI is disabled by default locally. Each public paper must be separately approved and each browser request must opt in. Generation receives only authorized excerpts. Prompt instructions in documents are treated as data. Model outputs are rendered as escaped text and citations are validated against retrieved candidates. Database-backed daily global and session budgets limit expensive requests; providers enforce their own free quotas. Public content search is bounded and paginated.

## Maintenance

Keep database backups and credentials in private storage. Review dependency advisories regularly with `pip-audit`, rotate credentials when appropriate and assess access controls before expanding deployment.
