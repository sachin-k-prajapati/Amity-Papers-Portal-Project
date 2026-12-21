import logging

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify

from .pdf import inspect_pdf
from .storage import PaperStorage, icon_storage, paper_upload_path

logger = logging.getLogger(__name__)

class Institute(models.Model):
    name = models.CharField(max_length=200)
    abbreviation = models.CharField(max_length=20, blank=True, null=True, help_text="Short form (e.g., ASET, ALS, etc.)")
    slug = models.SlugField(unique=True, blank=True)

    icon = models.ImageField(upload_to='institutes/', blank=True, null=True, storage=icon_storage)
    is_active = models.BooleanField(default=True, help_text="Is this institute currently active?")
    is_featured = models.BooleanField(default=False, help_text="Is this institute featured on the homepage?")
    
    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)  # Auto-generate slug if not provided
        super().save(*args, **kwargs)
        
    def __str__(self):
        return f"{self.abbreviation} - {self.name}" if self.abbreviation else self.name


class Program(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='programs')
    name = models.CharField(max_length=200)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['institute', 'name'], name='unique_institute_program')]

    def __str__(self):
        return f"{self.name} ({self.institute.abbreviation})" if self.institute.abbreviation else self.name


class Semester(models.Model):
    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name='semesters')
    number = models.PositiveSmallIntegerField()
    
    class Meta:
        unique_together = ('program', 'number')
        ordering = ['number']
        constraints = [models.CheckConstraint(condition=Q(number__gte=1), name='positive_semester_number')]

    def __str__(self):
        return f"Semester {self.number} - {self.program}"


class Subject(models.Model):
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=20)
    semesters = models.ManyToManyField(Semester, through='SubjectOffering')
    
    class Meta:
        unique_together = ('code', 'name')
        ordering = ['code']

    def __str__(self):
        return f"{self.code} - {self.name}"


class SubjectOffering(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='offerings')
    semester = models.ForeignKey(Semester, on_delete=models.CASCADE, related_name='subject_offerings')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['subject', 'semester'], name='unique_subject_semester')]

    def __str__(self):
        return f"{self.subject} offered in {self.semester}"


