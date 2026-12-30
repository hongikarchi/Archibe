"""Account deletion, and removal of the deleted account's stored files.

`delete_account` removes or detaches everything tied to a user in one transaction.
Files cannot be part of that transaction: each one is written down as a
PendingFileDeletion row inside it, deleted after the commit on a background
thread, and the row stays until the storage confirms (`manage.py
purge_personal_data` retries). Objects are only deleted where
settings.ACCOUNT_FILE_DELETION_ENABLED is on: a database copied from production
has the same profile ids, so elsewhere the rows just wait.

A new relation to UserProfile or User needs a line in RELATION_DECISIONS and, when
it is not a plain cascade, code below; a test fails until then.
"""
import logging
import re
import threading
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection, connections, transaction
from django.db.models import F, Q
from django.utils import timezone

from apps.feedback.models import CardReport, QueryReport
from apps.messaging.models import Conversation
from apps.notifications.models import Notification
from apps.recommendation.models import AnalysisSession, Project, SessionEvent
from apps.social.models import Reaction, UserFollow
from apps.works import storage as works_storage
from apps.works.models import Work

from . import storage as avatar_storage
from .authentication import invalidate_user_cache
from .models import PendingFileDeletion, UserProfile
from .storage import delete_avatar_or_raise, own_avatar

logger = logging.getLogger('apps.accounts')

CASCADE = 'cascade'  # goes with the user row
DELETE = 'delete'    # the database would only clear the link: deleted here
DETACH = 'detach'    # the row stays without the link

# Every foreign key / many-to-many that points at User or UserProfile.
RELATION_DECISIONS = {
    'accounts.UserProfile.user': CASCADE,
    'accounts.ConsentRecord.user': CASCADE,
    'accounts.PersonalityProfile.user': CASCADE,
    'accounts.SocialAccount.user': CASCADE,
    'admin.LogEntry.user': CASCADE,
    'admin_dashboard.AdminAuditLog.actor': DETACH,   # admin security log
    'admin_dashboard.ProviderNote.updated_by': DETACH,
    'auth.User_groups.user': CASCADE,
    'auth.User_user_permissions.user': CASCADE,
    'contests.ContestInterest.user': CASCADE,
    'feedback.CardReport.user': DELETE,
    'feedback.QueryReport.user': DELETE,
    'messaging.Block.blocker': CASCADE,
    'messaging.Block.blocked': CASCADE,
    'messaging.Conversation.user_a': DETACH,         # the other person keeps the history
    'messaging.Conversation.user_b': DETACH,
    'messaging.Message.sender': DETACH,
    'messaging.Report.reporter': DETACH,             # kept REPORT_RETENTION_DAYS
    'notifications.KnownDevice.user': CASCADE,
    'notifications.Notification.recipient': CASCADE,
    'notifications.Notification.actor': DELETE,
    'recommendation.AnalysisSession.user': CASCADE,
    'recommendation.Project.user': CASCADE,
    'recommendation.SessionEvent.user': DELETE,
    'social.ArchitectFollow.follower': CASCADE,
    'social.Reaction.user': CASCADE,
    'social.UserFollow.follower': CASCADE,
    'social.UserFollow.following': CASCADE,
    'token_blacklist.OutstandingToken.user': DELETE,
    'works.Work.owner': CASCADE,
}

# Removed from the Django models (messaging 0002) but still a table that holds
# profile ids and greeting text. The ORM cascade no longer reaches it (on
# PostgreSQL its foreign keys were dropped too), so it is cleared with SQL.
_LEGACY_CONTACT_TABLE = 'messaging_contactrequest'

# Network limits for the attempt made right after a deletion.
_CONNECT_TIMEOUT = 2
_READ_TIMEOUT = 3

_WORK_PREFIX_RE = re.compile(r'works/[0-9]+/')
_WORK_KEY_RE = re.compile(r'works/[0-9]+/[^/]+')


