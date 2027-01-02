"""Persona arch (#641): the rules, the stored column, the responses, the backfill.

The buildings table belongs to Make DB and is not in the test database, so
`fetch_arch_rows` is replaced, except in the one PostgreSQL test of its SQL.
"""
import json
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection

from apps.recommendation.models import Project
from apps.recommendation.services import persona_arch as pa
from apps.recommendation.services.persona_name import decide_persona_name
from apps.recommendation.services.persona_place import choose_place

FETCH = 'apps.recommendation.services.persona_arch.fetch_arch_rows'
COMMAND = 'apps.recommendation.management.commands.backfill_persona_arch'
THUMBS = 'apps.recommendation.engine.get_building_thumbnails'

CASES = json.loads((Path(__file__).parent / 'fixtures' / 'persona_arch_cases.json').read_text(encoding='utf-8'))

# Three wooden museums: a wood body with a painting beside it.
ROWS = {f'B{i}': (['timber cladding'], 'Museum') for i in range(1, 4)}
LIKES = [{'id': 'B1', 'intensity': 1.0}, {'id': 'B2', 'intensity': 1.8}, 'B3']
WOOD = {'body': 'wood', 'color': None, 'head': None, 'side': 'easel', 'v': 1}
STORED = {'body': 'color', 'color': 'mint', 'head': 'bird', 'side': None, 'v': 1}
REPORT = {'persona_type': 'P', 'generation_id': 'g1'}


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _board(profile, **kwargs):
    fields = {'name': 'Board', 'liked_ids': LIKES, **kwargs}
    return Project.objects.create(user=profile, **fields)


def _fetch(rows=ROWS):
    return patch(FETCH, side_effect=lambda ids: {b: rows[b] for b in ids if b in rows})


# -- rules --------------------------------------------------------------------

def test_body_colour_and_head_match_the_mockup():
    # The mockup's 300 cases. Its rule for the thing beside the arch is replaced
    # (persona_place.py), so `prop` is given here and only has to pass through,
    # except on a basic arch, which has none.
    assert len(CASES) == 300
    wrong = [
        (case['in'], got, case['out']) for case in CASES
        if (got := pa.decide_persona_arch(case['in'])) != {**case['out'], 'v': 1}
    ]
    assert wrong == []


@pytest.mark.parametrize('tag, group', [
    ('plywood', 'wood'), ('Timber Cladding', 'wood'), ('logs', 'wood'), ('wooded landscape', 'wood'),
    ('woodland', None), ('archaeological remains', None), ('loggia', None), ('fiberglass', None),
    ('street furniture', None), ('planting garden', 'garden'), ('green roof', 'garden'),
    ('corten steel', 'metal'), ('fibre cement', 'concrete'), ('curtain wall', 'glass'),
    ('brickwork', 'brick'), ('rammed earth', 'earth'), ('sandstone', 'stone'), ('rendered wall', 'plaster'),
    ('', None), (None, None),
])
def test_tag_group(tag, group):
    assert pa.tag_group(tag) == group


def test_one_building_counts_once_per_group():
    rows = {'A': (['oak', 'pine', 'garden', 'trees'], 'Museum'), 'B': (None, 'Museum'), 'C': ([], None)}
    with patch.object(pa, 'decide_persona_arch', side_effect=lambda facts: facts):
        facts = pa.arch_from_rows(['A', 'B', 'C'], None, rows)
    assert facts['n'] == 3
    assert facts['materials'] == {'wood': 1}
    assert facts['garden'] == 1
    assert facts['prop'] == 'easel'


@pytest.mark.parametrize('axis_scores', [
    None, [], {}, {'materiality': 0.9, 'tradition': -0.9},
    {'materiality': {'score': True}, 'tradition': {'score': '0.9'}},
    {'materiality': {'score': float('nan')}, 'tradition': None},
])
def test_legacy_or_broken_axis_scores_count_as_no_score(axis_scores):
    plain = {f'B{i}': ([], 'Other') for i in range(1, 4)}
    assert pa.arch_from_rows(LIKES, axis_scores, plain)['body'] == 'basic'
    # A clear material still shows.
    assert pa.arch_from_rows(LIKES, axis_scores, ROWS) == WOOD


