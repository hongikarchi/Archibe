"""Consent to the terms of service / privacy policy and the age confirmation."""
from django.conf import settings

from .models import ConsentRecord


def consent_error(data):
    """The `detail` code for a request that does not consent properly, else None."""
    if data.get('consent_accepted') is not True:
        return 'consent_required'
    if data.get('age_confirmed') is not True:
        return 'age_required'
    if data.get('consent_policy_version') != settings.CONSENT_POLICY_VERSION:
        return 'policy_outdated'
    return None


def _recorded_kinds(profile):
    return set(
        ConsentRecord.objects
        .filter(user=profile, policy_version=settings.CONSENT_POLICY_VERSION)
        .values_list('kind', flat=True)
    )


def has_current_consent(profile):
    return _recorded_kinds(profile) >= set(ConsentRecord.KINDS)


def record_consent(profile):
    """Add the records still missing for the current version; True when any was added.

    The caller holds a transaction and a lock on the profile row.
    """
    recorded = _recorded_kinds(profile)
    missing = [kind for kind in ConsentRecord.KINDS if kind not in recorded]
    for kind in missing:
        ConsentRecord.objects.create(
            user=profile, kind=kind, policy_version=settings.CONSENT_POLICY_VERSION,
        )
    return bool(missing)
