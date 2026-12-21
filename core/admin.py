import csv
import logging
import re

from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from django.db.models.functions import Lower
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path
from django.views.decorators.http import require_http_methods
from django.utils.decorators import method_decorator

from .ingestion import embed_catalogue_batch, embedding_progress

from .models import DocumentIndex, ExamPaper, Institute, Program, Semester, Subject, SubjectOffering

logger = logging.getLogger(__name__)
admin.site.site_header = 'AmiSangrah Intelligence Administration'
admin.site.site_title = 'AmiSangrah Admin'
admin.site.index_title = 'Academic resource management'


def suggest_paper_metadata(paper):
    """Find high-confidence metadata candidates in the first page for staff review."""
    text = '\n'.join(paper.chunks.filter(page_number=1).order_by('ordinal').values_list('text', flat=True)[:8])
    if not text:
        return 'Index the PDF to see suggestions.'
    tokens = set(re.findall(r'[a-z][a-z0-9_-]{1,19}', text.lower()))
    codes = list(Subject.objects.annotate(normalized=Lower('code')).filter(normalized__in=tokens).order_by('code').values_list('code', flat=True).distinct())[:10]
    years = sorted(set(re.findall(r'(?<!\d)(?:19|20|21)\d{2}(?!\d)', text)))[:10]
    suggestions = []
    if codes:
        suggestions.append('Subject codes: ' + ', '.join(codes))
    if years:
        suggestions.append('Years: ' + ', '.join(years))
    if re.search(r'\bback\s*paper\b', text, re.I):
        suggestions.append('Paper type: Back Paper')
    elif re.search(r'\bend[ -]sem(?:ester)?\b', text, re.I):
        suggestions.append('Paper type: End Sem')
    return '; '.join(suggestions) or 'No metadata candidates detected on page one.'


class SubjectOfferingInline(admin.TabularInline):
    model = SubjectOffering
    extra = 1


class SemesterInline(admin.TabularInline):
    model = Semester
    extra = 1


@admin.register(Institute)
class InstituteAdmin(admin.ModelAdmin):
    list_display = ('name', 'abbreviation', 'is_active', 'is_featured')
    search_fields = ('name', 'abbreviation')
    list_filter = ('is_active', 'is_featured')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ('name', 'institute')
    list_filter = ('institute',)
    search_fields = ('name', 'institute__name')
    inlines = [SemesterInline]


@admin.register(Semester)
class SemesterAdmin(admin.ModelAdmin):
    list_display = ('number', 'program')
    list_filter = ('program__institute', 'number')
    search_fields = ('program__name', 'program__institute__name')
    inlines = [SubjectOfferingInline]
    autocomplete_fields = ['program']


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('code', 'name')
    search_fields = ('name', 'code')
    list_filter = ('code',)


@admin.register(SubjectOffering)
class SubjectOfferingAdmin(admin.ModelAdmin):
    list_display = ('subject', 'semester')
    list_filter = ('semester__program__institute', 'semester__program', 'semester__number')
    search_fields = ('subject__name', 'subject__code', 'semester__program__name')
    autocomplete_fields = ['subject', 'semester']
    list_select_related = ('subject', 'semester__program__institute')


