"""Persona name (#642): the rules, and the name on the generated report."""
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.db import connection

from apps.recommendation.models import Project
from apps.recommendation.services import persona_name as pn

CONNECTIONS = 'apps.recommendation.services.persona_name.connections'
NAME_FOR = 'apps.recommendation.views.reports.persona_name_for'
NAME = {'ko': '고요한 나무집', 'en': 'Quiet Wooden House'}


def _rows(count, atmosphere='Serene', typology='House', tags=()):
    return [(atmosphere, typology, list(tags))] * count


def _arch(body=None, head=None):
    return {'body': body, 'color': None, 'head': head, 'side': None, 'v': 1}


# -- rules --------------------------------------------------------------------

def test_clear_case():
    assert pn.decide_persona_name(_rows(5), _arch('wood')) == NAME


def test_garden_replaces_the_mood():
    assert pn.decide_persona_name(_rows(5), _arch('earth', 'vine')) == {
        'ko': '정원이 있는 흙집', 'en': 'Earthen House with a Garden',
    }


def test_a_park_keeps_the_mood_next_to_a_garden():
    assert pn.decide_persona_name(_rows(5, typology='Park'), _arch('stone', 'vine')) == {
        'ko': '고요한 돌 공원', 'en': 'Quiet Stone Park',
    }


def test_plaster_as_the_fallback_names_no_material():
    rows = _rows(1, tags=['stucco']) + _rows(4, tags=['glass'])
    assert pn.decide_persona_name(rows, _arch('plaster')) == {'ko': '고요한 집', 'en': 'Quiet House'}


def test_clear_plaster_is_white():
    rows = _rows(2, typology='Museum', tags=['white render']) + _rows(3, typology='Gallery')
    assert pn.decide_persona_name(rows, _arch('plaster')) == {
        'ko': '고요한 하얀 전시관', 'en': 'Quiet White Gallery',
    }


@pytest.mark.parametrize('body', ['color', 'basic', None])
def test_bodies_without_a_material(body):
    assert pn.decide_persona_name(_rows(3), _arch(body))['ko'] == '고요한 집'


def test_a_factory_is_not_factory_like():
    rows = _rows(3, 'Industrial', 'Industrial') + _rows(2, 'Raw', 'Industrial')
    assert pn.decide_persona_name(rows, None) == {'ko': '거친 공장', 'en': 'Raw Factory'}
    assert pn.decide_persona_name(_rows(5, 'Industrial'), None)['ko'] == '공장 같은 집'


def test_mixed_places_take_the_second_pass():
    # No place has 40%: the library (20%, many times the usual share) beats the houses.
    typologies = ['House'] * 3 + ['Library'] * 2 + ['Mixed Use'] * 5
    rows = [('Serene', typology, []) for typology in typologies]
    assert pn.decide_persona_name(rows, None)['ko'] == '고요한 도서관'


def test_no_place_and_no_data():
    assert pn.decide_persona_name(_rows(3, typology=None), None) == {
        'ko': '고요한 건물', 'en': 'Quiet Building',
    }
    assert pn.decide_persona_name([], None) == {'ko': '건물', 'en': 'Building'}


def test_the_most_common_mood_when_none_passes():
    # Serene in 1 of 10: under both shares, still the only mood.
    rows = _rows(1) + _rows(9, atmosphere=None)
    assert pn.decide_persona_name(rows, None)['ko'] == '고요한 집'


@pytest.mark.parametrize('body, typology, ko', [
    ('wood', 'House', '나무집'), ('stone', 'Apartment', '돌집'), ('brick', 'Housing', '벽돌집'),
    ('earth', 'Student Housing', '흙집'), ('concrete', 'House', '콘크리트 집'),
    ('stone', 'Religious Building', '돌 예배당'),
])
def test_joining(body, typology, ko):
    assert pn.decide_persona_name(_rows(3, typology=typology), _arch(body))['ko'] == f'고요한 {ko}'