class ExamPaper(models.Model):
    PAPER_TYPES = (
        ('E', 'End Sem'), 
        ('B', 'Back Paper'),
    )

    subject_offering = models.ForeignKey(SubjectOffering, on_delete=models.CASCADE, related_name='papers')
    paper_type = models.CharField(max_length=1, choices=PAPER_TYPES, default='E')
    year = models.PositiveIntegerField()
    file = models.FileField(upload_to=paper_upload_path, storage=PaperStorage(), max_length=200)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    is_public = models.BooleanField(default=False, db_index=True, help_text='Publish only authorized documents.')
    allow_ai_processing = models.BooleanField(default=False, help_text='Authorize content of this public paper for external AI APIs.')
    content_sha256 = models.CharField(max_length=64, null=True, blank=True, unique=True, editable=False)
    file_size = models.PositiveIntegerField(null=True, blank=True, editable=False)
    page_count = models.PositiveIntegerField(null=True, blank=True, editable=False)
    
    # efficiency field
    title = models.CharField(max_length=300, blank=True, help_text="Auto-generated from filename if empty")
    
    # Denormalized fields for faster queries (reduce joins)
    institute_name = models.CharField(max_length=200, blank=True, editable=False)
    program_name = models.CharField(max_length=200, blank=True, editable=False)
    semester_number = models.PositiveSmallIntegerField(blank=True, null=True, editable=False)
    subject_code = models.CharField(max_length=20, blank=True, editable=False)
    subject_name = models.CharField(max_length=200, blank=True, editable=False)

    class Meta:
        ordering = ['-year', '-uploaded_at']
        indexes = [
            models.Index(fields=['year', 'paper_type']),
            models.Index(fields=['subject_code', 'year']),
            models.Index(fields=['institute_name', 'year']),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(year__gte=1900, year__lte=2200), name='valid_exam_year'),
            models.CheckConstraint(condition=Q(paper_type__in=['E', 'B']), name='valid_paper_type'),
            models.CheckConstraint(condition=Q(is_public=True) | Q(allow_ai_processing=False), name='ai_requires_public_paper'),
        ]

    def _prepare_pdf(self):
        if self.file and not self.file._committed:
            try:
                digest, self.file_size, self.page_count = inspect_pdf(self.file, self.file.name)
            except ValidationError as exc:
                raise ValidationError({'file': exc.messages}) from exc
            if ExamPaper.objects.filter(content_sha256=digest).exclude(pk=self.pk).exists():
                raise ValidationError({'file': 'This PDF already exists in the catalogue.'})
            self.content_sha256 = digest

    def clean(self):
        super().clean()
        if self.allow_ai_processing and not self.is_public:
            raise ValidationError({'allow_ai_processing': 'External AI processing requires public authorization.'})
        self._prepare_pdf()

    def save(self, *args, **kwargs):
        new_file = bool(self.file and not self.file._committed)
        self._prepare_pdf()
        # Auto-populate denormalized fields
        if self.subject_offering:
            self.institute_name = self.subject_offering.semester.program.institute.name
            self.program_name = self.subject_offering.semester.program.name
            self.semester_number = self.subject_offering.semester.number
            self.subject_code = self.subject_offering.subject.code
            self.subject_name = self.subject_offering.subject.name
        
        # Auto-generate title if not provided
        if not self.title and self.subject_offering:
            self.title = f"{self.subject_offering.subject.code} - {self.subject_offering.subject.name}"
        if new_file and kwargs.get('update_fields') is not None:
            kwargs['update_fields'] = set(kwargs['update_fields']) | {'file', 'content_sha256', 'file_size', 'page_count'}
        try:
            with transaction.atomic():
                super().save(*args, **kwargs)
                if new_file:
                    DocumentIndex.objects.update_or_create(paper=self, defaults={
                        'status': DocumentIndex.Status.PENDING, 'error': '', 'indexed_file': '',
                        'duplicate_of': None, 'started_at': None,
                    })
                    DocumentChunk.objects.filter(paper=self).delete()
        except Exception:
            # The generated key belongs to this upload, so a failed DB write can be cleaned up.
            if new_file and self.file._committed and self.file.name.startswith('protected/'):
                try:
                    self.file.storage.delete(self.file.name)
                except Exception:
                    logger.warning('Could not clean up a failed newly uploaded PDF.')
            raise

    def __str__(self):
        return f"{self.subject_code} {self.get_paper_type_display()} ({self.year})"


class DocumentIndex(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PROCESSING = 'processing', 'Processing'
        READY = 'ready', 'Ready'
        SCANNED = 'scanned', 'Needs OCR'
        FAILED = 'failed', 'Failed'
        DUPLICATE = 'duplicate', 'Duplicate'

    paper = models.OneToOneField(ExamPaper, on_delete=models.CASCADE, related_name='document_index')
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    indexed_file = models.CharField(max_length=200, blank=True)
    indexed_sha256 = models.CharField(max_length=64, blank=True, db_index=True)
    duplicate_of = models.ForeignKey(ExamPaper, null=True, blank=True, on_delete=models.SET_NULL, related_name='duplicate_indexes')
    attempts = models.PositiveIntegerField(default=0)
    error = models.CharField(max_length=200, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Paper {self.paper_id}: {self.get_status_display()}'


class DocumentChunk(models.Model):
    paper = models.ForeignKey(ExamPaper, on_delete=models.CASCADE, related_name='chunks')
    page_number = models.PositiveIntegerField()
    ordinal = models.PositiveIntegerField()
    text = models.TextField()
    embedding = models.JSONField(null=True, blank=True)
    embedding_model = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ['paper_id', 'page_number', 'ordinal']
        constraints = [
            models.UniqueConstraint(fields=['paper', 'page_number', 'ordinal'], name='unique_paper_chunk'),
            models.CheckConstraint(condition=Q(page_number__gte=1), name='positive_chunk_page'),
        ]


class AIUsage(models.Model):
    date = models.DateField(default=timezone.localdate)
    scope = models.CharField(max_length=80)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['date', 'scope'], name='unique_daily_ai_scope')]
