"""Unauthenticated liveness and readiness probes for Docker and Cloud Run."""

import logging

from django.db import Error as DatabaseError
from django.db import connection
from django.http import HttpRequest, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

logger = logging.getLogger(__name__)


@never_cache
@require_GET
def health_liveness(request: HttpRequest) -> JsonResponse:
    """Confirm the Django process is alive without hitting external dependencies."""
    return JsonResponse({"status": "ok"}, status=200)


@never_cache
@require_GET
def health_readiness(request: HttpRequest) -> JsonResponse:
    """Verify database connectivity via a lightweight SELECT 1 query."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        logger.exception("Readiness check failed: database unavailable")
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)

    return JsonResponse({"status": "ok", "database": "ok"}, status=200)
