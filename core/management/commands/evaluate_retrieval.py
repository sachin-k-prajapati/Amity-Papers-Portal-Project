from time import perf_counter

from django.core.management.base import BaseCommand

from core.retrieval import retrieve
from core.showcase import EVALUATION_CASES, SHOWCASE_SLUG


class Command(BaseCommand):
    help = 'Measure keyword retrieval against known page-level synthetic showcase evidence.'

    def handle(self, *args, **options):
        recalls, reciprocal_ranks, precision_scores, timings = [], [], [], []
        no_evidence_correct = 0
        for query, expected in EVALUATION_CASES:
            start = perf_counter()
            hits, _ = retrieve(query, {'institute': SHOWCASE_SLUG})
            timings.append((perf_counter() - start) * 1000)
            found = [(chunk.paper.title, chunk.page_number) for chunk in hits]
            if expected:
                matching = set(found) & expected
                recalls.append(len(matching) / len(expected))
                precision_scores.append(len(matching) / len(found) if found else 0)
                reciprocal_ranks.append(next((1 / i for i, pair in enumerate(found, 1) if pair in expected), 0))
            else:
                no_evidence_correct += int(not found)
            self.stdout.write(f'{query}: {len(set(found) & expected)}/{len(expected)} expected pages; {len(found)} retrieved')
        self.stdout.write(f'Mean recall@6: {sum(recalls)/len(recalls):.3f}')
        self.stdout.write(f'Mean precision among returned pages (up to 6): {sum(precision_scores)/len(precision_scores):.3f}')
        self.stdout.write(f'MRR: {sum(reciprocal_ranks)/len(reciprocal_ranks):.3f}')
        self.stdout.write(f'Correct no-evidence cases: {no_evidence_correct}')
        self.stdout.write(f'Mean retrieval latency (ms): {sum(timings)/len(timings):.2f}')
