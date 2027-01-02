"""GET visits/ -- visit counts per social channel. Permissions: test_permissions.py."""
from datetime import timedelta

import pytest

from apps.visits.models import SOURCES, VisitCount, korean_today

URL = '/api/v1/admin/dashboard/visits/'


def _add(days_ago, source, step, count):
    VisitCount.objects.create(
        day=korean_today() - timedelta(days=days_ago), source=source, step=step, count=count)


def _sums(source, visit=0, login=0, report=0, follow=0):
    return {'source': source, 'visit': visit, 'login': login, 'report': report, 'follow': follow}


@pytest.mark.django_db
class TestVisits:

    def test_empty(self, admin_client):
        assert admin_client.get(URL).json() == {
            'enabled': False, 'days': 30, 'totals': [_sums(s) for s in SOURCES], 'daily': [],
        }

    def test_shape_order_zeros_and_window(self, admin_client, settings):
        settings.VISIT_COUNTS_ENABLED = True
        _add(0, 'unknown', 'visit', 4)
        _add(0, 'instagram', 'visit', 10)
        _add(0, 'instagram', 'login', 3)
        _add(1, 'x', 'follow', 1)
        _add(29, 'instagram', 'report', 2)
        _add(29, 'instagram', 'visit', 5)
        _add(30, 'youtube', 'visit', 99)  # older than the 30 days
        today = korean_today()

        def day(days_ago, sums):
            return {'day': (today - timedelta(days=days_ago)).isoformat(), **sums}

        assert admin_client.get(URL).json() == {
            'enabled': True,
            'days': 30,
            'totals': [
                _sums('instagram', visit=15, login=3, report=2),
                _sums('youtube'),
                _sums('x', follow=1),
                _sums('threads'),
                _sums('tistory'),
                _sums('unknown', visit=4),
            ],
            'daily': [
                day(0, _sums('instagram', visit=10, login=3)),
                day(0, _sums('unknown', visit=4)),
                day(1, _sums('x', follow=1)),
                day(29, _sums('instagram', visit=5, report=2)),
            ],
        }

    def test_one_query_on_the_table(self, admin_client):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        _add(0, 'x', 'visit', 1)
        with CaptureQueriesContext(connection) as captured:
            admin_client.get(URL)
        assert len([q for q in captured.captured_queries if 'visits_visitcount' in q['sql']]) == 1
