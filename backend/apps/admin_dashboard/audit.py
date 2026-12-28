"""log_admin_action -- write one AdminAuditLog row for an ADMITTED admin request."""
import ipaddress
import logging

from rest_framework.throttling import BaseThrottle

from .models import AdminAuditLog

logger = logging.getLogger('apps.admin_dashboard')


def _client_ip(request):
    # The address the throttles count by (NUM_PROXIES): a caller writes the first entries itself.
    try:
        return str(ipaddress.ip_address(BaseThrottle().get_ident(request)))
    except ValueError:
        return None


def log_admin_action(request, action, target_type='', target_id='', payload=None, strict=False):
    """Best-effort by default: an audit-write failure must never break the admin read.

    strict=True re-raises so a caller inside transaction.atomic() rolls its mutation back.
    """
    try:
        return AdminAuditLog.objects.create(
            actor=request.user,
            action=action,
            target_type=target_type or '',
            target_id=str(target_id) if target_id != '' else '',
            payload=payload or {},
            ip=_client_ip(request),
        )
    except Exception:
        if strict:
            raise
        logger.exception('log_admin_action failed: action=%s', action)
        return None
