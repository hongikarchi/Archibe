"""The followed architects show the same cover as the rest of the app (issue #602)."""
import pytest

from apps.recommendation.tests.cover_fake import ARCHITECT, COVERS, building_with_covers
from apps.social.models import ArchitectFollow

NO_COVER = (None, None, None)


@pytest.mark.parametrize('display, default, shown', [*COVERS, NO_COVER])
def test_saved_studios_cover(auth_client_a, user_a, display, default, shown):
    user, profile = user_a
    ArchitectFollow.objects.create(follower=profile, architect_id=ARCHITECT)
    with building_with_covers(display, default):
        response = auth_client_a.get(f'/api/v1/users/{user.pk}/saved_studios/')
    assert response.status_code == 200
    assert response.json()[0]['cover_image_url'] == shown