def test_scores_are_read_from_the_current_shape():
    scores = {'materiality': {'score': 0.5}, 'energy': {'score': -0.5}, 'tradition': None}
    plain = {f'B{i}': ([], 'Other') for i in range(1, 4)}
    arch = pa.arch_from_rows(LIKES, scores, plain)
    assert (arch['body'], arch['color'], arch['head']) == ('color', 'mint', 'bird')


def test_duplicates_and_unpublishable_likes_do_not_count():
    likes = ['B1', {'id': 'B1'}, 'B2', 'GONE', {'intensity': 1.0}]
    with _fetch():
        assert pa.persona_arch_for(likes, None)['body'] == 'basic'  # two buildings
    with _fetch({}):
        assert pa.persona_arch_for(LIKES, None) == {
            'body': 'basic', 'color': None, 'head': None, 'side': None, 'v': 1,
        }


@pytest.mark.skipif(connection.vendor != 'postgresql', reason='PostgreSQL-only SQL')
@pytest.mark.django_db
def test_query_reads_publishable_rows_only():
    # On the test's own connection: a second one would still be open at teardown.
    with connection.cursor() as cur:
        cur.execute(
            'CREATE TABLE canonical_v2_buildings (canonical_bld_id text PRIMARY KEY,'
            ' material_visual text[], typology_primary text, is_publishable boolean)'
        )
        cur.execute(
            "INSERT INTO canonical_v2_buildings VALUES"
            " ('A', ARRAY['oak','glass'], 'Museum', true), ('B', ARRAY['brick'], 'Office', false)"
        )
    with patch.object(pa, 'connections', {'buildings': connection}):
        assert pa.fetch_arch_rows(['A', 'B', 'C']) == {'A': (['oak', 'glass'], 'Museum')}


@pytest.mark.parametrize('typology, liked, of, place', [
    ('Office', 2, 10, None), ('Office', 3, 10, '사무실'),
    ('Office', 3, 15, None), ('Office', 4, 15, '사무실'),
    ('House', 4, 10, None), ('House', 5, 10, '집'),
    (None, 0, 0, None),
])
def test_choose_place(typology, liked, of, place):
    row = choose_place([typology] * liked + [None] * (of - liked))
    assert (row[0] if row else None) == place


@pytest.mark.parametrize('offices, ending, side', [(3, '사무실', 'lamp'), (2, '건물', None)])
def test_name_and_arch_agree(offices, ending, side):
    rows = [(['oak'], 'Office')] * offices + [(['oak'], None)] * (10 - offices)
    ids = [f'B{i}' for i in range(10)]
    arch = pa.arch_from_rows(ids, None, dict(zip(ids, rows)))
    name = decide_persona_name([('Serene', typology, tags) for tags, typology in rows], arch)
    assert name['ko'].endswith(ending)
    assert arch['side'] == side


# -- report generate ----------------------------------------------------------

def _generate(client, board, **body):
    return client.post(f'/api/v1/projects/{board.project_id}/report/generate/', body, format='json')


@pytest.fixture
def _no_model_calls():
    with patch('apps.recommendation.services.generate_persona_report',
               side_effect=lambda *a, **k: {'persona_type': 'P'}), \
         patch('apps.recommendation.views.reports.compute_axis_scores', return_value={}):
        yield


