"""Upload requests: allowed types and sizes, the signed size, hourly limits."""
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest

PRESIGN = '/api/v1/works/presign/'
WEBP = {'file_size': 1024, 'content_type': 'image/webp'}


@pytest.fixture
def storage(settings):
    settings.WORKS_R2_ENABLED = True
    settings.R2_WORKS_BUCKET = 'works-test'
    settings.R2_ENDPOINT_URL = None
    settings.R2_ACCESS_KEY_ID = 'made-up'
    settings.R2_SECRET_ACCESS_KEY = 'made-up'
    settings.R2_REGION = 'ap-northeast-2'


@pytest.mark.django_db
@pytest.mark.parametrize('bad', [
    {**WEBP, 'file_size': size} for size in (None, 0, -1, 1.5, True, '1024', 10 * 1024 * 1024 + 1)
] + [
    {**WEBP, 'content_type': kind} for kind in (None, ['image/webp'], 'image/svg+xml', 'image/heic', 'text/html')
] + [{'content_type': 'image/webp'}, 'text'])
def test_presign_refuses(auth_client, storage, bad):
    assert auth_client.post(PRESIGN, {'files': [WEBP, bad]}, format='json').status_code == 400


@pytest.mark.django_db
def test_presigned_url_signs_type_and_size(auth_client, storage):
    pytest.importorskip('boto3')
    res = auth_client.post(PRESIGN, {'files': [WEBP]}, format='json')
    query = parse_qs(urlparse(res.json()['presign_results'][0]['url']).query)
    assert query['X-Amz-SignedHeaders'] == ['content-length;content-type;host']


@pytest.mark.django_db
def test_presign_hourly_limit(auth_client, storage):
    with patch('apps.works.views.generate_presigned_put', return_value={'url': 'x'}):
        codes = [auth_client.post(PRESIGN, {'files': [WEBP]}, format='json').status_code for _ in range(21)]
    assert codes == [200] * 20 + [429]


@pytest.mark.django_db
def test_new_works_hourly_limit_leaves_reading_open(auth_client):
    codes = [auth_client.post('/api/v1/works/', {}, format='json').status_code for _ in range(21)]
    assert codes == [400] * 20 + [429]
    assert auth_client.get('/api/v1/works/').status_code == 200
