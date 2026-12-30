"""manage.py purge_personal_data."""
from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.accounts.models import PendingFileDeletion
from apps.messaging.models import Report


@pytest.fixture(autouse=True)
def _file_deletion_on(settings):
    settings.ACCOUNT_FILE_DELETION_ENABLED = True


def _report(age_days):
    return Report.objects.create(
        target_type='user', target_id='1', created_at=timezone.now() - timedelta(days=age_days)).pk


def _run(*args):
    out = StringIO()
    call_command('purge_personal_data', *args, stdout=out)
    return out.getvalue()


@pytest.mark.django_db
def test_deletes_only_expired_reports():
    _report(3 * 365 + 1)
    kept = [_report(3 * 365 - 1), _report(0)]
    assert 'reports: 1 expired ones deleted' in _run()
    assert sorted(Report.objects.values_list('pk', flat=True)) == sorted(kept)


@pytest.mark.django_db
def test_dry_run_changes_nothing(monkeypatch):
    monkeypatch.setattr('apps.accounts.deletion._remove', lambda *a: pytest.fail('tried to delete'))
    _report(5000)
    PendingFileDeletion.objects.create(storage='work', key='works/1/a.jpg')
    assert 'dry run: 1 file removals waiting, 1 expired reports' in _run('--dry-run')
    assert Report.objects.count() == 1 and PendingFileDeletion.objects.get().attempts == 0


@pytest.mark.django_db
@pytest.mark.parametrize('args', [(), ('--dry-run',)])
def test_says_when_file_removal_is_off(settings, monkeypatch, args):
    settings.ACCOUNT_FILE_DELETION_ENABLED = False
    monkeypatch.setattr('apps.accounts.deletion._remove', lambda *a: pytest.fail('tried to delete'))
    _report(5000)
    PendingFileDeletion.objects.create(storage='work', key='works/1/a.jpg')
    output = _run(*args)
    assert 'file removal is OFF (ACCOUNT_FILE_DELETION_ENABLED)' in output
    assert '1 removals stay queued' in output
    assert PendingFileDeletion.objects.get().attempts == 0
    assert Report.objects.count() == (1 if args else 0)  # expired reports still go


@pytest.mark.django_db
def test_shows_what_keeps_failing(settings):
    settings.WORKS_R2_ENABLED = False
    PendingFileDeletion.objects.create(storage='work', key='works/1/a.jpg')
    output = _run()
    assert 'files: 0 removed, 1 failed, 1 still waiting' in output
    assert 'works storage is not configured' in output
