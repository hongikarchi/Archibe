import logging
import time
import uuid

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCurrentConsent, IsVerifiedUser

from ..models import Project
from .. import services
from ..caches import evict_projects_list, evict_project_detail, evict_user_profile_detail
from ..discovery_feed import DISCOVERY_REPORT_MARK, is_discovery_draft
from ..report_name import followed_board_name
from ..report_signature import liked_count, liked_signature
from ..services.axis_scores import compute_axis_scores
from ..services.persona_arch import persona_arch_for
from ..services.persona_name import apply_persona_name, persona_name_for
from ..throttles import ReportGenerateDayThrottle, ReportGenerateThrottle
from ._shared import _get_profile, _liked_id_only

logger = logging.getLogger('apps.recommendation')
RC = settings.RECOMMENDATION


# ── Reports ───────────────────────────────────────────────────────────────────

# Per-project report-generation lock: a duplicate concurrent POST waits for the
# leader and returns its stored report instead of paying for a second LLM call.
# The lock value is a per-request token; release is compare-then-delete so a
# leader whose TTL expired never deletes a later leader's lock. TTL is a crash
# fallback.
REPORT_LOCK_TTL = 120
# Must stay below the client fetch timeout (frontend core.js FETCH_TIMEOUT_MS=15s)
# so the follower's 202 actually reaches the browser.
REPORT_WAIT_BUDGET = 10
REPORT_WAIT_POLL = 1.0


def _report_lock_key(pk):
    return f'report_generate_lock:{pk}'


def _generation_id(report):
    """Per-generation id stamped into final_report by _generate (None if legacy)."""
    return report.get('generation_id') if isinstance(report, dict) else None


