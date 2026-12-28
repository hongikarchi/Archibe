"""IsAdminOperator -- the single admin gate for the whole API (ADMIN-DASH-1).

An admin operator must satisfy ALL of:
  1. authenticated
  2. ``user.is_staff`` (granted out-of-band via ``manage.py grant_admin``)
  3. lowercased ``user.email`` in ``settings.ADMIN_EMAILS`` (env allow-list;
     empty/unset -> nobody)
  4. profile is not a guest (``is_guest`` == "not Google-verified", LOGIN-ONBOARD-1)
  5. a ``SocialAccount(provider='google')`` row exists for the profile

``SocialAccount`` stores no email, so (3) compares the mutable-looking ``User.email``.
That is safe ONLY because no endpoint lets a user set ``User.email`` to an arbitrary
value (audited 2026-12-28; ``tests/test_email_writers.py`` fails on a new writer):
  - ``GuestPromoteView`` and ``LinkEmailView`` change it on an existing user, to the address
    Google verified (``GuestPromoteView`` empties it when Google did not verify it);
  - the first social login creates the user (``_create_social_user``) with the address the
    provider verified, else ``''``. That provider is Google or KAKAO; Naver's is never stored.
    A Kakao-verified address does not make a NEW account an admin: (5) still asks for a Google
    account, and linking one either overwrites the address with Google's or needs Google to
    have verified the same address. But a Kakao login with the verified address of an EXISTING
    account signs into that account (``_get_or_create_user``, branch ii), an admin's included:
    (5) says the account has a Google link, not that this session came from Google;
  - register / guest-login create users with ``email=''``;
  - ``DevLoginView`` and the ``seed_discovery`` command create users with fixed addresses.
No profile/settings serializer writes ``email``. If a future endpoint can change
``User.email``, compare against the Google-sourced email instead (and add it to this note).

Dev-open rule (local servers only): when ``admin_dev_open()`` is True, ANY
authenticated user is an admin operator and checks 2-5 are skipped. This is safe because
a local server is reached only by its own developer, who already holds the dev DB and API
keys in ``backend/.env``. It is double-guarded: ``settings.DEBUG`` must be True AND the app
DB host must be neither the old production host (``PROD_DB_HOST_MARKER``) nor any RDS host
(``RDS_HOST_SUFFIX``), so a mis-set DEBUG on production still fails on the DB-host check.
Django/pytest force DEBUG=False during tests, so the strict path is what tests exercise
unless they opt in via ``settings``.

Denials are logged with ``logger.warning`` ONLY -- never a DB row (the permission
check runs before the throttle, so a DB write here would be a DB-fill vector).

Kept dependency-light (no model imports at module level) so ``accounts`` can import
``is_admin_operator`` without a circular import.
"""
import logging

from django.conf import settings
from rest_framework.permissions import BasePermission

logger = logging.getLogger('apps.admin_dashboard')

# Dev-open is never allowed on these app-DB hosts: the old production host (substring) and
# RDS, where production is now.
PROD_DB_HOST_MARKER = 'broad-hat'
RDS_HOST_SUFFIX = '.rds.amazonaws.com'


def admin_dev_open():
    """True only on a local DEBUG server whose app DB is not the production DB."""
    if not getattr(settings, 'DEBUG', False):
        return False
    host = str(settings.DATABASES.get('default', {}).get('HOST', '') or '').lower()
    return PROD_DB_HOST_MARKER not in host and not host.endswith(RDS_HOST_SUFFIX)


def is_admin_operator(user):
    """Pure predicate shared by IsAdminOperator and the /auth/me/ ``is_admin`` flag."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return False
    if admin_dev_open():
        return True
    if not getattr(user, 'is_staff', False):
        return False
    allow = getattr(settings, 'ADMIN_EMAILS', None) or ()
    email = (getattr(user, 'email', '') or '').strip().lower()
    if not email or email not in allow:
        return False
    # Local import: avoids a circular import with apps.accounts at module load.
    from apps.accounts.models import SocialAccount
    profile = getattr(user, 'profile', None)
    if profile is None or profile.is_guest:
        return False
    return SocialAccount.objects.filter(user=profile, provider='google').exists()


class IsAdminOperator(BasePermission):
    message = 'Admin access required.'

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False  # DRF turns this into 401 (JWT authenticator has a header)
        if is_admin_operator(user):
            return True
        logger.warning('admin access denied: user=%s path=%s', user.pk, request.path)
        return False
