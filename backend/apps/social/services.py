"""Domain helpers for the user-to-user follow (SNS-FOLLOW-1). No HTTP concerns.

`is_guest_account` is the ONLY place in the follow / messaging code that reads
`UserProfile.is_guest` (issue #443 may remove the guest path; then only that
function changes). Every follow decision goes through `can_follow` (`follow_flags` is its bulk form
for lists; both apply the same `_accepts` rule).
"""
from django.conf import settings

from apps.accounts.models import PersonalityProfile
from apps.messaging.services import blocked_profile_ids, is_blocked_between

from .models import UserFollow


def is_guest_account(profile):
    """True for an unverified guest account. The single reader of `is_guest`."""
    return bool(profile.is_guest)


def accepts_new_followers(profile):
    """May `profile` be newly followed?

    False for guests and for users who opted out of discovery
    (PersonalityProfile.discovery_opt_in=False). A user with NO PersonalityProfile
    (assessment not done) CAN be followed. Existing follows are not affected by
    this rule — it only gates creating new ones.
    """
    return _accepts(profile, lambda: _opted_out(user=profile).exists())


def _opted_out(**who):
    return PersonalityProfile.objects.filter(discovery_opt_in=False, **who)


def _accepts(target, opted_out):
    """The target-side rule. `opted_out` is a callable so a guest target costs no query."""
    return not is_guest_account(target) and not opted_out()


def can_follow(me, target):
    """The single follow-creation decision (GET status, POST follow, migrations mirror it)."""
    if me.pk == target.pk:
        return False
    if is_blocked_between(me, target):
        return False
    return accepts_new_followers(target)


def follow_flags(me, targets, blocked_ids=None):
    """Bulk follow state of `me` towards each of `targets`, in a constant number of queries.

    Returns {target.pk: {is_me, is_following, is_followed_by, can_follow}} with the
    meaning of `follow_status` (views_follow.py): `can_follow` is False for self, a
    guest requester, a blocked pair, a guest or opted-out target, and never says why.
    With FOLLOW_ENABLED off, or `me` None, everything but `is_me` is False.
    Pass `blocked_ids` (blocked_profile_ids(me)) if the caller already has it.
    """
    my_pk = None if me is None else me.pk
    flags = {
        t.pk: {
            'is_me': t.pk == my_pk,
            'is_following': False,
            'is_followed_by': False,
            'can_follow': False,
        }
        for t in targets
    }
    if me is None or not flags or not getattr(settings, 'FOLLOW_ENABLED', False):
        return flags

    ids = list(flags)
    following = set(
        UserFollow.objects.filter(follower=me, following_id__in=ids)
        .values_list('following_id', flat=True)
    )
    followers = set(
        UserFollow.objects.filter(following=me, follower_id__in=ids)
        .values_list('follower_id', flat=True)
    )
    if blocked_ids is None:
        blocked_ids = blocked_profile_ids(me)
    opted_out = set(_opted_out(user_id__in=ids).values_list('user_id', flat=True))
    guest_requester = is_guest_account(me)

    for target in targets:
        row = flags[target.pk]
        if row['is_me']:
            continue
        row['is_following'] = target.pk in following
        row['is_followed_by'] = target.pk in followers
        row['can_follow'] = (
            not guest_requester
            and target.pk not in blocked_ids
            and _accepts(target, lambda: target.pk in opted_out)
        )
    return flags


def is_following(a, b):
    """Does `a` follow `b`? (one direction)"""
    return UserFollow.objects.filter(follower=a, following=b).exists()


def follower_count(profile):
    return UserFollow.objects.filter(following=profile).count()


def following_count(profile):
    return UserFollow.objects.filter(follower=profile).count()


def evict_follow_counts_cache(*profiles):
    """Profile-detail payloads embed follower/following counts: drop them for these users."""
    from apps.recommendation.caches import evict_user_profile_detail
    for profile in profiles:
        evict_user_profile_detail(profile.user_id)