def delete_account(profile):
    """Delete the account behind `profile`. Does nothing when it is already gone."""
    with transaction.atomic():
        profile, user = _lock_account(profile)
        if profile is None:
            return

        projects = list(
            Project.objects.filter(user=profile).values_list('project_id', flat=True))
        reacted = list(
            Reaction.objects.filter(user=profile)
            .values_list('project_id', 'project__user_id', 'project__user__user_id'))
        follow_peers = set()
        for follower, following in UserFollow.objects.filter(
            Q(follower=profile) | Q(following=profile)
        ).values_list('follower__user_id', 'following__user_id'):
            follow_peers.update((follower, following))
        follow_peers.discard(user.pk)

        _close_conversations(profile)
        _delete_legacy_contact_requests(profile)
        CardReport.objects.filter(user=profile).delete()
        QueryReport.objects.filter(user=profile).delete()
        SessionEvent.objects.filter(
            Q(user=profile) | Q(session__user=profile) | Q(session__project__user=profile)
        ).delete()
        Notification.objects.filter(
            Q(actor=profile) | Q(payload__project_id__in=[str(pk) for pk in projects])
        ).delete()

        _queue_files(profile)
        # The avatar is queued above. Cleared here so the post_delete signal does
        # not delete it over the network before this transaction has committed.
        UserProfile.objects.filter(pk=profile.pk).update(avatar_url=None)

        from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
        OutstandingToken.objects.filter(user=user).delete()

        profile_pk, user_pk = profile.pk, user.pk
        # Through the ORM, so the reaction / interest counter signals run.
        user.delete()

        def _after_commit():
            _evict_caches(profile_pk, user_pk, projects, reacted, follow_peers)
            if settings.ACCOUNT_FILE_DELETION_ENABLED:
                _in_background(_delete_files_now)

        transaction.on_commit(_after_commit, robust=True)


def _lock_account(profile):
    """Lock the account's rows for this transaction; (None, None) when it is gone.

    First the locks messaging.services.lock_pair also takes (NO KEY: requests that
    are about to finish may still point new rows at this user). Then the rows such
    requests hold while they write. Only then FOR UPDATE on the user and profile,
    after which nothing new can be attached to them. Taking FOR UPDATE at once
    would deadlock with a message or swipe in flight.
    """
    user = User.objects.select_for_update(no_key=True).filter(pk=profile.user_id).first()
    if user is None:
        return None, None
    profile = UserProfile.objects.select_for_update(no_key=True).filter(pk=profile.pk).first()
    if profile is None:
        return None, None
    for queryset in (
        Conversation.objects.filter(Q(user_a=profile) | Q(user_b=profile)),
        AnalysisSession.objects.filter(user=profile),
        Project.objects.filter(user=profile),
    ):
        list(queryset.select_for_update().order_by('pk').values_list('pk', flat=True))
    User.objects.select_for_update().filter(pk=user.pk).values_list('pk').get()
    UserProfile.objects.select_for_update().filter(pk=profile.pk).values_list('pk').get()
    return profile, user


def _close_conversations(profile):
    """Close what the other person keeps; delete what nobody would be left to read."""
    now = timezone.now()
    for conv in Conversation.objects.filter(Q(user_a=profile) | Q(user_b=profile)):
        if conv.other_id(profile) is None:
            conv.delete()
        elif conv.closed_at is None:
            conv.closed_at = now
            conv.save(update_fields=['closed_at'])


def _delete_legacy_contact_requests(profile):
    with connection.cursor() as cursor:
        if _LEGACY_CONTACT_TABLE not in connection.introspection.table_names(cursor):
            return
        cursor.execute(
            f'DELETE FROM {_LEGACY_CONTACT_TABLE} WHERE sender_id = %s OR recipient_id = %s',
            [profile.pk, profile.pk])


def _queue_files(profile):
    """One PendingFileDeletion per stored file of this account."""
    rows = []
    url = profile.avatar_url
    if (url and own_avatar(url)
            and not UserProfile.objects.filter(avatar_url=url).exclude(pk=profile.pk).exists()):
        rows.append(PendingFileDeletion(storage=PendingFileDeletion.STORAGE_AVATAR, key=url))

    prefix = f'works/{profile.pk}/'
    keys = set()
    for r2_keys, cover in Work.objects.filter(owner=profile).values_list('r2_keys', 'cover_r2_key'):
        for key in [*(r2_keys if isinstance(r2_keys, list) else []), cover]:
            # Only this account's own objects: never another owner's key.
            if isinstance(key, str) and key.startswith(prefix) and _WORK_KEY_RE.fullmatch(key):
                keys.add(key)
    # The prefix also covers uploads that were never turned into a Work.
    rows.extend(
        PendingFileDeletion(storage=PendingFileDeletion.STORAGE_WORK, key=key)
        for key in [prefix, *sorted(keys)])
    PendingFileDeletion.objects.bulk_create(rows)


def _evict_caches(profile_pk, user_pk, projects, reacted, follow_peers):
    """Drop cached payloads that name the account or count it."""
    try:
        from apps.recommendation.caches import (
            evict_project_detail, evict_projects_list, evict_user_profile_detail,
        )
        invalidate_user_cache(user_pk)
        cache.delete(f'discovery_centroids:{profile_pk}')
        evict_projects_list(profile_pk)
        for viewed_user_id in {user_pk, *follow_peers}:
            evict_user_profile_detail(viewed_user_id)
        for project_id in projects:
            evict_project_detail(str(project_id))
        for project_id, owner_pk, owner_user_id in reacted:
            evict_project_detail(str(project_id))
            evict_projects_list(owner_pk)
            evict_user_profile_detail(owner_user_id)
    except Exception:
        # Every one of these expires by itself.
        logger.warning('account deletion: cache eviction failed', exc_info=True)


