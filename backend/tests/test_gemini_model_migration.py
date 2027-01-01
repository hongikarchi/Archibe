"""
test_gemini_model_migration.py -- Tests for Gemini 3.1 model migration.

Covers:
  1. settings defaults and env override for GEMINI_TEXT_MODEL / GEMINI_IMAGE_MODEL.
  2. generate_content_with_fallback: primary model used; NotFound triggers fallback.
  3. No assertions remain for the old hardcoded 'gemini-2.5-flash' string.

No real Gemini API calls are made; all SDK interactions are mocked.
"""

import pytest
from unittest.mock import MagicMock
from google.api_core import exceptions as gax_exceptions
from google.genai import errors as genai_errors

from django.test import override_settings


# ---------------------------------------------------------------------------
# 1. settings defaults and env override
# ---------------------------------------------------------------------------

class TestGeminiSettingsDefaults:

    def test_text_model_default(self):
        from django.conf import settings
        assert settings.GEMINI_TEXT_MODEL == 'gemini-3.1-flash-lite'

    def test_image_model_default(self):
        from django.conf import settings
        assert settings.GEMINI_IMAGE_MODEL == 'gemini-3.1-flash-image'

    def test_text_model_fallback_default(self):
        from django.conf import settings
        assert settings.GEMINI_TEXT_MODEL_FALLBACK == 'gemini-2.5-flash'

    def test_text_model_env_override(self):
        with override_settings(GEMINI_TEXT_MODEL='gemini-custom-text'):
            from django.conf import settings
            assert settings.GEMINI_TEXT_MODEL == 'gemini-custom-text'

    def test_image_model_env_override(self):
        with override_settings(GEMINI_IMAGE_MODEL='gemini-custom-image'):
            from django.conf import settings
            assert settings.GEMINI_IMAGE_MODEL == 'gemini-custom-image'


# ---------------------------------------------------------------------------
# 2. generate_content_with_fallback
# ---------------------------------------------------------------------------

