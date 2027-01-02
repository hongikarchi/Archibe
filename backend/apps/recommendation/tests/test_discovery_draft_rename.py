"""
test_discovery_draft_rename.py -- issue #446: a discovery draft renamed by its
persona report keeps collecting the likes sent with its id.
"""
import pytest
from unittest.mock import MagicMock, patch

from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.recommendation.discovery_feed import (
    create_discovery_draft, get_discovery_draft,
)
from apps.recommendation.draft_name import is_discovery_draft_name
from apps.recommendation.models import Project

FIRST = {'persona_type': 'First Name'}
SECOND = {'persona_type': 'Second Name'}

pytestmark = pytest.mark.usefixtures('mocked_report_keeps_its_name')


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _like(client, bld_id, draft_id=None):
    body = {'canonical_bld_id': bld_id, 'action': 'like'}
    if draft_id is not None:
        body['draft_id'] = str(draft_id)
    cursor = MagicMock()
    cursor.__enter__ = lambda s: s
    cursor.__exit__ = MagicMock(return_value=False)
    cursor.fetchone.return_value = (1,)
    with patch('apps.recommendation.views.discovery._dj_connections') as conns:
        conns.__getitem__.return_value.cursor.return_value = cursor
        res = client.post('/api/v1/discovery/feedback/', body, format='json')
    assert res.status_code == 200
    return res.json()


def _report(client, project_id, report, regenerate=False):
    with patch('apps.recommendation.services.generate_persona_report',
               side_effect=lambda *a, **k: dict(report)), \
         patch('apps.recommendation.views.reports.compute_axis_scores', return_value={'form': 0.1}):
        res = client.post(f'/api/v1/projects/{project_id}/report/generate/',
                          {'regenerate': regenerate}, format='json')
    assert res.status_code == 200


def _liked(project):
    project.refresh_from_db()
    return [entry['id'] for entry in project.liked_ids]


@pytest.mark.django_db
class TestLikesAfterReportRename:

    def test_like_stays_on_the_renamed_board(self, auth_client, user_profile):
        draft_id = _like(auth_client, 'bld_000001')['draft_id']
        _report(auth_client, draft_id, FIRST)
        board = Project.objects.get(project_id=draft_id)
        assert board.name == 'First Name'   # the rename itself stays as it was

        assert _like(auth_client, 'bld_000002', draft_id)['draft_id'] == draft_id
        assert _liked(board) == ['bld_000001', 'bld_000002']
        assert board.name == 'First Name'
        assert Project.objects.filter(user=user_profile).count() == 1

    def test_like_stays_after_a_second_report(self, auth_client, user_profile):
        draft_id = _like(auth_client, 'bld_000001')['draft_id']
        _report(auth_client, draft_id, FIRST)
        _report(auth_client, draft_id, SECOND, regenerate=True)
        board = Project.objects.get(project_id=draft_id)
        assert board.name == 'Second Name'

        assert _like(auth_client, 'bld_000002', draft_id)['draft_id'] == draft_id
        assert _liked(board) == ['bld_000001', 'bld_000002']
        assert Project.objects.filter(user=user_profile).count() == 1

    def test_viewers_do_not_learn_where_the_board_came_from(self, auth_client, user_profile, other_profile):
        draft_id = _like(auth_client, 'bld_000001')['draft_id']
        _report(auth_client, draft_id, FIRST)
        viewer = APIClient()
        viewer.force_authenticate(other_profile.user)
        seen = viewer.get(f'/api/v1/projects/{draft_id}/').json()['final_report']
        assert seen == FIRST


@pytest.mark.django_db
class TestOtherBoardsStayClosed:

    def _refused(self, client, profile, board):
        """The like lands on a new draft; `board` is untouched."""
        before = _liked(board)
        answer = _like(client, 'bld_000009', board.project_id)
        assert answer['draft_id'] != str(board.project_id)
        assert _liked(board) == before
        new = Project.objects.get(project_id=answer['draft_id'])
        assert new.user == profile
        assert is_discovery_draft_name(new.name)

    def test_renamed_draft_of_someone_else(self, auth_client, user_profile, other_profile):
        other = APIClient()
        token = RefreshToken.for_user(other_profile.user).access_token
        other.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        draft_id = _like(other, 'bld_000001')['draft_id']
        _report(other, draft_id, FIRST)
        self._refused(auth_client, user_profile, Project.objects.get(project_id=draft_id))

    def test_other_board_renamed_by_its_report(self, auth_client, user_profile):
        """A report that follows the persona name does not make a board a draft."""
        board = Project.objects.create(
            user=user_profile, name='First Name', final_report=FIRST,
            liked_ids=[{'id': 'bld_000001', 'intensity': 1.0}],
        )
        _report(auth_client, board.project_id, SECOND, regenerate=True)
        board.refresh_from_db()
        assert board.name == 'Second Name'
        self._refused(auth_client, user_profile, board)

    def test_draft_the_user_renamed_before_its_report(self, auth_client, user_profile):
        board = create_discovery_draft(user_profile)
        board.name = 'My Board'
        board.liked_ids = [{'id': 'bld_000001', 'intensity': 1.0}]
        board.save()
        _report(auth_client, board.project_id, FIRST)
        self._refused(auth_client, user_profile, board)

    @pytest.mark.parametrize('report', [
        None, {}, FIRST, 'text', [],
        {'generation_id': None}, {'generation_id': 5}, {'generation_id': 'a1b2'},
    ])
    def test_reports_without_the_mark(self, user_profile, report):
        board = Project.objects.create(user=user_profile, name='First Name', final_report=report)
        assert get_discovery_draft(user_profile, board.project_id) is None