def test_one_liked_building():
    assert pn.decide_persona_name(_rows(1, 'Playful', 'School'), _arch('basic')) == {
        'ko': '톡톡 튀는 학교', 'en': 'Playful School',
    }


def test_query_failure_still_names():
    with patch(CONNECTIONS, {}), patch.object(pn.logger, 'exception') as log:
        assert pn.persona_name_for(['B1'], _arch('wood')) == {'ko': '나무 건물', 'en': 'Wooden Building'}
    log.assert_called_once()


@pytest.mark.skipif(connection.vendor != 'postgresql', reason='PostgreSQL-only SQL')
@pytest.mark.django_db
def test_query_reads_publishable_rows_only():
    with connection.cursor() as cur:
        cur.execute(
            'CREATE TABLE canonical_v2_buildings (canonical_bld_id text PRIMARY KEY, atmosphere text,'
            ' typology_primary text, material_visual text[], is_publishable boolean)'
        )
        cur.execute(
            "INSERT INTO canonical_v2_buildings VALUES"
            " ('A', 'Warm', 'Library', ARRAY['oak'], true), ('B', 'Raw', 'Bank', ARRAY['brick'], false)"
        )
    with patch.object(pn, 'connections', {'buildings': connection}):
        assert pn.persona_name_for(['A', 'A', 'B'], _arch('wood'))['ko'] == '따뜻한 나무 도서관'


# -- report generate ----------------------------------------------------------

@pytest.fixture
def _no_outside_calls():
    cache.clear()
    with patch('apps.recommendation.views.reports.compute_axis_scores', return_value={}), \
         patch('apps.recommendation.views.reports.persona_arch_for', return_value=_arch('wood')), \
         patch(NAME_FOR, return_value=NAME) as name_for:
        yield name_for
    cache.clear()


def _generate(client, profile, board_name, report, old_report=None, **body):
    board = Project.objects.create(
        user=profile, name=board_name, liked_ids=['B1'], final_report=old_report,
    )
    with patch('apps.recommendation.services.generate_persona_report', return_value=report):
        resp = client.post(f'/api/v1/projects/{board.project_id}/report/generate/', body, format='json')
    assert resp.status_code == 200
    board.refresh_from_db()
    assert resp.json()['final_report'] == board.final_report
    return board


@pytest.mark.django_db
@pytest.mark.usefixtures('_no_outside_calls')
class TestGeneratedReport:
    def test_name_on_the_report_and_the_board_follows(self, auth_client, user_profile, _no_outside_calls):
        report = {'description': 'd', 'i18n': {'ko': {'description': '설'}, 'en': {'description': 'd'}}}
        old = {'persona_type': 'Old Name'}
        board = _generate(auth_client, user_profile, 'Old Name', report, old, regenerate=True)
        stored = board.final_report
        assert stored['persona_type'] == NAME['ko']
        assert stored['i18n']['ko'] == {'description': '설', 'persona_type': NAME['ko']}
        assert stored['i18n']['en'] == {'description': 'd', 'persona_type': NAME['en']}
        assert stored['name_source'] == 'tags'
        assert board.name == NAME['ko']
        _no_outside_calls.assert_called_once_with(['B1'], _arch('wood'))

    def test_english_user_and_no_i18n(self, auth_client, user_profile):
        user_profile.language = 'en'
        user_profile.save(update_fields=['language'])
        board = _generate(auth_client, user_profile, 'Board', {'description': 'd'})
        assert board.final_report['persona_type'] == NAME['en']
        assert 'i18n' not in board.final_report

    def test_a_typed_board_name_stays(self, auth_client, user_profile):
        old = {'persona_type': 'Old Name'}
        board = _generate(auth_client, user_profile, 'Mine', {'description': 'd'}, old, regenerate=True)
        assert board.name == 'Mine'
        assert board.final_report['persona_type'] == NAME['ko']
