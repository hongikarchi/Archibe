"""Thin, read-only loaders over the app DB (ORM reads only)."""
from ..models import AnalysisSession, SwipeEvent
from ..taste_start.session_pool import is_v2


def load_sessions(min_likes, since=None, exclude_users=(), max_per_user=None):
    """taste_v2 sessions with >= `min_likes` like swipes, oldest first, as plain dicts:
    {'user_id', 'multimodal_floor', 'swipes': [(canonical_bld_id, action), ...], 'exposed_ids': [...]}.
    """
    qs = AnalysisSession.objects.order_by('created_at', 'pk')
    if since is not None:
        qs = qs.filter(created_at__gte=since)
    if exclude_users:
        qs = qs.exclude(user_id__in=list(exclude_users))

    rows = [s for s in qs.only('session_id', 'user_id', 'original_filters', 'multimodal_floor', 'exposed_ids')
            if is_v2(s)]
    swipes = {s.pk: [] for s in rows}
    events = (SwipeEvent.objects.filter(session_id__in=list(swipes))
              .order_by('created_at', 'id')
              .values_list('session_id', 'canonical_bld_id', 'action'))
    for session_id, bld_id, action in events:
        swipes[session_id].append((bld_id, action))

    out, per_user = [], {}
    for s in rows:
        if sum(1 for _, action in swipes[s.pk] if action == 'like') < min_likes:
            continue
        if max_per_user is not None and per_user.get(s.user_id, 0) >= max_per_user:
            continue
        per_user[s.user_id] = per_user.get(s.user_id, 0) + 1
        out.append({'user_id': s.user_id, 'multimodal_floor': s.multimodal_floor,
                    'swipes': swipes[s.pk], 'exposed_ids': list(s.exposed_ids or [])})
    return out
