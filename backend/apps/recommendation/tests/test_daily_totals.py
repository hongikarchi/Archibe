"""The daily totals of paid AI calls (services/spend.py)."""
from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
from django.core.cache import cache

from apps.recommendation import services
from apps.recommendation.models import Project
from apps.recommendation.services.spend import DailySpendReached, take
from apps.recommendation.taste_start import jev_client


@pytest.fixture(autouse=True)
def totals(settings):
    cache.clear()
    settings.PAID_CALLS_PER_DAY = {'tags': 1, 'text': 2, 'image': 1}
    yield
    cache.clear()


def test_a_total_ends_with_its_day():
    with patch('apps.recommendation.services.spend.timezone.now') as now:
        now.return_value = datetime(2027, 1, 1, 23)
        take('image')
        with pytest.raises(DailySpendReached):
            take('image')
        now.return_value = datetime(2027, 1, 2, 0)
        take('image')


def test_text_and_images_have_their_own_totals(settings):
    call = MagicMock(return_value='ok')
    for model in (settings.GEMINI_TEXT_MODEL, settings.OPENAI_TEXT_MODEL, settings.OPENAI_IMAGE_MODEL):
        assert services._retry_gemini_call(call, model=model) == 'ok'
    for model in (settings.GEMINI_TEXT_MODEL, settings.GEMINI_IMAGE_MODEL):
        with pytest.raises(DailySpendReached):
            services._retry_gemini_call(call, model=model)
    assert call.call_count == 3


def test_tag_recognition_stops_calling_out(settings):
    settings.TYPESAFE_API_KEY = 'k'
    answer = MagicMock(status_code=200)
    answer.json.return_value = {'answers': {}}
    with patch.object(jev_client.requests, 'post', return_value=answer) as post:
        jev_client.call_jev('concrete', [])
        with pytest.raises(jev_client.JevUnavailable):
            jev_client.call_jev('concrete', [])
    assert post.call_count == 1


@pytest.mark.django_db
def test_report_answers_502_when_the_total_is_used_up(auth_client, user_profile):
    user_profile.is_guest = False
    user_profile.save()
    board = Project.objects.create(user=user_profile, name='Board', liked_ids=['bld_000001'])
    take('text')
    take('text')
    row = {'canonical_bld_id': 'bld_000001', 'name_en': 'House', 'style': 'Modern'}
    call = MagicMock()
    with patch('apps.recommendation.services.generation._fetch_taste_rows', return_value=[row]), \
            patch('apps.recommendation.services._gemini._retry_gemini_call', call), \
            patch('apps.recommendation.services._get_client', return_value=MagicMock()):
        res = auth_client.post(f'/api/v1/projects/{board.project_id}/report/generate/', {}, format='json')
    assert res.status_code == 502
    assert not call.called