def _in_background(function):
    """Run `function` off the request, on a thread with its own DB connections."""
    def run():
        try:
            function()
        finally:
            connections.close_all()

    thread = threading.Thread(target=run, name='account-file-removal', daemon=True)
    thread.start()
    return thread


def _delete_files_now():
    """Best effort right after the commit; what is left waits for the purge command."""
    try:
        from botocore.config import Config
        process_pending_files(client_config=Config(
            connect_timeout=_CONNECT_TIMEOUT, read_timeout=_READ_TIMEOUT,
            retries={'total_max_attempts': 1},
        ))
    except Exception:
        logger.warning('account deletion: file removal failed', exc_info=True)


def process_pending_files(client_config=None):
    """Try to remove every queued file. Returns (removed, failed); never raises per row.

    Does nothing while ACCOUNT_FILE_DELETION_ENABLED is off.
    """
    if not settings.ACCOUNT_FILE_DELETION_ENABLED:
        return 0, 0
    # One client per storage for the whole run, made when first needed.
    factories = {
        PendingFileDeletion.STORAGE_AVATAR: avatar_storage.make_r2_client,
        PendingFileDeletion.STORAGE_WORK: works_storage._make_s3_client,
    }
    clients = {}

    def client_for(storage):
        if storage not in clients:
            clients[storage] = factories[storage](client_config)
        return clients[storage]

    # Whole-account prefixes first: each removes most of that account's objects.
    # Within both groups the newest first, so the backlog does not come first.
    rows = sorted(
        PendingFileDeletion.objects.order_by('-created_at', 'pk'),
        key=lambda row: not _is_prefix(row))
    removed = failed = 0
    for row in rows:
        try:
            done = _remove(row, client_for)
        except Exception as exc:
            logger.warning('file removal failed: pending=%s %s', row.pk, type(exc).__name__)
            PendingFileDeletion.objects.filter(pk=row.pk).update(
                attempts=F('attempts') + 1,
                last_error=f'{type(exc).__name__}: {exc}'[:300])
            failed += 1
            continue
        if done:
            PendingFileDeletion.objects.filter(pk=row.pk).delete()
            removed += 1
    return removed, failed


def _is_prefix(row):
    return (row.storage == PendingFileDeletion.STORAGE_WORK
            and bool(_WORK_PREFIX_RE.fullmatch(row.key)))


def _remove(row, client_for):
    """Delete the file(s) of one row. True when the row can go; raises on failure."""
    if row.storage == PendingFileDeletion.STORAGE_AVATAR:
        # A picture some profile still shows is not garbage.
        if UserProfile.objects.filter(avatar_url=row.key).exists():
            return True
        target = own_avatar(row.key)
        client = None
        if target and target[0] == 'r2' and settings.AVATAR_R2_ENABLED:
            client = client_for(row.storage)
        delete_avatar_or_raise(row.key, client)
        return True
    if not _is_prefix(row) and not _WORK_KEY_RE.fullmatch(row.key):
        raise ValueError('not a works key')
    if not settings.WORKS_R2_ENABLED:
        raise RuntimeError('works storage is not configured')
    client = client_for(row.storage)
    if not _is_prefix(row):
        client.delete_object(Bucket=settings.R2_WORKS_BUCKET, Key=row.key)
        return True
    _delete_prefix(client, row.key)
    # A signed upload URL given out before the deletion still works for a while:
    # keep the prefix and look once more after it has expired.
    lifetime = timedelta(seconds=works_storage.UPLOAD_URL_SECONDS)
    return row.created_at < timezone.now() - lifetime


def _delete_prefix(client, prefix):
    token = {}
    while True:
        page = client.list_objects_v2(Bucket=settings.R2_WORKS_BUCKET, Prefix=prefix, **token)
        objects = [
            {'Key': item['Key']} for item in page.get('Contents', [])
            if item['Key'].startswith(prefix)
        ]
        if objects:
            answer = client.delete_objects(
                Bucket=settings.R2_WORKS_BUCKET, Delete={'Objects': objects, 'Quiet': True})
            if answer.get('Errors'):
                raise RuntimeError(f"{len(answer['Errors'])} objects were not deleted")
        if not page.get('IsTruncated'):
            return
        token = {'ContinuationToken': page['NextContinuationToken']}
