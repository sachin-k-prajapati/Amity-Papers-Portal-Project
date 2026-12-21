"""Server-side AI providers and database-backed request budgeting."""

import hashlib
import json
import logging
import math

import requests
from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import AIUsage

EMBEDDING_DIMENSIONS = 384
logger = logging.getLogger(__name__)


class AIUnavailable(Exception):
    """A provider, model, budget or response is unavailable."""


class BudgetExceeded(AIUnavailable):
    def __init__(self, limit):
        self.limit = limit
        super().__init__(f'Daily {limit} AI request limit reached.')

    @property
    def user_message(self):
        if self.limit == 'session':
            return 'This browser session has reached its daily AI usage limit. Keyword search remains available until the daily reset.'
        return 'The site has reached its daily AI usage limit. Keyword search remains available until the daily reset.'


def reserve_request(scope=None):
    """Count a request before contacting a provider, including unsuccessful calls."""
    day = timezone.localdate()
    limits = [('global', settings.AI_REQUESTS_PER_DAY)]
    if scope:
        limits.append(('session:' + hashlib.sha256(scope.encode()).hexdigest(), settings.AI_REQUESTS_PER_SESSION))
    with transaction.atomic():
        for name, limit in limits:
            usage, _ = AIUsage.objects.get_or_create(date=day, scope=name)
            if not AIUsage.objects.filter(pk=usage.pk, count__lt=limit).update(count=F('count') + 1):
                raise BudgetExceeded('global' if name == 'global' else 'session')


def valid_vector(value):
    return isinstance(value, list) and len(value) == EMBEDDING_DIMENSIONS and all(
        isinstance(component, (int, float)) and not isinstance(component, bool) and math.isfinite(component)
        for component in value
    ) and any(value)


def _post(url, token, body):
    if not token:
        raise AIUnavailable('Provider has no API credentials.')
    try:
        response = requests.post(url, headers={'Authorization': f'Bearer {token}'}, json=body,
                                 timeout=(5, settings.AI_TIMEOUT_SECONDS), allow_redirects=False)
        if response.status_code != 200:
            logger.warning('AI provider returned HTTP %s', response.status_code)
            raise AIUnavailable('Provider request failed or quota exceeded.')
        return response.json()
    except (requests.RequestException, ValueError) as exc:
        raise AIUnavailable('Provider request unavailable.') from exc


class CloudflareProvider:
    @staticmethod
    def _run(model, body):
        if not settings.CLOUDFLARE_ACCOUNT_ID:
            raise AIUnavailable('Cloudflare account is not configured.')
        result = _post(
            f'https://api.cloudflare.com/client/v4/accounts/{settings.CLOUDFLARE_ACCOUNT_ID}/ai/run/{model}',
            settings.CLOUDFLARE_AI_TOKEN, body,
        )
        if not isinstance(result, dict) or not result.get('success') or not isinstance(result.get('result'), dict):
            raise AIUnavailable('Invalid inference response.')
        return result['result']

    def generate(self, messages):
        model = settings.CLOUDFLARE_GENERATION_MODEL
        body = {'messages': messages, 'max_tokens': 600, 'temperature': 0.1}
        if model == '@cf/google/gemma-4-26b-a4b-it':
            body.pop('max_tokens')
            body.update(max_completion_tokens=600, chat_template_kwargs={'enable_thinking': False},
                        response_format={'type': 'json_object'})
        result = self._run(model, body)
        content = result.get('response')
        if not isinstance(content, str):
            try:
                content = result['choices'][0]['message']['content']
            except (KeyError, IndexError, TypeError) as exc:
                raise AIUnavailable('Invalid generation response.') from exc
        if not isinstance(content, str):
            raise AIUnavailable('Invalid generation response.')
        return content

    def embed(self, texts):
        result = self._run(settings.CLOUDFLARE_EMBEDDING_MODEL, {'text': texts})
        vectors = result.get('data')
        if not isinstance(vectors, list) or len(vectors) != len(texts) or not all(map(valid_vector, vectors)):
            raise AIUnavailable('Invalid embedding response.')
        return vectors


class GroqProvider:
    def generate(self, messages):
        result = _post('https://api.groq.com/openai/v1/chat/completions', settings.GROQ_API_KEY, {
            'model': settings.GROQ_MODEL, 'messages': messages, 'temperature': 0.1,
            'max_completion_tokens': 750,
        })
        try:
            output = result['choices'][0]['message']['content']
        except (KeyError, IndexError, TypeError) as exc:
            raise AIUnavailable('Invalid generation response.') from exc
        if not isinstance(output, str):
            raise AIUnavailable('Invalid generation response.')
        return output


def generate(messages, scope):
    providers = {'cloudflare': CloudflareProvider, 'groq': GroqProvider}
    for name in dict.fromkeys([settings.AI_PROVIDER, settings.AI_FALLBACK_PROVIDER]):
        if name not in providers:
            continue
        reserve_request(scope)
        try:
            return providers[name]().generate(messages)
        except AIUnavailable as exc:
            logger.info('AI generation provider %s unavailable: %s', name, exc)
            continue
    raise AIUnavailable('AI generation temporarily unavailable.')


def embed(texts, scope=None):
    if settings.AI_EMBEDDING_PROVIDER != 'cloudflare':
        raise AIUnavailable('Embeddings are disabled.')
    reserve_request(scope)
    return CloudflareProvider().embed(texts)


def parse_cited_answer(raw, source_ids):
    """Reject unsupported citation identifiers or malformed model output."""
    import re

    raw = raw.strip()
    if raw.startswith('```json') and raw.endswith('```'):
        raw = raw[7:-3].strip()
    try:
        answer = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise AIUnavailable('Model returned an invalid answer format.') from exc
    if not isinstance(answer, dict) or not isinstance(answer.get('answer'), str) or not isinstance(answer.get('citations'), list):
        raise AIUnavailable('Model returned an invalid answer format.')
    content = answer['answer'].strip()
    citations = answer['citations']
    if not content or len(content) > 4000 or not citations or any(type(item) is not int for item in citations):
        raise AIUnavailable('Model returned insufficient evidence.')
    if not set(citations) <= set(source_ids) or set(map(int, re.findall(r'\[(\d+)\]', content))) != set(citations):
        raise AIUnavailable('Model returned invalid citations.')
    return content, list(dict.fromkeys(citations))
