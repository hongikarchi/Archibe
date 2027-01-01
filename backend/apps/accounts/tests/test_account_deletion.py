"""POST /auth/account/delete/: every table, the files, the tokens."""
import threading
from datetime import timedelta
from io import StringIO
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from django.apps import apps as django_apps
from django.contrib.admin.models import ADDITION, LogEntry
from django.contrib.auth.models import Group, Permission, User
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.db import connection, models
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts import deletion
from apps.accounts.models import (
    ConsentRecord, PendingFileDeletion, PersonalityProfile, SocialAccount, UserProfile,
)
from apps.accounts.views.auth import _get_or_create_user
from apps.admin_dashboard.models import AdminAuditLog, ProviderNote
from apps.contests.models import Contest, ContestInterest
from apps.feedback.models import CardReport, QueryReport
from apps.messaging.models import Block, Conversation, Message, Report
from apps.messaging.services import pair
from apps.notifications.models import KnownDevice, Notification
from apps.recommendation.models import AnalysisSession, Project, SessionEvent, SwipeEvent
from apps.social.models import ArchitectFollow, Reaction, UserFollow
from apps.works.models import Work

DELETE = '/api/v1/auth/account/delete/'
# Taken at import, before the root conftest makes it run inline.
REAL_IN_BACKGROUND = deletion._in_background
AVATAR_BASE = 'https://pictures.example.com'
AVATAR_KEY = 'avatars/' + 'a' * 32 + '.webp'


@pytest.fixture(autouse=True)
def _flags(settings):
    settings.MESSAGING_ENABLED = True
    settings.FOLLOW_ENABLED = True
    settings.WORKS_R2_ENABLED = True
    settings.AVATAR_R2_ENABLED = True
    settings.AVATAR_PUBLIC_BASE_URL = AVATAR_BASE
    settings.ACCOUNT_FILE_DELETION_ENABLED = True


@pytest.fixture(autouse=True)
def storage(monkeypatch):
    """Stand-ins for both storage clients; nothing leaves the process."""
    works = MagicMock()
    works.list_objects_v2.return_value = {'Contents': [], 'IsTruncated': False}
    works.delete_objects.return_value = {}
    avatar = MagicMock()
    monkeypatch.setattr('apps.works.storage._make_s3_client', lambda config=None: works)
    monkeypatch.setattr('apps.accounts.storage.make_r2_client', lambda config=None: MagicMock())
    monkeypatch.setattr('apps.accounts.storage._delete_r2',
                        lambda key, client=None: avatar(key))
    return SimpleNamespace(works=works, avatar=avatar)


def account(name, password=None, **fields):
    user = User.objects.create_user(username=name, email=f'{name}@example.com', password=password)
    fields.setdefault('display_name', name)
    fields.setdefault('handle', name)
    return UserProfile.objects.create(user=user, **fields)


