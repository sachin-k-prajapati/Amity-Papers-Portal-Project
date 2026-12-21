"""Student-facing catalogue, document delivery and account-independent APIs."""

import json
import logging

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.core.validators import validate_email
from django.db import DatabaseError, connection
from django.db.models import Count, Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from django.views.generic import ListView

from .catalogue import accessible_papers, filter_catalogue, metadata_search, number_list, positive_integer, public_papers
from .models import Institute, Program, Semester, Subject
from .serializers import serialize_papers

logger = logging.getLogger(__name__)
PAGE_SIZE = 12
PUBLIC_PAPER_FILTER = Q(programs__semesters__subject_offerings__papers__is_public=True)


def subject_options(semester):
    if not semester:
        return {'subjects': [], 'years': []}
    rows = public_papers().filter(subject_offering__semester_id=semester).values_list(
        'subject_offering__subject_id', 'subject_offering__subject__code',
        'subject_offering__subject__name', 'year',
    ).order_by('subject_offering__subject__code', 'subject_offering__subject__name', '-year').distinct()
    grouped = {}
    all_years = set()
    for subject_id, code, name, year in rows:
        grouped.setdefault(subject_id, {'id': subject_id, 'code': code, 'name': name, 'years': set()})['years'].add(year)
        all_years.add(year)
    for subject in grouped.values():
        subject['years'] = sorted(subject['years'], reverse=True)
    return {'subjects': list(grouped.values()), 'years': sorted(all_years, reverse=True)}


class HomeView(ListView):
    template_name = 'core/home.html'
    model = Institute
    context_object_name = 'institutes'

    def get_queryset(self):
        return Institute.objects.filter(is_active=True).annotate(
            paper_count=Count('programs__semesters__subject_offerings__papers', filter=PUBLIC_PAPER_FILTER, distinct=True),
        )

    @classmethod
    def as_view(cls, **initkwargs):
        return ensure_csrf_cookie(super().as_view(**initkwargs))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        papers = public_papers()
        context.update(
            recent_papers=papers.order_by('-uploaded_at')[:9],
            aset_programs=Program.objects.filter(institute__slug='amity-school-of-engineering-technology', institute__is_active=True),
            total_institutes=Institute.objects.filter(is_active=True).count(),
            total_papers=papers.count(),
            total_subjects=Subject.objects.filter(offerings__papers__in=papers.values('pk')).distinct().count(),
        )
        return context


class PaperListView(ListView):
    template_name = 'core/papers.html'
    paginate_by = PAGE_SIZE
    context_object_name = 'papers'

    def get_queryset(self):
        try:
            queryset = filter_catalogue(public_papers(), self.request.GET)
            query = self.request.GET.get('q', '').strip()
            if len(query) > 100:
                raise ValidationError('Search query is too long.')
            return metadata_search(queryset, query) if query else queryset
        except ValidationError:
            return public_papers().none()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET
        institute = params.get('institute', '')
        try:
            program = positive_integer(params['program']) if params.get('program') else None
            semester = positive_integer(params['semester']) if params.get('semester') else None
            years = number_list(params.getlist('year'))
            subjects = number_list(params.getlist('subject'))
        except ValidationError:
            program, semester, years, subjects = None, None, [], []
        context.update(
            institutes=Institute.objects.filter(is_active=True),
            programs=Program.objects.filter(institute__slug=institute, institute__is_active=True),
            semesters=Semester.objects.filter(program_id=program),
            selected_institute=institute, selected_program=program, selected_semester=semester,
            selected_years=years, selected_subjects=subjects, sort_by=params.get('sort', 'recent'),
            query=params.get('q', ''),
        )
        context.update(subject_options(semester))
        page_params = params.copy()
        page_params.pop('page', None)
        context['page_query'] = page_params.urlencode()
        return context


class FilterPapersView(View):
    def get(self, request):
        try:
            queryset = filter_catalogue(public_papers(), request.GET)
            query = request.GET.get('q', '').strip()
            if len(query) > 100:
                raise ValidationError('Query is too long.')
            if query:
                queryset = metadata_search(queryset, query)
            page = Paginator(queryset, PAGE_SIZE).get_page(request.GET.get('page', 1))
        except ValidationError as exc:
            return JsonResponse({'error': exc.messages[0]}, status=400)
        return JsonResponse({
            'papers': serialize_papers(page.object_list), 'page': page.number,
            'pages': page.paginator.num_pages, 'total': page.paginator.count,
        })


@require_GET
def api_programs(request):
    slug = request.GET.get('institute', '')
    programs = Program.objects.filter(institute__slug=slug, institute__is_active=True).values('id', 'name').order_by('name')
    return JsonResponse(list(programs), safe=False)


