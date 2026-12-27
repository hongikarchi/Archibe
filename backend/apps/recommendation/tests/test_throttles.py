"""Throttle configuration tests for recommendation app.

HIGH-THROTTLE-1 (audit 2026-07-17): verify throttle classes are wired to
the three Gemini-calling views and scopes are registered in settings.
"""
import pytest


@pytest.mark.django_db
class TestRecommendationThrottles:

    def test_llm_search_throttle_configured(self):
        """TasteRecognizeView has LLMSearchThrottle; scope registered in settings."""
        from django.conf import settings
        from apps.recommendation.views.taste_start import TasteRecognizeView
        from apps.recommendation.throttles import LLMSearchThrottle
        from rest_framework.throttling import UserRateThrottle

        assert issubclass(LLMSearchThrottle, UserRateThrottle)
        assert LLMSearchThrottle.scope == 'llm_search'
        assert LLMSearchThrottle in TasteRecognizeView.throttle_classes

        rates = settings.REST_FRAMEWORK.get('DEFAULT_THROTTLE_RATES', {})
        assert 'llm_search' in rates, "'llm_search' scope missing from DEFAULT_THROTTLE_RATES"

    def test_taste_recognize_daily_throttle_attached(self):
        """Paid JEV call: per-minute throttle kept, daily cap added."""
        from django.conf import settings
        from apps.recommendation.views.taste_start import TasteRecognizeView
        from apps.recommendation.throttles import LLMSearchThrottle, TasteRecognizeDailyThrottle
        from rest_framework.throttling import UserRateThrottle

        assert issubclass(TasteRecognizeDailyThrottle, UserRateThrottle)
        assert TasteRecognizeDailyThrottle.scope == 'taste_recognize_day'
        assert TasteRecognizeDailyThrottle.rate == '200/day'
        assert LLMSearchThrottle in TasteRecognizeView.throttle_classes
        assert TasteRecognizeDailyThrottle in TasteRecognizeView.throttle_classes
        rates = settings.REST_FRAMEWORK.get('DEFAULT_THROTTLE_RATES', {})
        assert rates.get('taste_recognize_day') == '200/day'

    def test_report_generate_throttle_configured(self):
        """ProjectReportGenerateView has ReportGenerateThrottle; scope registered."""
        from django.conf import settings
        from apps.recommendation.views.reports import ProjectReportGenerateView
        from apps.recommendation.throttles import ReportGenerateThrottle
        from rest_framework.throttling import UserRateThrottle

        assert issubclass(ReportGenerateThrottle, UserRateThrottle)
        assert ReportGenerateThrottle.scope == 'report_generate'
        assert ReportGenerateThrottle in ProjectReportGenerateView.throttle_classes

        rates = settings.REST_FRAMEWORK.get('DEFAULT_THROTTLE_RATES', {})
        assert 'report_generate' in rates, "'report_generate' scope missing from DEFAULT_THROTTLE_RATES"

    def test_report_image_throttle_configured(self):
        """ProjectReportImageView has ReportImageThrottle; scope registered."""
        from django.conf import settings
        from apps.recommendation.views.reports import ProjectReportImageView
        from apps.recommendation.throttles import ReportImageThrottle
        from rest_framework.throttling import UserRateThrottle

        assert issubclass(ReportImageThrottle, UserRateThrottle)
        assert ReportImageThrottle.scope == 'report_image'
        assert ReportImageThrottle in ProjectReportImageView.throttle_classes

        rates = settings.REST_FRAMEWORK.get('DEFAULT_THROTTLE_RATES', {})
        assert 'report_image' in rates, "'report_image' scope missing from DEFAULT_THROTTLE_RATES"

    def test_throttle_scopes_are_unique(self):
        """Three throttle scopes are distinct — no shared DRF cache key collisions."""
        from apps.recommendation.throttles import (
            LLMSearchThrottle, ReportGenerateThrottle, ReportImageThrottle,
        )
        scopes = [LLMSearchThrottle.scope, ReportGenerateThrottle.scope, ReportImageThrottle.scope]
        assert len(scopes) == len(set(scopes)), f"Duplicate scopes: {scopes}"


class TestVisitorAddress:
    """Callers without an account are counted by the address the proxy saw (#490)."""

    @staticmethod
    def _allowed(**meta):
        from django.contrib.auth.models import AnonymousUser
        from rest_framework.request import Request
        from rest_framework.test import APIRequestFactory
        from apps.recommendation.throttles import ArchitectRecommendationsThrottle

        request = Request(APIRequestFactory().get('/', **meta))
        request.user = AnonymousUser()
        return ArchitectRecommendationsThrottle().allow_request(request, None)

    @pytest.fixture(autouse=True)
    def _clear_cache(self):
        from django.core.cache import cache
        cache.clear()
        yield
        cache.clear()

    def test_invented_address_does_not_reset_the_count(self):
        for i in range(30):
            assert self._allowed(HTTP_X_FORWARDED_FOR=f'10.0.0.{i}, 203.0.113.7')
        assert not self._allowed(HTTP_X_FORWARDED_FOR='10.9.9.9, 203.0.113.7')
        assert not self._allowed(HTTP_X_FORWARDED_FOR='203.0.113.7')

    def test_another_visitor_has_a_count_of_their_own(self):
        for _ in range(31):
            self._allowed(HTTP_X_FORWARDED_FOR='203.0.113.7')
        assert self._allowed(HTTP_X_FORWARDED_FOR='198.51.100.4')

    def test_without_a_proxy_the_connection_counts(self):
        for _ in range(30):
            assert self._allowed(REMOTE_ADDR='127.0.0.1')
        assert not self._allowed(REMOTE_ADDR='127.0.0.1')
        assert self._allowed(REMOTE_ADDR='127.0.0.2')
