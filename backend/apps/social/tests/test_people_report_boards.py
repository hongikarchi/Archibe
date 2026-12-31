"""Which boards the feed (/people/) takes: a persona report or a stored image.

final_report is nullable JSON: SQL NULL, JSON null and {} all mean "no report".
"""
import pytest
from django.db.models import JSONField, Value

from apps.recommendation.models import Project
from apps.social.tests.test_board_feed import _client, _ids, _person

FEED = '/api/v1/people/'
REPORT = {'persona_type': 'secret persona', 'description': 'secret description'}

NO_REPORT = {
    'sql-null': None,
    'json-null': Value(None, JSONField()),
    'empty-object': {},
}


def _board(profile, report=None, image=None, **kwargs):
    fields = {'name': 'B', 'visibility': 'public', 'is_temp': False, **kwargs}
    return Project.objects.create(user=profile, final_report=report, report_image=image, **fields)


@pytest.fixture
def viewer(db):
    return _person('viewer')


@pytest.fixture
def owner(db):
    return _person('owner', vec=(1, 0, 0, 0, 0))


@pytest.mark.django_db
def test_the_three_empty_forms_are_stored_differently(owner):
    boards = {form: _board(owner[1], report=value) for form, value in NO_REPORT.items()}
    sql_null = Project.objects.filter(final_report__isnull=True)
    assert [p.pk for p in sql_null] == [boards['sql-null'].pk]
    empty = Project.objects.filter(final_report={})
    assert [p.pk for p in empty] == [boards['empty-object'].pk]


@pytest.mark.django_db
class TestFeedPool:
    @pytest.mark.parametrize('image', [None, ''])
    def test_report_without_image_is_listed(self, viewer, owner, image):
        board = _board(owner[1], report=REPORT, image=image)
        assert _ids(_client(viewer[0]).get(FEED)) == [str(board.pk)]

    @pytest.mark.parametrize('form', NO_REPORT)
    def test_image_without_report_is_listed(self, viewer, owner, form):
        board = _board(owner[1], report=NO_REPORT[form], image='abc')
        assert _ids(_client(viewer[0]).get(FEED)) == [str(board.pk)]

    @pytest.mark.parametrize('image', [None, ''])
    @pytest.mark.parametrize('form', NO_REPORT)
    def test_neither_is_not_listed(self, viewer, owner, form, image):
        _board(owner[1], report=NO_REPORT[form], image=image)
        assert _ids(_client(viewer[0]).get(FEED)) == []

    def test_no_report_content_in_the_response(self, viewer, owner):
        _board(owner[1], report=REPORT)
        response = _client(viewer[0]).get(FEED)
        assert len(response.data['results']) == 1
        assert b'secret' not in response.content

    @pytest.mark.parametrize('gate', [{'visibility': 'private'}, {'is_temp': True}])
    def test_a_report_does_not_open_the_other_gates(self, viewer, owner, gate):
        _board(owner[1], report=REPORT, **gate)
        assert _ids(_client(viewer[0]).get(FEED)) == []

    def test_opt_out_and_block_still_hide_report_boards(self, viewer):
        from apps.messaging.models import Block
        _, hidden = _person('hidden', opt_in=False)
        _, blocked = _person('blocked')
        Block.objects.create(blocker=viewer[1], blocked=blocked)
        _board(hidden, report=REPORT)
        _board(blocked, report=REPORT)
        assert _ids(_client(viewer[0]).get(FEED)) == []

    def test_cached_board_that_lost_its_report_is_dropped(self, viewer, owner):
        board = _board(owner[1], report=REPORT)
        client = _client(viewer[0])
        assert _ids(client.get(FEED)) == [str(board.pk)]
        Project.objects.filter(pk=board.pk).update(final_report={})
        assert _ids(client.get(FEED)) == []


@pytest.mark.django_db
class TestMeDiscoverableByReport:
    @staticmethod
    def _me(user):
        body = _client(user).get(FEED).json()
        return body['me_discoverable'], body['me_hint']

    def test_saved_public_report_board(self, viewer):
        _board(viewer[1], report=REPORT)
        assert self._me(viewer[0]) == (True, None)

    def test_temp_report_board_is_unsaved(self, viewer):
        _board(viewer[1], report=REPORT, is_temp=True)
        assert self._me(viewer[0]) == (False, 'unsaved_board')

    def test_private_report_board_does_not_count(self, viewer):
        _board(viewer[1], report=REPORT, visibility='private')
        assert self._me(viewer[0]) == (False, 'no_public_report_image')

    @pytest.mark.parametrize('form', NO_REPORT)
    def test_board_with_neither_does_not_count(self, viewer, form):
        _board(viewer[1], report=NO_REPORT[form])
        _board(viewer[1], report=NO_REPORT[form], is_temp=True)
        assert self._me(viewer[0]) == (False, 'no_public_report_image')