@require_GET
def api_semesters(request):
    try:
        program = request.GET.get('program')
        if not program:
            return JsonResponse([], safe=False)
        program = positive_integer(program)
    except ValidationError as exc:
        return JsonResponse({'error': exc.messages[0]}, status=400)
    semesters = Semester.objects.filter(program_id=program, program__institute__is_active=True).values('id', 'number')
    return JsonResponse(list(semesters), safe=False)


@require_GET
def api_subjects(request):
    try:
        semester = request.GET.get('semester')
        return JsonResponse(subject_options(positive_integer(semester) if semester else None))
    except ValidationError as exc:
        return JsonResponse({'error': exc.messages[0]}, status=400)


@require_GET
def api_search(request):
    query = request.GET.get('q', '').strip()
    if not query:
        return JsonResponse([], safe=False)
    if len(query) > 100:
        return JsonResponse({'error': 'Query too long'}, status=400)
    papers = metadata_search(public_papers(), query)[:10]
    return JsonResponse(serialize_papers(papers), safe=False)


@require_POST
def api_generateReport(request):
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict) or not data.get('institute'):
            raise ValidationError('Institute is required.')
        papers = filter_catalogue(public_papers(), data)
        if papers.count() > 500:
            raise ValidationError('Select a narrower scope of up to 500 papers.')
        return JsonResponse({'success': True, 'papers': serialize_papers(papers)})
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Invalid JSON data'}, status=400)
    except ValidationError as exc:
        return JsonResponse({'error': exc.messages[0]}, status=400)


@require_GET
def api_report(request):
    return render(request, 'core/report.html')


def serve_pdf(paper, attachment):
    try:
        if not paper.file:
            raise OSError('Missing file')
        document = paper.file.open('rb')
        if document.read(5) != b'%PDF-':
            document.close()
            raise OSError('Invalid PDF signature')
        document.seek(0)
    except (OSError, ValueError):
        logger.warning('PDF unavailable for paper %s', paper.pk)
        raise Http404('PDF not available')
    response = FileResponse(document, content_type='application/pdf', as_attachment=attachment,
                            filename=f'{paper.subject_offering.subject.code}_{paper.year}.pdf')
    response['Cache-Control'] = 'private, no-store'
    return response


@require_GET
@xframe_options_sameorigin
def preview_paper(request, paper_id):
    return serve_pdf(get_object_or_404(accessible_papers(request.user), pk=paper_id), False)


@require_GET
def download_paper(request, paper_id):
    return serve_pdf(get_object_or_404(accessible_papers(request.user), pk=paper_id), True)


@require_GET
@xframe_options_sameorigin
def paper_by_key(request, key):
    paper = accessible_papers(request.user).filter(file=key).first()
    if paper is None:
        raise Http404('PDF not available')
    return serve_pdf(paper, False)


@require_GET
def paper_detail(request, paper_id):
    paper = get_object_or_404(accessible_papers(request.user), pk=paper_id)
    index = getattr(paper, 'document_index', None)
    return render(request, 'core/paper_detail.html', {'paper': paper, 'index': index})


def contact_us(request):
    return render(request, 'core/contact.html', {'email': settings.ADMIN_EMAIL, 'address': 'Amity University Madhya Pradesh, Gwalior'})


def departments(request):
    institutes = Institute.objects.filter(is_active=True).annotate(
        paper_count=Count('programs__semesters__subject_offerings__papers', filter=PUBLIC_PAPER_FILTER, distinct=True),
        program_count=Count('programs', distinct=True),
    ).filter(paper_count__gt=0).order_by('name')
    return render(request, 'core/departments.html', {'institutes': institutes, 'total_institutes': institutes.count()})


def report_issue(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        issue = request.POST.get('issue', '').strip()
        try:
            validate_email(email)
            if not name or len(name) > 100 or not issue or len(issue) > 2000:
                raise ValidationError('Provide a name and issue of up to 2,000 characters.')
            if not settings.ADMIN_EMAIL:
                raise OSError('Issue reporting is not configured.')
            send_mail('AmiSangrah issue report', f'Name: {name}\nEmail: {email}\n\n{issue}',
                      settings.DEFAULT_FROM_EMAIL, [settings.ADMIN_EMAIL])
            messages.success(request, 'Your issue report has been sent.')
        except ValidationError:
            messages.error(request, 'Please provide valid contact information and an issue description.')
        except Exception:
            logger.warning('Issue report could not be delivered.')
            messages.error(request, 'Issue reporting is currently unavailable.')
    return redirect('core:contact_us')


@require_GET
def health(request):
    # Liveness deliberately avoids waking a scale-to-zero database.
    return JsonResponse({'status': 'ok'})


@require_GET
def readiness(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
        return JsonResponse({'status': 'ready'})
    except DatabaseError:
        return JsonResponse({'status': 'unavailable'}, status=503)
