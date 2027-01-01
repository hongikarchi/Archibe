"""
views.py -- apps/contests

  GET /api/v1/contests/       -- published, not past submission deadline, soonest first (cap 100)
      ?include_closed=1         -- then published past-deadline rows, latest closed first (cap 50)
  GET /api/v1/contests/<id>/  -- detail; opens past-deadline rows; hidden/pending -> 404

  POST   /api/v1/contests/<id>/interest/       -- 201 new / 200 existing {interest_count, interested}
  DELETE /api/v1/contests/<id>/interest/       -- 204 (idempotent)

  GET    /api/v1/contests/<id>/interested/     -- discoverable people interested (cap 50)

Design record: docs/decisions/2026-10-09-contest-real-data.md (§4-2).
"""
from django.db.models import BooleanField, Exists, OuterRef, Value
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import IsVerifiedUser
from apps.messaging.services import blocked_profile_ids

from .models import Contest, ContestInterest
from .serializers import ContestSerializer

_LIST_CAP = 100
_CLOSED_CAP = 50
_INTERESTED_CAP = 50


def _with_interested(qs, user):
    """Annotate `interested` for `user` as one Exists subquery (no N+1)."""
    profile = getattr(user, 'profile', None)
    if profile is None:
        return qs.annotate(interested=Value(False, output_field=BooleanField()))
    return qs.annotate(interested=Exists(
        ContestInterest.objects.filter(contest=OuterRef('pk'), user=profile)
    ))


class ContestListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        now = timezone.now()
        published = _with_interested(Contest.objects, request.user).filter(
            status=Contest.STATUS_PUBLISHED,
        )
        rows = list(
            published.filter(submission_deadline__gte=now)
            .order_by('submission_deadline', 'id')[:_LIST_CAP]
        )
        # Closed rows are a separate batch with their own cap, appended after the
        # open ones (the open list stays exactly as without the param).
        if request.query_params.get('include_closed') == '1':
            rows += list(
                published.filter(submission_deadline__lt=now)
                .order_by('-submission_deadline', '-id')[:_CLOSED_CAP]
            )
        data = ContestSerializer(rows, many=True, context={'now': now}).data
        return Response({'results': data})


class ContestDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        contest = get_object_or_404(
            _with_interested(Contest.objects, request.user),
            pk=pk, status=Contest.STATUS_PUBLISHED,
        )
        return Response(ContestSerializer(contest, context={'now': timezone.now()}).data)


class ContestInterestThrottle(UserRateThrottle):
    """60 interest toggles per user per minute (rate in DEFAULT_THROTTLE_RATES)."""
    scope = 'contest_interest'


class ContestInterestView(APIView):
    """POST + DELETE /api/v1/contests/<id>/interest/ (published contests only).

    Allowed after the deadline has passed. Counter maintained by signals.
    A user without a profile gets 403. Guests (is_guest) get 403
    verify_required: interest rows feed the planned interested-users list, and
    the frontend already opens the verify modal on that response.
    """

    permission_classes = [IsAuthenticated, IsVerifiedUser]
    throttle_classes = [ContestInterestThrottle]

    def post(self, request, pk):
        profile = getattr(request.user, 'profile', None)
        if profile is None:
            return Response({'detail': 'Profile not found.'}, status=status.HTTP_403_FORBIDDEN)
        contest = get_object_or_404(Contest, pk=pk, status=Contest.STATUS_PUBLISHED)
        _interest, created = ContestInterest.objects.get_or_create(user=profile, contest=contest)
        contest.refresh_from_db(fields=['interest_count'])
        return Response(
            {'interest_count': contest.interest_count, 'interested': True},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def delete(self, request, pk):
        profile = getattr(request.user, 'profile', None)
        if profile is None:
            return Response({'detail': 'Profile not found.'}, status=status.HTTP_403_FORBIDDEN)
        contest = get_object_or_404(Contest, pk=pk, status=Contest.STATUS_PUBLISHED)
        # Per-instance delete so post_delete signals fire; idempotent (0 rows -> still 204).
        for interest in ContestInterest.objects.filter(user=profile, contest=contest):
            interest.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ContestInterestedThrottle(UserRateThrottle):
    scope = 'contest_interested'
    rate = '60/min'  # pinned here, not in DEFAULT_THROTTLE_RATES


class ContestInterestedView(APIView):
    """GET /api/v1/contests/<id>/interested/ -- who is interested (D10, §4-2).

    Only people who left discovery on, have an active account and are not
    blocked either way. Newest interest first. The requester is left out.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [ContestInterestedThrottle]

    def get(self, request, pk):
        profile = getattr(request.user, 'profile', None)
        if profile is None:
            return Response({'detail': 'Profile not found.'}, status=status.HTTP_403_FORBIDDEN)
        contest = get_object_or_404(Contest, pk=pk, status=Contest.STATUS_PUBLISHED)
        # A user with no PersonalityProfile drops out through the opt-in join.
        rows = (
            ContestInterest.objects
            .filter(
                contest=contest,
                user__personality__discovery_opt_in=True,
                user__user__is_active=True,
            )
            # Block set is read fresh on every request, never cached.
            .exclude(user_id__in={profile.pk} | blocked_profile_ids(profile))
            .order_by('-created_at', '-id')
            .values(
                'user__user_id', 'user__display_name', 'user__avatar_url',
                'user__personality__type_code',
                *(f'user__personality__axis_{i}' for i in range(1, 6)),
            )[:_INTERESTED_CAP]
        )
        return Response({'results': [
            {
                'user_id': r['user__user_id'],
                'display_name': r['user__display_name'],
                'avatar_url': r['user__avatar_url'] or None,
                'type_code': r['user__personality__type_code'],
                'vector': [r[f'user__personality__axis_{i}'] for i in range(1, 6)],
            }
            for r in rows
        ]})
