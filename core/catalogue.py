"""Shared academic catalogue filtering and visibility policy."""

from django.core.exceptions import ValidationError
from django.db.models import Case, IntegerField, Q, Value, When

from .models import ExamPaper


def public_papers():
    return ExamPaper.objects.filter(
        is_public=True, subject_offering__semester__program__institute__is_active=True,
    ).select_related('subject_offering__subject', 'subject_offering__semester__program__institute')


def accessible_papers(user):
    if user.is_authenticated and user.has_perm('core.view_exampaper'):
        return ExamPaper.objects.select_related('subject_offering__subject', 'subject_offering__semester__program__institute')
    return public_papers()


def positive_integer(value):
    try:
        number = int(value)
        if isinstance(value, (bool, float)) or not 0 < number <= 2147483647:
            raise ValueError
        return number
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValidationError('Invalid numeric filter.') from exc


def number_list(values):
    if not isinstance(values, list) or len(values) > 200:
        raise ValidationError('Filters must be arrays of up to 200 numbers.')
    return [positive_integer(value) for value in values if value != '']


def filter_catalogue(queryset, params):
    """Filter by actual offering relationships; works with query strings and JSON."""
    for parameter, field in (
        ('institute', 'subject_offering__semester__program__institute__slug'),
        ('program', 'subject_offering__semester__program_id'),
        ('semester', 'subject_offering__semester_id'),
    ):
        value = params.get(parameter)
        if value:
            if parameter == 'institute':
                if not isinstance(value, str) or len(value) > 100:
                    raise ValidationError('Invalid institute.')
            else:
                value = positive_integer(value)
            queryset = queryset.filter(**{field: value})
    for parameter, field in (('year', 'year__in'), ('subject', 'subject_offering__subject_id__in')):
        values = params.getlist(parameter) if hasattr(params, 'getlist') else params.get(parameter + 's', [])
        numbers = number_list(values)
        if numbers:
            queryset = queryset.filter(**{field: numbers})
    if params.get('sort') == 'alphabetical':
        return queryset.order_by('subject_offering__subject__name', '-year', 'pk')
    return queryset.order_by('-year', '-uploaded_at', 'pk')


def metadata_search(queryset, query):
    return queryset.filter(
        Q(subject_offering__subject__code__icontains=query) |
        Q(subject_offering__subject__name__icontains=query)
    ).annotate(relevance=Case(
        When(subject_offering__subject__code__iexact=query, then=Value(0)),
        When(subject_offering__subject__code__istartswith=query, then=Value(1)),
        When(subject_offering__subject__name__istartswith=query, then=Value(2)),
        default=Value(3), output_field=IntegerField(),
    )).order_by('relevance', '-year', 'pk')
