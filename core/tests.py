import io
import json
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from .ai import AIUnavailable, BudgetExceeded, CloudflareProvider, parse_cited_answer, reserve_request
from .admin import suggest_paper_metadata
from .ingestion import ingest_paper
from .models import AIUsage, DocumentIndex, ExamPaper, Institute, Program, Semester, Subject, SubjectOffering
from .retrieval import answer_query
from .storage import PaperStorage


def make_pdf(texts, title='Synthetic test paper'):
    writer = PdfWriter()
    writer.add_metadata({'/Title': title})
    for text in texts:
        page = writer.add_blank_page(width=612, height=792)
        if not text:
            continue
        font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): font})})
        escaped = text.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
        stream = DecodedStreamObject()
        stream.set_data(f'BT /F1 12 Tf 50 700 Td ({escaped}) Tj ET'.encode('ascii'))
        page[NameObject('/Contents')] = writer._add_object(stream)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


class CloudflareProviderTests(TestCase):
    @override_settings(CLOUDFLARE_GENERATION_MODEL='@cf/google/gemma-4-26b-a4b-it')
    @patch.object(CloudflareProvider, '_run')
    def test_gemma_chat_completion_response(self, run):
        content = '{"answer":"Concept [1].", "citations":[1]}'
        run.return_value = {'choices': [{'message': {'content': content}}]}
        self.assertEqual(CloudflareProvider().generate([]), content)
        self.assertEqual(run.call_args.args[1]['response_format'], {'type': 'json_object'})
        run.return_value = {'response': content}
        self.assertEqual(CloudflareProvider().generate([]), content)

class CloudinaryStorageTests(TestCase):
    @patch('core.storage.cloudinary.CloudinaryResource')
    def test_legacy_pdf_uses_stored_public_id(self, resource):
        resource.return_value.url = 'https://example.com/raw/upload/papers/exam.pdf'
        for key in ('papers/exam.pdf', 'media/papers/exam.pdf'):
            with self.subTest(key=key):
                self.assertEqual(PaperStorage()._remote_url(key), resource.return_value.url)
                resource.assert_called_with(key, default_resource_type='raw')

class CatalogueTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.institute = Institute.objects.create(name='Test Institute')
        cls.program = Program.objects.create(institute=cls.institute, name='Engineering')
        cls.semester = Semester.objects.create(program=cls.program, number=5)
        cls.subject = Subject.objects.create(name='Operating Systems', code='CS501')
        cls.offering = SubjectOffering.objects.create(subject=cls.subject, semester=cls.semester)
        cls.paper = ExamPaper.objects.create(subject_offering=cls.offering, year=2024, file='legacy/sample.pdf', is_public=True)
        cls.private = ExamPaper.objects.create(subject_offering=cls.offering, year=2025, file='legacy/private.pdf')

    def test_catalogue_filters_use_offering(self):
        response = self.client.get(reverse('core:paper_list'), {'institute': self.institute.slug, 'program': self.program.pk, 'semester': self.semester.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['papers']), [self.paper])
        api = self.client.get(reverse('core:filter_papers'), {'semester': self.semester.pk, 'year': [2024]})
        self.assertEqual(api.json()['total'], 1)
        self.assertEqual(api.json()['papers'][0]['id'], self.paper.pk)

    def test_search_case_insensitive_and_private_exclusion(self):
        for query in ['cs501', 'cs50', 'operating systems']:
            data = self.client.get(reverse('core:api_search'), {'q': query}).json()
            self.assertEqual([row['id'] for row in data], [self.paper.pk])
            self.assertNotIn('cloudinary', data[0]['url'])

    def test_filter_pagination_and_invalid_values(self):
        for number in range(14):
            ExamPaper.objects.create(subject_offering=self.offering, year=2000 + number, file=f'legacy/{number}.pdf', is_public=True)
        response = self.client.get(reverse('core:filter_papers'), {'page': 2}).json()
        self.assertEqual(response['total'], 15)
        self.assertEqual(response['page'], 2)
        self.assertEqual(len(response['papers']), 3)
        self.assertEqual(self.client.get(reverse('core:filter_papers'), {'semester': 'bad'}).status_code, 400)
        self.assertEqual(self.client.get(reverse('core:paper_list'), {'semester': 'bad'}).status_code, 200)

    def test_same_code_subjects_preserve_distinct_ids(self):
        other = Subject.objects.create(name='Different course', code=self.subject.code)
        offering = SubjectOffering.objects.create(subject=other, semester=self.semester)
        ExamPaper.objects.create(subject_offering=offering, year=2023, file='legacy/other.pdf', is_public=True)
        data = self.client.get(reverse('core:api_subjects'), {'semester': self.semester.pk}).json()
        self.assertEqual({item['id'] for item in data['subjects']}, {self.subject.pk, other.pk})
        self.assertEqual(data['years'], [2024, 2023])

    def test_offering_database_constraint(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubjectOffering.objects.create(subject=self.subject, semester=self.semester)

    def test_report_csrf_and_structured_filters(self):
        client = Client(enforce_csrf_checks=True)
        payload = {'institute': self.institute.slug, 'years': [2024], 'subjects': [self.subject.pk]}
        url = reverse('core:api_generateReport')
        self.assertEqual(client.post(url, payload, content_type='application/json').status_code, 403)
        self.assertEqual(client.get(reverse('core:home')).status_code, 200)
        response = client.post(url, payload, content_type='application/json', HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.json()['papers']], [self.paper.pk])

    def test_bulk_requires_model_add_permission(self):
        user = get_user_model().objects.create_user(username='staff-user', is_staff=True)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('admin:core_exampaper_bulk_upload')).status_code, 403)

    def test_health_and_public_pages(self):
        for route in ['core:home', 'core:paper_list', 'core:departments', 'core:contact_us', 'core:analytics', 'core:intelligence', 'core:health', 'core:readiness']:
            self.assertEqual(self.client.get(reverse(route)).status_code, 200, route)


