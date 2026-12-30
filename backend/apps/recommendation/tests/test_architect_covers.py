"""The architect views show the same cover as the rest of the app (issue #602)."""
import pytest

from apps.recommendation.models import Project
from apps.recommendation.tests.cover_fake import ARCHITECT, COVERS, building_with_covers

NO_COVER = (None, None, '')


@pytest.mark.parametrize('display, default, shown', [*COVERS, NO_COVER])
def test_recommended_architects_cover(auth_client, user_profile, display, default, shown):
    project = Project.objects.create(user=user_profile, name='Board', liked_ids=['bld_2'])
    with building_with_covers(display, default):
        response = auth_client.get(f'/api/v1/projects/{project.project_id}/recommended_architects/')
    assert response.status_code == 200
    assert response.json()[0]['buildings'][0]['image_url'] == shown


@pytest.mark.parametrize('display, default, shown', [*COVERS, NO_COVER])
def test_architect_detail_cover(auth_client, display, default, shown):
    with building_with_covers(display, default):
        response = auth_client.get(f'/api/v1/architects/{ARCHITECT}/')
    assert response.status_code == 200
    assert response.json()['buildings'][0]['image_url'] == shown