@pytest.mark.django_db
@pytest.mark.usefixtures('_no_model_calls', 'mocked_report_keeps_its_name')
class TestGenerate:
    def test_stores_returns_and_regenerate_changes_it(self, auth_client, user_profile):
        board = _board(user_profile)
        with _fetch():
            resp = _generate(auth_client, board)
        assert resp.status_code == 200
        assert resp.json()['persona_arch'] == WOOD
        board.refresh_from_db()
        assert board.persona_arch == WOOD

        cached = _generate(auth_client, board)
        assert cached.json()['cached'] is True and cached.json()['persona_arch'] == WOOD

        stone = {b: (['granite'], 'Museum') for b in ROWS}
        with _fetch(stone):
            again = _generate(auth_client, board, regenerate=True)
        assert again.json()['persona_arch']['body'] == 'stone'
        board.refresh_from_db()
        assert board.persona_arch['body'] == 'stone'

    def test_failure_stores_null_and_keeps_the_report(self, auth_client, user_profile):
        board = _board(user_profile, final_report=REPORT, persona_arch=STORED)
        with patch(FETCH, side_effect=RuntimeError('buildings down')):
            resp = _generate(auth_client, board, regenerate=True)
        assert resp.status_code == 200
        assert resp.json()['persona_arch'] is None
        assert resp.json()['final_report']['persona_type'] == 'P'
        board.refresh_from_db()
        assert board.persona_arch is None

    def test_if_generation_answer_carries_it(self, auth_client, user_profile):
        from apps.recommendation.report_signature import liked_signature
        report = {**REPORT, 'source_signature': liked_signature(LIKES)}
        board = _board(user_profile, final_report=report, persona_arch=STORED)
        resp = _generate(auth_client, board, regenerate=True, if_generation='older')
        assert resp.json()['persona_arch'] == STORED

    def test_stored_answer_for_a_follower_carries_it(self, user_profile):
        from apps.recommendation.views.reports import ProjectReportGenerateView
        board = _board(user_profile, final_report=REPORT, persona_arch=STORED)
        assert ProjectReportGenerateView._stored_response(board.pk).data['persona_arch'] == STORED

    def test_concurrent_answer_carries_the_other_arch(self, auth_client, user_profile):
        from apps.recommendation.report_signature import liked_signature
        board = _board(user_profile)
        other = {'persona_type': 'Other', 'source_signature': liked_signature(LIKES)}

        def commit_meanwhile(*args, **kwargs):
            Project.objects.filter(pk=board.pk).update(final_report=other, persona_arch=STORED)
            return {'persona_type': 'P'}

        with patch('apps.recommendation.services.generate_persona_report', side_effect=commit_meanwhile), _fetch():
            resp = _generate(auth_client, board)
        assert resp.json()['persona_arch'] == STORED
        board.refresh_from_db()
        assert board.persona_arch == STORED


# -- responses ----------------------------------------------------------------

@pytest.mark.django_db
class TestResponses:
    def test_owner_detail_list_and_patch(self, auth_client, user_profile):
        board = _board(user_profile, final_report=REPORT, persona_arch=STORED)
        url = f'/api/v1/projects/{board.project_id}/'
        assert auth_client.get(url).json()['persona_arch'] == STORED
        assert auth_client.get('/api/v1/projects/').json()['results'][0]['persona_arch'] == STORED
        patched = auth_client.patch(url, {'name': 'New', 'persona_arch': WOOD}, format='json')
        assert patched.status_code == 200
        assert patched.json()['persona_arch'] == STORED
        board.refresh_from_db()
        assert (board.name, board.persona_arch) == ('New', STORED)

    def test_post_cannot_write_it(self, auth_client, user_profile):
        resp = auth_client.post('/api/v1/projects/', {'name': 'N', 'persona_arch': WOOD}, format='json')
        assert resp.status_code == 201
        assert resp.json()['persona_arch'] is None
        assert Project.objects.get(pk=resp.json()['project_id']).persona_arch is None

    def test_viewers_get_it(self, other_auth_client, user_profile):
        board = _board(user_profile, final_report=REPORT, persona_arch=STORED)
        detail = other_auth_client.get(f'/api/v1/projects/{board.project_id}/').json()
        assert detail['persona_arch'] == STORED
        public = other_auth_client.get(f'/api/v1/users/{user_profile.user.id}/projects/').json()
        assert public['results'][0]['persona_arch'] == STORED
        with patch(THUMBS, return_value=[]):
            profile = other_auth_client.get(f'/api/v1/users/{user_profile.user.id}/').json()
        assert profile['boards']['items'][0]['persona_arch'] == STORED

    def test_liked_boards_and_people_feed(self, auth_client, user_profile, other_profile):
        from apps.accounts.models import PersonalityProfile
        from apps.social.models import Reaction
        for profile in (user_profile, other_profile):
            PersonalityProfile.objects.create(
                user=profile, axis_1=0, axis_2=0, axis_3=0, axis_4=0, axis_5=0,
                type_code='CLON', discovery_opt_in=True,
            )
        board = _board(other_profile, final_report=REPORT, persona_arch=STORED)
        Reaction.objects.create(user=user_profile, project=board)
        with patch(THUMBS, return_value=[]):
            liked = auth_client.get('/api/v1/liked-boards/').json()
        assert liked['items'][0]['persona_arch'] == STORED
        feed = auth_client.get('/api/v1/people/').json()
        assert feed['results'][0]['persona_arch'] == STORED


