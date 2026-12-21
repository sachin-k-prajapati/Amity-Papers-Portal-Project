from django.db import migrations


def enable_search(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("CREATE INDEX IF NOT EXISTS document_chunk_text_gin ON core_documentchunk USING GIN (to_tsvector('english'::regconfig, COALESCE(text, '')))")
        cursor.execute("SELECT EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'vector')")
        if cursor.fetchone()[0]:
            cursor.execute('CREATE EXTENSION IF NOT EXISTS vector')


def remove_search_index(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute('DROP INDEX IF EXISTS document_chunk_text_gin')


class Migration(migrations.Migration):
    dependencies = [('core', '0003_intelligence_foundation')]
    operations = [migrations.RunPython(enable_search, remove_search_index)]