class ProjectReportGenerateView(APIView):
    permission_classes = [IsAuthenticated, IsVerifiedUser, HasCurrentConsent]
    throttle_classes   = [ReportGenerateThrottle, ReportGenerateDayThrottle]

    def post(self, request, pk):
        profile = _get_profile(request)
        project = Project.objects.filter(project_id=pk, user=profile).first() if profile else None
        if not project:
            return Response({'detail': 'Not found'}, status=status.HTTP_404_NOT_FOUND)

        # BACK-REPORT-CACHE-1: short-circuit on stored report unless regenerate
        # is explicitly requested. Avoids Gemini call + DB write + cache eviction
        # on every revisit-triggered POST (was causing silent 429s + nondeterministic
        # report rewrites — reports.py regenerated+overwrote on every call).
        if project.final_report and not request.data.get('regenerate'):
            # 2026-09-28: no recompute on the cached short-circuit path -- a
            # legacy-format stored axis_scores is returned as-is (original
            # BACK-REPORT-CACHE-1 behaviour). It only upgrades to the new
            # embedding-projection shape via the generate/regenerate path below.
            # cached: nothing was generated, so the board was not renamed either.
            return Response({'final_report': project.final_report, 'axis_scores': project.axis_scores,
                             'persona_arch': project.persona_arch, 'cached': True})

        prev_gen = _generation_id(project.final_report)
        fr = project.final_report
        prev_sig = fr.get('source_signature') if isinstance(fr, dict) else None

        # Lock before the like recheck: only the lock holder may sleep waiting
        # for late likes, so parallel POSTs cannot pile up sleeping threads.
        # (cache lock, no DB transaction is open during the wait.)
        lock_key = _report_lock_key(pk)
        lock_token = uuid.uuid4().hex
        if not cache.add(lock_key, lock_token, REPORT_LOCK_TTL):
            return self._follow(request, pk, project, lock_key, prev_sig, prev_gen)

        try:
            # T1-c-1: if the client says the board has more likes than the server
            # sees, give in-flight swipe writes a short bounded window to land.
            liked_entries, like_count_mismatch = self._await_client_likes(
                project, request.data.get('client_liked_count'),
            )
            liked_id_strings = _liked_id_only(liked_entries)
            if not liked_id_strings:
                return self._no_likes_response()

            # Signature of the liked set this request will build from. The manual
            # "regenerate report" button (useRegeneration) deliberately asks for a
            # fresh LLM report even when the stored one is NOT stale, so equality
            # with prev_sig must NOT short-circuit. Dedupe is the per-project lock
            # plus a post-lock check that only fires when ANOTHER request
            # committed a current-signature report while we were generating.
            current_sig = liked_signature(liked_id_strings)
            stored = self._regenerated_since(request, project, prev_gen, current_sig)
            if stored is not None:
                return stored

            return self._generate(
                request, pk, profile, project, liked_id_strings, current_sig, prev_sig,
                like_count_mismatch,
            )
        finally:
            # Release only our own lock. get-then-delete is not atomic (Django's
            # cache API has no compare-and-delete); the tiny race is accepted.
            if cache.get(lock_key) == lock_token:
                cache.delete(lock_key)

    def _follow(self, request, pk, project, lock_key, prev_sig, prev_gen):
        """Duplicate POST while a leader holds the lock: no like recheck here."""
        liked_id_strings = _liked_id_only(project.liked_ids)
        client_count = self._client_count(request.data.get('client_liked_count'))
        if client_count is not None and liked_count(project.liked_ids) < client_count:
            # Server is behind the client: the signature is read after the leader
            # (which does wait for late likes) finishes.
            return self._wait_for_leader(pk, lock_key, prev_sig, prev_gen, None)
        if not liked_id_strings:
            return self._no_likes_response()
        current_sig = liked_signature(liked_id_strings)
        stored = self._regenerated_since(request, project, prev_gen, current_sig)
        if stored is not None:
            return stored
        return self._wait_for_leader(pk, lock_key, prev_sig, prev_gen, current_sig)

    @staticmethod
    def _no_likes_response():
        return Response({'detail': 'No liked buildings yet'}, status=status.HTTP_400_BAD_REQUEST)

    @staticmethod
    def _regenerated_since(request, project, prev_gen, current_sig):
        """Optimistic re-POST guard.

        A follower that got 202 re-POSTs {regenerate: true, if_generation:
        <based_on>}. If the stored report was regenerated since (generation_id
        differs) AND was built from the current liked set, hand it back -- no 2nd
        LLM call. A newer report from an OLDER liked set (leader started before
        more likes) must not satisfy an explicit regenerate.
        """
        fr = project.final_report
        if (
            fr
            and 'if_generation' in request.data
            and request.data.get('if_generation') != prev_gen
            and isinstance(fr, dict)
            and fr.get('source_signature') == current_sig
        ):
            return Response({'final_report': fr, 'axis_scores': project.axis_scores,
                             'persona_arch': project.persona_arch})
        return None

    @staticmethod
    def _client_count(raw):
        """`client_liked_count` as a non-negative int, else None."""
        if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
            return None
        return raw

    @classmethod
    def _await_client_likes(cls, project, client_count):
        """Return (liked_entries, mismatch).

        `client_count` is the optional `client_liked_count` body field. Missing
        or invalid -> no check (backward compatible). When the server's distinct
        liked count is lower, re-read the board's liked ids every
        report_like_recheck_interval_s until it catches up or
        report_like_recheck_max_s elapses. Never raises; mismatch=True means the
        report is built from fewer likes than the client reported (a later like
        changes source_signature, so report_stale turns true on its own).
        """
        entries = project.liked_ids
        client_count = cls._client_count(client_count)
        if client_count is None or liked_count(entries) >= client_count:
            return entries, False
        max_wait = float(RC.get('report_like_recheck_max_s', 3.0))
        interval = max(float(RC.get('report_like_recheck_interval_s', 0.5)), 0.05)
        deadline = time.monotonic() + max_wait
        while time.monotonic() < deadline:
            time.sleep(interval)
            entries = Project.objects.filter(pk=project.pk).values_list('liked_ids', flat=True).first()
            if liked_count(entries) >= client_count:
                return entries, False
        return entries, True

    @staticmethod
    def _stored_response(pk):
        row = Project.objects.filter(project_id=pk).values('final_report', 'axis_scores', 'persona_arch').first()
        if row and row['final_report']:
            return Response(row)
        return None

    def _wait_for_leader(self, pk, lock_key, prev_sig, prev_gen=None, current_sig=None):
        deadline = time.monotonic() + REPORT_WAIT_BUDGET
        while cache.get(lock_key) is not None:
            if time.monotonic() >= deadline:
                return Response(
                    {'status': 'in_progress', 'detail': 'Report generation in progress.',
                     'retry_after': 5, 'based_on': prev_gen},
                    status=status.HTTP_202_ACCEPTED,
                    headers={'Retry-After': '5'},
                )
            time.sleep(REPORT_WAIT_POLL)
        # Only hand back the stored report if the leader actually committed a
        # current-signature one (generation_id changed -- a same-signature manual regenerate
        # keeps source_signature, so the signature cannot tell); a failed leader
        # leaves the pre-request report in place.
        stored = self._stored_response(pk)
        if stored is not None:
            if current_sig is None:
                liked = Project.objects.filter(project_id=pk).values_list('liked_ids', flat=True).first()
                current_sig = liked_signature(_liked_id_only(liked))
            fr = stored.data['final_report']
            new_gen = _generation_id(fr)
            if new_gen != prev_gen:
                if fr.get('source_signature') == current_sig:
                    return stored
                # Leader committed a report from an older liked set: tell the
                # client to re-POST with if_generation=new_gen, which then
                # generates fresh against the current liked set.
                return Response(
                    {'status': 'in_progress', 'detail': 'Report is out of date; retry.',
                     'retry_after': 1, 'based_on': new_gen},
                    status=status.HTTP_202_ACCEPTED,
                    headers={'Retry-After': '1'},
                )
        return Response({'detail': 'Report generation failed.'}, status=status.HTTP_502_BAD_GATEWAY)

    def _generate(self, request, pk, profile, project, liked_id_strings, current_sig, prev_sig,
                  like_count_mismatch=False):
        # BACK-LLM-5: ground the report in BOTH sides of the swipe history +
        # the requesting profile's language preference (fallback 'ko').
        disliked_id_strings = list(project.disliked_ids or [])
        language = getattr(profile, 'language', 'ko') or 'ko'
        logger.info(
            'Persona report generation start: project=%s regenerate=%s liked_used=%d',
            pk, bool(request.data.get('regenerate')), liked_count(liked_id_strings),
        )

        # The report's single buildings query also returns the liked buildings'
        # embeddings; compute_axis_scores reuses them instead of re-querying.
        embedding_sink = {}
        try:
            report = services.generate_persona_report(
                liked_id_strings, disliked_id_strings, language,
                embedding_sink=embedding_sink,
            )
        except (ValueError, RuntimeError) as e:
            return Response(
                {'detail': str(e), 'error_type': type(e).__name__},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if not report:
            return Response(
                {'detail': 'No building data found for report generation'},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Empty sink (mocked/failed prefetch) -> None -> compute_axis_scores queries itself.
        axis_scores = compute_axis_scores(liked_id_strings, embeddings=embedding_sink or None)

        # The arch is decoration: failing to decide it never fails the report.
        try:
            persona_arch = persona_arch_for(liked_id_strings, axis_scores)
        except Exception:
            logger.exception('Persona arch not decided (project=%s)', pk)
            persona_arch = None

        # FULL-REPORT-UI-1: stamp which liked set this report was built from so
        # ProjectSerializer.report_stale can detect later liked-building changes.
        if isinstance(report, dict):
            report['source_signature'] = current_sig
            report['source_count'] = liked_count(liked_id_strings)
            report['generation_id'] = uuid.uuid4().hex
            # Named from tags, not by the model; set before the board name follows it.
            apply_persona_name(report, persona_name_for(liked_id_strings, persona_arch), language)

        # Final writes are mutually exclusive with ProjectDetailView.patch (which
        # also row-locks and may re-save final_report): take the same row lock so
        # a PATCH cannot overwrite this fresh report with its stamped older copy.
        with transaction.atomic():
            locked = (
                Project.objects.select_for_update()
                .filter(pk=project.pk, user=profile)
                .first()
            )
            if locked is None:
                return Response({'detail': 'Not found'}, status=status.HTTP_404_NOT_FOUND)

            # Another request committed a current-signature report while this
            # one was generating: keep it (no overwrite, no rename, no evict).
            stored = locked.final_report
            if (
                isinstance(stored, dict)
                and stored.get('source_signature') == current_sig
                and prev_sig != current_sig
            ):
                return Response({'final_report': stored, 'axis_scores': locked.axis_scores,
                                 'persona_arch': locked.persona_arch})

            # Board name follows the new persona name unless the user renamed it
            # (current name != OLD report's persona name). Decided from the
            # LOCKED row, so a rename committed during the LLM call wins and the
            # old report is the one actually being replaced.
            new_name = followed_board_name(locked.name, stored, report, language)

            # The rename takes the draft's name prefix away: keep its origin in the
            # report, so Discovery still finds the board by id.
            if isinstance(report, dict) and is_discovery_draft(locked):
                report['generation_id'] = DISCOVERY_REPORT_MARK + report['generation_id']

            locked.final_report = report
            locked.axis_scores = axis_scores
            locked.persona_arch = persona_arch
            update_fields = ['final_report', 'axis_scores', 'persona_arch']
            if new_name is not None:
                locked.name = new_name
                update_fields.append('name')
            # Write ONLY these columns (never a stale copy of liked_ids
            # loaded before the slow LLM call).
            locked.save(update_fields=update_fields)

        # Evictions run after commit so readers never re-cache pre-commit state.
        evict_projects_list(profile.id)
        evict_project_detail(str(pk))
        # final_report / report_stale appear in the profile boards serializers, so
        # always drop the cached profile card (not only when the name followed).
        evict_user_profile_detail(profile.user.id)
        # Diagnostic: re-read the board's CURRENT liked set (one small query) so a
        # like that landed during the LLM call shows as liked_now != liked_used.
        # The report is saved: a failure here must not answer 500, or the client
        # asks (and pays) for another one.
        try:
            liked_used = liked_count(liked_id_strings)
            now_ids = Project.objects.filter(pk=project.pk).values_list('liked_ids', flat=True).first()
            liked_now = liked_count(now_ids)
            logger.info(
                'Persona report generated: project=%s regenerate=%s liked_used=%d liked_now=%d '
                'current_sig=%s prev_sig=%s now_sig=%s',
                pk, bool(request.data.get('regenerate')), liked_used, liked_now,
                current_sig, prev_sig, liked_signature(now_ids),
            )
            if liked_now != liked_used:
                logger.warning(
                    'Report built from %d likes but board now has %d (project=%s)',
                    liked_used, liked_now, pk,
                )
        except Exception:
            logger.exception('Report saved, but its diagnostic re-read failed (project=%s)', pk)
        body = {'final_report': report, 'axis_scores': axis_scores, 'persona_arch': persona_arch,
                'cached': False}
        if like_count_mismatch:
            body['like_count_mismatch'] = True
        return Response(body)