class TestGenerateContentWithFallback:

    def _make_mock_response(self):
        r = MagicMock()
        r.text = '{"test": true}'
        return r

    def test_primary_model_used(self):
        """Wrapper passes settings.GEMINI_TEXT_MODEL as the model kwarg."""
        from apps.recommendation.services._gemini import generate_content_with_fallback

        mock_gc = MagicMock(return_value=self._make_mock_response())
        mock_client = MagicMock()
        mock_client.models.generate_content = mock_gc

        with override_settings(
            GEMINI_TEXT_MODEL='gemini-test-primary',
            GEMINI_TEXT_MODEL_FALLBACK='gemini-test-fallback',
        ):
            generate_content_with_fallback(mock_client, contents='hello')

        assert mock_gc.call_count == 1
        assert mock_gc.call_args.kwargs['model'] == 'gemini-test-primary'

    def test_fallback_on_not_found(self, monkeypatch):
        """When primary raises NotFound, wrapper retries with fallback model."""
        from apps.recommendation.services._gemini import generate_content_with_fallback

        call_models = []

        def _fake_gc(**kwargs):
            call_models.append(kwargs.get('model'))
            if kwargs['model'] == 'gemini-test-primary':
                raise gax_exceptions.NotFound('model not found')
            return self._make_mock_response()

        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = _fake_gc
        # Suppress retry sleep
        monkeypatch.setattr('apps.recommendation.services._gemini.time.sleep', lambda _: None)

        with override_settings(
            GEMINI_TEXT_MODEL='gemini-test-primary',
            GEMINI_TEXT_MODEL_FALLBACK='gemini-test-fallback',
        ):
            result = generate_content_with_fallback(mock_client, contents='hello')

        assert 'gemini-test-primary' in call_models
        assert 'gemini-test-fallback' in call_models
        assert result.text == '{"test": true}'

    def test_fallback_on_invalid_argument(self, monkeypatch):
        """When primary raises InvalidArgument, wrapper retries with fallback."""
        from apps.recommendation.services._gemini import generate_content_with_fallback

        called_with = []

        def _fake_gc(**kwargs):
            called_with.append(kwargs.get('model'))
            if kwargs['model'] == 'gemini-test-primary':
                raise gax_exceptions.InvalidArgument('bad model')
            return self._make_mock_response()

        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = _fake_gc
        monkeypatch.setattr('apps.recommendation.services._gemini.time.sleep', lambda _: None)

        with override_settings(
            GEMINI_TEXT_MODEL='gemini-test-primary',
            GEMINI_TEXT_MODEL_FALLBACK='gemini-test-fallback',
        ):
            result = generate_content_with_fallback(mock_client, contents='hello')

        assert result.text == '{"test": true}'
        assert called_with[-1] == 'gemini-test-fallback'

    def test_no_fallback_when_same_model(self, monkeypatch):
        """When primary == fallback, NotFound is re-raised without a second attempt."""
        from apps.recommendation.services._gemini import generate_content_with_fallback

        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = gax_exceptions.NotFound('nope')
        monkeypatch.setattr('apps.recommendation.services._gemini.time.sleep', lambda _: None)

        with override_settings(
            GEMINI_TEXT_MODEL='gemini-same',
            GEMINI_TEXT_MODEL_FALLBACK='gemini-same',
        ):
            with pytest.raises(gax_exceptions.NotFound):
                generate_content_with_fallback(mock_client, contents='hello')

        # Called only once (the single primary attempt)
        assert mock_client.models.generate_content.call_count == 1

    def test_kwargs_forwarded(self):
        """Extra kwargs (contents, config) are passed through to generate_content."""
        from apps.recommendation.services._gemini import generate_content_with_fallback
        from google.genai import types

        captured = {}

        def _fake_gc(**kwargs):
            captured.update(kwargs)
            return self._make_mock_response()

        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = _fake_gc

        cfg = types.GenerateContentConfig(temperature=0.5)

        with override_settings(
            GEMINI_TEXT_MODEL='gemini-test',
            GEMINI_TEXT_MODEL_FALLBACK='gemini-fb',
        ):
            generate_content_with_fallback(mock_client, contents='test', config=cfg)

        assert captured.get('contents') == 'test'
        assert captured.get('config') is cfg

    def test_fallback_on_genai_client_error_404(self, monkeypatch):
        """LIVE google-genai raises errors.ClientError(404) -- NOT gax.NotFound.
        The wrapper must fall back on the REAL production error type (regression
        guard: self-raising gax.NotFound in other tests would not catch a
        wrong-exception-family bug)."""
        from apps.recommendation.services._gemini import generate_content_with_fallback

        call_models = []

        def _fake_gc(**kwargs):
            call_models.append(kwargs.get('model'))
            if kwargs['model'] == 'gemini-test-primary':
                raise genai_errors.ClientError(404, {'error': {'message': 'model not found'}})
            return self._make_mock_response()

        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = _fake_gc
        monkeypatch.setattr('apps.recommendation.services._gemini.time.sleep', lambda _: None)

        with override_settings(
            GEMINI_TEXT_MODEL='gemini-test-primary',
            GEMINI_TEXT_MODEL_FALLBACK='gemini-test-fallback',
        ):
            result = generate_content_with_fallback(mock_client, contents='hello')

        assert call_models[-1] == 'gemini-test-fallback'
        assert result.text == '{"test": true}'

    def test_client_error_429_does_not_trigger_model_fallback(self, monkeypatch):
        """429 rate-limit is transient, not model-unavailable -> no model fallback,
        re-raised after _retry_gemini_call's transient retry."""
        from apps.recommendation.services._gemini import generate_content_with_fallback

        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = genai_errors.ClientError(
            429, {'error': {'message': 'rate limited'}})
        monkeypatch.setattr('apps.recommendation.services._gemini.time.sleep', lambda _: None)

        with override_settings(
            GEMINI_TEXT_MODEL='gemini-test-primary',
            GEMINI_TEXT_MODEL_FALLBACK='gemini-test-fallback',
        ):
            with pytest.raises(genai_errors.ClientError):
                generate_content_with_fallback(mock_client, contents='hello')

        models = [c.kwargs.get('model') for c in mock_client.models.generate_content.call_args_list]
        assert 'gemini-test-fallback' not in models  # 429 never falls back to another model