@override_settings(USE_CLOUDINARY=False, AI_PROVIDER='disabled', AI_FALLBACK_PROVIDER='disabled', AI_EMBEDDING_PROVIDER='disabled')
class DocumentIntelligenceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        institute = Institute.objects.create(name='Synthetic School')
        program = Program.objects.create(institute=institute, name='Computer Science')
        semester = Semester.objects.create(program=program, number=5)
        subject = Subject.objects.create(code='CS501', name='Operating Systems')
        cls.offering = SubjectOffering.objects.create(subject=subject, semester=semester)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        override = override_settings(PRIVATE_MEDIA_ROOT=self.directory.name)
        override.enable()
        self.addCleanup(override.disable)

    def upload(self, texts, title='Synthetic paper', public=True, ai=False, year=2024):
        return ExamPaper.objects.create(subject_offering=self.offering, year=year, is_public=public, allow_ai_processing=ai,
                                        file=SimpleUploadedFile('exam.pdf', make_pdf(texts, title), content_type='application/pdf'))

    def test_upload_validation_and_duplicate_hash(self):
        with self.assertRaises(ValidationError):
            ExamPaper.objects.create(subject_offering=self.offering, year=2024, file=SimpleUploadedFile('bad.pdf', b'not a PDF'))
        paper = self.upload(['What are deadlocks?'])
        self.assertEqual(len(paper.content_sha256), 64)
        self.assertTrue(paper.file.name.startswith('protected/papers/'))
        with self.assertRaises(ValidationError):
            self.upload(['What are deadlocks?'])

    def test_visibility_and_streamed_pdf(self):
        paper = self.upload(['Restricted synthetic test.'], public=False)
        for route in ['core:preview_paper', 'core:download_paper']:
            self.assertEqual(self.client.get(reverse(route, args=[paper.pk])).status_code, 404)
        self.assertEqual(self.client.get(paper.file.url).status_code, 404)
        user = get_user_model().objects.create_user(username='paper-reviewer', is_staff=True)
        user.user_permissions.add(Permission.objects.get(codename='view_exampaper'))
        self.client.force_login(user)
        response = self.client.get(reverse('core:preview_paper', args=[paper.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['X-Frame-Options'], 'SAMEORIGIN')
        self.assertTrue(b''.join(response.streaming_content).startswith(b'%PDF-'))
        response.close()

    def test_ingestion_is_retryable_and_preserves_pages(self):
        paper = self.upload(['What is a semaphore?', 'Explain deadlocks and circular wait.'])
        self.assertEqual(ingest_paper(paper.pk), 'ready')
        self.assertEqual(ingest_paper(paper.pk), 'skipped')
        self.assertEqual(list(paper.chunks.values_list('page_number', flat=True)), [1, 2])
        result = answer_query('Find questions about deadlocks', {})
        self.assertEqual(result['mode'], 'evidence')
        self.assertEqual(result['sources'][0]['page'], 2)
        self.assertTrue(result['sources'][0]['url'].endswith('#page=2'))
        self.assertEqual(answer_query('quantum entanglement', {})['mode'], 'insufficient_evidence')

    def test_keyword_matches_complete_terms(self):
        first = self.upload(['Explain SQL normalization.'], 'db-one')
        second = self.upload(['Describe PostgreSQL query execution.'], 'db-two')
        for paper in (first, second):
            ingest_paper(paper.pk)
        result = answer_query('Which papers contain SQL normalization questions?', {})
        self.assertEqual([source['paper_id'] for source in result['sources']], [first.pk])

    def test_document_metadata_suggestion_is_review_only(self):
        paper = self.upload(['CS501 Back Paper 2023. What are deadlocks?'], year=2024)
        ingest_paper(paper.pk)
        suggestion = suggest_paper_metadata(paper)
        self.assertIn('CS501', suggestion)
        self.assertIn('2023', suggestion)
        self.assertIn('Back Paper', suggestion)
        paper.refresh_from_db()
        self.assertEqual(paper.year, 2024)
        self.assertEqual(paper.paper_type, 'E')
        self.assertEqual(self.client.get(reverse('core:paper_detail', args=[paper.pk])).status_code, 200)

    def test_scanned_pdf_has_explicit_status(self):
        paper = self.upload([''])
        self.assertEqual(ingest_paper(paper.pk), 'scanned')
        self.assertEqual(paper.chunks.count(), 0)
        self.assertIn('OCR', DocumentIndex.objects.get(paper=paper).error)

    @override_settings(AI_PROVIDER='cloudflare')
    def test_generation_excludes_unapproved_and_private_sources(self):
        approved = self.upload(['Explain deadlocks and circular wait.'], 'approved', ai=True)
        unapproved = self.upload(['Deadlocks: unapproved public material.'], 'unapproved')
        private = self.upload(['Deadlocks: private document.'], 'private', public=False)
        for paper in (approved, unapproved, private):
            ingest_paper(paper.pk)
        with patch('core.retrieval.generate') as model:
            def generate(messages, scope):
                payload = json.loads(messages[1]['content'])
                self.assertEqual([source['paper_id'] for source in payload['sources']], [approved.pk])
                self.assertNotIn('private document', messages[1]['content'])
                number = payload['sources'][0]['id']
                return json.dumps({'answer': f'The paper discusses circular wait [{number}].', 'citations': [number]})
            model.side_effect = generate
            result = answer_query('deadlocks', {}, external=True, scope='session')
        self.assertEqual(result['mode'], 'generated')
        self.assertNotIn(private.pk, [item['paper_id'] for item in result['sources']])

    @override_settings(AI_PROVIDER='cloudflare')
    def test_model_failure_and_hallucinated_citation_fallback(self):
        paper = self.upload(['What causes deadlocks?'], ai=True)
        ingest_paper(paper.pk)
        with patch('core.retrieval.generate', return_value='{"answer":"Unknown [99]", "citations":[99]}'):
            result = answer_query('deadlocks', {}, external=True, scope='session')
        self.assertEqual(result['mode'], 'evidence')
        with patch('core.retrieval.generate', side_effect=AIUnavailable):
            self.assertEqual(answer_query('deadlocks', {}, external=True, scope='session')['mode'], 'evidence')

    @override_settings(AI_PROVIDER='cloudflare')
    def test_no_authorized_content_means_no_remote_request(self):
        paper = self.upload(['Explain deadlocks.'])
        ingest_paper(paper.pk)
        with patch('core.retrieval.generate') as model:
            self.assertEqual(answer_query('deadlocks', {}, external=True, scope='session')['mode'], 'evidence')
            model.assert_not_called()

    def test_analytics_uses_indexed_public_sources(self):
        phrase = 'What is a process synchronization mechanism?'
        first = self.upload([phrase], 'first', year=2023)
        second = self.upload([phrase], 'second', year=2024)
        hidden = self.upload([phrase], 'hidden', public=False)
        for paper in (first, second, hidden):
            ingest_paper(paper.pk)
        result = self.client.get(reverse('core:analytics_api')).json()
        self.assertEqual(result['total_papers'], 2)
        self.assertEqual(result['repeated_questions'][0]['papers'], 2)
        self.assertEqual(self.client.get(reverse('core:intelligence_search'), {'q': 'process synchronization'}).status_code, 200)

    def test_invalid_api_input(self):
        response = self.client.post(reverse('core:intelligence_ask'), {'q': 'deadlocks', 'external': 'yes'}, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.get(reverse('core:intelligence_search'), {'q': 'x'}).status_code, 400)

    @override_settings(AI_EMBEDDING_PROVIDER='cloudflare')
    def test_staff_embedding_batches_are_bounded_and_resumable(self):
        approved = self.upload(['Approved passage ' + str(i) for i in range(10)], 'approved', ai=True)
        unapproved = self.upload(['Unapproved passage'], 'unapproved')
        for paper in (approved, unapproved):
            ingest_paper(paper.pk)
        url = reverse('admin:core_documentindex_embeddings') + '?format=json'
        self.assertEqual(self.client.get(url).status_code, 302)
        staff = get_user_model().objects.create_user(username='index-reviewer', is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.post(url).status_code, 403)
        staff.is_superuser = True
        staff.save(update_fields=['is_superuser'])
        self.client.force_login(staff)
        with patch('core.ingestion.embed', side_effect=lambda texts: [[1.0] + [0.0] * 383 for _ in texts]) as provider:
            self.assertEqual(self.client.post(url).json(), {'total': 10, 'embedded': 8, 'pending': 2, 'processed': 8})
            self.assertEqual(self.client.post(url).json(), {'total': 10, 'embedded': 10, 'pending': 0, 'processed': 2})
            self.assertEqual(self.client.post(url).json()['processed'], 0)
            self.assertEqual(provider.call_count, 2)
        self.assertFalse(unapproved.chunks.filter(embedding__isnull=False).exists())
    @override_settings(AI_EMBEDDING_PROVIDER='cloudflare', AI_PROVIDER='cloudflare')
    def test_modes_and_repeated_requests_use_distinct_retrieval_and_cache(self):
        paper = self.upload(['Explain deadlocks and circular wait.'], 'modes', ai=True)
        ingest_paper(paper.pk)
        from django.conf import settings
        vector = [1.0] + [0.0] * 383
        paper.chunks.update(embedding=vector, embedding_model=settings.CLOUDFLARE_EMBEDDING_MODEL)
        query = 'deadlocks'
        with patch('core.retrieval.embed', return_value=[vector]) as embed_model, patch(
            'core.retrieval.generate', return_value='{"answer":"Review deadlocks [1].","citations":[1]}'
        ) as generation:
            keyword = answer_query(query, {}, scope='mode-test')
            self.assertEqual(keyword['retrieval'], 'keyword')
            embed_model.assert_not_called()
            generation.assert_not_called()
            semantic = answer_query(query, {}, semantic=True, scope='mode-test')
            self.assertEqual(semantic['retrieval'], 'semantic')
            self.assertEqual(semantic['requested_mode'], 'semantic')
            answer = answer_query(query, {}, external=True, scope='mode-test')
            self.assertEqual(answer['mode'], 'generated')
            self.assertEqual(answer['retrieval'], 'hybrid')
            repeated = answer_query(query, {}, external=True, scope='mode-test')
            self.assertEqual(repeated['answer'], answer['answer'])
            self.assertEqual(embed_model.call_count, 1)
            self.assertEqual(generation.call_count, 1)
            paper.allow_ai_processing = False
            paper.save(update_fields=['allow_ai_processing'])
            revoked = answer_query(query, {}, external=True, scope='mode-test')
            self.assertEqual(revoked['mode'], 'evidence')
            self.assertEqual(generation.call_count, 1)

    @override_settings(AI_EMBEDDING_PROVIDER='cloudflare', AI_PROVIDER='cloudflare')
    def test_budget_fallback_is_explicit_and_keyword_answer_saves_embedding(self):
        paper = self.upload(['Explain deadlocks.'], 'budget', ai=True)
        ingest_paper(paper.pk)
        from django.conf import settings
        paper.chunks.update(embedding=[1.0] + [0.0] * 383, embedding_model=settings.CLOUDFLARE_EMBEDDING_MODEL)
        with patch('core.retrieval.embed', side_effect=BudgetExceeded('session')) as embed_model, patch(
            'core.retrieval.generate', side_effect=BudgetExceeded('session')
        ) as generation:
            answer = answer_query('deadlocks', {}, external=True, scope='quota-test')
            self.assertEqual(answer['mode'], 'evidence')
            self.assertIn('browser session', answer['notice'])
            embed_model.assert_not_called()
            generation.assert_called_once()
            semantic = answer_query('deadlocks', {}, semantic=True, scope='quota-test')
            self.assertEqual(semantic['retrieval'], 'keyword')
            self.assertIn('browser session', semantic['notice'])
            embed_model.assert_called_once()

    @override_settings(AI_EMBEDDING_PROVIDER='cloudflare')
    def test_semantic_retrieval_with_mocked_embeddings(self):
        first = self.upload(['A semaphore controls concurrent access.'], 'matching', ai=True)
        other = self.upload(['An SQL table stores records.'], 'unrelated', ai=True)
        for paper in (first, other):
            ingest_paper(paper.pk)
        vector = [1.0] + [0.0] * 383
        other_vector = [0.0, 1.0] + [0.0] * 382
        from django.conf import settings
        first.chunks.update(embedding=vector, embedding_model=settings.CLOUDFLARE_EMBEDDING_MODEL)
        other.chunks.update(embedding=other_vector, embedding_model=settings.CLOUDFLARE_EMBEDDING_MODEL)
        with patch('core.retrieval.embed', return_value=[vector]):
            result = answer_query('coordination', {}, external=True, scope='session')
        self.assertEqual(result['retrieval'], 'hybrid')
        self.assertEqual([source['paper_id'] for source in result['sources']], [first.pk])


class AIProviderTests(TestCase):
    @override_settings(AI_REQUESTS_PER_DAY=2, AI_REQUESTS_PER_SESSION=1)
    def test_request_budget_is_atomic(self):
        reserve_request('session-a')
        with self.assertRaises(BudgetExceeded):
            reserve_request('session-a')
        self.assertEqual(AIUsage.objects.get(scope='global').count, 1)
        reserve_request('session-b')
        with self.assertRaises(BudgetExceeded):
            reserve_request('session-c')

    def test_citation_parsing(self):
        self.assertEqual(parse_cited_answer('{"answer":"Concept [1].", "citations":[1]}', [1]), ('Concept [1].', [1]))
        for raw in ['[]', '{"answer":"Claim [2]", "citations":[2]}', '{"answer":"No citations", "citations":[1]}']:
            with self.assertRaises(AIUnavailable):
                parse_cited_answer(raw, [1])