@admin.register(ExamPaper)
class ExamPaperAdmin(admin.ModelAdmin):
    list_display = ['title', 'subject_code', 'year', 'paper_type', 'is_public', 'index_state']
    list_filter = ['paper_type', 'year', 'is_public', 'allow_ai_processing']
    search_fields = ['title', 'subject_offering__subject__code', 'subject_offering__subject__name', 'subject_offering__semester__program__name']
    readonly_fields = ['uploaded_at', 'institute_name', 'program_name', 'semester_number', 'subject_code', 'subject_name', 'content_sha256', 'file_size', 'page_count', 'metadata_suggestions']
    list_select_related = ('subject_offering__subject', 'document_index')
    autocomplete_fields = ['subject_offering']
    list_per_page = 50
    actions = ['export_csv', 'queue_indexing']

    @admin.display(description='Index status')
    def index_state(self, obj):
        return obj.document_index.get_status_display() if hasattr(obj, 'document_index') else 'Pending'

    @admin.display(description='Document metadata suggestions (review before changing)')
    def metadata_suggestions(self, obj):
        return suggest_paper_metadata(obj) if obj and obj.pk else 'Upload and index a PDF first.'

    def get_urls(self):
        return [path('bulk-upload/', self.admin_site.admin_view(self.bulk_upload_view), name='core_exampaper_bulk_upload')] + super().get_urls()

    def bulk_upload_view(self, request):
        if not self.has_add_permission(request):
            raise PermissionDenied
        offerings = SubjectOffering.objects.select_related('subject', 'semester__program__institute')
        if request.method == 'POST':
            files = request.FILES.getlist('files')
            try:
                offering = offerings.get(pk=int(request.POST.get('subject_offering', '')))
            except (ValueError, SubjectOffering.DoesNotExist):
                messages.error(request, 'Select a valid subject offering.')
                return redirect(request.path)
            if not 1 <= len(files) <= 20:
                messages.error(request, 'Select between 1 and 20 PDF files.')
                return redirect(request.path)
            uploaded = 0
            for file in files:
                year_match = re.search(r'(?<!\d)(19\d{2}|20\d{2}|21\d{2})(?!\d)', file.name)
                if not year_match:
                    messages.warning(request, 'A file has no examination year in its name. Upload it individually to enter a year.')
                    continue
                paper_type = 'B' if re.search(r'\b(back\s*paper|back|bp|compartment|reappear)\b', file.name.replace('_', ' '), re.I) else 'E'
                paper = ExamPaper(subject_offering=offering, year=int(year_match.group()), paper_type=paper_type,
                                  file=file, is_public=request.POST.get('publish') == 'on')
                try:
                    paper.full_clean()
                    paper.save()
                except ValidationError as exc:
                    messages.warning(request, 'A PDF was rejected: ' + '; '.join(exc.messages))
                except IntegrityError:
                    messages.warning(request, 'A duplicate or conflicting document was rejected.')
                except Exception:
                    logger.warning('Bulk PDF upload failed for offering %s', offering.pk)
                    messages.error(request, 'A PDF could not be stored. Please retry.')
                else:
                    uploaded += 1
            messages.info(request, f'Uploaded {uploaded} of {len(files)} files.')
            return redirect('admin:core_exampaper_changelist')
        return TemplateResponse(request, 'admin/bulk_upload.html', {
            **self.admin_site.each_context(request), 'title': 'Bulk paper upload',
            'subject_offerings': offerings.order_by('semester__program__institute__name', 'semester__program__name', 'semester__number', 'subject__code'),
            'opts': self.model._meta,
        })

    @admin.action(permissions=['change'], description='Queue selected papers for indexing')
    def queue_indexing(self, request, queryset):
        count = 0
        for paper in queryset:
            index, created = DocumentIndex.objects.get_or_create(paper=paper)
            if created or index.status in (DocumentIndex.Status.FAILED, DocumentIndex.Status.SCANNED):
                DocumentIndex.objects.filter(pk=index.pk).update(status=DocumentIndex.Status.PENDING, error='')
                count += 1
        self.message_user(request, f'{count} papers queued for the ingestion command.')

    @admin.action(permissions=['view'], description='Export selected paper metadata as CSV')
    def export_csv(self, request, queryset):
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="papers.csv"'
        writer = csv.writer(response)
        writer.writerow(['Title', 'Subject Code', 'Institute', 'Year', 'Paper Type'])
        for paper in queryset:
            # Avoid interpreting database strings as spreadsheet formulas.
            fields = [paper.title, paper.subject_code, paper.institute_name, str(paper.year), paper.get_paper_type_display()]
            writer.writerow([f"'{value}" if value.startswith(('=', '+', '-', '@', '\t', '\r')) else value for value in fields])
        return response


@admin.register(DocumentIndex)
class DocumentIndexAdmin(admin.ModelAdmin):
    list_display = ('paper', 'status', 'attempts', 'updated_at', 'error')
    list_filter = ('status',)
    list_select_related = ('paper',)
    search_fields = ('paper__title', 'paper__subject_offering__subject__code')
    readonly_fields = ('paper', 'status', 'indexed_file', 'indexed_sha256', 'duplicate_of', 'attempts', 'error', 'started_at', 'updated_at')
    actions = ['retry_failed']

    def get_urls(self):
        return [path('embeddings/', self.admin_site.admin_view(self.embeddings_view),
                     name='core_documentindex_embeddings')] + super().get_urls()

    @method_decorator(require_http_methods(['GET', 'POST']))
    def embeddings_view(self, request):
        if not self.has_change_permission(request) or not request.user.has_perm('core.change_exampaper'):
            raise PermissionDenied
        processed = embed_catalogue_batch() if request.method == 'POST' else 0
        progress = embedding_progress()
        if request.GET.get('format') == 'json':
            return JsonResponse({**progress, 'processed': processed})
        return TemplateResponse(request, 'admin/embeddings.html', {
            **self.admin_site.each_context(request), 'title': 'Semantic indexing',
            'opts': self.model._meta, 'progress': progress, 'processed': processed,
            'paused': request.method == 'POST' and not processed and progress['pending'] > 0,
        })

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(permissions=['change'], description='Retry selected failed or scanned documents')
    def retry_failed(self, request, queryset):
        count = queryset.filter(status__in=[DocumentIndex.Status.FAILED, DocumentIndex.Status.SCANNED]).update(status=DocumentIndex.Status.PENDING, error='')
        self.message_user(request, f'{count} papers queued.')
