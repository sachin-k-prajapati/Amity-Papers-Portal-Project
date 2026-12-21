# Database backup and recovery

## Original backup

The user's `bos_backup.sql` is a 134,868-byte plain PostgreSQL SQL dump. It was restored into a separate PostgreSQL 17.4 cluster and validated before schema changes. Its database owners and default privileges refer to its original hosting provider. The file is sensitive, ignored by Git and must be kept unchanged in private storage.

## Restore into a **new staging database**

1. Back up any existing destination first. Create a new empty database with a unique staging name. Obtain authorizations for cloud content before any external upload or real-data deployment.
2. For a custom-format dump, use `pg_restore --list` to inspect it and then `pg_restore --exit-on-error --no-owner --no-acl --dbname <new-staging-db> <dump>`. For the known plain SQL dump, make a working copy with ownership and grants removed. The helper below refuses overwriting the original and skips only provider-specific statements outside COPY blocks.
3. Restore into the new empty database using `psql --set ON_ERROR_STOP=1 --dbname <new-staging-db> --file <working-copy.sql>`. Do not use an existing production URL.
4. Query aggregate counts, verify relationships, confirm actual asset existence via the authorized Cloudinary account and review any duplicate records before migrations.
5. Apply `python manage.py migrate --noinput` with the staging URL. Repeat counts and sample workflows. Verify the existing file references and authorization flags.

```bash
python scripts/prepare_restore.py /secure/path/original.sql /secure/path/working-copy.sql
```

The helper is for the known plain PG dump. Review the resulting script privately before execution; avoid printing its data in a console or sharing it. The staging restore succeeded after removing ownership, grant and `ALTER DEFAULT PRIVILEGES` statements. Restored counts were 1 institute, 2 programmes, 16 semesters, 110 subjects, 107 offerings and 199 papers. After migrations 0003/0004, the paper and offering counts remained identical.

## Recurring backup

Use a direct PostgreSQL connection with TLS, and write a new timestamped custom dump to an access-controlled location outside the repository. A representative `pg_dump -Fc --no-owner --no-acl --file <private-backup.dump> --dbname <direct-url>` command produces an independently restorable backup. Store credentials securely and avoid logging the connection URL. Test recovery periodically into a fresh isolated database. Back up authorized PDFs separately from PostgreSQL, since the database contains storage references and extracted text.
