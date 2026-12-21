"""Academic intelligence web views and JSON endpoints."""

import json
from collections import Counter, defaultdict
import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from .catalogue import filter_catalogue, public_papers
from .models import DocumentIndex, Subject
from .retrieval import allowed_chunks, answer_query, query_terms


def _query(value):
    if not isinstance(value, str) or not 2 <= len(value.strip()) <= 300:
        raise ValidationError('Enter a question between 2 and 300 characters.')
    return value.strip()


def _scope(request, external):
    if not external:
        return None
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


@require_http_methods(['GET', 'POST'])
def intelligence(request):
    params = request.POST if request.method == 'POST' else request.GET
    query = params.get('q', '')
    result = None
    error = ''
    mode = params.get('mode', 'answer' if params.get('external') == 'on' else 'keyword') if request.method == 'POST' else 'keyword'
    if query:
        try:
            if mode not in ('keyword', 'semantic', 'answer'):
                raise ValidationError('Select a valid search mode.')
            external = mode == 'answer'
            semantic = mode == 'semantic'
            result = answer_query(_query(query), params, external, _scope(request, external or semantic), semantic=semantic)
        except ValidationError as exc:
            error = exc.messages[0]
    context = {
        'query': query, 'result': result, 'error': error, 'mode': mode, 'selected_year': params.get('year', ''),
        'selected_subject': params.get('subject', ''),
        'subjects': Subject.objects.filter(offerings__papers__in=public_papers().values('pk')).distinct(),
        'years': public_papers().order_by('-year').values_list('year', flat=True).distinct(),
    }
    return render(request, 'core/intelligence.html', context)


@require_GET
def api_intelligence_search(request):
    try:
        return JsonResponse(answer_query(_query(request.GET.get('q')), request.GET))
    except ValidationError as exc:
        return JsonResponse({'error': exc.messages[0]}, status=400)


@require_POST
def api_intelligence_ask(request):
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict) or not isinstance(data.get('filters', {}), dict):
            raise ValidationError('Expected a JSON object with optional filters.')
        if not all(isinstance(data.get(key, False), bool) for key in ('external', 'semantic')):
            raise ValidationError('External processing preferences must be booleans.')
        query = _query(data.get('q'))
        external = data.get('external', False)
        semantic = data.get('semantic', False)
        return JsonResponse(answer_query(query, data.get('filters', {}), external, _scope(request, external or semantic), semantic=semantic))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({'error': 'Invalid JSON.'}, status=400)
    except ValidationError as exc:
        return JsonResponse({'error': exc.messages[0]}, status=400)


def analytics_data(params):
    papers = filter_catalogue(public_papers(), params)
    by_subject = list(papers.values('subject_offering__subject__code', 'subject_offering__subject__name').annotate(
        count=Count('pk'),
    ).order_by('-count', 'subject_offering__subject__code')[:20])
    by_year = list(papers.values('year').annotate(count=Count('pk')).order_by('-year'))
    coverage = list(papers.values('subject_offering__subject__code', 'subject_offering__subject__name', 'year').annotate(
        count=Count('pk'),
    ).order_by('subject_offering__subject__code', '-year')[:200])
    statuses = Counter(dict(DocumentIndex.objects.filter(paper__in=papers.values('pk')).values('status').annotate(count=Count('pk')).values_list('status', 'count')))
    total = papers.count()
    statuses['pending'] += total - sum(statuses.values())
    occurrences = defaultdict(set)
    display_text = {}
    chunks = allowed_chunks(params)
    metrics = chunks.aggregate(passages=Count('pk'), indexed_papers=Count('paper_id', distinct=True),
        semantic_passages=Count('pk', filter=Q(paper__allow_ai_processing=True, embedding__isnull=False, embedding_model=settings.CLOUDFLARE_EMBEDDING_MODEL)))
    for chunk in chunks.order_by('paper_id', 'page_number', 'ordinal').values('paper_id', 'page_number', 'text')[:5000]:
        for line in chunk['text'].splitlines():
            line = re.sub(r'^\s*(?:q(?:uestion)?\.?\s*)?\d+[.)\s-]+', '', line.strip(), flags=re.I)
            if not 15 <= len(line) <= 300 or '?' not in line:
                continue
            normalized = ' '.join(re.findall(r'[a-z0-9]+', line.lower()))
            if len(normalized.split()) < 4:
                continue
            occurrences[normalized].add((chunk['paper_id'], chunk['page_number']))
            display_text.setdefault(normalized, line)
    frequency = Counter()
    for text, sources in occurrences.items():
        for term in set(query_terms(text)):
            frequency[term] += len({paper_id for paper_id, _ in sources})
    repeated = []
    for key, locations in sorted(occurrences.items(), key=lambda entry: (-len({paper for paper, _ in entry[1]}), entry[0])):
        paper_count = len({paper for paper, _ in locations})
        if paper_count < 2:
            continue
        repeated.append({'text': display_text[key], 'papers': paper_count,
                         'sources': [{'paper_id': paper, 'page': page} for paper, page in sorted(locations)[:10]]})
        if len(repeated) == 10:
            break
    return {'total_papers': total, 'by_subject': by_subject, 'by_year': by_year, 'coverage': coverage,
            'index_statuses': dict(statuses), 'topic_keywords': frequency.most_common(12), 'repeated_questions': repeated, **metrics}


@require_GET
def analytics(request):
    try:
        data = analytics_data(request.GET)
        return render(request, 'core/analytics.html', {'data': data,
            'subjects': Subject.objects.filter(offerings__papers__in=public_papers().values('pk')).distinct().order_by('code'),
            'years': public_papers().order_by('-year').values_list('year', flat=True).distinct(),
            'selected_subject': request.GET.get('subject', ''), 'selected_year': request.GET.get('year', '')})
    except ValidationError as exc:
        return render(request, 'core/analytics.html', {'error': exc.messages[0]}, status=400)


@require_GET
def api_analytics(request):
    try:
        return JsonResponse(analytics_data(request.GET))
    except ValidationError as exc:
        return JsonResponse({'error': exc.messages[0]}, status=400)
