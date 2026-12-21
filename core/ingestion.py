"""Retryable page-level PDF ingestion with transactionally replaced chunks."""

from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone
from pypdf import PdfReader

from .ai import AIUnavailable, embed
from .models import DocumentChunk, DocumentIndex, ExamPaper
from .pdf import inspect_pdf

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 120


def chunk_page(text):
    # Normalise whitespace while preserving page provenance and question line breaks.
    lines = [' '.join(line.split()) for line in text.splitlines()]
    text = '\n'.join(line for line in lines if line).replace('\x00', '')
    while text:
        if len(text) <= CHUNK_SIZE:
            yield text
            return
        end = max(text.rfind('\n', 600, CHUNK_SIZE), text.rfind(' ', 600, CHUNK_SIZE))
        if end == -1:
            end = CHUNK_SIZE
        yield text[:end].strip()
        text = text[max(end - CHUNK_OVERLAP, 1):].lstrip()


def _claim(paper_id, force):
    with transaction.atomic():
        paper = ExamPaper.objects.select_for_update().get(pk=paper_id)
        index, _ = DocumentIndex.objects.get_or_create(paper=paper)
        if index.status == DocumentIndex.Status.PROCESSING and index.started_at and index.started_at > timezone.now() - timedelta(minutes=30):
            return None
        final_states = (DocumentIndex.Status.READY, DocumentIndex.Status.SCANNED, DocumentIndex.Status.DUPLICATE)
        if not force and index.status in final_states and index.indexed_file == paper.file.name:
            return None
        index.status = DocumentIndex.Status.PROCESSING
        index.started_at = timezone.now()
        index.attempts += 1
        index.error = ''
        index.save()
        return paper, index.attempts


def ingest_paper(paper_id, force=False):
    claim = _claim(paper_id, force)
    if claim is None:
        return 'skipped'
    paper, attempt = claim
    indexed_file = paper.file.name
    try:
        with paper.file.open('rb') as document:
            digest, size, pages = inspect_pdf(document)
            reader = PdfReader(document)
            chunks = []
            empty_pages = 0
            for number, page in enumerate(reader.pages, 1):
                text = page.extract_text() or ''
                if len(text) > 50000:
                    raise ValidationError('An extracted page exceeds the text limit.')
                if not text.strip():
                    empty_pages += 1
                    continue
                for ordinal, chunk in enumerate(chunk_page(text), 1):
                    chunks.append(DocumentChunk(paper_id=paper_id, page_number=number, ordinal=ordinal, text=chunk))
                if len(chunks) > 5000:
                    raise ValidationError('Document exceeds the maximum chunk count.')
        return _finish(paper_id, attempt, indexed_file, digest, size, pages, chunks, empty_pages)
    except (ValidationError, OSError, ValueError, IntegrityError):
        DocumentIndex.objects.filter(paper_id=paper_id, attempts=attempt, status=DocumentIndex.Status.PROCESSING).update(
            status=DocumentIndex.Status.FAILED, error='PDF unavailable, invalid or could not be indexed.',
            updated_at=timezone.now(),
        )
        return DocumentIndex.Status.FAILED
    except Exception:
        DocumentIndex.objects.filter(paper_id=paper_id, attempts=attempt, status=DocumentIndex.Status.PROCESSING).update(
            status=DocumentIndex.Status.FAILED, error='PDF text extraction failed. Retry after review.', updated_at=timezone.now(),
        )
        return DocumentIndex.Status.FAILED


