from rest_framework.throttling import AnonRateThrottle


class VisitThrottle(AnonRateThrottle):
    """120 counted steps per minute per IP (class `rate` is the effective value).

    Many people can share one address (an office, a phone network); one visit sends
    at most 4.
    """
    scope = 'visit_count'
    rate = '120/min'
