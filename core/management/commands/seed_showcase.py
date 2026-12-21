from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError

from core.ingestion import ingest_paper
from core.models import ExamPaper, Institute, Program, Semester, Subject, SubjectOffering
from core.showcase import PAPERS, SHOWCASE_SLUG, synthetic_pdf


class Command(BaseCommand):
    help = 'Create and index explicitly synthetic, public demonstration papers without importing private records.'

    def add_arguments(self, parser):
        parser.add_argument('--allow-ai', action='store_true', help='Authorize these synthetic papers for external inference.')

    def handle(self, *args, **options):
        institute, _ = Institute.objects.get_or_create(slug=SHOWCASE_SLUG, defaults={'name': 'AmiSangrah Demo Institute', 'abbreviation': 'DEMO'})
        if institute.name != 'AmiSangrah Demo Institute':
            raise CommandError('Existing showcase slug belongs to a different institute.')
        program, _ = Program.objects.get_or_create(institute=institute, name='Synthetic Computer Science')
        semester, _ = Semester.objects.get_or_create(program=program, number=5)
        for title, code, name, year, pages in PAPERS:
            subject, _ = Subject.objects.get_or_create(code=code, name=name)
            offering, _ = SubjectOffering.objects.get_or_create(subject=subject, semester=semester)
            paper = ExamPaper.objects.filter(subject_offering=offering, title=title, year=year).first()
            if paper is None:
                paper = ExamPaper.objects.create(subject_offering=offering, title=title, year=year, is_public=True,
                    allow_ai_processing=options['allow_ai'], file=ContentFile(synthetic_pdf(title, pages), name=f'{title}.pdf'))
            elif options['allow_ai'] and paper.is_public and not paper.allow_ai_processing:
                paper.allow_ai_processing = True
                paper.save(update_fields=['allow_ai_processing'])
            status = ingest_paper(paper.pk)
            if status not in ('ready', 'skipped'):
                raise CommandError(f'Synthetic document {title} did not index: {status}.')
        self.stdout.write(self.style.SUCCESS(f'Created or reused {len(PAPERS)} synthetic showcase papers.'))
