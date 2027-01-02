"""
Management command: backfill_persona_name

Gives boards with an older, model-named persona report the name built from tags
(issue #642). Run after backfill_persona_arch: the name follows the stored arch.
No model call. Safe to run again.
No cache eviction: project lists, details and profile cards expire within 60 s.

Usage:
    python manage.py backfill_persona_name            # boards not yet named from tags
    python manage.py backfill_persona_name --all      # also name tag-named ones again
    python manage.py backfill_persona_name --dry-run  # show the names, write nothing
"""
import copy

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q

from apps.recommendation.discovery_feed import is_discovery_draft_name
from apps.recommendation.models import Project
from apps.recommendation.report_name import followed_board_name
from apps.recommendation.report_signature import liked_ids_of
from apps.recommendation.services import persona_name

from .backfill_persona_arch import _HAS_REPORT

BATCH_SIZE = 200


class Command(BaseCommand):
    help = 'Name older persona reports, and the boards that follow them, from tags.'

    def add_arguments(self, parser):
        parser.add_argument('--all', dest='redo', action='store_true',
                            help='Also name boards already named from tags.')
        parser.add_argument('--dry-run', action='store_true', help='Write nothing.')

    def handle(self, *args, redo=False, dry_run=False, **options):
        boards = Project.objects.filter(_HAS_REPORT)
        if not redo:
            boards = boards.filter(
                Q(final_report__name_source__isnull=True) | ~Q(final_report__name_source='tags')
            )
        pks = list(boards.order_by('pk').values_list('pk', flat=True))

        renamed = kept = no_buildings = changed_meanwhile = 0
        for start in range(0, len(pks), BATCH_SIZE):
            rows = list(
                Project.objects.filter(pk__in=pks[start:start + BATCH_SIZE]).order_by('pk')
                .values('pk', 'name', 'liked_ids', 'persona_arch', 'final_report', 'user__language')
            )
            for row in rows:
                row['ids'] = list(dict.fromkeys(liked_ids_of(row['liked_ids'])))
            # Raises on a failing query: a name without its buildings must not be stored.
            buildings = persona_name.fetch_name_rows(sorted({b for row in rows for b in row['ids']}))

            changes = []
            for row in rows:
                found = [buildings[b] for b in row['ids'] if b in buildings]
                if not found:
                    no_buildings += 1
                    continue
                language = row['user__language'] or 'ko'
                report = copy.deepcopy(row['final_report'])
                persona_name.apply_persona_name(
                    report, persona_name.decide_persona_name(found, row['persona_arch']), language,
                )
                # A draft's default name marks its origin for Discovery: keep it.
                new_name = None
                if not is_discovery_draft_name(row['name']):
                    new_name = followed_board_name(row['name'], row['final_report'], report, language)
                changes.append((row, report, new_name))

            if dry_run:
                for row, report, new_name in changes:
                    board = f'{row["name"]} -> {new_name}' if new_name else f'(kept) {row["name"]}'
                    self._print(f'{board} | report: {report["persona_type"]}')
                written = changes
            else:
                written = self._write(changes)
                changed_meanwhile += len(changes) - len(written)
            for row, report, new_name in written:
                if new_name:
                    renamed += 1
                elif row['name'] != report['persona_type']:
                    kept += 1

        self.stdout.write(f'reports to name: {len(pks)}')
        self.stdout.write(f'board names changed: {renamed}')
        self.stdout.write(f'typed or draft names kept: {kept}')
        self.stdout.write(f'skipped (no liked building found): {no_buildings}')
        if dry_run:
            self.stdout.write('dry run: nothing written')
        else:
            self.stdout.write(f'skipped (changed meanwhile): {changed_meanwhile}')

    def _print(self, line):
        """A console such as cp949 cannot show every typed character."""
        encoding = getattr(self.stdout, 'encoding', None) or 'utf-8'
        self.stdout.write(line.encode(encoding, 'replace').decode(encoding))

    @staticmethod
    def _write(changes):
        """Store the batch's names; return the changes that were stored.

        A board whose report, name or arch changed since it was read is left
        alone. update() leaves updated_at (social feed order) alone.
        """
        read = {change[0]['pk']: change for change in changes}
        written = []
        with transaction.atomic():
            current = (
                Project.objects.select_for_update()
                .filter(pk__in=read)
                .order_by('pk')
                .values('pk', 'name', 'final_report', 'persona_arch')
            )
            for now in current:
                row, report, new_name = read[now['pk']]
                if any(now[field] != row[field] for field in ('name', 'final_report', 'persona_arch')):
                    continue
                fields = {'final_report': report}
                if new_name:
                    fields['name'] = new_name
                Project.objects.filter(pk=now['pk']).update(**fields)
                written.append((row, report, new_name))
        return written
