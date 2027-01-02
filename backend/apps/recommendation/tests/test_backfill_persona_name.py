"""backfill_persona_name (#642): older reports get the tag-built name."""
from io import BytesIO, StringIO, TextIOWrapper
from unittest.mock import patch

import pytest
from django.core.management import call_command

from apps.recommendation.models import Project

FETCH = 'apps.recommendation.services.persona_name.fetch_name_rows'
ARCH = {'body': 'wood', 'color': None, 'head': None, 'side': None, 'v': 1}
ROWS = {f'B{i}': ('Serene', 'House', []) for i in range(1, 4)}
LIKES = [{'id': 'B1', 'intensity': 1.0}, 'B2', 'B3']
OLD = {
    'persona_type': 'AI Name', 'description': 'd', 'source_signature': 's', 'generation_id': 'g1',
    'i18n': {'ko': {'persona_type': 'AI 이름', 'description': '설'}, 'en': {'persona_type': 'AI Name'}},
}
KO, EN = '고요한 나무집', 'Quiet Wooden House'

pytestmark = pytest.mark.django_db


def _board(profile, name='AI 이름', report=OLD, **kwargs):
    fields = {'liked_ids': LIKES, 'persona_arch': ARCH, **kwargs}
    return Project.objects.create(user=profile, name=name, final_report=report, **fields)


def _fetch():
    return patch(FETCH, side_effect=lambda ids: {b: ROWS[b] for b in ids if b in ROWS})


def _run(*args):
    out = StringIO()
    with _fetch():
        call_command('backfill_persona_name', *args, stdout=out)
    return out.getvalue()


def _state(board):
    return Project.objects.values('name', 'final_report', 'updated_at').get(pk=board.pk)


def test_renames_once_and_keeps_the_rest(user_profile):
    board = _board(user_profile)
    before = _state(board)
    out = _run()
    after = _state(board)
    assert after['name'] == KO
    assert after['updated_at'] == before['updated_at']
    assert after['final_report'] == {
        **OLD, 'persona_type': KO, 'name_source': 'tags',
        'i18n': {'ko': {'persona_type': KO, 'description': '설'}, 'en': {'persona_type': EN}},
    }
    assert 'reports to name: 1' in out and 'board names changed: 1' in out

    with patch.object(Project.objects, 'select_for_update') as lock:
        assert 'reports to name: 0' in _run()
    lock.assert_not_called()
    assert _state(board) == after


def test_typed_name_stays_while_the_report_changes(user_profile):
    board = _board(user_profile, name='Mine')
    out = _run()
    assert _state(board)['name'] == 'Mine'
    assert _state(board)['final_report']['persona_type'] == KO
    assert 'typed or draft names kept: 1' in out


def test_english_owner(user_profile):
    user_profile.language = 'en'
    user_profile.save(update_fields=['language'])
    board = _board(user_profile, name='AI Name')
    _run()
    assert _state(board)['name'] == EN
    assert _state(board)['final_report']['persona_type'] == EN


def test_discovery_draft_name_stays(user_profile):
    board = _board(user_profile, name='discovery_260604_1430')
    _run()
    assert _state(board)['name'] == 'discovery_260604_1430'
    assert _state(board)['final_report']['persona_type'] == KO


@pytest.mark.parametrize('kwargs, line', [
    ({'report': {**OLD, 'name_source': 'tags'}}, 'reports to name: 0'),
    ({'liked_ids': ['GONE']}, 'skipped (no liked building found): 1'),
    ({'liked_ids': []}, 'skipped (no liked building found): 1'),
])
def test_left_alone(user_profile, kwargs, line):
    board = _board(user_profile, **kwargs)
    before = _state(board)
    assert line in _run()
    assert _state(board) == before


def test_all_names_tag_named_boards_again(user_profile):
    stale = {**OLD, 'persona_type': 'Old Tag Name', 'name_source': 'tags', 'i18n': {}}
    board = _board(user_profile, name='Old Tag Name', report=stale)
    _run()
    assert _state(board)['name'] == 'Old Tag Name'
    assert 'board names changed: 1' in _run('--all')
    assert _state(board)['name'] == KO
    assert _state(board)['final_report']['persona_type'] == KO


def test_query_failure_aborts_and_writes_nothing(user_profile):
    board = _board(user_profile)
    before = _state(board)
    with patch(FETCH, side_effect=RuntimeError('buildings down')), pytest.raises(RuntimeError):
        call_command('backfill_persona_name', stdout=StringIO())
    assert _state(board) == before


def test_dry_run_writes_nothing(user_profile):
    board = _board(user_profile)
    _board(user_profile, name='Mine')
    before = _state(board)
    out = _run('--dry-run')
    assert f'AI 이름 -> {KO} | report: {KO}' in out
    assert f'(kept) Mine | report: {KO}' in out
    assert 'board names changed: 1' in out
    assert _state(board) == before


def test_dry_run_on_a_cp949_console(user_profile):
    _board(user_profile, name='Mine \U0001F3E0')
    raw = BytesIO()
    console = TextIOWrapper(raw, encoding='cp949')
    with _fetch():
        call_command('backfill_persona_name', '--dry-run', stdout=console)
    console.flush()
    assert '(kept) Mine ?' in raw.getvalue().decode('cp949')


def test_renamed_meanwhile_is_not_overwritten(user_profile):
    board = _board(user_profile)

    def rename_meanwhile(ids):
        Project.objects.filter(pk=board.pk).update(name='Mine')
        return ROWS

    out = StringIO()
    with patch(FETCH, side_effect=rename_meanwhile):
        call_command('backfill_persona_name', stdout=out)
    assert _state(board)['name'] == 'Mine'
    assert _state(board)['final_report'] == OLD
    assert 'skipped (changed meanwhile): 1' in out.getvalue()