def client_for(profile):
    refresh = RefreshToken.for_user(profile.user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
    client.refresh_token = str(refresh)
    return client


def conversation(a, b, *senders):
    lo, hi = pair(a, b)
    conv = Conversation.objects.create(user_a=lo, user_b=hi, last_message_at=timezone.now())
    for sender in senders:
        Message.objects.create(conversation=conv, sender=sender, body=f'from {sender.handle}')
    return conv


def delete(profile, django_capture_on_commit_callbacks, body=None, client=None):
    client = client or client_for(profile)
    with django_capture_on_commit_callbacks(execute=True):
        return client.post(DELETE, {'confirm': True} if body is None else body, format='json')


def rows_pointing_at(label, user_pk, profile_pk):
    app_label, model_name, field_name = label.split('.')
    model = django_apps.get_model(app_label, model_name)
    field = model._meta.get_field(field_name)
    pk = user_pk if field.related_model is User else profile_pk
    return model._default_manager.filter(**{field_name: pk}).count()


def seed_everything(me, other, older):
    """At least one row of every relation to `me`, plus rows of others that must survive.

    `older` was created before `me`, so `me` is user_b of their conversation and
    user_a of the one with `other`.
    """
    user = me.user
    PersonalityProfile.objects.create(
        user=me, axis_1=0, axis_2=0, axis_3=0, axis_4=0, axis_5=0, type_code='CLON')
    SocialAccount.objects.create(user=me, provider='google', provider_id='g-1')
    ConsentRecord.objects.create(user=me, kind='terms', policy_version='2.0')
    content_type = ContentType.objects.get_for_model(User)
    LogEntry.objects.create(user=user, content_type=content_type, action_flag=ADDITION, object_repr='x')
    AdminAuditLog.objects.create(actor=user, action='dashboard_open')
    ProviderNote.objects.create(provider='p', updated_by=user)
    user.groups.add(Group.objects.create(name='g'))
    user.user_permissions.add(Permission.objects.first())

    mine = Project.objects.create(user=me, name='my board')
    theirs = Project.objects.create(user=other, name='their board')
    session = AnalysisSession.objects.create(user=me, project=mine)
    SwipeEvent.objects.create(session=session, canonical_bld_id='bld_000001', action='like',
                              idempotency_key='k')
    SessionEvent.objects.create(user=me, session=session, event_type='swipe')
    SessionEvent.objects.create(user=None, session=session, event_type='swipe')
    SessionEvent.objects.create(user=me, session=None, event_type='image_load')
    their_session = AnalysisSession.objects.create(user=other, project=theirs)
    SessionEvent.objects.create(user=other, session=their_session, event_type='swipe')

    report = dict(round_key='r1', query_text='q', source='jev', language='ko')
    CardReport.objects.create(user=me, canonical_bld_id='bld_000001', card_rank=1, hit=1, total=1, **report)
    QueryReport.objects.create(user=me, **report)
    QueryReport.objects.create(user=other, **report)

    contest = Contest.objects.create(title='c', submission_deadline=timezone.now() + timedelta(days=9))
    ContestInterest.objects.create(user=me, contest=contest)
    ContestInterest.objects.create(user=other, contest=contest)
    Reaction.objects.create(user=me, project=theirs)
    Reaction.objects.create(user=other, project=theirs)
    Reaction.objects.create(user=other, project=mine)

    UserFollow.objects.create(follower=me, following=other)
    UserFollow.objects.create(follower=other, following=me)
    ArchitectFollow.objects.create(follower=me, architect_id='arch_000001')
    third = account('third')
    fourth = account('fourth')
    Block.objects.create(blocker=me, blocked=third)
    Block.objects.create(blocker=fourth, blocked=me)

    KnownDevice.objects.create(user=me, ua_hash='h')
    Notification.objects.create(recipient=me, actor=other, type='reaction', category='social',
                                payload={'project_id': str(mine.pk), 'project_title': mine.name})
    Notification.objects.create(recipient=other, actor=me, type='reaction', category='social',
                                payload={'project_id': str(theirs.pk), 'project_title': theirs.name})
    # A payload naming my board in someone else's inbox, with no actor left to find it by.
    Notification.objects.create(recipient=other, actor=None, type='reaction', category='social',
                                payload={'project_id': str(mine.pk), 'project_title': mine.name})
    Notification.objects.create(recipient=other, type='new_login', category='security')

    Work.objects.create(owner=me, upload_id='usr_1', title='w', program='office',
                        r2_keys=[f'works/{me.pk}/1_cover.jpg', f'works/{me.pk}/2_gallery_1.jpg'],
                        cover_r2_key=f'works/{me.pk}/1_cover.jpg')
    conv = conversation(me, other, me, other)
    older_conv = conversation(older, me, older)
    Report.objects.create(reporter=me, target_type='user', target_id=str(other.user_id), reason='spam')
    with connection.cursor() as cursor:
        cursor.execute(
            'INSERT INTO messaging_contactrequest (greeting, status, created_at, sender_id, recipient_id) '
            "VALUES ('hello', 'pending', %s, %s, %s)", [timezone.now(), me.pk, other.pk])
    return SimpleNamespace(mine=mine, theirs=theirs, contest=contest, conv=conv, older_conv=older_conv)


# -- Every relation has a decision ---------------------------------------------

def _relations_to_accounts():
    found = {}
    for model in django_apps.get_models(include_auto_created=True):
        for field in model._meta.local_fields + model._meta.local_many_to_many:
            if not field.is_relation or field.related_model not in (User, UserProfile):
                continue
            # A many-to-many without its own model appears through the auto-created one.
            if isinstance(field, models.ManyToManyField):
                continue
            found[f'{model._meta.app_label}.{model.__name__}.{field.name}'] = field
    return found


def test_every_relation_to_an_account_has_a_decision():
    """A new relation to User / UserProfile: decide in deletion.py what deletion does with it."""
    assert set(_relations_to_accounts()) == set(deletion.RELATION_DECISIONS)


def test_many_to_many_with_own_model_is_covered_by_that_model():
    for model in django_apps.get_models():
        for field in model._meta.local_many_to_many:
            if field.related_model in (User, UserProfile):
                through = field.remote_field.through
                assert any(f.related_model in (User, UserProfile) for f in through._meta.local_fields)


def test_decisions_fit_the_database_rules():
    for label, field in _relations_to_accounts().items():
        decision = deletion.RELATION_DECISIONS[label]
        if decision == deletion.CASCADE:
            assert field.remote_field.on_delete is models.CASCADE, label
        else:
            assert field.remote_field.on_delete is models.SET_NULL, label


# -- The request ----------------------------------------------------------------

@pytest.mark.django_db
class TestRefusals:
    @pytest.mark.parametrize('body', [{}, {'confirm': False}, {'confirm': 'true'}, {'confirm': 1}, [True]])
    def test_confirm_required(self, body, django_capture_on_commit_callbacks):
        me = account('me')
        response = delete(me, django_capture_on_commit_callbacks, body=body)
        assert (response.status_code, response.data['detail']) == (400, 'confirm_required')
        assert UserProfile.objects.filter(pk=me.pk).exists()

    @pytest.mark.parametrize('extra', [
        {}, {'current_password': ''}, {'current_password': 'wrong'}, {'current_password': 12345},
        {'current_password': ['Secur3P@ssw0rd!']},
    ])
    def test_password_invalid(self, extra, django_capture_on_commit_callbacks):
        me = account('me', password='Secur3P@ssw0rd!')
        response = delete(me, django_capture_on_commit_callbacks, body={'confirm': True, **extra})
        assert (response.status_code, response.data['detail']) == (400, 'password_invalid')
        assert UserProfile.objects.filter(pk=me.pk).exists()

    def test_password_path(self, django_capture_on_commit_callbacks):
        me = account('me', password='Secur3P@ssw0rd!')
        response = delete(me, django_capture_on_commit_callbacks,
                          body={'confirm': True, 'current_password': 'Secur3P@ssw0rd!'})
        assert response.status_code == 204
        assert not User.objects.filter(username='me').exists()

    @pytest.mark.parametrize('flag', ['is_staff', 'is_superuser'])
    def test_admin_account(self, flag, django_capture_on_commit_callbacks):
        me = account('me')
        client = client_for(me)
        User.objects.filter(pk=me.user_id).update(**{flag: True})
        response = delete(me, django_capture_on_commit_callbacks, client=client)
        assert (response.status_code, response.data['detail']) == (403, 'admin_account')
        assert UserProfile.objects.filter(pk=me.pk).exists()

    def test_admin_operator(self, monkeypatch, django_capture_on_commit_callbacks):
        monkeypatch.setattr('apps.accounts.views.account.admin_dev_open', lambda: False)
        monkeypatch.setattr('apps.accounts.views.account.is_admin_operator', lambda user: True)
        response = delete(account('me'), django_capture_on_commit_callbacks)
        assert (response.status_code, response.data['detail']) == (403, 'admin_account')

    def test_local_dev_open_does_not_block_an_ordinary_account(
            self, monkeypatch, django_capture_on_commit_callbacks):
        monkeypatch.setattr('apps.accounts.views.account.admin_dev_open', lambda: True)
        monkeypatch.setattr('apps.accounts.views.account.is_admin_operator', lambda user: True)
        assert delete(account('me'), django_capture_on_commit_callbacks).status_code == 204

    def test_guest_may_delete(self, django_capture_on_commit_callbacks):
        assert delete(account('me', is_guest=True), django_capture_on_commit_callbacks).status_code == 204

    def test_anonymous(self):
        assert APIClient().post(DELETE, {'confirm': True}, format='json').status_code == 401

    def test_throttled_after_five(self):
        client = client_for(account('me'))
        codes = [client.post(DELETE, {}, format='json').status_code for _ in range(6)]
        assert codes == [400] * 5 + [429]


@pytest.mark.django_db
class TestEverything:
    def test_every_table(self, django_capture_on_commit_callbacks):
        older, me, other = account('older'), account('me'), account('other')
        seeded = seed_everything(me, other, older)
        client = client_for(me)
        BlacklistedToken.objects.create(token=OutstandingToken.objects.get(user=me.user))
        user_pk, profile_pk = me.user_id, me.pk
        for label in deletion.RELATION_DECISIONS:
            if label != 'accounts.UserProfile.user':
                assert rows_pointing_at(label, user_pk, profile_pk), f'seed misses {label}'

        assert delete(me, django_capture_on_commit_callbacks, client=client).status_code == 204

        for label in deletion.RELATION_DECISIONS:
            assert rows_pointing_at(label, user_pk, profile_pk) == 0, label
        assert not User.objects.filter(pk=user_pk).exists()
        assert not UserProfile.objects.filter(pk=profile_pk).exists()
        assert BlacklistedToken.objects.count() == 0
        assert not OutstandingToken.objects.filter(token__contains=client.refresh_token).exists()
        for model in (PersonalityProfile, SocialAccount, ConsentRecord, CardReport, SwipeEvent, KnownDevice,
                      Block, UserFollow, ArchitectFollow, Work):
            assert model.objects.count() == 0, model.__name__
        assert list(QueryReport.objects.values_list('user_id', flat=True)) == [other.pk]
        assert list(Project.objects.values_list('name', flat=True)) == ['their board']
        assert AnalysisSession.objects.count() == 1
        assert list(SessionEvent.objects.values_list('user_id', flat=True)) == [other.pk]
        # only the other person's own security notice is left
        assert list(Notification.objects.values_list('type', flat=True)) == ['new_login']
        with connection.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM messaging_contactrequest')
            assert cursor.fetchone()[0] == 0

        seeded.theirs.refresh_from_db()
        seeded.contest.refresh_from_db()
        assert seeded.theirs.reaction_count == 1
        assert seeded.contest.interest_count == 1

        report = Report.objects.get()
        assert report.reporter_id is None and report.reason == 'spam'
        seeded.conv.refresh_from_db()
        assert seeded.conv.closed_at is not None
        assert list(Message.objects.order_by('id').values_list('sender_id', 'body')) == [
            (None, 'from me'), (other.pk, 'from other'), (older.pk, 'from older')]
        seeded.older_conv.refresh_from_db()
        assert (seeded.older_conv.user_a_id, seeded.older_conv.user_b_id) == (older.pk, None)
        assert seeded.older_conv.closed_at is not None
        assert (seeded.conv.user_a_id, seeded.conv.user_b_id) == (None, other.pk)
        assert AdminAuditLog.objects.get().actor_id is None
        assert ProviderNote.objects.get().updated_by_id is None

    def test_one_transaction(self, monkeypatch, storage, django_capture_on_commit_callbacks):
        older = account('older')
        me, other = account('me', avatar_url=f'{AVATAR_BASE}/{AVATAR_KEY}'), account('other')
        seed_everything(me, other, older)
        RefreshToken.for_user(me.user)

        def boom(self, *args, **kwargs):
            raise RuntimeError('boom')
        monkeypatch.setattr(User, 'delete', boom)
        with django_capture_on_commit_callbacks(execute=True) as callbacks:
            with pytest.raises(RuntimeError):
                deletion.delete_account(me)
        assert callbacks == []
        for label in deletion.RELATION_DECISIONS:
            if label != 'accounts.UserProfile.user':
                assert rows_pointing_at(label, me.user_id, me.pk), label
        assert PendingFileDeletion.objects.count() == 0
        me.refresh_from_db()
        assert me.avatar_url
        assert not Conversation.objects.exclude(closed_at=None).exists()
        storage.avatar.assert_not_called()
        storage.works.delete_object.assert_not_called()

    def test_twice_is_harmless(self, django_capture_on_commit_callbacks):
        me = account('me')
        with django_capture_on_commit_callbacks(execute=True):
            deletion.delete_account(me)
            deletion.delete_account(me)


@pytest.mark.django_db
class TestTheOtherPerson:
    def test_keeps_the_history(self, django_capture_on_commit_callbacks):
        me, other = account('me'), account('other')
        conv = conversation(me, other, me, other)
        theirs = client_for(other)
        assert theirs.get('/api/v1/messages/unread-count/').data['count'] == 1
        delete(me, django_capture_on_commit_callbacks)

        inbox = theirs.get('/api/v1/conversations/')
        assert inbox.status_code == 200
        (row,) = inbox.data['results']
        assert row['other'] == {'user_id': None, 'display_name': '', 'handle': None,
                                'avatar_url': '', 'deleted': True}
        assert row['closed'] is True and row['unread_count'] == 0

        url = f'/api/v1/conversations/{conv.pk}/messages/'
        messages = theirs.get(url)
        assert messages.status_code == 200 and messages.data['closed'] is True
        assert [(m['sender_id'], m['is_mine'], m['body']) for m in messages.data['results']] == [
            (None, False, 'from me'), (other.user_id, True, 'from other')]
        sent = theirs.post(url, {'body': 'hi'}, format='json')
        assert (sent.status_code, sent.data['detail']) == (403, 'conversation_closed')
        assert theirs.post(f'/api/v1/conversations/{conv.pk}/read/').status_code == 200
        assert theirs.get('/api/v1/messages/unread-count/').data['count'] == 0
        reported = theirs.post('/api/v1/reports/', {
            'target_type': 'message', 'target_id': str(Message.objects.first().pk)}, format='json')
        assert reported.status_code == 201

    def test_a_live_peer_is_not_marked_deleted(self):
        me, other = account('me'), account('other')
        conversation(me, other, me)
        (row,) = client_for(other).get('/api/v1/conversations/').data['results']
        assert row['other']['deleted'] is False and row['closed'] is False

    def test_a_missing_side_counts_as_closed_even_without_closed_at(self):
        """Removed some other way (Django admin, a script): still read only."""
        me, other = account('me'), account('other')
        conv = conversation(me, other, me)
        me.user.delete()
        theirs = client_for(other)
        assert theirs.get('/api/v1/messages/unread-count/').data['count'] == 0
        (row,) = theirs.get('/api/v1/conversations/').data['results']
        assert row['closed'] is True and row['other']['deleted'] is True
        sent = theirs.post(f'/api/v1/conversations/{conv.pk}/messages/', {'body': 'x'}, format='json')
        assert sent.status_code == 403

    def test_both_gone_removes_the_conversation(self, django_capture_on_commit_callbacks):
        me, other = account('me'), account('other')
        conversation(me, other, me, other)
        delete(me, django_capture_on_commit_callbacks)
        assert Conversation.objects.count() == 1
        delete(other, django_capture_on_commit_callbacks)
        assert Conversation.objects.count() == 0 and Message.objects.count() == 0


@pytest.mark.django_db
class TestAfterwards:
    def test_tokens_stop_working(self, django_capture_on_commit_callbacks):
        me = account('me')
        client = client_for(me)
        assert client.get('/api/v1/auth/me/').status_code == 200  # now cached
        delete(me, django_capture_on_commit_callbacks, client=client)
        assert client.get('/api/v1/auth/me/').status_code == 401
        refreshed = APIClient().post(
            '/api/v1/auth/token/refresh/', {'refresh': client.refresh_token}, format='json')
        assert refreshed.status_code == 401
        assert OutstandingToken.objects.count() == 0

    def test_rotated_token_that_was_never_recorded(self, django_capture_on_commit_callbacks):
        me = account('me')
        first = str(RefreshToken.for_user(me.user))
        second = APIClient().post(
            '/api/v1/auth/token/refresh/', {'refresh': first}, format='json').data['refresh']
        delete(me, django_capture_on_commit_callbacks)
        response = APIClient().post('/api/v1/auth/token/refresh/', {'refresh': second}, format='json')
        assert response.status_code == 401
        assert OutstandingToken.objects.count() == 0

    def test_inactive_user_gets_no_token(self):
        me = account('me')
        token = str(RefreshToken.for_user(me.user))
        User.objects.filter(pk=me.user_id).update(is_active=False)
        response = APIClient().post('/api/v1/auth/token/refresh/', {'refresh': token}, format='json')
        assert response.status_code == 401
        assert BlacklistedToken.objects.count() == 0

    def test_same_provider_id_signs_up_again(self, django_capture_on_commit_callbacks):
        args = ('google', 'g-9', 'me@example.com', 'me', '')
        first = _get_or_create_user(*args, email_verified=True)
        delete(first, django_capture_on_commit_callbacks)
        again = _get_or_create_user(*args, email_verified=True)
        assert again.pk != first.pk and again.consent_accepted_at is None

    def test_cached_counts_are_dropped(self, django_capture_on_commit_callbacks):
        me, other = account('me'), account('other')
        UserFollow.objects.create(follower=me, following=other)
        url = f'/api/v1/users/{other.user_id}/'
        viewer = APIClient()  # logged-out callers always get 0
        viewer.force_authenticate(other.user)
        assert viewer.get(url).data['follower_count'] == 1
        delete(me, django_capture_on_commit_callbacks)
        assert viewer.get(url).data['follower_count'] == 0


@pytest.mark.django_db
class TestFiles:
    def _with_files(self, **fields):
        fields.setdefault('avatar_url', f'{AVATAR_BASE}/{AVATAR_KEY}')
        me = account('me', **fields)
        Work.objects.create(owner=me, upload_id='usr_1', title='w', program='office',
                            r2_keys=[f'works/{me.pk}/a.jpg'], cover_r2_key=f'works/{me.pk}/a.jpg')
        return me

    def _expire_links(self):
        PendingFileDeletion.objects.update(created_at=timezone.now() - timedelta(hours=1))

    def test_queued_in_the_transaction_and_deleted_after(self, storage, django_capture_on_commit_callbacks):
        me = self._with_files()
        with django_capture_on_commit_callbacks() as callbacks:
            deletion.delete_account(me)
        # written, and nothing touched before the commit
        assert set(PendingFileDeletion.objects.values_list('storage', 'key')) == {
            ('avatar', f'{AVATAR_BASE}/{AVATAR_KEY}'),
            ('work', f'works/{me.pk}/'), ('work', f'works/{me.pk}/a.jpg')}
        storage.avatar.assert_not_called()
        storage.works.delete_object.assert_not_called()
        storage.works.list_objects_v2.assert_not_called()

        for callback in callbacks:
            callback()
        storage.avatar.assert_called_once_with(AVATAR_KEY)
        storage.works.delete_object.assert_called_once()
        assert storage.works.delete_object.call_args.kwargs['Key'] == f'works/{me.pk}/a.jpg'
        # the prefix stays until the upload links given out before have expired
        assert list(PendingFileDeletion.objects.values_list('key', flat=True)) == [f'works/{me.pk}/']
        self._expire_links()
        call_command('purge_personal_data', stdout=StringIO())
        assert PendingFileDeletion.objects.count() == 0

    def test_prefix_removes_uploads_that_never_became_a_work(
            self, storage, django_capture_on_commit_callbacks):
        me = account('me')
        prefix = f'works/{me.pk}/'
        storage.works.list_objects_v2.side_effect = [
            {'Contents': [{'Key': prefix + 'x.jpg'}], 'IsTruncated': True, 'NextContinuationToken': 't'},
            {'Contents': [{'Key': prefix + 'y.jpg'}, {'Key': 'works/0/foreign.jpg'}], 'IsTruncated': False},
        ]
        delete(me, django_capture_on_commit_callbacks)
        deleted = [obj['Key'] for call in storage.works.delete_objects.call_args_list
                   for obj in call.kwargs['Delete']['Objects']]
        assert deleted == [prefix + 'x.jpg', prefix + 'y.jpg']
        assert storage.works.list_objects_v2.call_args_list[1].kwargs == {
            'Bucket': storage.works.list_objects_v2.call_args.kwargs['Bucket'],
            'Prefix': prefix, 'ContinuationToken': 't'}

    def test_failure_keeps_the_row_and_the_retry_removes_it(
            self, storage, django_capture_on_commit_callbacks):
        me = self._with_files()
        storage.avatar.side_effect = ConnectionError('down')
        storage.works.delete_object.side_effect = ConnectionError('down')
        storage.works.list_objects_v2.side_effect = ConnectionError('down')
        assert delete(me, django_capture_on_commit_callbacks).status_code == 204
        assert not User.objects.filter(username='me').exists()
        rows = PendingFileDeletion.objects.all()
        assert len(rows) == 3
        assert all(r.attempts == 1 and r.last_error == 'ConnectionError: down' for r in rows)

        storage.avatar.side_effect = None
        storage.works.delete_object.side_effect = None
        storage.works.list_objects_v2.side_effect = None
        self._expire_links()
        out = StringIO()
        call_command('purge_personal_data', stdout=out)
        assert 'files: 3 removed, 0 failed, 0 still waiting' in out.getvalue()

    def test_partly_failed_prefix_stays(self, storage, django_capture_on_commit_callbacks):
        me = account('me')
        storage.works.list_objects_v2.return_value = {'Contents': [{'Key': f'works/{me.pk}/x'}]}
        storage.works.delete_objects.return_value = {'Errors': [{'Key': 'x'}]}
        delete(me, django_capture_on_commit_callbacks)
        assert PendingFileDeletion.objects.get().attempts == 1

    def test_storage_not_configured_keeps_rows(self, settings, django_capture_on_commit_callbacks):
        me = self._with_files()
        settings.WORKS_R2_ENABLED = False
        settings.AVATAR_R2_ENABLED = False
        delete(me, django_capture_on_commit_callbacks)
        assert PendingFileDeletion.objects.filter(attempts=1).count() == 3

    def test_a_broken_retry_never_fails_the_request(self, monkeypatch, django_capture_on_commit_callbacks):
        def boom(*args, **kwargs):
            raise RuntimeError('boom')
        monkeypatch.setattr(deletion, 'process_pending_files', boom)
        assert delete(self._with_files(), django_capture_on_commit_callbacks).status_code == 204
        assert PendingFileDeletion.objects.count() == 3

    def test_switched_off_deletes_nothing(
            self, settings, storage, django_capture_on_commit_callbacks):
        settings.ACCOUNT_FILE_DELETION_ENABLED = False
        assert delete(self._with_files(), django_capture_on_commit_callbacks).status_code == 204
        assert deletion.process_pending_files() == (0, 0)
        assert PendingFileDeletion.objects.count() == 3
        assert not PendingFileDeletion.objects.exclude(attempts=0).exists()
        storage.avatar.assert_not_called()
        assert not storage.works.method_calls

    def test_prefixes_go_first_with_one_client_per_storage(self, monkeypatch):
        calls, made = [], []
        works = MagicMock()
        works.list_objects_v2.side_effect = lambda **kw: calls.append(kw['Prefix']) or {}
        works.delete_object.side_effect = lambda **kw: calls.append(kw['Key'])
        monkeypatch.setattr('apps.works.storage._make_s3_client',
                            lambda config=None: made.append('work') or works)
        monkeypatch.setattr('apps.accounts.storage.make_r2_client',
                            lambda config=None: made.append('avatar') or MagicMock())
        for age, key in enumerate(('works/2/b.jpg', 'works/2/', 'works/1/a.jpg', 'works/1/')):
            row = PendingFileDeletion.objects.create(storage='work', key=key)
            PendingFileDeletion.objects.filter(pk=row.pk).update(
                created_at=timezone.now() - timedelta(minutes=age))
        for digit in 'bc':
            PendingFileDeletion.objects.create(
                storage='avatar', key=f'{AVATAR_BASE}/avatars/{digit * 32}.webp')
        deletion.process_pending_files()
        assert calls == ['works/2/', 'works/1/', 'works/2/b.jpg', 'works/1/a.jpg']
        assert sorted(made) == ['avatar', 'work']

    def test_removal_runs_on_a_daemon_thread_that_closes_its_connections(self, monkeypatch):
        connections = MagicMock()
        monkeypatch.setattr(deletion, 'connections', connections)
        seen = []
        thread = REAL_IN_BACKGROUND(
            lambda: seen.append(threading.current_thread() is threading.main_thread()))
        thread.join(5)
        assert seen == [False] and thread.daemon
        connections.close_all.assert_called_once_with()

    def test_the_request_only_starts_the_removal(
            self, monkeypatch, storage, django_capture_on_commit_callbacks):
        started = []
        monkeypatch.setattr(deletion, '_in_background', started.append)
        assert delete(self._with_files(), django_capture_on_commit_callbacks).status_code == 204
        assert started == [deletion._delete_files_now]
        storage.avatar.assert_not_called()
        assert not storage.works.method_calls

    def test_an_avatar_a_profile_still_shows_is_not_deleted(self, storage):
        url = f'{AVATAR_BASE}/{AVATAR_KEY}'
        account('keeper', avatar_url=url)
        PendingFileDeletion.objects.create(storage='avatar', key=url)
        assert deletion.process_pending_files() == (1, 0)
        storage.avatar.assert_not_called()

    def test_only_own_work_keys(self, storage, django_capture_on_commit_callbacks):
        me = account('me')
        Work.objects.create(
            owner=me, upload_id='usr_1', title='w', program='office',
            r2_keys=['works/999999/theirs.jpg', f'works/{me.pk}1/neighbour.jpg', f'works/{me.pk}/../9/x.jpg',
                     AVATAR_KEY, f'works/{me.pk}/', 7],
            cover_r2_key='works/999999/theirs.jpg')
        delete(me, django_capture_on_commit_callbacks)
        storage.works.delete_object.assert_not_called()
        assert list(PendingFileDeletion.objects.values_list('key', flat=True)) == [f'works/{me.pk}/']

    @pytest.mark.parametrize('key', ['works/', '', 'works/1', 'avatars/x.webp', 'works/a/', 'works/1/b/c'])
    def test_a_bad_queued_key_is_never_deleted(self, storage, key):
        """Above all the bare 'works/' prefix, which would remove everybody's files."""
        PendingFileDeletion.objects.create(storage='work', key=key)
        assert deletion.process_pending_files() == (0, 1)
        storage.works.list_objects_v2.assert_not_called()
        storage.works.delete_object.assert_not_called()

    @pytest.mark.parametrize('url', [
        'https://lh3.googleusercontent.com/a/photo.jpg',
        'https://k.kakaocdn.net/dn/profile.jpg',
        f'{AVATAR_BASE}/avatars/../works/1/a.jpg',
        f'{AVATAR_BASE}/avatars/not-ours.webp',
        f'https://elsewhere.example.com/{AVATAR_KEY}',
    ])
    def test_foreign_avatar_url_is_never_deleted(self, storage, url, django_capture_on_commit_callbacks):
        delete(account('me', avatar_url=url), django_capture_on_commit_callbacks)
        storage.avatar.assert_not_called()
        assert not PendingFileDeletion.objects.filter(storage='avatar').exists()

    def test_avatar_another_account_shows_is_kept(self, storage, django_capture_on_commit_callbacks):
        url = f'{AVATAR_BASE}/{AVATAR_KEY}'
        account('other', avatar_url=url)
        delete(account('me', avatar_url=url), django_capture_on_commit_callbacks)
        storage.avatar.assert_not_called()

    def test_local_media_avatar(self, settings, tmp_path, django_capture_on_commit_callbacks):
        settings.AVATAR_R2_ENABLED = False
        settings.AVATAR_PUBLIC_BASE_URL = ''
        settings.MEDIA_ROOT = tmp_path
        stored = tmp_path / AVATAR_KEY
        stored.parent.mkdir()
        stored.write_bytes(b'x')
        delete(account('me', avatar_url=f'http://testserver/media/{AVATAR_KEY}'),
               django_capture_on_commit_callbacks)
        assert not stored.exists()
