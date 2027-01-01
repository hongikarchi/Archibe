"""
Management command: backfill_persona_arch

Gives boards that already have a persona report their persona arch (issue #641).
No model call. Safe to run again.

Usage:
    python manage.py backfill_persona_arch            # boards without an arch
    python manage.py backfill_persona_arch --all      # also decide existing ones again
    python manage.py backfill_persona_arch --dry-run  # count only, write nothing
"""
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import JSONField, Q, Value

from apps.recommendation.models import Project
from apps.recommendation.report_signature import liked_ids_of
from apps.recommendation.services import persona_arch

BATCH_SIZE = 200

# final_report is nullable JSON, so "no report" has three forms: SQL NULL, JSON
# null and {}. Same test as _HAS_REPORT_OR_IMAGE in social/views_people.py.
_HAS_REPORT = (
    Q(final_report__isnull=False)
    & ~Q(final_report=Value(None, JSONField()))
    & ~Q(final_report={})
)


class Command(BaseCommand):
    help = 'Decide the persona arch of boards that have a persona report.'

    def add_arguments(self, parser):
        parser.add_argument('--all', dest='redo', action='store_true',
                            help='Also decide boards that already have an arch.')
        parser.add_argument('--dry-run', action='store_true', help='Write nothing.')

    def handle(self, *args, redo=False, dry_run=False, **options):
        boards = Project.objects.filter(_HAS_REPORT)
        if not redo:
            boards = boards.filter(persona_arch__isnull=True)
        pks = list(boards.order_by('pk').values_list('pk', flat=True))

        counts = {'body': Counter(), 'head': Counter(), 'side': Counter()}
        written = changed_meanwhile = 0
        for start in range(0, len(pks), BATCH_SIZE):
            rows = list(
                Project.objects.filter(pk__in=pks[start:start + BATCH_SIZE])
                .values('pk', 'liked_ids', 'axis_scores', 'final_report')
            )
            buildings = persona_arch.fetch_arch_rows(sorted({b for r in rows for b in liked_ids_of(r['liked_ids'])}))
            arches = {
                r['pk']: persona_arch.arch_from_rows(r['liked_ids'], r['axis_scores'], buildings) for r in rows
            }
            for arch in arches.values():
                for part, counter in counts.items():
                    label = arch[part] or 'none'
                    if part == 'body' and arch['color']:
                        label = f'{label}:{arch["color"]}'
                    counter[label] += 1
            if not dry_run:
                done = self._write(rows, arches, redo)
                written += done
                changed_meanwhile += len(rows) - done

        self.stdout.write(f'boards with a report to decide: {len(pks)}')
        for part, counter in counts.items():
            listed = ', '.join(f'{name}={number}' for name, number in sorted(counter.items()))
            self.stdout.write(f'{part}: {listed or "-"}')
        if dry_run:
            self.stdout.write('dry run: nothing written')
        else:
            self.stdout.write(f'written: {written}, skipped (changed meanwhile): {changed_meanwhile}')

    @staticmethod
    def _write(rows, arches, redo):
        """Store the batch's arches; return how many were stored.

        A board whose report was regenerated since it was read keeps what the
        regeneration stored. update() leaves updated_at (social feed order) alone.
        """
        read = {r['pk']: r for r in rows}
        written = 0
        with transaction.atomic():
            current = (
                Project.objects.select_for_update()
                .filter(pk__in=read)
                .order_by('pk')
                .values('pk', 'axis_scores', 'final_report', 'persona_arch')
            )
            for now in current:
                before = read[now['pk']]
                if (now['final_report'] != before['final_report']
                        or now['axis_scores'] != before['axis_scores']
                        or (not redo and now['persona_arch'] is not None)):
                    continue
                written += Project.objects.filter(pk=now['pk']).update(persona_arch=arches[now['pk']])
        return written
