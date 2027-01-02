"""POST /api/v1/visits/ and the table behind it."""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone as dt_timezone
from threading import Barrier

import pytest
from django.db import connection, connections
from django.utils import timezone

from apps.visits.models import SOURCES, STEPS, VisitCount, add_one, korean_today
from tests.database import ON_POSTGRES

URL = '/api/v1/visits/'
BODY = {'source': 'instagram', 'step': 'visit'}


@pytest.fixture
def on(settings):
    settings.VISIT_COUNTS_ENABLED = True


def _rows():
    return list(VisitCount.objects.values_list('day', 'source', 'step', 'count'))


@pytest.mark.django_db
class TestSwitchedOff:

    def test_off_by_default_404_and_nothing_written(self, api_client, settings, django_assert_num_queries):
        assert settings.VISIT_COUNTS_ENABLED is False
        with django_assert_num_queries(0):
            assert api_client.post(URL, BODY, format='json').status_code == 404
        assert _rows() == []

    def test_off_answers_404_for_a_bad_body_too(self, api_client):
        resp = api_client.post(URL, '{not json', content_type='application/json')
        assert resp.status_code == 404

    def test_off_is_never_throttled_and_keeps_no_history(self, api_client, settings):
        for _ in range(121):
            assert api_client.post(URL, BODY, format='json').status_code == 404
        settings.VISIT_COUNTS_ENABLED = True
        for _ in range(120):
            assert api_client.post(URL, BODY, format='json').status_code == 204


@pytest.mark.django_db
@pytest.mark.usefixtures('on')
class TestCounting:

    def test_204_one_row_then_two(self, api_client):
        resp = api_client.post(URL, BODY, format='json')
        assert resp.status_code == 204
        assert resp.content == b''
        today = korean_today()
        assert _rows() == [(today, 'instagram', 'visit', 1)]
        assert api_client.post(URL, BODY, format='json').status_code == 204
        assert _rows() == [(today, 'instagram', 'visit', 2)]
        assert VisitCount.objects.get(day=today, source='instagram', step='visit').count == 2

    def test_every_listed_source_and_step_is_taken(self, api_client):
        for source in SOURCES:
            for step in STEPS:
                resp = api_client.post(URL, {'source': source, 'step': step}, format='json')
                assert resp.status_code == 204, (source, step)
        assert VisitCount.objects.count() == len(SOURCES) * len(STEPS)

    def test_one_sql_statement(self, api_client, django_assert_num_queries):
        for _ in range(2):  # the insert, then the update
            with django_assert_num_queries(1) as captured:
                assert api_client.post(URL, BODY, format='json').status_code == 204
            assert 'ON CONFLICT' in captured.captured_queries[0]['sql']

    @pytest.mark.parametrize('body', [
        {'source': 'facebook', 'step': 'visit'},
        {'source': 'Instagram', 'step': 'visit'},
        {'source': '', 'step': 'visit'},
        {'source': 'instagram', 'step': 'signup'},
        {'source': 'instagram', 'step': ''},
        {'source': 'instagram'},
        {'step': 'visit'},
        {},
        {'source': 'instagram', 'step': 'visit', 'user_id': 1},
        {'source': 1, 'step': 'visit'},
        {'source': 'instagram', 'step': None},
        {'source': ['instagram'], 'step': 'visit'},
        {'source': 'instagram', 'step': {'visit': 1}},
        [],
        [BODY],
        ['source', 'step'],
        'instagram',
        1,
        None,
    ])
    def test_anything_else_is_400_and_nothing_written(self, api_client, body):
        import json
        resp = api_client.post(URL, json.dumps(body), content_type='application/json')
        assert resp.status_code == 400
        assert _rows() == []

    def test_broken_json_is_400(self, api_client):
        resp = api_client.post(URL, '{not json', content_type='application/json')
        assert resp.status_code == 400
        assert _rows() == []

    def test_form_body_is_not_taken(self, api_client):
        resp = api_client.post(URL, BODY, format='multipart')
        assert resp.status_code == 415
        assert _rows() == []

    def test_get_is_not_allowed(self, api_client):
        assert api_client.get(URL).status_code == 405

    def test_korean_day(self, api_client, monkeypatch):
        late = datetime(2027, 3, 1, 15, 30, tzinfo=dt_timezone.utc)  # 00:30 on 2 March in Korea
        monkeypatch.setattr(timezone, 'now', lambda: late)
        assert api_client.post(URL, BODY, format='json').status_code == 204
        assert _rows() == [(date(2027, 3, 2), 'instagram', 'visit', 1)]

    def test_broken_authorization_header_is_ignored(self, api_client):
        api_client.credentials(HTTP_AUTHORIZATION='Bearer not-a-token')
        assert api_client.post(URL, BODY, format='json').status_code == 204
        assert VisitCount.objects.get().count == 1

    def test_121st_request_of_a_minute_is_429_and_not_counted(self, api_client):
        for _ in range(120):
            assert api_client.post(URL, BODY, format='json').status_code == 204
        assert api_client.post(URL, BODY, format='json').status_code == 429
        assert VisitCount.objects.get().count == 120

    def test_signed_in_caller_is_throttled_too(self, auth_client):
        for _ in range(120):
            assert auth_client.post(URL, BODY, format='json').status_code == 204
        assert auth_client.post(URL, BODY, format='json').status_code == 429


@pytest.mark.django_db
def test_table_has_exactly_four_columns():
    with connection.cursor() as cursor:
        columns = connection.introspection.get_table_description(cursor, VisitCount._meta.db_table)
    assert sorted(column.name for column in columns) == ['count', 'day', 'source', 'step']


@pytest.mark.skipif(os.environ.get(ON_POSTGRES) != '1', reason='needs PostgreSQL concurrent writes')
@pytest.mark.django_db(transaction=True)
def test_adds_at_the_same_time_are_all_counted():
    threads, each = 8, 25
    barrier = Barrier(threads)

    def run():
        try:
            barrier.wait(10)
            for _ in range(each):
                add_one('x', 'visit')
        finally:
            connections.close_all()

    with ThreadPoolExecutor(threads) as pool:
        for future in [pool.submit(run) for _ in range(threads)]:
            future.result(30)
    assert VisitCount.objects.get().count == threads * each
