"""Consent for existing accounts, and account deletion."""
import logging

from django.conf import settings
from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.admin_dashboard.permissions import admin_dev_open, is_admin_operator

from ..consent import consent_error, record_consent
from ..deletion import delete_account
from ..models import UserProfile
from ..serializers import UserSerializer
from ..throttling import AccountDeleteThrottle

logger = logging.getLogger('apps.accounts')


def _error(code, status_code=status.HTTP_400_BAD_REQUEST):
    return Response({'detail': code}, status=status_code)


def _body(request):
    """The request body as a mapping; a JSON list or string counts as empty."""
    return request.data if hasattr(request.data, 'get') else {}


class ConsentView(APIView):
    """POST /api/v1/auth/consent/ - an onboarded account accepts the current policy.

    Body: {consent_accepted: true, age_confirmed: true, consent_policy_version}
    200 UserSerializer; 400 consent_required | age_required | policy_outdated;
    409 onboarding_required.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        profile = getattr(request.user, 'profile', None)
        if profile is None:
            return _error('Profile not found', status.HTTP_404_NOT_FOUND)
        with transaction.atomic():
            profile = UserProfile.objects.select_for_update(no_key=True).get(pk=profile.pk)
            if profile.consent_accepted_at is None:
                return _error('onboarding_required', status.HTTP_409_CONFLICT)
            error = consent_error(_body(request))
            if error:
                return _error(error)
            if record_consent(profile):
                profile.consent_accepted_at = timezone.now()
                profile.consent_policy_version = settings.CONSENT_POLICY_VERSION
                profile.save(update_fields=['consent_accepted_at', 'consent_policy_version', 'updated_at'])
        return Response(UserSerializer(profile).data)


class AccountDeleteView(APIView):
    """POST /api/v1/auth/account/delete/ {confirm: true, current_password?} -> 204.

    400 confirm_required | password_invalid; 403 admin_account.
    """
    permission_classes = [IsAuthenticated]
    throttle_classes = [AccountDeleteThrottle]

    def post(self, request):
        # A fresh row: request.user may come from the authentication cache.
        user = User.objects.filter(pk=request.user.pk).first()
        profile = UserProfile.objects.filter(user=user).first() if user else None
        if profile is None:
            return _error('Profile not found', status.HTTP_404_NOT_FOUND)
        data = _body(request)
        if data.get('confirm') is not True:
            return _error('confirm_required')
        if user.has_usable_password():
            password = data.get('current_password')
            if not isinstance(password, str) or not password or not user.check_password(password):
                return _error('password_invalid')
        # admin_dev_open() (local servers only) makes everyone an operator; it must
        # not stop a developer's ordinary account from being deleted.
        if user.is_staff or user.is_superuser or (not admin_dev_open() and is_admin_operator(user)):
            return _error('admin_account', status.HTTP_403_FORBIDDEN)
        profile_pk = profile.pk
        delete_account(profile)
        logger.info('Account deleted: profile=%s', profile_pk)
        return Response(status=status.HTTP_204_NO_CONTENT)
