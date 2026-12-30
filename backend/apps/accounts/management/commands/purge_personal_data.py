"""purge_personal_data [--dry-run] -- the periodic cleanup of personal data.

1. Retries the file removals that account deletion could not finish.
2. Deletes user reports older than settings.REPORT_RETENTION_DAYS.

Step 1 runs only where settings.ACCOUNT_FILE_DELETION_ENABLED is on (production).
Runs under the runtime DB role (no DDL). Safe to repeat.
"""
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.deletion import process_pending_files
from apps.accounts.models import PendingFileDeletion
from apps.messaging.models import Report


class Command(BaseCommand):
    help = "Retry deleted accounts' file removals and delete expired user reports."

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Only count; delete nothing.')

    def handle(self, *args, **opts):
        cutoff = timezone.now() - timedelta(days=settings.REPORT_RETENTION_DAYS)
        expired = Report.objects.filter(created_at__lt=cutoff)
        if not settings.ACCOUNT_FILE_DELETION_ENABLED:
            self.stdout.write(self.style.WARNING(
                'file removal is OFF (ACCOUNT_FILE_DELETION_ENABLED): no file is deleted, '
                f'{PendingFileDeletion.objects.count()} removals stay queued'))
        if opts['dry_run']:
            self.stdout.write(f'dry run: {PendingFileDeletion.objects.count()} file removals waiting, '
                              f'{expired.count()} expired reports')
            return
        removed, failed = process_pending_files()
        reports, _ = expired.delete()
        self.stdout.write(f'files: {removed} removed, {failed} failed, '
                          f'{PendingFileDeletion.objects.count()} still waiting')
        self.stdout.write(f'reports: {reports} expired ones deleted')
        for row in PendingFileDeletion.objects.filter(attempts__gt=0).order_by('pk')[:20]:
            self.stdout.write(self.style.WARNING(
                f'  #{row.pk} {row.storage}: {row.attempts} attempts, {row.last_error}'))