# -- backfill command ---------------------------------------------------------

def _run(*args):
    out = StringIO()
    call_command('backfill_persona_arch', *args, stdout=out)
    return out.getvalue()


def _updated_at(board):
    return Project.objects.values_list('updated_at', flat=True).get(pk=board.pk)


@pytest.mark.django_db
class TestBackfill:
    def test_dry_run_then_write_twice(self, user_profile):
        board = _board(user_profile, final_report=REPORT)
        before = _updated_at(board)
        with _fetch():
            dry = _run('--dry-run')
        assert Project.objects.get(pk=board.pk).persona_arch is None

        with _fetch():
            first = _run()
        assert Project.objects.get(pk=board.pk).persona_arch == WOOD
        assert _updated_at(board) == before
        summary = first.splitlines()[:4]
        assert summary == dry.splitlines()[:4]
        assert summary == [
            'boards with a report to decide: 1', 'body: wood=1', 'head: none=1', 'side: easel=1',
        ]
        assert 'written: 1' in first
        assert str(board.pk) not in first and user_profile.display_name not in first

        with _fetch() as fetch:
            second = _run()
        assert 'to decide: 0' in second and 'written: 0' in second
        fetch.assert_not_called()

    def test_all_redoes_existing_ones(self, user_profile):
        board = _board(user_profile, final_report=REPORT, persona_arch=STORED)
        with _fetch():
            _run()
            assert Project.objects.get(pk=board.pk).persona_arch == STORED
            _run('--all')
            _run('--all')
        assert Project.objects.get(pk=board.pk).persona_arch == WOOD

    def test_boards_without_a_report_are_left_alone(self, user_profile):
        from django.db.models import JSONField, Value
        null = _board(user_profile)
        empty = _board(user_profile, final_report={})
        json_null = _board(user_profile)
        Project.objects.filter(pk=json_null.pk).update(final_report=Value(None, JSONField()))
        with _fetch() as fetch:
            out = _run('--all')
        assert 'to decide: 0' in out
        fetch.assert_not_called()
        for board in (null, empty, json_null):
            assert Project.objects.get(pk=board.pk).persona_arch is None

    def test_one_buildings_query_per_batch(self, user_profile):
        for _ in range(3):
            _board(user_profile, final_report=REPORT)
        with _fetch() as fetch, patch(f'{COMMAND}.BATCH_SIZE', 2):
            out = _run()
        assert fetch.call_count == 2
        assert 'written: 3' in out

    @pytest.mark.parametrize('args', [(), ('--all',)])
    def test_report_regenerated_meanwhile_is_not_overwritten(self, user_profile, args):
        board = _board(user_profile, final_report=REPORT)

        def regenerate_meanwhile(ids):
            Project.objects.filter(pk=board.pk).update(
                final_report={'persona_type': 'New'}, persona_arch=STORED)
            return ROWS

        with patch(FETCH, side_effect=regenerate_meanwhile):
            out = _run(*args)
        assert Project.objects.get(pk=board.pk).persona_arch == STORED
        assert 'skipped (changed meanwhile): 1' in out
