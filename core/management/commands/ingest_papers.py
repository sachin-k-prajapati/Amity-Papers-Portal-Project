from django.core.management.base import BaseCommand
from django.db.models import Q

from core.ingestion import embed_paper, ingest_paper
from core.models import ExamPaper


class Command(BaseCommand):
    help = 'Extract and index academic PDFs locally; optionally embed authorized public documents.'

    def add_arguments(self, parser):
        parser.add_argument('--paper-id', type=int, action='append')
        parser.add_argument('--limit', type=int, default=20)
        parser.add_argument('--force', action='store_true')
        parser.add_argument('--embed', action='store_true')

    def handle(self, *args, **options):
        papers = ExamPaper.objects.order_by('pk')
        if options['paper_id']:
            papers = papers.filter(pk__in=options['paper_id'])
        elif not options['force'] and not options['embed']:
            papers = papers.filter(Q(document_index__isnull=True) | Q(document_index__status__in=['pending', 'failed', 'processing']))
        elif options['embed'] and not options['force']:
            papers = papers.filter(is_public=True, allow_ai_processing=True)
        for paper_id in papers.values_list('pk', flat=True)[:max(1, min(options['limit'], 500))]:
            status = ingest_paper(paper_id, options['force'])
            embedded = embed_paper(paper_id) if options['embed'] else 0
            self.stdout.write(f'Paper {paper_id}: {status}; embedded chunks: {embedded}')