def _finish(paper_id, attempt, indexed_file, digest, size, pages, chunks, empty_pages):
    with transaction.atomic():
        paper = ExamPaper.objects.select_for_update().get(pk=paper_id)
        index = DocumentIndex.objects.select_for_update().get(paper=paper)
        if paper.file.name != indexed_file or index.attempts != attempt or index.status != DocumentIndex.Status.PROCESSING:
            return 'superseded'
        duplicate = ExamPaper.objects.filter(content_sha256=digest).exclude(pk=paper_id).first()
        if duplicate is None:
            try:
                with transaction.atomic():
                    ExamPaper.objects.filter(pk=paper_id).update(content_sha256=digest, file_size=size, page_count=pages)
            except IntegrityError:
                duplicate = ExamPaper.objects.filter(content_sha256=digest).exclude(pk=paper_id).get()
        if duplicate:
            ExamPaper.objects.filter(pk=paper_id).update(file_size=size, page_count=pages)
        # Preserve the legacy paper itself. Its same-content chunks retain its own metadata and citations.
        DocumentChunk.objects.filter(paper=paper).delete()
        if chunks:
            DocumentChunk.objects.bulk_create(chunks, batch_size=200)
        index.status = DocumentIndex.Status.DUPLICATE if duplicate else (
            DocumentIndex.Status.READY if chunks else DocumentIndex.Status.SCANNED)
        index.duplicate_of = duplicate
        index.indexed_file = indexed_file
        index.indexed_sha256 = digest
        index.error = f'{empty_pages} page(s) need OCR.' if empty_pages else ''
        index.save()
        return index.status


def eligible_embedding_chunks():
    return DocumentChunk.objects.filter(
        paper__is_public=True, paper__allow_ai_processing=True,
        paper__document_index__status__in=['ready', 'duplicate'],
        paper__document_index__indexed_file=F('paper__file'),
    )


def pending_embedding_chunks(queryset):
    model = settings.CLOUDFLARE_EMBEDDING_MODEL
    return queryset.filter(Q(embedding__isnull=True) | ~Q(embedding_model=model))


def embedding_progress():
    eligible = eligible_embedding_chunks()
    total = eligible.count()
    pending = pending_embedding_chunks(eligible).count()
    return {'total': total, 'embedded': total - pending, 'pending': pending}


def embed_catalogue_batch():
    """Embed at most eight eligible passages in one quota-counted provider request."""
    pending = pending_embedding_chunks(eligible_embedding_chunks())
    candidate_ids = list(pending.order_by('pk').values_list('pk', flat=True)[:8])
    if not candidate_ids:
        return 0
    with transaction.atomic():
        paper_ids = pending.filter(pk__in=candidate_ids).values_list('paper_id', flat=True)
        # Lock papers first, the same order used during ingestion and file changes.
        list(ExamPaper.objects.select_for_update().filter(pk__in=paper_ids).order_by('pk'))
        batch = list(pending.filter(pk__in=candidate_ids).order_by('pk'))
        if not batch:
            return 0
        try:
            vectors = embed([chunk.text for chunk in batch])
        except AIUnavailable:
            return 0
        for chunk, vector in zip(batch, vectors):
            chunk.embedding = vector
            chunk.embedding_model = settings.CLOUDFLARE_EMBEDDING_MODEL
        DocumentChunk.objects.bulk_update(batch, ['embedding', 'embedding_model'])
        return len(batch)


def embed_paper(paper_id):
    """Embed only public, explicitly authorized papers. Re-run to resume partial work."""
    paper = ExamPaper.objects.filter(pk=paper_id, is_public=True, allow_ai_processing=True,
                                     document_index__status__in=['ready', 'duplicate']).first()
    if paper is None:
        return 0
    model = settings.CLOUDFLARE_EMBEDDING_MODEL
    count = 0
    queryset = pending_embedding_chunks(eligible_embedding_chunks().filter(paper=paper)).order_by('pk')
    while batch := list(queryset[:8]):
        # Check the approval and current file before each external request.
        if not ExamPaper.objects.filter(pk=paper_id, file=paper.file.name, is_public=True, allow_ai_processing=True).exists():
            return count
        try:
            vectors = embed([chunk.text for chunk in batch])
        except AIUnavailable:
            return count
        for chunk, vector in zip(batch, vectors):
            chunk.embedding = vector
            chunk.embedding_model = model
        with transaction.atomic():
            if not ExamPaper.objects.select_for_update().filter(pk=paper_id, file=paper.file.name, is_public=True, allow_ai_processing=True).exists():
                return count
            DocumentChunk.objects.bulk_update(batch, ['embedding', 'embedding_model'])
        count += len(batch)
    return count
