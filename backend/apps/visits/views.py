"""POST visits/ -- count one step of one visit (VISIT-SOURCES-669). Nothing is logged."""
from django.conf import settings
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import SOURCES, STEPS, add_one
from .throttling import VisitThrottle


class VisitCountView(APIView):
    # No authentication: the request never says who sent it, a stale token must not
    # give 401, and AnonRateThrottle would not count signed-in callers.
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [VisitThrottle]
    parser_classes = [JSONParser]

    def initial(self, request, *args, **kwargs):
        # Before the throttle, which would keep the caller's address in the cache.
        if not settings.VISIT_COUNTS_ENABLED:
            raise NotFound()
        super().initial(request, *args, **kwargs)

    def post(self, request):
        data = request.data
        if not (
            isinstance(data, dict)
            and set(data) == {'source', 'step'}
            and all(isinstance(value, str) for value in data.values())
            and data['source'] in SOURCES
            and data['step'] in STEPS
        ):
            return Response({'detail': 'Invalid source or step.'}, status=status.HTTP_400_BAD_REQUEST)
        add_one(data['source'], data['step'])
        return Response(status=status.HTTP_204_NO_CONTENT)
